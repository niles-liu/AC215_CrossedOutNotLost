# Later package versions on the test pages (exploratory)

PLAN's "A later package" arm: the package's 0.14.2 release, and 0.14.0 before it, on the 320 test
pages, each in its own pinned environment and cache, scored by this branch's harness unchanged
(20b4d6c). It is reported apart and chooses no model. No setting in either was tuned on the pages
PREREG holds out. Some of the problems were first seen on G0's and G2's dev pages; every setting
was then picked on fresh G0 seeds, G1-dev, bill versions published before 2026-06-30 and
BRESSAY's training and validation splits.

Arms are `P-app:<version>@<commit>/<arm>`. 0.14.0 at 0667f3f, run 2026-11-03, is the PyPI wheel.
0.14.2 at 18d29e2, run 2026-11-07, is a wheel built from its release tag. Both ship the same
StrikeNet (`fac2c51b`). The rows for three commits of the package's `release/0.13.0` branch
before its release (2bf0b68, a2fbb23 and 63ab851, run 2026-10-28 to 2026-10-31) are in this
folder at 94041dc. `P-scan-di` reads Azure AI Document Intelligence (DI) words in place of
RapidOCR's, with the package's `azure_di()` settings; `P-scan-di-free` uses `confidence_free()`
("free" of OCR confidences, not of cost). These are the package's own configurations, not
PREREG's hosted OCR arms. The DI rows reuse the 2026-10-29 DI reads; replayed through 2bf0b68,
those reads reproduce its output on all 320 pages.

Misses (struck sub-tokens left unmarked); 0.12.1 is results 2:

| | 0.12.1 | 0.14.0 | 0.14.2 |
|---|---|---|---|
| Born-digital (P-native, G0 and G2) | 11.3% | 0.18% | 0.18% |
| Images of print (P-scan, G0 and G2) | 22.3% | 12.0% | 12.0% |
| Handwriting (P-scan, G5) | 98.4% | 96.5% | 96.4% |
| Images of print, DI, `azure_di()` | | 15.7% | 15.7% |
| Images of print, DI, `confidence_free()` | | 10.2% | 10.2% |
| Handwriting, DI, `azure_di()` | | 94.7% | 94.9% |

- **0.14.2 against 0.14.0:** born-digital pages and images of print give the same output on every
  page, with RapidOCR words and with both DI settings. On handwriting, with RapidOCR words, marks
  change on 67 of 143 pages; netted page by page, 2 struck sub-tokens are gained and 1 lost, and
  125 live sub-tokens are newly marked and 57 no longer: misses -0.12 points (95% paired cluster
  bootstrap interval -0.60 to +0.25), and the share of live sub-tokens marked goes from 4.89% to
  5.00%. With DI and `azure_di()`, 2 struck sub-tokens are gained and 4 lost (misses +0.24
  points, interval -0.46 to +1.12), and the share marked goes from 0.76% to 0.81%. The package's
  CHANGELOG for 0.14.2 also reports more live words marked on handwriting, with both OCRs, on
  BRESSAY's training and validation pages. Scan CPU per page differs from 0.14.0's by -0.8% to
  +3.2% by set, in runs four days apart, and the latency pass's P-scan takes 7.09 s a page
  against 6.92 s.
- **0.14.2 against 0.12.1:** born-digital G0 goes from 17.7% to 0.27% missed; images of print, G0
  from 28.6% to 17.4% and the bills from 11.2% to 2.5%. With DI and `azure_di()`, the bills are
  at 2.4% and G0 at 23.3%. On handwriting 5.0% of live sub-tokens are marked, against 3.2%. Scan
  CPU per page is 10% to 14% higher by set, in runs weeks apart; the scan path costs about $0.12
  per 1,000 pages of print and $0.13 of handwriting.
- G0's gains overstate what real documents gain: the scan fixes were tuned on fresh seeds of G0's
  own generator. The bills, real documents rendered as images, are the check that matters.
- With DI, handwriting misses fall only to 94.9% and leakage doubles (57% against 27%): DI reads
  struck words the package then doesn't mark.

Tables: `results.csv`, `clusters.csv` and `strata.csv`, with [`../test/`](../test/)'s columns and
sets (the DI arms had no latency pass). Raw records, git-ignored: the free arms' in
`runs/p-app-0.14.0/` and `runs/p-app-0.14.2/`; the DI reads in `runs/p-app-0.13.0-di/`. The
replayed DI arms kept only their scores, in these tables.
