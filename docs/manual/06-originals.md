# 6. Deleting the originals

When copying has finished and at least one copy verified, SHOBS-DATA asks:

> **Delete the originals from E:\  (ASISSD)?**
> These 506 files were copied to the library and verified, so their originals in E:\  (ASISSD) are no longer
> needed. Deleting them frees 21.4 GB.
>
> Deleting can't be undone.

If some files are not in that number (they did not verify, or you kept a dark or bias set out), the question adds
*The other N (any that did not verify, or a set you kept out) stay where they are.*

- **Keep them** is the first choice, and the answer for Enter, Escape or closing the window. Nothing is deleted.
- **Delete the 506 originals** deletes exactly those files from the source. The busy bar says *Deleting the
  originals: 120 of 506…*, and the status strip then says *✔ Deleted the 506 originals from the source.* **Cancel**
  stops between files (*Stopped: 120 originals deleted, 386 kept.*).

Just before deleting each original, SHOBS-DATA looks again for its copy in the library, at the size it was proven at
(the original's size, or a little more for a light whose OBJECT was fixed). If a
copy has gone (moved by hand in the meantime, say), that original is kept: *✖ 1 original not deleted (its copy in the
library is not where it was proven)*.

What is never deleted:

- a frame whose copy did **not** verify (the question says how many stay);
- a frame shared by two targets (a flat) unless **both** its copies verified;
- darks or bias you chose not to copy (**Keep the old sets**, chapter 5), or a set that did not move in;
- anything that was not copied: Preview and Live folders, thumbnails, files SHOBS-DATA could not read.

Folders on the source are left in place (empty ones too); the ASIAIR makes them again anyway. Deleting is never
automatic, and nothing is deleted if you stopped the copying with **Cancel**.

---

Previous: [5. Darks and bias: replacing a set](05-darks-and-bias.md) · Next: [7. The Ingest log and Settings](07-log-and-settings.md)
