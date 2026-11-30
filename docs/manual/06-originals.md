# 6. Deleting the originals

When copying has finished and at least one copy verified, SHOBS-DATA asks:

> **Delete the originals from E:\  (ASISSD)?**
> All 506 of these files were copied to the library and verified, so the copies in E:\  (ASISSD) are no longer
> needed. Deleting them frees 21.4 GB.
>
> Deleting can't be undone.

- **Keep them** is the first choice, and the answer for Enter, Escape or closing the window. Nothing is deleted.
- **Delete the 506 originals** deletes exactly those files from the source. The busy bar says *Deleting the
  originals: 120 of 506…*, and the status strip then says *✔ Deleted the 506 originals from the source.*

What is never deleted:

- a frame whose copy did **not** verify (the question says how many stay);
- a frame shared by two targets (a flat) unless **both** its copies verified;
- darks or bias you chose not to copy (**Keep the old sets**, chapter 5);
- anything that was not copied: Preview and Live folders, thumbnails, files SHOBS-DATA could not read.

Folders on the source are left in place (empty ones too); the ASIAIR makes them again anyway. Deleting is never
automatic, and nothing is deleted if you stopped the copying with **Cancel**.

---

Previous: [5. Darks and bias: replacing a set](05-darks-and-bias.md) · Next: [7. The Ingest log and Settings](07-log-and-settings.md)
