# Building the Windows executable

The GBN implementation (`src/`) is pure Python standard library — no
third-party dependencies at all (only `socket`, `struct`, `threading`,
`configparser`, `time`, `os`, `random` from the standard library) — so
packaging it is a single PyInstaller command.

**Why this isn't pre-built:** PyInstaller has to run on the target OS —
it does not cross-compile — and this project was developed on a Linux
machine. The executable has to be built once on an actual Windows 10
machine, which you need anyway, since the spec requires the program to
*run* on Windows 10.

## No access to a Windows machine at all?

You don't need VirtualBox, a licensed Windows copy, or a dual-boot setup.
Pick whichever of these is easiest for you:

- **GitHub Actions (recommended, free, no Windows needed anywhere):** push
  this project to a GitHub repo (public or private — the free tier
  includes Windows runner minutes). The workflow file already included at
  `.github/workflows/build-windows-exe.yml` will build the exe on a real
  Windows runner automatically. Trigger it from the repo's "Actions" tab
  ("Run workflow"), wait ~1-2 minutes, then download the
  `1820269129GBNFileTransfer-windows-exe` artifact from the finished run —
  it contains the `.exe` and a sample `config.ini`.
- **A campus computer lab or library PC:** most have Python preinstalled
  or let you install it; the whole build takes under 5 minutes (see below).
- **Ask a classmate with Windows** to run `build/build_windows.bat` for
  you and send back the resulting `.exe`.

## Steps if you do have a Windows machine (5 minutes, one-time)

1. Make sure Python 3.9+ is installed on the Windows machine
   (<https://www.python.org/downloads/windows/> — tick "Add python.exe
   to PATH" during install).
2. Unzip the submitted source project anywhere on that machine.
3. Double-click `build/build_windows.bat` (or run it from `cmd.exe`).
   It will:
   - `pip install pyinstaller`
   - run `pyinstaller --onefile` on `src/main.py`
   - copy a sample `config.ini` next to the resulting executable
4. You'll get `dist/1820269129GBNFileTransfer.exe` — a single,
   self-contained file with no Python installation required to *run*
   it (only to *build* it).

## Running it

```
1820269129GBNFileTransfer.exe                 REM uses config.ini next to the exe
1820269129GBNFileTransfer.exe C:\path\to.ini  REM or pass an explicit config file
```

Run one copy per host (two machines, or two folders/ports on the same
machine for a local demo — see `src/config_host1.ini` /
`src/config_host2.ini` for a working local pair) and each side will
simultaneously send its configured `SendFile` and receive into
`RecvFile`.

If you'd rather not build it yourself, the already-tested way to run
everything (used for every result in the project report) is simply:

```
python main.py config_host1.ini
python main.py config_host2.ini
```

from inside `src/`, with Python 3 installed — no build step needed.
