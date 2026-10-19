# Deviations

Each change to a rule of [PREREG.md](PREREG.md) after `prereg-1`: the date, what changed, why,
and the results both ways (PREREG.md, Operations). The first three came out of stage B2's pilot,
on dev pages, before any test page was touched; the fourth out of the test run's reports.

## 1. How a page is scored

**2026-10-17, from triaging the pilot and the author's audit of it.** PREREG.md, Scoring and G2's
Furniture; `bench/score.py`, `bench/g2.py`.

**What changed.**
- **Words out of the ground truth's order.** After the in-order alignment, a token left over that
  equals a word left over, both normalized, pairs with it whatever the order, scored words first.
  A token equal to a furniture word no equal token took is ignored, as aligned furniture is.
- **Furniture's own pass.** Furniture aligns after the page's other words, leaving out a token
  equal to a word left over and to no furniture word, so a margin line number no longer keeps the
  two halves of a hyphenated word apart.
- **LaTeX.** A command for a printed symbol reads as the symbol (`\cdot` as `·`, `\Delta` as `Δ`);
  font, sizing and fraction commands and environments are markup; an operator (`\max`) reads as
  its name, and any other command stays text. Braces break words.
- **Garbled lines.** A line whose text layer is garbled (a math font mapping its glyphs to the
  wrong Unicode) is not scored, and an output token reading it, with nothing scored between, is
  not counted as inserted.
- **GPO's seal.** The authentication seal on each bill's first page is G2 furniture, with its five
  words. It is drawn, not text, so the ground truth had lacked them.

G1's ground truth and every page list and sample are unchanged (`g1 check`, and the dev pages
redraw as `config/dev_pages.json`). G2's gains the seal's 130 words on its 26 first pages and is
otherwise identical (`g2 check`).

**Why.** Each rule as written charged a reader for reading the page right, and P-native, which
reads the PDF's own words in the ground truth's order, met none of them. So they biased inserted
tokens, over-deletion and CER against every arm that reads the page:
- the bills' margin line numbers, typed beside their lines rather than in the ground truth's order
  (146 of G2-dev's 213 inserted tokens), which also split hyphenated words: a struck "Aviation"
  scored as one half marked and the other absent, 13 audit items;
- a G1 table whose ground truth lists its row numbers first, read row by row (75 to 90 tokens per
  arm), and a running foot;
- the models' LaTeX for G1's equations, counted as words;
- a math font's wrong Unicode on 70 of G1-dev's 477 pages (`⋅ሺ0.955ሻെ` for `·(0.955) −` on
  `epa-hd2027-nprm-reg-redline.p300`), which no reader could match: 15 of the 21 audit items the
  author answered "the scorer read it wrong". No test page has it;
- the seal, read by most image readers, on 23 of G2's 51 test pages.

Of the audit's 21 such items and the 13 hyphen items, 29 are no longer disagreements. Left as
they are: two equation pieces on p300 (a subscript's `,999`, and `$$v`), two of B-pm4llm's
fragments of words drawn with combining strokes (stratum E6, a declared limitation), and the one
ground-truth error, which goes through G1's error-rate sample and relabel. The audit was sampled
again after the first of these changes, and labels begun on the earlier sample were set aside.

**Results both ways.** The pilot: dev pages, the models at R2 on C2, under prereg-1's scoring →
now; P-scan is the call as frozen (now P-scan-shipped). Every row that changed; `=` is unchanged.
Leakage rose where a struck word typed out of order as live text had been scored absent: it is a
leak.

| Arm | Set | Leakage | Over-deletion (absent) | Unmarked | F1 | Inserted per 1,000 | CER |
|---|---|---|---|---|---|---|---|
| B-pm4llm | G0 | = | = | = | = | 23.0 → 19.6 | 0.096 → 0.089 |
| B-pm4llm | G1 | = | 2.2% → 0.3% | 3.1% → 1.5% | 0.983 → 0.990 | 32.2 → 7.1 | 0.033 → 0.026 |
| B-pm4llm | G2 | = | = | = | = | 52.5 → 3.2 | 0.034 → 0.001 |
| P-scan | G0 | 27.1% → 27.2% | = | = | 0.759 → 0.758 | 61.3 → 60.9 | = |
| P-scan | G1 | = | 3.3% → 1.5% | 16.4% → 13.0% | 0.751 → 0.770 | 36.0 → 14.4 | 0.065 → 0.058 |
| P-scan | G2 | = | = | = | = | 106.7 → 44.6 | 0.149 → 0.074 |
| Gemini 3.8 Flash | G1 | 25.2% → 25.6% | 2.0% → 0.1% | 29.8% → 25.6% | 0.676 → 0.703 | 30.3 → 3.3 | 0.074 → 0.054 |
| Gemini 3.8 Flash | G2 | = | = | = | = | 57.3 → 0.0 | 0.057 → 0.001 |
| GPT-6 Sol | G1 | = | 2.8% → 0.1% | 4.6% → 0.0% | 0.704 → 0.726 | 27.1 → 2.4 | 0.081 → 0.060 |
| GPT-6 Sol | G2 | = | = | 2.9% → 0.0% | 0.985 → 1.000 | 47.8 → 0.0 | 0.067 → 0.001 |
| Grok 4.3 | G1 | 48.1% → 51.5% | 1.9% → 0.3% | = | = | 20.5 → 0.9 | 0.060 → 0.053 |
| Grok 4.3 | G2 | 97.1% → 100% | = | = | = | 31.8 → 0.0 | 0.866 → 0.845 |
| Sonnet 5.5 | G1 | = | 1.7% → 0.0% | 3.4% → 0.0% | 0.983 → 1.000 | 26.7 → 2.1 | 0.031 → 0.018 |
| Sonnet 5.5 | G2 | = | 0.3% → 0.0% | 1.8% → 0.0% | 0.991 → 1.000 | 43.0 → 0.0 | 0.031 → 0.001 |

On G2 the struck halves of hyphenated words now count: marked for the readers that marked the
word, leaked for Grok 4.3, which passes struck text as live.

## 2. P-scan's OCR setting

**2026-10-17, while triaging the pilot.** PREREG.md, Arms and inputs; `bench/arms.py`.

**What changed.**
- P-scan calls `rapidocr_backend(params={"Global.use_cls": False})`, the package's own backend
  with RapidOCR's text-line orientation classifier off; everything else is the call as frozen.
- A page the call refuses is a failed page, scored worst case. With the classifier off, RapidOCR
  can return a word box past the page's edge, which the package's word check rejects: 1 of the
  504 dev pages (G1-dev `p111`), none of the pilot's.
- The call as released stays as an arm, **P-scan-shipped**, reported beside P-scan and in no
  endpoint or route. Each record carries its OCR settings; one without them is P-scan-shipped's.
  The pilot audit samples P-scan.

**Why.** P-scan's output held runs of stray letters ("r t t n r") where whole lines should be.
RapidOCR ships with the classifier on, and it reads a line carrying a strike or an underline as
upside down, so it turns the line over before reading it: the result is letters, or a line scored
below RapidOCR's cut-off and dropped. The package passes RapidOCR no settings, so its documented
call inherits this. It is a pipeline setting, not the strike detector: the CNN and every threshold
are as frozen, and it was found on dev pages, as each model's settings are chosen there.

**Results both ways.** The pilot, P-scan-shipped → P-scan, both under deviation 1's scoring.

| Set | Leakage | Over-deletion (absent) | Unmarked | F1 | Strikes found | Strikes read | Found of read | Inserted per 1,000 | CER |
|---|---|---|---|---|---|---|---|---|---|
| G0 | 27.2% → 28.4% | 9.4% → 0.2% | 37.5% → 29.3% | 0.758 → 0.817 | 62.5% → 70.7% | 89.7% → 99.1% | 69.7% → 71.3% | 60.9 → 8.2 | 0.135 → 0.064 |
| G1 | = | 1.5% → 0.1% | = | 0.770 → 0.765 | = | = | = | 14.4 → 1.7 | 0.058 → 0.046 |
| G2 | 13.3% → 14.0% | = | 19.4% → 14.0% | 0.893 → 0.925 | 80.6% → 86.0% | 93.9% → 100% | 85.9% → 86.0% | 44.6 → 0.0 | 0.074 → 0.056 |

Leakage rose a little where struck words that had been lost are now read, some as live. Strikes
found of those read barely moved: the setting fixes the reading, not the finding. The CPU-seconds
per page read 10.5 → 19.2, but from runs on different days; timed together in one process, the two
calls cost the same (6.4 to 7.7 s on two G0 pages). The test stage's cost pass times both in one
pass.

## 3. What is reported: the strike columns and the routing rule

**2026-10-17, before any route was computed.** PREREG.md, Scoring and Routing; `bench/report.py`
(`report routes`, new).

**What changed.**
- **Strike columns,** exploratory, for every arm: strikes found, strikes read, strikes found of
  those read, and mark precision. On a failed page each of the first three takes its worst.
- **Misses** are the unmarked share on every page kind. They had been leakage on born-digital
  pages and images of print.
- **Guards.** The paid option is guarded on misses, leakage and both over-deletions, each apart,
  against a reference: the system with the fewest misses among those not shown to be more than a
  point worse than the free default on either over-deletion. It had been guarded on misses and
  marked over-deletion only, against the system with the fewest misses, which passed against
  itself.
- **Systems** are named (cells covering every test page of the kind); a paid system's failed page
  scores as the free default's output, while its failure rate beside the route is its own.
- **Cascades** are scored on whole pages with the same rates (PREREG's cascade table gains the
  unmarked share and absent over-deletion), and one that passes at no more than half the price
  replaces the paid option.
- Smaller edits: the paid option is the cheapest *paid* system; each route shows its inserted
  tokens beside it; a limitation names what three clusters or fewer can't show. The rule is code,
  hashed at `prereg-2`.

**Why.**
- **Finding against reading.** F1 and the unmarked share count a struck word the OCR lost as a
  miss. Strikes found of those read does not, and strikes read sits beside it, so dropping a word
  never helps.
- **Lost text cost nothing in routing.** A struck word lost entirely (P-scan's garbled lines, or a
  clean copy that leaves struck text out) and live text lost entirely went unguarded, though the
  app audits struck values.
- **The reference was never guarded.** A system marking every word struck had no misses, became
  the reference, and won if cheapest.
- **The rule was not yet code,** so its details would have been settled by hand after the results.
- **Rejected:** weighting a drop at half a leak (a new number); one summed over-deletion guard (a
  system marking 9% of live text passed); two other references (each left the paid option empty,
  or the mark-everything system winning, in a simulation); an inserted-token guard (B-pm4llm,
  which cannot invent a word, scored 20 per 1,000, so the count was then mostly scorer artefacts);
  a guard on the free default (each kind has one real free reader so far).

**Results both ways.** On the pilot every route is the same under both rules: P-native for
born-digital pages, with no paid system on C1; for images of print, P-scan as the free default and
Sonnet 5.5 as the paid option. The change moves only against the package: P-scan's misses on images
of print are 26.0% as the unmarked share, against 25.3% as leakage.

## 4. When a batched xAI request was sent

**2026-10-19, running the test run's reports.** PREREG.md, Operations (the test window);
`bench/report.py` (`report canary`).

**What changed.** The window check times a request by its own start only when that records a
time; a bare date falls back to the batch's submission, as a batched request with no start
already did. A time with no UTC offset is read as UTC, the harness's own clock.

**Why.** xAI's batch metadata gives a request's start as a date with no time (`2026-10-18`), so
all 941 of Grok 4.3's batched canary and test answers recorded one, and the report stopped when
it compared those dates with Grok 4.3's latency-sample times. Read as midnight, all of Grok 4.3's
batched sends, canaries included, would fall on one instant a day, and the check would say
nothing about that model.

**Results both ways.** As frozen, `report canary` stops with an error and reports nothing. With
the fix, no model drifts (every p is 0.25 or more), every model's window lasts 0.96 days, and no
test request falls outside its canaries; Grok 4.3's first test request went 64 minutes after its
first canary. The drift tests read no times.
