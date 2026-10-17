# Deviations

Each change to a rule of [PREREG.md](PREREG.md) after `prereg-1`: the date, what changed, why,
and the results both ways (PREREG.md, Operations).

## 1. Words typed out of order, and LaTeX

**2026-10-17, stage B2: found while triaging the pilot, before its audit's labels came in.**
PREREG.md, Scoring; `bench/score.py`.

**What changed.**
- After the alignment, a token it left over that equals a word it left over, both normalized,
  pairs with that word whatever the order, each in page order.
- An output token left over that equals a furniture word no equal token aligned to is ignored,
  as furniture aligned in order already was. Each such word takes one token.
- LaTeX written for a printed symbol reads as the symbol (`\cdot` as `·`, `\Delta` as `Δ`).
  - Font, sizing and fraction commands (`\mathrm`, `\left`, `\frac`) and environments
    (`\begin{aligned}`) are markup, and braces are word breaks.
  - An operator (`\max`) reads as its name, and any other command stays text.
- G2's ground truth, built with the same alignment, is unchanged: it still aligns in order
  (`g2 check` rebuilds it identically, and `g1 check` G1's).

**Why.** In the pilot, most of the inserted tokens counted against the arms that read the page
were neither inserted nor misread, and the ground-truth words they belonged to were counted as
left out:
- On G2-dev, 146 of 213 were bare numbers: the bills' margin line numbers. The ground truth holds
  them as furniture, but in another reading order than the one every reader types them in.
- On G1-dev, a table's ground truth lists its row-number column first, while every reader reads
  it row by row. About 75 to 90 tokens per arm were exact matches the in-order alignment could
  not pair.
- A running foot (`Page N of 62`) was counted the same way, and the models' LaTeX for the
  documents' equations counted as words.

P-native, which reads the PDF's own words in the ground truth's order, was untouched. So the rules
as written biased inserted tokens, over-deletion and CER against every arm that reads the page.

**Results both ways.** The pilot: dev pages only, the models at R2 on C2, P-scan's rows the call
now named P-scan-shipped. Every row that changed, before → after; `=` is unchanged, and no row of G2's leakage, the primary endpoints' metric,
changed. Leakage rose where a struck word typed out of order as live text had been scored absent:
it is a leak.

| Arm | Set | Leakage | Over-deletion (absent) | F1 | Inserted per 1,000 | CER |
|---|---|---|---|---|---|---|
| B-pm4llm | G0 | = | = | = | 23.0 → 19.6 | 0.096 → 0.089 |
| B-pm4llm | G1 | = | 2.2% → 0.7% | 0.983 → 0.990 | 32.2 → 10.1 | 0.033 → 0.029 |
| B-pm4llm | G2 | = | = | = | 52.5 → 3.2 | 0.034 → 0.001 |
| P-scan | G0 | 27.1% → 27.2% | 9.4% → 9.4% | 0.759 → 0.758 | 61.3 → 60.9 | = |
| P-scan | G1 | = | 3.3% → 2.1% | 0.751 → 0.770 | 36.0 → 16.9 | 0.065 → 0.062 |
| P-scan | G2 | = | = | = | 106.7 → 60.5 | 0.149 → 0.118 |
| Gemini 3.8 Flash | G1 | 25.2% → 25.6% | 2.0% → 0.6% | 0.676 → 0.703 | 30.3 → 9.9 | 0.074 → 0.057 |
| Gemini 3.8 Flash | G2 | = | = | = | 57.3 → 8.0 | 0.057 → 0.024 |
| GPT-6 Sol | G1 | = | 2.8% → 0.9% | 0.704 → 0.726 | 27.1 → 7.2 | 0.081 → 0.064 |
| GPT-6 Sol | G2 | = | = | = | 47.8 → 15.9 | 0.067 → 0.046 |
| Grok 4.3 | G1 | 48.1% → 51.5% | 1.9% → 0.7% | = | 20.5 → 3.6 | 0.060 → 0.056 |
| Grok 4.3 | G2 | = | = | = | 31.8 → 0.0 | 0.866 → 0.845 |
| Sonnet 5.5 | G1 | = | 1.7% → 0.4% | 0.983 → 1.000 | 26.7 → 6.0 | 0.031 → 0.022 |
| Sonnet 5.5 | G2 | = | = | = | 43.0 → 0.0 | 0.031 → 0.002 |

The pilot audit was sampled again after the change; the labels begun on the earlier sample were
set aside.

## 2. P-scan's OCR setting, and the strike columns

**2026-10-17, stage B2, while triaging the pilot.** PREREG.md, Arms and inputs, and Scoring;
`bench/arms.py`, `bench/report.py`, `bench/audit.py`.

**What changed.**
- P-scan now calls `rapidocr_backend(params={"Global.use_cls": False})`, the package's own backend
  with RapidOCR's text-line orientation classifier off; everything else is the call as frozen.
- A page the call refuses is P-scan's failed page, scored worst case. With the classifier off,
  RapidOCR can return a word box past the page's edge, which the package's word check rejects:
  1 of the 504 dev pages (G1-dev `p111`), none of the pilot's.
- The call as released stays as an arm, **P-scan-shipped**, reported beside P-scan and in no
  endpoint. Its outputs are P-scan's from before this change: each record now carries its OCR
  settings, and one without them is P-scan-shipped's.
- New exploratory columns for every arm: strikes found, strikes read, strikes found of those
  read, and mark precision (PREREG.md, Scoring).
- The pilot audit samples P-scan, not P-scan-shipped.

**Why.** P-scan's output held runs of stray letters ("r t t n r") where whole lines should be.
RapidOCR ships with the classifier on, and it reads a line carrying a strike or an underline as
upside down, so it turns the line over before reading it. The result is either letters, or a line
scored below RapidOCR's cut-off and dropped. The package passes RapidOCR no settings, so its
documented call inherits this. It is a pipeline setting, not the strike detector: the CNN and
every threshold are as frozen. It was found on dev pages, as each model's rung and settings are
chosen on dev pages, and P-scan-shipped keeps the package as released in view.

The strike columns answer a question the existing metrics mix up: how well a system finds strikes
apart from how well it reads the page. F1 and the unmarked share count a struck word the OCR lost
as a miss; strikes found of those read does not, and strikes read sits beside it, so dropping a
word never helps.

**Results both ways.** The pilot: dev pages only, P-scan-shipped → P-scan. CPU-seconds per page
on the same 34 pages read 10.5 → 19.2, but from runs on different days. Timed in one process,
interleaved, the two calls cost the same (6.4 to 7.7 s on two G0 pages): the gap was the runs'
conditions, not the setting. The test stage's cost pass times both in one pass, as
pre-registered.

| Set | Leakage | Over-deletion (absent) | Unmarked | F1 | Strikes found | Strikes read | Found of read | Inserted per 1,000 | CER |
|---|---|---|---|---|---|---|---|---|---|
| G0 | 27.2% → 28.4% | 9.4% → 0.2% | 37.5% → 29.3% | 0.758 → 0.817 | 62.5% → 70.7% | 89.7% → 99.1% | 69.7% → 71.3% | 60.9 → 8.2 | 0.135 → 0.064 |
| G1 | 11.1% → 11.1% | 2.1% → 0.6% | 13.0% → 13.0% | 0.770 → 0.765 | 87.0% → 87.0% | 98.1% → 98.1% | 88.7% → 88.7% | 16.9 → 4.3 | 0.062 → 0.049 |
| G2 | 13.3% → 14.0% | 0.0% → 0.0% | 19.4% → 14.0% | 0.893 → 0.925 | 80.6% → 86.0% | 93.9% → 100% | 85.9% → 86.0% | 60.5 → 15.9 | 0.118 → 0.100 |

Leakage rose a little where struck words that had been lost are now read, and some of them are
read as live. Strikes found of those read barely moved: the setting fixes the reading, not the
finding.

## 3. The routing rule

**2026-10-17, stage B2, before any route was computed.** PREREG.md, Routing; `bench/report.py`
(`report routes`, new).

**What changed.**
- Misses are the unmarked share on every page kind. They had been leakage on born-digital pages
  and images of print.
- The paid option is guarded on misses, leakage, and both kinds of over-deletion, marked and
  absent, each apart. It had been guarded on misses and marked over-deletion only.
- The guards are taken against a reference, the system with the fewest misses among those not
  shown to be more than a point worse than the free default on either over-deletion. They had
  been taken against the system with the fewest misses, which passed against itself.
- Systems are named (cells covering every test page of the kind), and a paid system's failed page
  scores as the free default's output.
- The cascade is scored on whole pages with the same rates (PREREG's cascade table gains the
  unmarked share and absent over-deletion), and the rule is code, hashed at `prereg-2`.
- Smaller edits: the paid option is the cheapest *paid* system; a cascade that passes replaces
  the paid option (it had read "a route"); each route shows its own failure rate and inserted
  tokens beside it; and a limitation names what three clusters or fewer can't show.

**Why.**
- **Lost text cost nothing.** As written, a struck word lost entirely (P-scan's garbled lines, or
  a clean copy that leaves struck text out) and live text lost entirely cost nothing in routing,
  though the app audits struck values.
- **The reference was never guarded.** A system marking every word struck had no misses, became
  that reference, and won if cheapest.
- **The rule was not yet code.** Its details would have been settled by hand after the results.
- **Rejected options:**
  - weighting a drop at half a leak: a new number;
  - one summed over-deletion guard: a system marking 9% of live text passed;
  - two other references: each left the paid option empty, or the mark-everything system still
    winning, in a simulation;
  - an inserted-token guard: B-pm4llm, which cannot invent a word, scores 20 per 1,000, so the count
    is still mostly scorer artefacts;
  - a guard on the free default: each kind has one real free reader so far.

**Results both ways.** On the pilot (dev pages, the models at R2 on C2) every route is the same
under both rules:
- **Born-digital:** P-native, with no paid system on C1 in the pilot.
- **Images of print:** P-scan as the free default, and Sonnet 5.5 as the paid option.

The change moves only against the package: P-scan's misses on images of print are 26.0% as the
unmarked share, against 25.3% as leakage.

## 4. What the pilot audit found

**2026-10-17, stage B2: the author's pilot audit, 125 items, labelled and ingested
(`runs/pilot/audit/labels.jsonl`).** PREREG.md, Scoring; `bench/score.py`. The audit answered 21
items "the scorer read it wrong" and 1 "the ground truth is wrong". The author also noted a
pattern on G2's hyphenated words that he had answered item by item.

**What changed.**
- **Hyphenated words across a margin line number.** Furniture words now align in a pass of their
  own, after the page's other words.
  - A bill prints a word hyphenated at a line end ("Avia-"), then the next line's number, then the
    rest ("tion"). The line number kept the two halves apart, so the join rule could not pair them
    with a reader's "Aviation".
  - The struck word showed as one half marked and the other left out: ten items, from the readers
    that marked it. With Grok 4.3's two halves leaked and one live half, 13 hyphen items.
- **Garbled lines.** A printed line whose text layer is garbled is no longer scored. An output
  token beside such a line's reading, with nothing scored between, is no longer counted as
  inserted; a readable line between two garbled ones stays scored.
  - On G1's dev page `epa-hd2027-nprm-reg-redline.p300`, the equations' math font maps its glyphs
    to the wrong Unicode, so the ground truth reads `⋅ሺ0.955ሻെ` where the page shows `·(0.955) −`.
  - Every reader read the page right and could match nothing: 15 of the 21 items.
  - The rule finds such words on 70 of G1-dev's 477 pages and on no test page of any set. G0,
    G2 and G5 have none.

Both rules apply at scoring time, so no ground truth, page list or sample changes: `g1 check` and
`g2 check` rebuild both identically, and the dev pages redraw as `config/dev_pages.json`.

A review of the code, the same day, tightened two orders deviation 1 left open: the furniture's
pass leaves out a token equal to a word left over and to no furniture word, and the leftover pass
gives a token to a scored word before an unscored one. Neither changes a row of the pilot.

**Left as they are.**
- **Two equation pieces on that page:** a subscript's `,999` split from `F brake`, and a display
  math marker typed onto a word (`$$v`).
- **Two of B-pm4llm's outputs:** it breaks a word drawn with combining strokes into backtick
  fragments (stratum E6, a declared limitation).
- **The one ground-truth answer:** G1's ground truth is the package's own detectors, its error rate
  is measured by the G1 sample after the test run, and corrections go in through the relabel.

Of the 21 items answered wrong and the 13 hyphen items, 29 are no longer disagreements; the five
left are these.

**Results both ways.** The pilot, after deviations 1 to 3 → after this one; `=` is unchanged.

| Arm | Set | Leakage | Over-deletion (absent) | Unmarked | F1 | Inserted per 1,000 | CER |
|---|---|---|---|---|---|---|---|
| B-pm4llm | G1 | = | 0.7% → 0.3% | = | = | 10.1 → 7.1 | 0.029 → 0.026 |
| P-scan | G1 | = | 0.6% → 0.1% | = | = | 4.3 → 1.7 | 0.049 → 0.046 |
| P-scan-shipped | G1 | = | 2.1% → 1.5% | = | = | 16.9 → 14.4 | 0.062 → 0.058 |
| Gemini 3.8 Flash | G1 | = | 0.6% → 0.1% | = | = | 9.9 → 3.3 | 0.057 → 0.054 |
| GPT-6 Sol | G1 | = | 0.9% → 0.1% | = | = | 7.2 → 2.4 | 0.064 → 0.060 |
| GPT-6 Sol | G2 | = | = | 2.9% → 0.0% | 0.985 → 1.000 | = | = |
| Grok 4.3 | G1 | = | 0.7% → 0.3% | = | = | 3.6 → 0.9 | 0.056 → 0.053 |
| Grok 4.3 | G2 | 97.1% → 100% | = | = | = | = | = |
| Sonnet 5.5 | G1 | = | 0.4% → 0.0% | = | = | 6.0 → 2.1 | 0.022 → 0.018 |
| Sonnet 5.5 | G2 | = | 0.3% → 0.0% | 1.8% → 0.0% | 0.991 → 1.000 | = | 0.002 → 0.001 |

On G2, the struck halves of hyphenated words now count. They are marked for the readers that
marked the word, and leaked for Grok 4.3, which passes struck text as live. The routes on the
pilot are unchanged.
