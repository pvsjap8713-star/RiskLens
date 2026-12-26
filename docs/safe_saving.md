# How results are saved safely

All three stages use `risklens/outputs.py`: replace every file, or none.

1. All work happens in a temporary folder named `.building_...`.
2. Old files are touched only after every new file exists and is not empty.
3. Files are swapped one by one. If a swap fails (for example, a file is open in Excel, or you press Ctrl+C),
   every old file is put back.
4. If an old file cannot be put back, the temporary folder is kept and the message says where it is.

## Stage 1

Raw data, clean data, report, log and chart are replaced **together**. This matters because the clean file
records a fingerprint of the raw file. Replacing only the raw data would make the old clean data unusable.

| What fails | What happens |
| --- | --- |
| Download, date check or edited raw file | Nothing is replaced |
| Validation or cleaning leaves unresolved issues | Nothing is replaced. The report, log and rejected raw data go to `outputs/stage1_failed` |
| Writing or swapping files | Nothing is replaced |

The new clean data must pass the same check that Stages 2 and 3 use before it can replace the old data.
`outputs/stage1_failed` is removed after the next successful run.

## What the protection does not cover

- Old data is kept, but it is not silently reused. If you changed tickers, dates or verified closes, Stages 2
  and 3 stop until Stage 1 succeeds with the new settings.
- A power cut or forced shutdown during the swap itself (normally a fraction of a second) can leave a mixture
  of files. The fingerprints then stop Stages 2 and 3, and the old files remain in the `.building_...` folder.
- A rejected download is downloaded again on the next run.
