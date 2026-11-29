"""
Core Go-Back-N node: a full-duplex peer that simultaneously
  (a) sends its own local file to the peer using a GBN sliding window
      sender, and
  (b) receives whatever file the peer is sending, acting as a GBN
      receiver,
over a *single* UDP socket shared by both roles (one socket per node,
not one per direction -- this is what "full duplex over one UDP
association" means here).

Threads per node:
  - recv_loop        : single thread, owns the UDP socket's recvfrom(),
                        demultiplexes incoming frames to the sender
                        logic (ACK/FIN_ACK) or receiver logic
                        (DATA/FIN).
  - sender_loop       : single thread, implements the classic GBN
                        sliding-window sender with a single
                        retransmission timer for the oldest
                        outstanding frame; on timeout the whole
                        window [base, nextseq) is retransmitted
                        ("go back N").

Threads communicate through a shared Condition variable
(`send_cond`) guarding the sender's state (base, nextseq, window,
timer deadline).
"""

import os
import socket
import threading
import time

from pdu import PDU, TYPE_DATA, TYPE_ACK, TYPE_FIN, TYPE_FIN_ACK, MAX_SEQ, seq_distance
from error_sim import LinkSimulator
from logger import NodeLogger


def _chunk_file(path: str, chunk_size: int, init_seq: int):
    """Split a file into (seq, data, is_last) chunks starting at init_seq.

    Always yields at least one chunk (possibly empty) so that an empty
    or missing SendFile still results in a single FIN frame, cleanly
    signalling "nothing to send" to the peer.
    """
    chunks = []
    seq = init_seq % MAX_SEQ
    if path and os.path.isfile(path):
        with open(path, "rb") as f:
            data = f.read(chunk_size)
            while True:
                nxt = f.read(chunk_size)
                is_last = (len(nxt) == 0)
                chunks.append((seq, data, is_last))
                seq = (seq + 1) % MAX_SEQ
                if is_last:
                    break
                data = nxt
    else:
        chunks.append((seq, b"", True))
    return chunks


class GBNNode:
    def __init__(self, cfg, verbose=True):
        self.cfg = cfg
        self.verbose = verbose
        self.logger = NodeLogger(cfg.log_file, cfg.name)
        self.link = LinkSimulator(cfg.error_rate, cfg.lost_rate)

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", cfg.local_port))
        self.sock.settimeout(0.2)
        self.peer_addr = (cfg.peer_host, cfg.peer_port)

        # ---- sender-side state (protected by send_cond) ----
        self.send_cond = threading.Condition()
        self.base = cfg.init_seq_no % MAX_SEQ
        self.next_seq = cfg.init_seq_no % MAX_SEQ
        self.window = {}            # seq -> PDU (for retransmission)
        self.timer_deadline = None  # monotonic time, or None if no timer running
        self.send_done = threading.Event()
        self.bytes_sent_file = 0

        # ---- receiver-side state (only touched by recv_loop thread) ----
        self.expected_seq = cfg.init_seq_no % MAX_SEQ
        self.recv_done = threading.Event()
        self._recv_buffer = bytearray()
        self._last_ack_sent = (cfg.init_seq_no - 1) % MAX_SEQ

        # stats
        self.stats = {
            "data_sent": 0, "data_retrans_timeout": 0, "ack_sent": 0,
            "data_recv_ok": 0, "data_recv_err": 0, "data_recv_seqerr": 0,
            "ack_recv": 0, "timeouts": 0,
        }

        self._stop = threading.Event()

    # ------------------------------------------------------------------
    # low-level send helpers
    # ------------------------------------------------------------------
    def _wire_send(self, pdu: PDU, is_retransmit_status=None, pdu_kind="DATA"):
        raw = pdu.encode()
        out, lost, corrupted = self.link.apply(raw)
        status = is_retransmit_status or "New"
        acked_no = (self.base - 1) % MAX_SEQ if pdu_kind in ("DATA",) else pdu.ack
        outcome = "LOST" if lost else ("CORRUPTED" if corrupted else "OK")
        self.logger.log_send(pdu.seq if pdu_kind == "DATA" else pdu.ack,
                              status, acked_no,
                              extra=f"pduType={pdu_kind}, outcome={outcome}")
        if out is not None:
            self.sock.sendto(out, self.peer_addr)

    def _send_data_pdu(self, pdu: PDU, status: str):
        kind = "FIN" if pdu.type == TYPE_FIN else "DATA"
        self._wire_send(pdu, is_retransmit_status=status, pdu_kind=kind)
        if status == "New":
            self.stats["data_sent"] += 1
        else:
            self.stats["data_retrans_timeout"] += 1

    def _send_ack(self, ack_value: int, is_fin_ack: bool = False):
        pdu = PDU(type=TYPE_FIN_ACK if is_fin_ack else TYPE_ACK, seq=0, ack=ack_value)
        self._wire_send(pdu, is_retransmit_status="New", pdu_kind="FIN_ACK" if is_fin_ack else "ACK")
        self._last_ack_sent = ack_value
        self.stats["ack_sent"] += 1

    # ------------------------------------------------------------------
    # sender logic (one thread)
    # ------------------------------------------------------------------
    def _sender_loop(self):
        chunks = _chunk_file(self.cfg.send_file, self.cfg.data_size, self.cfg.init_seq_no)
        total = len(chunks)
        idx = 0
        with self.send_cond:
            while True:
                # (1) fill the window as far as SWSize allows
                while idx < total and seq_distance(self.next_seq, self.base) < self.cfg.sw_size:
                    seq, data, is_last = chunks[idx]
                    ptype = TYPE_FIN if is_last else TYPE_DATA
                    pdu = PDU(type=ptype, seq=seq, ack=0, data=data)
                    self.window[seq] = pdu
                    self._send_data_pdu(pdu, "New")
                    self.bytes_sent_file += len(data)
                    if self.timer_deadline is None:
                        self.timer_deadline = time.monotonic() + self.cfg.timeout_sec
                    self.next_seq = (self.next_seq + 1) % MAX_SEQ
                    idx += 1

                # (2) done? (everything queued has been sent AND acked)
                if idx >= total and self.base == self.next_seq:
                    break

                # (3) wait for either a timer expiry or an ACK notification
                if self.timer_deadline is not None:
                    wait_s = max(0.0, self.timer_deadline - time.monotonic())
                else:
                    wait_s = None
                notified = self.send_cond.wait(timeout=wait_s)

                if not notified and self.timer_deadline is not None \
                        and time.monotonic() >= self.timer_deadline:
                    # ---- TIMEOUT: go back N -> resend whole outstanding window ----
                    self.stats["timeouts"] += 1
                    win_count = seq_distance(self.next_seq, self.base)
                    self.logger.log_note(
                        f"TIMEOUT event: base={self.base} next_seq={self.next_seq} "
                        f"window_pdus={win_count}")
                    s = self.base
                    while s != self.next_seq:
                        self._send_data_pdu(self.window[s], "TO")
                        s = (s + 1) % MAX_SEQ
                    self.timer_deadline = time.monotonic() + self.cfg.timeout_sec

        self.send_done.set()
        if self.verbose:
            print(f"[{self.cfg.name}] file send complete "
                  f"({self.bytes_sent_file} bytes, {total} PDUs).")

    def _handle_incoming_ack(self, pdu: PDU, corrupted: bool):
        with self.send_cond:
            if corrupted:
                self.logger.log_recv(self.base, -1, "DataErr", extra="pduType=ACK")
                return
            ack = pdu.ack
            is_fin_ack = (pdu.type == TYPE_FIN_ACK)
            # forward progress check: is `ack` within the currently outstanding window?
            dist = seq_distance(ack, self.base - 1)  # how far ack is past (base-1)
            in_range = 1 <= dist <= self.cfg.sw_size if self.window else dist >= 1
            self.logger.log_recv(self.base - 1, ack, "OK" if in_range or ack == (self.base - 1) % MAX_SEQ else "NoErr",
                                  extra=f"pduType={'FIN_ACK' if is_fin_ack else 'ACK'}")
            self.stats["ack_recv"] += 1
            if in_range:
                new_base = (ack + 1) % MAX_SEQ
                s = self.base
                while s != new_base:
                    self.window.pop(s, None)
                    s = (s + 1) % MAX_SEQ
                self.base = new_base
                if self.base == self.next_seq:
                    self.timer_deadline = None
                else:
                    self.timer_deadline = time.monotonic() + self.cfg.timeout_sec
                self.send_cond.notify_all()

    # ------------------------------------------------------------------
    # receiver logic (called from recv_loop thread only)
    # ------------------------------------------------------------------
    def _handle_incoming_data(self, pdu: PDU):
        if pdu.seq == self.expected_seq:
            self._recv_buffer.extend(pdu.data)
            self.stats["data_recv_ok"] += 1
            self.logger.log_recv(self.expected_seq, pdu.seq, "OK",
                                  extra=f"pduType={'FIN' if pdu.type == TYPE_FIN else 'DATA'}")
            is_fin = (pdu.type == TYPE_FIN)
            self.expected_seq = (self.expected_seq + 1) % MAX_SEQ
            self._send_ack(pdu.seq, is_fin_ack=is_fin)
            if is_fin:
                self._flush_recv_buffer()
                self.recv_done.set()
                if self.verbose:
                    print(f"[{self.cfg.name}] file receive complete "
                          f"({len(self._recv_buffer)} bytes) -> {self.cfg.recv_file}")
        else:
            self.stats["data_recv_seqerr"] += 1
            self.logger.log_recv(self.expected_seq, pdu.seq, "NoErr",
                                  extra=f"pduType={'FIN' if pdu.type == TYPE_FIN else 'DATA'}")
            # classic GBN: re-ACK the last correctly received, in-order frame
            self._send_ack(self._last_ack_sent)

    def _flush_recv_buffer(self):
        if self.cfg.recv_file:
            os.makedirs(os.path.dirname(self.cfg.recv_file) or ".", exist_ok=True)
            with open(self.cfg.recv_file, "wb") as f:
                f.write(self._recv_buffer)

    # ------------------------------------------------------------------
    # recv_loop: owns the socket
    # ------------------------------------------------------------------
    def _recv_loop(self):
        grace_deadline = None
        while True:
            if self._stop.is_set():
                break
            if self.send_done.is_set() and self.recv_done.is_set():
                if grace_deadline is None:
                    grace_deadline = time.monotonic() + max(3 * self.cfg.timeout_sec, 1.0)
                elif time.monotonic() >= grace_deadline:
                    break
            try:
                raw, _addr = self.sock.recvfrom(65535)
            except socket.timeout:
                continue
            except OSError:
                break

            pdu, ok = PDU.decode(raw)
            if not ok:
                self.stats["data_recv_err"] += 1
                self.logger.log_recv(self.expected_seq, -1, "DataErr", extra="pduType=UNKNOWN")
                continue

            if pdu.type in (TYPE_DATA, TYPE_FIN):
                self._handle_incoming_data(pdu)
            elif pdu.type in (TYPE_ACK, TYPE_FIN_ACK):
                self._handle_incoming_ack(pdu, corrupted=False)

    # ------------------------------------------------------------------
    def run(self, timeout_overall=None):
        self.logger.log_note(
            f"config: port={self.cfg.local_port} peer={self.peer_addr} "
            f"DataSize={self.cfg.data_size} ErrorRate={self.cfg.error_rate} "
            f"LostRate={self.cfg.lost_rate} SWSize={self.cfg.sw_size} "
            f"InitSeqNo={self.cfg.init_seq_no} Timeout={self.cfg.timeout_ms}ms")
        t_recv = threading.Thread(target=self._recv_loop, name=f"{self.cfg.name}-recv", daemon=True)
        t_send = threading.Thread(target=self._sender_loop, name=f"{self.cfg.name}-send", daemon=True)
        start = time.monotonic()
        t_recv.start()
        t_send.start()
        t_send.join(timeout=timeout_overall)
        t_recv.join(timeout=timeout_overall)
        elapsed = time.monotonic() - start
        self.sock.close()
        self.logger.log_note(f"run finished in {elapsed:.3f}s; stats={self.stats}")
        return elapsed, dict(self.stats)
