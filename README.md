# GBN Reliable File Transfer — Source Project

Computer Networks — Network Programming Project 3
Student ID: 1820269129 | Name: Kalen Khantemir | Class: 1

A full-duplex, UDP-based implementation of the Go-Back-N sliding-window ARQ
protocol for reliable file transfer, written in Python 3. Both hosts run the
same program; each can simultaneously send a file to the other and receive
one back over a single UDP socket per side.

## Directory layout

```
src/                  Program source code (run this)
  main.py             CLI entry point
  gbn_node.py         Core GBN sender/receiver engine (threaded)
  pdu.py              PDU (frame) encode/decode, header layout, constants
  crc.py              CRC-CCITT (CRC-16/CCITT-FALSE) checksum
  config.py           .ini config file loader/validator
  error_sim.py        Configurable packet loss/corruption simulator
  logger.py           Structured, thread-safe event logger
  config_host1.ini    Example config for Host 1 (local loopback test)
  config_host2.ini    Example config for Host 2 (local loopback test)

analysis/             Performance analysis tooling
  run_experiments.py  Harness that runs the baseline + 5 parameter sweeps
  analyze_logs.py      Independent log-file parser -> stats CSV + charts
  results.csv          Raw results from run_experiments.py
  log_derived_stats.csv  Stats recomputed purely from log text (cross-check)
  charts/              Generated matplotlib charts (PNG)

diagrams/              Protocol diagrams (Mermaid sources + rendered PNGs)
  sequence.mmd/.png     Example send/ack/timeout exchange
  sender_state.mmd/.png  Sender state machine
  receiver_state.mmd/.png Receiver state machine
  architecture.mmd/.png  Thread/module architecture
  frame_structure.py/.png PDU byte-layout diagram (matplotlib)

screenshots/           Terminal screenshots used in the report (rendered
                        from genuinely captured program output — see the
                        .txt files alongside each .png for the raw text)

build/                 Windows .exe packaging
  build_windows.bat     One-command PyInstaller build script (run on Windows)
  README_BUILD.md       Why the .exe must be built on Windows, and how
```

## Running it (Linux/macOS/Windows, Python 3.8+)

No third-party dependencies — standard library only.

1. Edit `src/config_host1.ini` and `src/config_host2.ini` if needed (ports,
   error/loss rates, window size, timeout, file paths). `UDPPort` defaults
   to the last 4 digits of the student ID (9129/9130).
2. In one terminal: `python3 src/main.py src/config_host1.ini`
3. In another terminal: `python3 src/main.py src/config_host2.ini`
4. Each side sends its configured `SendFile` to the other and writes what
   it receives to `RecvFile`. Compare with `sha256sum` to verify integrity.

On Windows, use the prebuilt `.exe` (see `build/README_BUILD.md` to build
your own) or run with `python main.py config_host1.ini` the same way.

## Reproducing the performance analysis

```
cd analysis
python3 run_experiments.py      # runs baseline + all 5 sweeps, writes results.csv
python3 analyze_logs.py         # parses the raw logs, writes log_derived_stats.csv + charts/
```

## Reproducing the diagrams

```
cd diagrams
mmdc -i sequence.mmd -o sequence.png -b white -s 2        # repeat for the other .mmd files
python3 frame_structure.py                                 # matplotlib diagram
```

## Notes

- All test results, hashes, log excerpts and charts referenced in the report
  and slide deck come from real runs of this code.
- See the report's Section 4.3 and `build/README_BUILD.md` for why the
  Windows `.exe` must be built once on an actual Windows machine.
