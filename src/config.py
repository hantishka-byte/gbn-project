"""
Configuration file loader for the GBN file-transfer node.

Config files are plain INI files, e.g.:

    [Network]
    LocalPort = 49129
    PeerHost  = 127.0.0.1
    PeerPort  = 49130

    [Protocol]
    DataSize   = 1024     ; bytes per PDU data field (<= 4096)
    ErrorRate  = 10        ; percent of PDUs corrupted in transit
    LostRate   = 10        ; percent of PDUs lost in transit
    SWSize     = 4         ; sender sliding window size
    InitSeqNo  = 1         ; first sequence number used
    Timeout    = 1000      ; retransmission timer, milliseconds

    [Files]
    SendFile = test_data/testfile_3mb.bin   ; file this node sends to its peer (optional)
    RecvFile = received_from_peer.bin        ; where to save the file this node receives (optional)
    LogFile  = logs/host1.log
"""

import configparser
from dataclasses import dataclass

from pdu import MAX_SEQ, MAX_DATA_SIZE


@dataclass
class NodeConfig:
    local_port: int
    peer_host: str
    peer_port: int
    data_size: int
    error_rate: float
    lost_rate: float
    sw_size: int
    init_seq_no: int
    timeout_ms: int
    send_file: str
    recv_file: str
    log_file: str
    name: str = "node"

    @property
    def timeout_sec(self) -> float:
        return self.timeout_ms / 1000.0


def load_config(path: str) -> NodeConfig:
    cp = configparser.ConfigParser(inline_comment_prefixes=(";", "#"))
    with open(path, "r", encoding="utf-8") as f:
        cp.read_file(f)

    net = cp["Network"]
    proto = cp["Protocol"]
    files = cp["Files"]

    cfg = NodeConfig(
        local_port=net.getint("LocalPort"),
        peer_host=net.get("PeerHost", fallback="127.0.0.1"),
        peer_port=net.getint("PeerPort"),
        data_size=proto.getint("DataSize", fallback=1024),
        error_rate=proto.getfloat("ErrorRate", fallback=0.0),
        lost_rate=proto.getfloat("LostRate", fallback=0.0),
        sw_size=proto.getint("SWSize", fallback=4),
        init_seq_no=proto.getint("InitSeqNo", fallback=1),
        timeout_ms=proto.getint("Timeout", fallback=1000),
        send_file=files.get("SendFile", fallback=""),
        recv_file=files.get("RecvFile", fallback=""),
        log_file=files.get("LogFile", fallback="gbn.log"),
        name=cp.get("Node", "Name", fallback="node") if cp.has_section("Node") else "node",
    )
    _validate(cfg)
    return cfg


def _validate(cfg: NodeConfig) -> None:
    if not (0 < cfg.data_size <= MAX_DATA_SIZE):
        raise ValueError(f"DataSize must be in (0, {MAX_DATA_SIZE}], got {cfg.data_size}")
    if not (0 <= cfg.error_rate <= 100):
        raise ValueError("ErrorRate must be a percentage in [0, 100]")
    if not (0 <= cfg.lost_rate <= 100):
        raise ValueError("LostRate must be a percentage in [0, 100]")
    # GBN correctness requirement: window size must be strictly less than the
    # sequence number space so that old and new packets can never be confused
    # (sequence numbers are 16-bit here, i.e. space size = 65536).
    if not (0 < cfg.sw_size < MAX_SEQ):
        raise ValueError(f"SWSize must satisfy 0 < SWSize < {MAX_SEQ} (16-bit seq space)")
    if cfg.timeout_ms <= 0:
        raise ValueError("Timeout must be positive (milliseconds)")


if __name__ == "__main__":
    import sys
    cfg = load_config(sys.argv[1] if len(sys.argv) > 1 else "config_host1.ini")
    print(cfg)
