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
  background**: the status strip says *Deleting the originals in the background: each copy and its original are read
  again first. The other pages can be used meanwhile.*, and the busy bar says *Checking each copy again and deleting
  the originals: 120 of 506…*. While it runs you can use the Catalog, the Quality check (Run checks too) and the
  Settings page; only the Ingest page (Browse…, Zip…, Scan, Copy and verify) and **Use this library** wait (*Wait: the
  originals are still being deleted (the busy bar shows how far).*), since they could touch the same source or library.
  When it is done the status strip says *✔ Deleted 506 originals from the source.* **Cancel** on the Ingest page stops
  between files (*Stopped: 120 originals deleted, 386 kept.*), and closing the window asks first, then stops it the
  same way.

Just before deleting each original, SHOBS-DATA looks again for its copy in the library, at the size it was proven at
(the original's size, or a little more for a light whose OBJECT was fixed). If a
copy has gone (moved by hand in the meantime, say), that original is kept.

From 1.1.0 it also **reads each copy again from the library drive, and the original a second time**, and both must
still give the SHA-256 checksum the copy was proven at. The first read-back during the copy may have come from the
computer's memory rather than the drive, and one bad read of the original (a flaky card reader or cable) would have
been copied faithfully; this second, separate reading catches both. From 1.2.0 the copy (on the library drive) and
the original (on the source) are read **side by side**, so each file takes as long as the slower of the two drives
rather than both one after the other; both checks are made exactly as before. Each copy and each delete also writes
one line to `data.log` with what each drive took (*copy and verify: … source read …, library write …, read back …*;
*delete originals: … copies read again …, originals read again …*), so a slow card reader or cable shows up in
numbers. Whatever it finds is SHOBS-DATA doing its job, not a
failure, so it is said in plain words:
*Deleted 290 originals from the source. 101 originals kept on the source: their library copies were moved or changed
after the copy was proven, so SHOBS-DATA would not delete them.* Only an
original the computer itself would not delete (in use, say) gets a ⚠, and it is still on the source.

An original whose copy, or which itself, **read differently the second time** is kept, with a ✖, because that needs
you: *✖ 1 original kept: it or its copy read differently the second time (Light_0042.fit). The library copy may be
bad: delete it, check the drive, card reader and cable, and ingest again from the original.*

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
