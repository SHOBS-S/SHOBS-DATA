# 1. What SHOBS-DATA is

SHOBS-DATA takes the frames from a night of observing (the ASIAIR SSD, a camera's capture folder, or a folder someone
sent you) and puts them away in **your library**, sorted the way SHOBS-P expects to find them. Every copy is
**proven** against its original before it counts, and the originals are never changed. Only when everything has
verified does SHOBS-DATA offer to delete the originals, and only if you say so.

It exists because most of October's problems at Shiloh Hill were data handling, not photometry: lights filed under the
wrong target, two flat sets in each other's folders, a dark cut short in copying that later stopped a calibration, and
a lot of copying by hand.

## What 0.1.0 does (milestone M1)

- **Reads every FITS frame's header** in the source: what it is (light, flat, dark, bias), when it was taken, what it
  points at, its exposure, gain and camera angle. It goes by the headers, not by the file or folder names.
- **Sorts** the frames: lights and their flats into the target's night folder; darks and bias into the library's
  shared Darks and Bias folders.
- **Finds the folders already there**: a target already in your library is found by where the telescope pointed, so
  frames named *HD 219134 b* still go into your existing *HD219134* folder.
- **Guesses the kind of work** for a new target (Exoplanet, Variables or Discovery); you can change it before copying.
- **Copies and verifies** every frame (chapter 4 says exactly what is checked), and never overwrites a file that is
  different.
- **Replaces** an old dark or bias set with a new one, after asking, once the new set has verified.
- **Offers to delete the originals** when everything has verified.
- **Keeps a log** of every ingest, in each night folder and on the Ingest log page.

## What comes later

| Milestone | What it adds |
|---|---|
| M2 | Fixing what the capture got wrong: lights under the wrong OBJECT name (caught by sky position), flats matched by focus and camera angle, dark-library checks for each night |
| M3 | A catalogue: every night in the library, searchable |
| M4 | A ledger: where each night's results were reported (AAVSO, ExoClock, ExoFOP…) and what is still pending |
| M5 | Checking other observers' data (MicroObservatory and others) **before** anyone spends time reducing it |
| M6 | SHOBS-P and SHOBS-FLUX open their folder pickers in your library |

## With the other SHOBS programs

SHOBS-DATA works on its own: you need nothing else to use it. With the others, the chain is: SHOBS-SCHED plans the
night, SHOBS-DATA brings the frames in, SHOBS-P reduces them, SHOBS-FLUX learns your system from them. SHOBS-DATA keeps
its settings in the same SHOBS data folder (`.shobs` in your user folder) as the others.
