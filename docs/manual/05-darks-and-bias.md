# 5. Darks and bias: replacing a set

Darks and bias serve every night and every kind of work, so they live at the top of your library: **Darks\<exposure>**
(e.g. `Darks\120 Sec`) and **Bias**. They come in with whatever night you shot them, and are sorted by their header
(IMAGETYP), not by the night. A MicroObservatory delivery's darks are the exception: they are another camera's, so they
stay with their night (`<night> MOBS\Darks`) and never replace your sets (chapter 4). So do the bias and darks of a Las Cumbres
Observatory run.

Each folder holds **one set**. When you bring in a new set, it **replaces** the old one, because two sets in one folder
(different dates, temperatures or gains) would be stacked together by SHOBS-P.

## When it asks

A new set with **at least as many frames** as the old one, **shot at the same settings**, replaces it when you press
**Copy and verify**, without a question: the row's **State** says *Replaces the old set* beforehand, and the notes after copying say what was replaced
and where the old set went.

![Replace a set shot at other settings? (the library's darks at gain 0, the new ones at gain 100)](images/05-replace-question.png)

Three kinds of new set are asked about first (their row's **State** says *Asks before replacing*):

- one with **fewer** frames than the old one, so a stray frame or two (a single test dark, say) never replaces a good
  set unasked;
- one shot at **other settings**: another camera (by its model, not the spelling of its name: chapter 4, *Which camera*) or frame size, another gain, offset or binning, or a
  set-point temperature more than 2 °C away (1.1.0). The old set serves lights the new one does not (your bright-variable gain and your faint-transit gain, a
  summer and a winter set-point, a second camera), so it is never lost without your say. The question names what
  differs between the two sets (with the cameras when the camera or frame size differs), for example *They were shot at different settings (gain 0, -20 °C in the new set; gain 100, -10 °C in the
  library's): the old set serves lights the new one does not.* The question's title is then **Replace a set shot at
  other settings?** (or **Replace these sets?** when both reasons apply).

- one with **light in it** (1.4.1; chapter 4, *Light in the darks*): *Light got into the new set: they read
  10,258 to 33,603, the bias 501. Keep the old one.* The question's title is then **Replace with darks that have light in them?**,
  and **Keep the old sets** is the green button. When the old set has light in it too, the line says so instead.

  ![Replace with darks that have light in them? (an example)](images/05-light-question.png)

For a smaller set it reads:

> **Replace with a smaller set?**
> • Darks (120 s, gain 100, -10 °C): 30 new frames would replace 51 frames shot 6 Oct 2026, with SHOBS-P masters in
> W:\Darks\120 Sec. The new set is smaller than the old one.
>
> A smaller set, one shot at other settings, or darks with light in them are asked about first, so they never replace a
> good set, or one you still use, unasked. Replace: the new set is
> copied and verified first; only then does the old set go to the Recycle Bin, or to a _Replaced folder beside it
> where there is no Recycle Bin (SHOBS-P's masters made from it go too, so it builds new ones). Keep the old sets: the
> new ones are not copied, so sets never mix.

If bigger sets at the same settings are replaced in the same run, the question names them too (*Also replaced,
without asking (at least as many frames, same settings): …*). To keep the old set whatever the size, untick the new
set's row before copying.

> **Keeping two setups.** SHOBS-DATA keeps one set per exposure folder, because SHOBS-P stacks everything in a
> folder. If you use two gains or two set-points at the same exposure, answer **Keep the old sets** and keep the
> other setup's darks in a folder of your own (`Darks\120 Sec gain 0`, say), pointing SHOBS-P's Dark box at it when
> you reduce those lights.

- **Replace** (or no question, for a set at least as big): the new set is copied into a staging folder inside the Darks or Bias folder and verified. Only when
  **every** new frame has verified does the old set go to the **Recycle Bin**, together with the folders made from
  it (**SHOBS-P masters**, and TransitLab's **Debayered** copies), and the new set moves in. If any new frame fails,
  the old set stays, the staging folder is removed, the row says ✖ *(old set kept)*, and none of that set's
  originals is offered for deletion.
  An old frame with the same name as a new one but other content counts as part of the old set: it goes to the
  Recycle Bin with the rest, never overwritten.
- **Keep the old sets**: the smaller new darks and bias are not copied this time; everything else is. Their originals stay
  in the source and are not offered for deletion.
- **Cancel** (or Escape): nothing is copied.

The Recycle Bin is Windows'; you can restore the old set from there. If the set is too big for the Recycle Bin, Windows
asks before deleting it for good; say **No** and the set is moved aside instead (say **Yes** and it is gone). Where there is no Recycle Bin (a
network or removable drive, Linux, a Mac), the old set is moved into a `_Replaced <date-time>` folder beside it; delete
that folder yourself when you are happy with the new set. The note after copying says where the old set went, for
example *Darks (120 s, …): replaced 51 frames shot 6 Oct 2026, with SHOBS-P masters. The old set is in the Recycle
Bin (unless Windows asked to delete it for good and you said Yes).*

Bringing in the **same** set again (the frames already in the folder, identical) replaces nothing, so SHOBS-P's masters
made from it stay.

If something goes wrong after the old set has gone (a file held open by another program while the new set moves in),
the note says ✖ which part of the new set is still in the `_staging_SHOBS-DATA` folder and where the old set went. None
of that set's originals is offered for deletion; scan the source again and copy, and the set is completed (the
leftover staging folder is cleared).

## Sets that mix

A set is one exposure. If its frames differ in gain, temperature or binning, the row has a ⚠ note: *This set mixes
gains.* Look at whether you meant to shoot it that way. A set with frames from two cameras says so too (1.4.2): *This set mixes
cameras (…): copy one camera's at a time, or the lights of one are calibrated with the other's.*

The library also has to be as the scan saw it: a dark or bias folder that changed between **Scan** and **Copy and
verify** (a set added by hand meanwhile, say) stops the copy before anything is copied, so two sets never mix (chapter
4).

---

Previous: [4. Ingesting a night](04-ingest.md) · Next: [6. Deleting the originals](06-originals.md)
