# 2. Installing and starting

SHOBS-DATA is a Python program. You install Python once, unzip SHOBS-DATA, and run one file that sets everything
else up. It takes a few minutes, most of it waiting for downloads. If you already run SHOBS-P or SHOBS-SCHED, it
works the same way: from 1.1.0 SHOBS-DATA uses the same setup and start files as they do.

## What you need

- **Windows 10 or 11, a Mac (macOS 12 Monterey or newer), or Linux.** SHOBS-DATA comes with start files for all
  three. It has been used on Windows; its Linux and Mac start files are the ones SHOBS-P and SHOBS-SCHED use, but
  SHOBS-DATA itself has not yet been tried on Linux or a Mac by a user (see "Linux and the Mac" below).
- **Python 3.11 or newer, with Tkinter** (the window toolkit). Python from python.org includes it. On Windows,
  Anaconda or Miniconda also works. On Linux, Python 3.13 is the best choice; on Windows and the Mac, Python 3.14
  (python.org makes no new 3.13 installers: 3.13.17 was the last).
- **Room for your library.** SHOBS-DATA copies a night's frames into it (it checks for room before it starts).
- **An internet connection** for the install, and for the VSX question when a new target turns up (chapter 4) and
  the target's position in the quality check (chapter 11). Everything else works without one.

SHOBS-DATA uses three packages on top of Python: **NumPy**, **SciPy** and **Astropy** (it decodes every copied frame
with Astropy to prove its pixel data; the quality check finds stars with SciPy). The setup installs them for you.

## Install Python (Windows)

1. Go to [python.org/downloads/windows](https://www.python.org/downloads/windows/) and download Python 3.14 for
   Windows (3.13.17, the last 3.13 with an installer, works too; a Python 3.13 you already have is used first). The
   very newest Python can be too new: some packages may not have ready-made copies for it yet. SHOBS-DATA then tries
   your next Python by itself, and says so.
2. Run the installer. On the first screen, tick **Add python.exe to PATH**. This matters: the SHOBS-DATA start files
   find Python this way.
3. Click **Install Now** and wait for it to finish.

> **Tip:** If you already have Python 3.11 or newer (for SHOBS-P or SHOBS-SCHED, say), you can skip this.
> SHOBS-DATA checks each Python it finds (3.13, 3.12 and 3.11 first, then newer ones) and uses the first one whose
> packages install ready-made, with Tkinter. It never compiles anything. Your Python itself is left as it is.

## Install SHOBS-DATA on Windows

1. Unzip SHOBS-DATA somewhere permanent, for example `C:\Astro\shobs_data`. Avoid your Downloads folder: the
   shortcuts point at this folder, so it should not move.
2. Open the folder. It holds files such as `data_app.py`, `Create shortcuts.bat`, `Run self-test.bat`,
   `run_windows.bat` and `README.md`.
3. Double-click **Create shortcuts.bat**. A black window opens. The first time it:
   - says `Looking for a Python that can run SHOBS-DATA...` and lists each Python it tries, ending with `usable:`
     and the one it picked (or `not usable:` and the reason for the others);
   - sets up SHOBS-DATA's own Python environment in `%LOCALAPPDATA%\SHOBS-DATA\python-env` (made from that Python,
     which is left untouched);
   - says `Installing the Python packages SHOBS-DATA needs...` and downloads NumPy, SciPy and Astropy, one
     `getting …` line each. When a Python has no ready-made copies of some packages, it says so and tries the next
     Python;
   - ends with `✔ SHOBS-DATA is set up with Python 3.13.x.` (or whichever it used) and makes a **SHOBS-DATA** icon
     on the Desktop and in the Start menu.
4. When it says `Done. Start SHOBS-DATA from the Desktop icon or the Start menu.`, press any key to close the window.

If the window says `SHOBS-DATA could not find a Python it can use`, every Python it tried is listed above that line
with the reason. Install Python from python.org (tick **Add python.exe to PATH**) and run **Create shortcuts.bat**
again. If it says `The shortcuts could not be made. Leave this window open and copy the message above.`, the lines
above it say why.

pip, the tool that downloads the packages, writes its own detailed messages to **pip_log.txt** next to the
environment: `%LOCALAPPDATA%\SHOBS-DATA\pip_log.txt` on Windows, `~/Library/Application Support/SHOBS-DATA/pip_log.txt`
on a Mac, `~/.local/share/SHOBS-DATA/pip_log.txt` on Linux. If you report a setup problem, attach this file.

> **Tip:** To pin SHOBS-DATA to the taskbar, open the Start menu, right-click **SHOBS-DATA** and choose **Pin to
> taskbar**.

If you ever move the SHOBS-DATA folder, run **Create shortcuts.bat** again so the shortcuts point at the new place.

## Check the install with the self-test

1. In the SHOBS-DATA folder, double-click **Run self-test.bat** (on Linux or a Mac, see below).
2. Wait for it to finish (under a minute). A SHOBS-DATA window may open and close by itself; that is part of the test.
3. The test's own last line reads `RESULT: ALL PASSED`, and the window then ends with `✔ Self-test passed.` and
   where the log is. If a check failed, it ends with `✖ Self-test: N checks failed` instead (the `RESULT` line above
   it names them); if the test itself crashed, with `✖ The self-test itself crashed (see CRASHED above).`; if setup
   failed, with `✖ The self-test could not run` (the lines above say why).

The test makes its own synthetic SSD and library in a temporary folder and runs a whole ingest on them, so it needs
none of your data and changes none of it. Its sections are:

| Section | What it checks |
|---|---|
| 1 Environment | Python, NumPy, SciPy, Astropy and Tk; that the test writes only to its temporary folder. |
| 2 Names and nights | The night (noon to noon) from the site longitude, east and west; the night-folder styles; Windows-safe names; target names matched across spellings. |
| 3 A whole ingest | Sorting into existing folders by sky position, flats with their targets, a dark set replacing an old one with its SHOBS-P masters, a damaged frame caught and kept out, a second run finding everything already there, deleting the originals. |
| 3b Fixing what the capture got wrong | Lights filed by where they point (OBJECT fixed in the library copy, the original unchanged), the dark check, flats matched by focus, pre-calibrated and cut-short frames kept apart. |
| 3c The catalog | Every night found and dated by its lights (noon to noon), a results folder spelled 'Ouput' flagged, a night's note, links that show where a file is; reading the library changes nothing in it. |
| 3d The ledger | A report's pending row, the Pending filter, Mark sent kept in the night folder, a row added by hand; a newer or damaged ledger file left alone. |
| 3e The quality check | On synthetic star fields: clouded frames found in magnitudes, a meridian flip named and not taken for cloud, the verdict, the results file, frames never changed, the shared instrument-profile file. |
| 4 The window | The window opens on the first-run page; every page shows. |
| 5 Your settings and library | Read only: your library folder and what is in it. Never a failure. |
| 6 The shared files | The files every SHOBS app carries (the start files, the link and profile files) are exactly the ones this version was built with (`shared_manifest.json`). |

Each check is marked `PASS` or `FAIL`. The log is written to `selftest_log.txt` in the SHOBS-DATA folder, and a copy
to `SHOBS-DATA_selftest_log.txt` in your Downloads folder (wherever Windows keeps it, a moved Downloads folder too).
If you ever report a problem, attach this file. Chapter 9 has more.

## Start SHOBS-DATA

Double-click the **SHOBS-DATA** icon on the Desktop, or choose it from the Start menu. The program opens without a
console window. The first time it opens on the **Welcome** page to choose your library (chapter 3); after that, on
the **Ingest** page.

### Other ways to start

**run_windows.bat** starts SHOBS-DATA with a black console window beside it, using the same Python as the shortcuts,
and checks the packages first. Use it when the program will not start from its icon: the console shows the error,
and the window stays open with `SHOBS-DATA did not start, or stopped with an error. Leave this window open and copy
the message above.`

### Linux and the Mac

SHOBS-DATA comes with start files for Linux and the Mac. They do the same job as **Create shortcuts.bat**: find a
Python that can run SHOBS-DATA, give SHOBS-DATA its own Python environment, install the packages, and start the
program.

> **Note:** These start files are SHOBS-P's and SHOBS-SCHED's, where they have been used on Linux and on a Mac.
> SHOBS-DATA itself has not yet been tried on either by a user. If something does not work, please report it
> (chapter 9).

**Install Python.**

- **Mac:** install **Python 3.14** from [python.org/downloads/macos](https://www.python.org/downloads/macos/) (it
  includes Tk). Pick 3.14 even if a newer Python is offered: a brand-new Python often has no ready-made copies of
  the packages yet. When it has installed, run **Install Certificates.command** in its folder under Applications:
  SHOBS-DATA's online questions (VSX, SIMBAD) need it, and python.org's Mac Python does not do it by itself.
- **Linux:** Python 3.13, 3.12 or 3.11 with Tkinter. Most distributions already have Python; add Tkinter (and, on
  Debian-based systems, the venv package) with your package manager: `sudo apt install python3-tk python3-venv`
  (Debian, Ubuntu, Mint), `sudo dnf install python3-tkinter` (Fedora), `sudo pacman -S tk` (Arch).

**Start SHOBS-DATA.**

- **Mac:** double-click **Start SHOBS-DATA.command**. The first time, macOS may refuse to open a file from a
  downloaded zip. Then Control-click (or right-click) it, choose **Open**, and **Open** again. On macOS 15 and newer
  there may be no **Open**: go to System Settings → Privacy & Security, scroll down and press **Open Anyway**; or, in
  Terminal in the SHOBS-DATA folder, type `xattr -d com.apple.quarantine *.command *.sh`. The environment goes in
  `~/Library/Application Support/SHOBS-DATA/python-env`. Keep the Terminal window open while SHOBS-DATA runs.
- **Mac, an app with its icon:** double-click **Create shortcut.command** once. It makes **SHOBS-DATA.app** in
  Applications (the one in your home folder if you may not write to the main one) and puts **SHOBS-DATA** on your
  Desktop; drag it to the Dock to keep it there. The app starts SHOBS-DATA from this folder through Terminal. Run
  **Create shortcut.command** again if you move the folder.
- **Linux:** in a terminal, in the SHOBS-DATA folder, type `./run_linux.sh`. The environment goes in
  `~/.local/share/SHOBS-DATA/python-env`. `./run_linux.sh --desktop` adds SHOBS-DATA to your applications menu, with
  its icon (no sudo needed).

The first time, it says `Looking for a Python that can run SHOBS-DATA...` and lists each Python it tries, as on
Windows; later starts reuse the environment. If it ends with `SHOBS-DATA could not find a Python it can use`, the
lines above say why each one failed. A brand-new Python with no ready-made packages yet is not an error: SHOBS-DATA
says so and tries the next one.

**The self-test.** On a Mac, double-click **Run self-test.command**. On Linux, type `./run_selftest.sh`. The log
goes to the same two places as on Windows, and the last lines say how it went, as on Windows.

## Where SHOBS-DATA keeps your things

Your frames go into **your library** (chapter 3). SHOBS-DATA's own few files are in the **SHOBS data folder**, `.shobs`
in your user folder (`C:\Users\<you>\.shobs` on Windows, `~/.shobs` on a Mac and on Linux), shared with SHOBS-FLUX:

| File or folder | What it holds |
|---|---|
| `data_settings.json` | Your library folder, the night-folder style, the site's clock, the last source, the quality-check limits and the folders added on the Quality check page (chapters 7 and 11). |
| `data_ingest_log.jsonl` | One line per ingest (Ingest history… on the Ingest page). |
| `data_index.json` | Where each target folder in your library points on the sky (read again when a folder changes). |
| `data_catalogue.json` | What the Catalog read from each night's first and last light, and each folder's size (read again when a folder changes; chapter 10). |
| `data_work_cache.json` | VSX's answers for new targets (chapter 4). |
| `data_target_cache.json` | SIMBAD's positions for targets, for the quality check (chapter 11). |
| `data_quality\` | The quality-check results of folders outside your library (chapter 11; a library night keeps its own in its night folder). |
| `data_unzipped\` | The working copy of a MicroObservatory zip while it is read (chapter 4); emptied when the next source is scanned. |
| `data.log` | What SHOBS-DATA did, and any error with its details (chapter 9). |

The name `.shobs` starts with a dot, so Windows Explorer may hide it: type `%USERPROFILE%\.shobs` into the Explorer
address bar to go straight there. On a Mac, press Cmd+Shift+. in Finder to show it; on Linux, Ctrl+H in most file
managers.

The Python environment is separate again: it holds only Python and its packages, in `%LOCALAPPDATA%\SHOBS-DATA` on
Windows, `~/Library/Application Support/SHOBS-DATA` on a Mac and `~/.local/share/SHOBS-DATA` on Linux.

## Updating to a new version

1. Unzip the new version, over the old folder or beside it.
2. On Windows, double-click **Create shortcuts.bat** in the new folder. It points the shortcuts at it and installs
   any new packages the new version needs. On Linux or a Mac, just start the new version with its start file (and
   run **Create shortcut.command** again on a Mac if it is in a new folder).
3. Run the self-test once.

Your settings and the ingest log stay where they are, in the `.shobs` folder; your library is not touched.

---

Previous: [1. What SHOBS-DATA is](01-what-it-is.md) · Next: [3. The first run: your library](03-first-run.md)
