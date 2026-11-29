"""
Thread-safe communication-state logger.

Log line formats are exactly as required by the project specification:

    Send event:
        <n>, pdu_to_send=<seq>, status=<New|TO|RT>, ackedNo=<ack>[, extra]

    Receive event:
        <n>, pdu_exp=<seq>, pdu_recv=<seq>, status=<DataErr|NoErr|OK>[, extra]

Where, per the spec's own naming:
    New  -> first transmission of this PDU
    TO   -> retransmission triggered by a timeout
    RT   -> retransmission for any other reason (kept distinct from TO)
    DataErr -> checksum failed (corrupted frame)
    NoErr   -> sequence number was wrong (out-of-order / unexpected seq)
    OK      -> correct, in-order, uncorrupted frame

Each node keeps its own monotonically increasing send-counter and
receive-counter (both starting at 1), as the spec asks for ("顺序编号，
反映第几次发送/接收，从1开始").
"""

import os
import threading
import time


class NodeLogger:
    def __init__(self, log_file: str, node_name: str = ""):
        self.log_file = log_file
        self.node_name = node_name
        os.makedirs(os.path.dirname(log_file) or ".", exist_ok=True)
        self._lock = threading.Lock()
        self._send_n = 0
        self._recv_n = 0
        # truncate / create fresh log for this run
        with open(self.log_file, "w", encoding="utf-8") as f:
            f.write(f"# GBN communication log - node={node_name} - started {time.strftime('%Y-%m-%d %H:%M:%S')}\n")

    def _write(self, line: str) -> None:
        with self._lock:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(line + "\n")

    def log_send(self, pdu_to_send: int, status: str, acked_no: int, extra: str = "") -> int:
        with self._lock:
            self._send_n += 1
            n = self._send_n
        line = f"{n}, pdu_to_send={pdu_to_send}, status={status}, ackedNo={acked_no}"
        if extra:
            line += f", {extra}"
        self._write(line)
        return n

    def log_recv(self, pdu_exp: int, pdu_recv: int, status: str, extra: str = "") -> int:
        with self._lock:
            self._recv_n += 1
            n = self._recv_n
        line = f"{n}, pdu_exp={pdu_exp}, pdu_recv={pdu_recv}, status={status}"
        if extra:
            line += f", {extra}"
        self._write(line)
        return n

    def log_note(self, text: str) -> None:
        self._write(f"# {text}")
