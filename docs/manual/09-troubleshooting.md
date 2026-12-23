# 9. Troubleshooting

## The self-test

Run **Run self-test.bat** on Windows, **Run self-test.command** on a Mac or `./run_selftest.sh` on Linux (chapter 2).
Its log, `selftest_log.txt` in the SHOBS-DATA folder and `SHOBS-DATA_selftest_log.txt` in your Downloads folder, is
the first thing to send with any report.

## data.log

`data.log` in the SHOBS data folder (`%USERPROFILE%\.shobs\data.log` on Windows, `~/.shobs/data.log` on a Mac and on
Linux) has a dated line for each library change, every frame that did not verify (with its source and destination),
every VSX question that got no answer, and the full details of any fault. Send it with the self-test log. You never
need it to find out what happened to your frames: the program lists every failed file itself (**Failed files…**,
chapter 4).

## A frame will not verify

The ✖ line under the table gives the reason. *pixel data cut short* or *no END card* usually means the original
itself is damaged (a full SSD, a pulled cable): try opening the original in another program. *the copy read back
differs from the original* means the copy went wrong: run the ingest again; a frame that keeps failing may point at
the library drive. An original kept at deleting (in an Ingest history entry from 1.1.0 to 1.4.0) with the reason
*its copy in the library read back differently from the disk just now: kept (check the library drive)* or *it read differently the second time (a flaky card reader or cable?): kept, as its copy may hold the bad read* (chapter 6) points the same way: at the drive, the card reader or the cable.

## A target went to the wrong folder

Before copying, change its **Work** (chapter 4). After copying, move the folder in the file manager; SHOBS-DATA reads
the library fresh at the next scan. If two different targets share a folder because their pointings are within 0.3°,
please report it: that is the match radius.

## The SSD or camera storage is not found

**Scan** grays with *That source folder is not there (is the drive or camera plugged in?)*. Plug it in, wait for the
computer to show the drive, and click **Scan**. If it says *The library … cannot be reached*, the same goes for the
library's drive.

## Nights filed a day early or late

The night comes from the longitude in the frames (chapter 3). If your site's date is a day off the solar one (near the
date line), or your capture program writes no longitude, type the site's UTC offset in **Local time at the telescope**
on the Settings page.

## Starting afresh

Delete `data_settings.json` in the SHOBS data folder: the next start opens the Welcome page, with every setting at its
default (the folders you added on the Quality check page are forgotten too). Your library and the ingest log are not
touched. The other files there (chapter 2, *Where SHOBS-DATA keeps your things*) are remembered answers and can be
deleted as well: `data_index.json`, `data_catalogue.json`, `data_work_cache.json` and `data_target_cache.json` are
read or asked again when needed; `data_quality\` holds the results of the folders you added (delete it and those are
checked afresh); `data_unzipped\` is only a working copy. Leave `data_ingest_log.jsonl` if you want to keep Ingest
history.

---

Previous: [8. The busy bar, buttons and messages](08-messages.md) · Next: [10. The Catalog](10-catalogue.md)
