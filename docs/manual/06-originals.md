# 6. Deleting the originals

When copying has finished and at least one copy verified, SHOBS-DATA asks:

![The Delete the originals question](images/06-delete-question.png)

> **Delete the originals from E:\  (ASISSD)?**
> These 506 files were copied to the library and verified, so their originals in E:\  (ASISSD) are no longer
> needed. Deleting them frees 21.4 GB.
>
> Deleting can't be undone.

If some files are not in that number (they did not verify, or you kept a dark or bias set out), the question adds
*The other N (any that did not verify, or a set you kept out) stay where they are.* Files in rows you unticked were
not copied and stay too, and so does a flat set copied to one target but unticked under another (the question says
how many of each).

- **Keep them** is the first choice, and the answer for Enter, Escape or closing the window. Nothing is deleted.
- **Delete the 506 originals** deletes exactly those files from the source. From 1.2.0 this runs **in the
  background**: the status strip says *Deleting the originals in the background. The other pages can be used
  meanwhile.*, and the busy bar says *Deleting the originals: 120 of 506…* (beside any other job's words, so its count
  always shows). From 1.4.1 nothing is read first, so this takes seconds, not minutes. While it runs you can use
  the Catalog and the Quality check (Run checks too) and look at the Settings page; only the Ingest page's Browse…,
  Zip…, Scan and Copy and verify, and **Save** on the Settings page, wait (*Wait: the originals are still being deleted
  (the busy bar shows how far).*), since they could touch the same source or library. The Ingest page itself, and its
  **Cancel**, stay in reach even while a quality check runs. When it is done the status strip says *✔ Deleted 506
  originals from the source.* **Cancel** on the Ingest page stops the delete between files (*Stopped: 120 originals
  deleted, 386 kept.*), whatever else is running (a library read the Catalog started goes on), and closing the window
  asks first, then stops it the same way.

  Since you may be on another page when it ends, **the outcome is kept**: the line *Deleting the originals (ended
  21:42): …* stays in the notes under the Ingest page's table until the next scan, any original kept is listed with
  its reason in **Kept originals…** (under the notes) and in **Ingest history…** (*⚠ Original kept: …* when it needs you, no mark when it does not), and
  `data.log` names each one (*kept: … (…)*). A line with a ✖ or ⚠ leads with it, so it stays on the status strip
  when you change pages. If the card or drive is unplugged part way, the originals no longer there are counted (*⚠
  Deleted 120 originals from the source. 386 originals were no longer on the source (unplugged?), so they were not
  deleted here.*).

Just before deleting each original, SHOBS-DATA looks again for its copy in the library, at the size it was proven at
(the original's size, or a little more for a light whose OBJECT was fixed). If a
copy has gone (moved by hand in the meantime, say), that original is kept.

It also makes sure the copy is not the original itself, and that the original is still on the source (one that is
gone, the card unplugged say, is counted, not deleted).

**What is checked, and when (1.4.1).** The copy step's check is the only one (chapter 4, *What "verified" means*):
size, the SHA-256 of the read-back against the original's, the header and pixel data. Nothing is read again before
an original is deleted. Said plainly, so you can weigh it: that read-back may come from the computer's memory rather
than the library drive, so it proves the bytes Windows wrote, not the bytes the drive kept. If the drive kept them
wrong, nothing catches it before the original goes, and the library copy is then the only copy. 1.1.0 to 1.4.0 read
each copy and its original again here to catch that, but it cost about two and a half minutes on a 500-frame night
(the whole wait was those reads), and a read-back proven to come from the drive would only have moved that wait into
the copy (that option was weighed and declined).

Each copy and each delete writes one line to `data.log` (*copy and verify: 534 copies of 484 originals in 204.0 s
(… source read …, library write …, read back …)*; *delete originals: 484 deleted, 0 kept of 484 in 0.5 s*). A flat
set used by two targets is one original with a copy in each target's night, which is why the copy line can count
more copies than the delete line counts originals: that alone is not files left behind (the copy line counts every
file the copy tried, and any that failed or were kept are named on their own). Whatever the guard finds is SHOBS-DATA
doing its job, not a failure, so it is said in plain words:
*Deleted 290 originals from the source. 101 originals kept on the source: their library copies were moved or changed
after the copy was proven, so SHOBS-DATA would not delete them.* Only an
original the computer itself would not delete (in use, say) gets a ⚠, and it is still on the source.

An entry in **Ingest history…** from 1.1.0 to 1.4.0 may still show *✖ Original kept: …* with one of the two
reasons those versions gave, *its copy in the library read back differently from the disk just now: kept (check the library drive)* or *it read differently the second time (a flaky card reader or cable?): kept, as its copy may hold the bad read*: that delete found a copy or original that read differently, and the advice then still stands (delete
that library copy, check the drive, card reader and cable, and ingest again from the original). 1.4.1 never gives it.

What is never deleted:

- a frame whose copy did **not** verify (the question says how many stay);
- a frame shared by two targets (a flat) unless **both** its copies verified;
- darks or bias you chose not to copy (**Keep the old sets**, chapter 5), or a set that did not move in;
- anything in a row you unticked, and a flat set still wanted by an unticked target row;
- the ASIAIR's own folders (GuidingDarkLibrary, Stacked, log …): they are never copied, so never offered;
- anything that was not copied: Preview and Live folders, thumbnails, files SHOBS-DATA could not read.

Folders on the source are left in place (empty ones too); the ASIAIR makes them again anyway. Deleting is never
automatic, and nothing is deleted if you stopped the copying with **Cancel**.

---

Previous: [5. Darks and bias: replacing a set](05-darks-and-bias.md) · Next: [7. Ingest history and Settings](07-log-and-settings.md)
