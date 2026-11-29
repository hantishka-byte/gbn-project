"""
Entry point: run a single GBN node (one "host") from a config file.

Usage:
    python main.py [config.ini]
    GBNFileTransfer.exe [config.ini]      (frozen Windows build)

If no config path is given, looks for "config.ini" next to the program
(or in the current directory). Run this once per host (e.g. two
separate OS processes, typically on two separate machines); each
instance simultaneously sends its own SendFile to the peer and
receives whatever file the peer is sending, over Go-Back-N.
"""

import os
import sys

from config import load_config
from gbn_node import GBNNode


def _default_config_path():
    base = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    return os.path.join(base, "config.ini")


def main():
    if len(sys.argv) >= 2:
        cfg_path = sys.argv[1]
    else:
        cfg_path = _default_config_path()
        print(f"No config file given on the command line; trying {cfg_path!r}")

    if not os.path.isfile(cfg_path):
        print(f"ERROR: config file not found: {cfg_path}")
        print("Usage: GBNFileTransfer.exe <config.ini>")
        _pause_if_interactive()
        sys.exit(1)

    try:
        cfg = load_config(cfg_path)
    except Exception as exc:  # noqa: BLE001 - surface any config error to the user clearly
        print(f"ERROR: could not load config {cfg_path!r}: {exc}")
        _pause_if_interactive()
        sys.exit(1)

    print(f"[{cfg.name}] listening on UDP port {cfg.local_port}, "
          f"peer = {cfg.peer_host}:{cfg.peer_port}")
    print(f"[{cfg.name}] SendFile={cfg.send_file!r}  RecvFile={cfg.recv_file!r}  "
          f"LogFile={cfg.log_file!r}")
    print(f"[{cfg.name}] DataSize={cfg.data_size} SWSize={cfg.sw_size} "
          f"ErrorRate={cfg.error_rate}% LostRate={cfg.lost_rate}% "
          f"Timeout={cfg.timeout_ms}ms InitSeqNo={cfg.init_seq_no}")

    node = GBNNode(cfg)
    elapsed, stats = node.run()

    print(f"[{cfg.name}] finished in {elapsed:.3f}s")
    for k, v in stats.items():
        print(f"  {k}: {v}")

    _pause_if_interactive()


def _pause_if_interactive():
    """Keep the console window open when double-clicked on Windows."""
    if getattr(sys, "frozen", False) and os.name == "nt" and os.environ.get("GBN_NOPAUSE") != "1":
        try:
            input("\nPress Enter to close...")
        except EOFError:
            pass


if __name__ == "__main__":
    main()
