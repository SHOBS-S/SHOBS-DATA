# 2. Installing and starting

SHOBS-DATA is a Python program. You install Python once, unzip SHOBS-DATA, and run one file that sets everything
else up. It takes a few minutes, most of it waiting for downloads. If you already run SHOBS-P or SHOBS-SCHED, it
works the same way.

## What you need

- **Windows 10 or 11, Linux, or a Mac.** SHOBS-DATA comes with start files for all three. It has been used on
  Windows; the Linux and Mac start files are the same ones SHOBS-P uses, but SHOBS-DATA itself has not yet been
  tried on Linux or a Mac by a user (see "Linux and the Mac" below).
- **Python 3.11 or newer, with Tkinter** (the window toolkit). Python from python.org includes it. On Windows,
  Anaconda or Miniconda also works.
- **Room for your library.** SHOBS-DATA copies a night's frames into it (it checks for room before it starts).
- **An internet connection** for the install, and for the VSX question when a new target turns up (chapter 4).
  Everything else works without one.

SHOBS-DATA uses three packages on top of Python: **NumPy**, **SciPy** and **Astropy** (it decodes every copied frame
with Astropy to prove its pixel data; the quality check finds stars with SciPy). The setup installs them for you.

## Install Python (Windows)

1. Go to [python.org/downloads](https://www.python.org/downloads/) and download the latest Python for Windows.
2. Run the installer. On the first screen, tick **Add python.exe to PATH**.
3. Click **Install Now** and wait for it to finish.

> **Tip:** If you already have Python 3.11 or newer (for SHOBS-P or SHOBS-SCHED, say), you can skip this.
> SHOBS-DATA tries each Python it finds and uses the first one that works, Tkinter included. Your Python itself is
> left as it is.

## Install SHOBS-DATA on Windows

1. Unzip SHOBS-DATA somewhere permanent, for example `C:\Astro\shobs_data`. Avoid your Downloads folder: the
   shortcuts point at this folder, so it should not move.
2. Open the folder. It holds files such as `data_app.py`, `Create shortcuts.bat`, `Run self-test.bat`,
   `run_windows.bat` and `README.md`.
3. Double-click **Create shortcuts.bat**. A black window opens. The first time it:
   - says `Looking for a Python that can run SHOBS-DATA...` and lists each Python it tries, with `usable:` beside
     the one that works, or `not usable:` and the reason for the others;
   - sets up SHOBS-DATA's own Python environment in `%LOCALAPPDATA%\SHOBS-DATA\python-env` (made from that Python,
     which is left untouched);
   - installs NumPy, SciPy and Astropy there;
   - makes a **SHOBS-DATA** icon on the Desktop and in the Start menu.
4. When it says `Done. Start SHOBS-DATA from the Desktop icon or the Start menu.`, press any key to close the window.

If the window says `SHOBS-DATA could not find a Python it can use`, every Python it tried is listed above that line
with the reason. Install Python from python.org (tick **Add python.exe to PATH**) and run **Create shortcuts.bat**
again. If it says `The shortcuts could not be made. Leave this window open and copy the message above.`, the lines
above it say why.

> **Tip:** To pin SHOBS-DATA to the taskbar, open the Start menu, right-click **SHOBS-DATA** and choose **Pin to
> taskbar**.

If you ever move the SHOBS-DATA folder, run **Create shortcuts.bat** again so the shortcuts point at the new place.

## Check the install with the self-test

1. In the SHOBS-DATA folder, double-click **Run self-test.bat** (on Linux or a Mac, see below).
2. Wait for it to finish. A SHOBS-DATA window may open and close by itself; that is part of the test.
3. The last result line should read `ALL PASSED`.

The test makes its own synthetic SSD and library in a temporary folder and runs a whole ingest on them, so it needs
none of your data and changes none of it. Its sections are:

| Section | What it checks |
|---|---|
| 1 Environment | Python, NumPy, SciPy, Astropy and Tk; that the test writes only to its temporary folder. |
| 2 Names and nights | The night (noon to noon) from the site longitude, east and west; the night-folder styles; Windows-safe names; target names matched across spellings. |
| 3 A whole ingest | Sorting into existing folders by sky position, flats with their targets, a dark set replacing an old one with its SHOBS-P masters, a damaged frame caught and kept out, a second run finding everything already there, deleting the originals. |
| 3e The quality check | On synthetic star fields: clouded frames found in magnitudes, a meridian flip named and not taken for cloud, the verdict, the results file, frames never changed, the shared instrument-profile file. |
| 4 The window | The window opens on the first-run page; every page shows. |
| 5 Your settings and library | Read only: your library folder and what is in it. Never a failure. |

Each check is marked `PASS` or `FAIL`. The log is written to `selftest_log.txt` in the SHOBS-DATA folder, and a copy
to `SHOBS-DATA_selftest_log.txt` in your Downloads folder. If you ever report a problem, attach this file. Chapter
9 has more.

## Start SHOBS-DATA

Double-click the **SHOBS-DATA** icon on the Desktop, or choose it from the Start menu. The program opens without a
console window. The first time it opens on the **Welcome** page to choose your library (chapter 3); after that, on
the **Ingest** page.

### Other ways to start

**run_windows.bat** starts SHOBS-DATA with a black console window beside it, using the same Python as the shortcuts,
and checks the packages first. Use it when the program will not start from its icon: the console shows the error,
and the window stays open with `The app did not start. Leave this window open and copy the message above.`

### Linux and the Mac

SHOBS-DATA comes with start files for Linux and the Mac. They do the same job as **Create shortcuts.bat**: find a
Python that can run SHOBS-DATA, give SHOBS-DATA its own Python environment, install the packages, and start the
program.

> **Note:** These start files are shared with SHOBS-P, where they have been used on Linux and on a Mac. SHOBS-DATA
> itself has not yet been tried on either by a user. If something does not work, please report it (chapter 9).

**Install Python.**

- **Mac:** install Python from [python.org/downloads/macos](https://www.python.org/downloads/macos/) (it includes
  Tk). When it has installed, run **Install Certificates.command** in its folder under Applications (the VSX
  question needs it).
- **Linux:** Python 3.11 or newer with Tkinter. If it is missing, the start file names the package for your system
  (on Debian or Ubuntu, `sudo apt install python3-tk`).

**Start SHOBS-DATA.**

- **Mac:** double-click **Start SHOBS-DATA.command**. The first time, macOS may refuse to open a file from a
  downloaded zip. Then Control-click (or right-click) it, choose **Open**, and **Open** again. The environment goes in
  `~/Library/Application Support/SHOBS-DATA/python-env`. Keep the Terminal window open while SHOBS-DATA runs.
- **Linux:** in a terminal, in the SHOBS-DATA folder, type `./run_linux.sh`. The environment goes in
  `~/.local/share/SHOBS-DATA/python-env`. `./run_linux.sh --desktop` adds SHOBS-DATA to your applications menu, with
  its icon (no sudo needed).

The first time, it says `Looking for a Python that can run SHOBS-DATA...` and lists each Python it tries, as on
Windows; later starts reuse the environment. If it ends with `SHOBS-DATA could not find a Python it can use`, the
lines above say why each one failed.

**The self-test.** On a Mac, double-click **Run self-test.command**. On Linux, type `./run_linux.sh --selftest` (or
`./run_selftest.sh`). The log goes to the same two places as on Windows.

## Where SHOBS-DATA keeps your things

Your frames go into **your library** (chapter 3). SHOBS-DATA's own few files are in the **SHOBS data folder**, `.shobs`
in your user folder (`C:\Users\<you>\.shobs` on Windows, `~/.shobs` elsewhere), shared with SHOBS-P, SHOBS-SCHED and
SHOBS-FLUX:

| File | What it holds |
|---|---|
| `data_settings.json` | Your library folder, the night-folder style, the last source. |
| `data_ingest_log.jsonl` | One line per ingest (Ingest history… on the Ingest page). |
| `data_index.json` | Where each target folder in your library points on the sky (read again when a folder changes). |
| `data_catalogue.json` | What the Catalogue read from each night's first and last light, and each folder's size (read again when a folder changes; chapter 10). |
| `data_work_cache.json` | VSX's answers for new targets (chapter 4). |
| `data.log` | What SHOBS-DATA did, and any error with its details (chapter 9). |

The name `.shobs` starts with a dot, so Windows Explorer may hide it: type `%USERPROFILE%\.shobs` into the Explorer
address bar to go straight there.

The Python environment is separate again: it holds only Python and its packages, in `%LOCALAPPDATA%\SHOBS-DATA` on
Windows, `~/Library/Application Support/SHOBS-DATA` on a Mac and `~/.local/share/SHOBS-DATA` on Linux.

## Updating to a new version

1. Unzip the new version, over the old folder or beside it.
2. On Windows, double-click **Create shortcuts.bat** in the new folder. It points the shortcuts at it and installs
   any new packages the new version needs. On Linux or a Mac, just start the new version with its start file.
3. Run the self-test once.

Your settings and the ingest log stay where they are, in the `.shobs` folder; your library is not touched.

---

Previous: [1. What SHOBS-DATA is](01-what-it-is.md) · Next: [3. The first run: your library](03-first-run.md)
