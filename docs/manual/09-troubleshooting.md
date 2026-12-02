# 9. Troubleshooting

## The self-test

Run **Run self-test.bat** (chapter 2). Its log, `selftest_log.txt` in the SHOBS-DATA folder and
`SHOBS-DATA_selftest_log.txt` in your Downloads folder, is the first thing to send with any report.

## data.log

`data.log` in the SHOBS data folder (`%USERPROFILE%\.shobs\data.log`) has a dated line for each library change, every
frame that did not verify (with its source and destination), every VSX question that got no answer, and the full
details of any fault. Send it with the self-test log.

## A frame will not verify

The ✖ line under the table gives the reason. *pixel data cut short* or *no END card* usually means the original
itself is damaged (a full SSD, a pulled cable): try opening the original in another program. *the copy read back
differs from the original* means the copy went wrong: run the ingest again; a frame that keeps failing may point at
the library drive.

## A target went to the wrong folder

Before copying, change its **Work** (chapter 4). After copying, move the folder in Windows Explorer; SHOBS-DATA reads
the library fresh at the next scan. If two different targets share a folder because their pointings are within 0.3°,
please report it: that is the match radius.

## The SSD or camera storage is not found

**Scan** greys with *That source folder is not there (is the drive or camera plugged in?)*. Plug it in, wait for Windows to show
the drive, and click **Scan**.

## Starting afresh

Delete `data_settings.json` in the SHOBS data folder: the next start opens the Welcome page. Your library and the
ingest log are not touched.

---

Next: [10. The Catalogue](10-catalogue.md) · Previous: [8. The busy bar, buttons and messages](08-messages.md)
