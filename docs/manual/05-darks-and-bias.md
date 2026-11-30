# 5. Darks and bias: replacing a set

Darks and bias serve every night and every kind of work, so they live at the top of your library: **Darks\<exposure>**
(e.g. `Darks\120 Sec`) and **Bias**. They come in with whatever night you shot them, and are sorted by their header
(IMAGETYP), not by the night.

Each folder holds **one set**. When you bring in a new set, it **replaces** the old one, because two sets in one folder
(different dates, temperatures or gains) would be stacked together by SHOBS-P.

## The question

When you press **Copy and verify** and a new set would replace an old one, SHOBS-DATA asks first:

> **Replace the old sets?**
> • Darks (120 s, gain 100, -10 °C): 30 new frames replace 51 frames from 6 Oct 2026, with SHOBS-P masters in
> W:\Darks\120 Sec
>
> The new set is copied and verified first; only then does the old set go to the Recycle Bin (SHOBS-P's masters made
> from it go too, so it builds new ones). Keep the old sets: the new ones are not copied, so sets never mix.

- **Replace**: the new set is copied into a staging folder inside the Darks or Bias folder and verified. Only when
  **every** new frame has verified does the old set go to the **Recycle Bin**, together with the folders made from
  it (**SHOBS-P masters**, and TransitLab's **Debayered** copies), and the new set moves in. If any new frame fails,
  the old set stays, the staging folder is removed, and the row says ✖ *(old set kept)*.
- **Keep the old sets**: the new darks and bias are not copied this time; everything else is. Their originals stay
  in the source and are not offered for deletion.
- **Cancel** (or Escape): nothing is copied.

The Recycle Bin is Windows'; you can restore the old set from there. Where there is no Recycle Bin (a network drive,
Linux, a Mac), the old set is moved into a `_Replaced <date-time>` folder beside it instead; delete that folder yourself
when you are happy with the new set.

## Sets that mix

A set is one exposure. If its frames differ in gain, temperature or binning, the row has a ⚠ note: *This set mixes
gains.* Look at whether you meant to shoot it that way.

---

Previous: [4. Ingesting a night](04-ingest.md) · Next: [6. Deleting the originals](06-originals.md)
