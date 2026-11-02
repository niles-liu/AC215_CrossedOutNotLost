# Later package versions on the test pages (exploratory)

PLAN's "A later package" arm: the package's `release/0.13.0` branch before its release, and the
released 0.14.0, on the 320 test pages, each in its own pinned environment and cache, scored by
this branch's harness unchanged (20b4d6c). It is reported apart and chooses no model. No setting
in either was tuned on the pages PREREG holds out. Some of the problems were first seen on G0's
and G2's dev pages; every setting was then picked on fresh G0 seeds, G1-dev, bill versions
published before 2026-06-30 and BRESSAY's training and validation splits.

Arms are `P-app:<version>@<commit>/<arm>`. 2bf0b68 holds the fixes merged by 2026-10-28; a2fbb23
adds the package's PRs #75 and #76 (thick and double strikes on scans), run 2026-10-30; 63ab851
adds #80 (model loading only) and #83 (with DI's `azure_di()` settings, a word passed on its OCR
confidence also gets the scan's strike retries), run 2026-10-31. 0.14.0 at 0667f3f is the PyPI
release, run 2026-11-02. It detects as 0.13.0 does, which adds #85 to #87 to 63ab851: review
fixes, and with `azure_di()` the confidence veto spares a word on a line that strikes another
word. All four ship the same StrikeNet (`fac2c51b`). `P-scan-di` reads Azure AI Document
Intelligence (DI) words in place of RapidOCR's, with the package's `azure_di()` settings;
`P-scan-di-free` uses `confidence_free()` ("free" of OCR confidences, not of cost). These are the
package's own configurations, not PREREG's hosted OCR arms. The later versions' DI rows reuse the
2026-10-29 DI reads; replayed through 2bf0b68, those reads reproduce its output on all 320 pages.

Misses (struck sub-tokens left unmarked); 0.12.1 is results 2:

| | 0.12.1 | 2bf0b68 | a2fbb23 | 63ab851 | 0.14.0 |
|---|---|---|---|---|---|
| Born-digital (P-native, G0 and G2) | 11.3% | 0.18% | 0.18% | 0.18% | 0.18% |
| Images of print (P-scan, G0 and G2) | 22.3% | 13.2% | 12.0% | 12.0% | 12.0% |
| Handwriting (P-scan, G5) | 98.4% | 96.5% | 96.5% | 96.5% | 96.5% |
| Images of print, DI, `azure_di()` | | 23.4% | 22.4% | 22.4% | 15.7% |
| Images of print, DI, `confidence_free()` | | 11.4% | 10.2% | 10.2% | 10.2% |
| Handwriting, DI, `azure_di()` | | 94.7% | 94.7% | 94.7% | 94.7% |

- **2bf0b68 against 0.12.1:** born-digital G0 goes from 17.7% to 0.27%; images of print, G0 from
  28.6% to 19.2% and the bills from 11.2% to 2.5%. On handwriting 4.9% of live sub-tokens are
  marked, against 3.2%. P-scan reads the same OCR words in both. Scan CPU is 1% to 17% higher by
  set, about $0.12 per 1,000 pages.
- **a2fbb23 against 2bf0b68:** images of print, 1.14 points fewer misses (95% paired cluster
  bootstrap interval 0.75 to 1.57), all on G0: 65 struck sub-tokens gained, none lost, no live
  sub-token newly marked. G0's thick strikes (S4) go from 34.5% to 21.6% missed, double strikes
  (S2) from 16.7% to 12.7%. G1, the bills and born-digital pages: no page changes. Handwriting:
  11 more live sub-tokens marked, on 4 of 143 pages. DI: 1.0 and 1.2 points fewer misses on
  print, no change on handwriting. CPU per page moved by -6% to +4% by set between the two runs.
- **63ab851 against a2fbb23:** without OCR confidences nothing changes: every page's output is
  the same on the free arms. With DI and `azure_di()`, one more struck sub-token is found on
  print (misses 22.38% to 22.36%) and one more live sub-token is marked on handwriting;
  `confidence_free()` is unchanged. Scan CPU per page moved by +0.4% to +7.4% by set on the same
  output, run to run.
- **0.14.0 against 63ab851:** P-native and P-scan give the same output on every page. With DI and
  `azure_di()`, images of print have 6.62 points fewer misses (95% paired cluster bootstrap
  interval 5.60 to 7.71): 378 struck sub-tokens gained on 85 pages, none lost, no live sub-token
  newly marked. The bills go from 12.1% to 2.4% missed, G0 from 28.2% to 23.3%. On handwriting 12
  more live sub-tokens are marked, on 5 pages; `confidence_free()` is unchanged. The run's CPU
  and latency read high: scan CPU per page is 19% to 28% above 63ab851's by set, and the latency
  pass's P-scan 8.33 s against 6.69 s, on a machine busy with other work. Timed in
  alternation on 8 bill and handwriting pages, 0.14.0's CPU per page is 63ab851's (median page
  +1.4%, range -4.7% to +6.1%).
- G0's gains overstate what real documents gain: the scan fixes were tuned on fresh seeds of G0's
  own generator. The bills, real documents rendered as images, are the check that matters.
- With DI, handwriting misses fall only to 94.7% and leakage doubles (56% against 28%): DI reads
  struck words the package then doesn't mark.

Tables: `results.csv`, `clusters.csv` and `strata.csv`, with [`../test/`](../test/)'s columns and
sets (the DI arms had no latency pass). Raw records, git-ignored: the free arms' in
`runs/p-app-0.13.0/` and, for a2fbb23 and 63ab851, `runs/p-app-0.13.0-b4/` and `-b5/` (the
package's fourth and fifth batches of fixes, not stage B4), and for 0.14.0 `runs/p-app-0.14.0/`;
the DI reads and 2bf0b68's `P-scan-di` in `runs/p-app-0.13.0-di/`. The replayed DI arms kept only
their scores, in these tables.
