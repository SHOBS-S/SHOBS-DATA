# 5. Darks and bias: replacing a set

Darks and bias serve every night and every kind of work, so they live at the top of your library: **Darks\<exposure>**
(e.g. `Darks\120 Sec`) and **Bias**. They come in with whatever night you shot them, and are sorted by their header
(IMAGETYP), not by the night. A MicroObservatory delivery's darks are the exception: they are another camera's, so they
stay with their night (`<night> MOBS\Darks`) and never replace your sets (chapter 4).

Each folder holds **one set**. When you bring in a new set, it **replaces** the old one, because two sets in one folder
(different dates, temperatures or gains) would be stacked together by SHOBS-P.

## When it asks

A new set with **at least as many frames** as the old one replaces it when you press **Copy and verify**, without a
question: the row's **State** says *Replaces the old set* beforehand, and the notes after copying say what was replaced
and where the old set went.

![Replace with a smaller set?](images/05-replace-question.png)

A new set with **fewer** frames than the old one is asked about first, so a stray frame or two (a single test dark,
say) never replaces a good set unasked:

> **Replace with a smaller set?**
> • Darks (120 s, gain 100, -10 °C): 30 new frames would replace 51 frames shot 6 Oct 2026, with SHOBS-P masters in
> W:\Darks\120 Sec. The new set is smaller than the old one.
>
> A smaller set is asked about first, so a stray frame or two never replaces a good set. Replace: the new set is
> copied and verified first; only then does the old set go to the Recycle Bin, or to a _Replaced folder beside it
> where there is no Recycle Bin (SHOBS-P's masters made from it go too, so it builds new ones). Keep the old sets: the
> new ones are not copied, so sets never mix.

If bigger sets are replaced in the same run, the question names them too (*Also replaced, without asking …*). To keep
the old set whatever the size, untick the new set's row before copying.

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
gains.* Look at whether you meant to shoot it that way.

---

Previous: [4. Ingesting a night](04-ingest.md) · Next: [6. Deleting the originals](06-originals.md)
