# Package notes

What the benchmark's dev pages show `pdf-strikethrough-detect` 0.12.1 could fix, ranked by
expected gain, each with its evidence and the check that would show it worked. They come from the
free arms' outputs on all 504 dev pages (G0 21, G1 477, G2 6) and the pilot's model answers,
analysed 2026-10-17. No test page was looked at. Package `file:line` references are to 0.12.1.

## Where the arms stand (dev, all pages)

| Arm | Set | Struck | Found | Found of read | Over-marked | Live absent | Inserted per 1,000 | Failed pages |
|---|---|---|---|---|---|---|---|---|
| P-native | G0 | 1,199 | 82.9% | 82.9% | 1.2% | 0.0% | 0 | 0 |
| P-native | G2 | 279 | 100% | 100% | 0.0% | 0.0% | 0 | 0 |
| P-scan | G0 | 1,199 | 71.4% | 72.2% | 0.5% | 0.1% | 7.3 | 0 |
| P-scan | G1 | 14,352 | 93.4% | 94.3% | 6.0% | 0.9% | 4.8 | 1 |
| P-scan | G2 | 279 | 86.0% | 86.0% | 0.0% | 0.1% | 20.6 | 0 |
| P-scan-shipped | G0 | 1,199 | 62.0% | 70.6% | 0.5% | 9.7% | 69.1 | 0 |
| P-scan-shipped | G1 | 14,352 | 93.1% | 94.3% | 5.9% | 1.3% | 9.2 | 0 |
| P-scan-shipped | G2 | 279 | 80.6% | 85.9% | 0.0% | 0.1% | 61.9 | 0 |

P-native on G1 is left out: G1's ground truth is the package's own vector detectors, so it agrees
by construction, while P-scan on G1 measures the scanned path against the vector path. What is
achievable: on the 34 pilot pages Sonnet 5.5 (R2, C2) marks every struck sub-token on G0, G1 and
G2, every one P-scan read but left unmarked included, from the same 200 dpi pixels.

| # | Fix | Arm | Dev evidence | Prototype |
|---|---|---|---|---|
| 1 | Underline over a table rule read as a strike | P-scan | 9,772 of 10,943 G1 over-marks | 8 G1 pages: 709 → 172 over-marks, strikes found unchanged |
| 2 | Orientation classifier on by default | P-scan-shipped | G0 live absent 9.7%, 173 stray-letter runs | P-scan itself: absent 0.1%, 7 runs |
| 3 | Combining overlay strokes (U+0336) ignored | P-native | E6 0 of 98 | 98 of 98, no change on G1 or G2 |
| 4 | Strokes slanted over 2° dropped | P-native | E5 0 of 100 | 100 of 100 at 15°, 1 new G1 mark |
| 5 | Thick strokes rejected as bold glyph bars | P-scan | S4 6 of 93, E2 71 of 114 | G0 found 856 → 931, over-marks unchanged |
| 6 | Short words left in StrikeNet's unsure band | P-scan | G2 two-letter words 21 of 53 | G2 found 86.0% → 95.7%, no new G2 over-marks |
| 7 | Partial-word strikes | P-scan | S5 33 of 110; G1 partial words 55% | span crop alone +4: needs model work |
| 8 | Courier baseline underlines marked | P-native | all 73 N2b words | not tried |
| 9 | Strokes under 6 pt dropped | P-native | 6 S7 digits, 1 S4 word | all 7 found at 3 pt |
| 10 | One off-page OCR box refuses the page | P-scan | 1 of 477 G1 pages | not tried |
| 11 | Garbled math-font text layer copied to `clean_text` | P-native | 957 tokens on 70 G1 pages | no score moves |
| 12 | Stray CJK tokens from the recogniser | P-scan | `斗` 145 times on 45 G1 pages | not tried |
| 13 | Thin or coloured strikes binarised away | P-scan | baseline the only line found | not tried |

Items 3, 4 and 9 together (slant at 10°) find 1,194 of G0's 1,199 struck sub-tokens with P-native,
up from 82.9%; at 15° the last 5 come back, and item 8 is then P-native's only G0 error.

## 1. P-scan marks underlined text sitting on a table rule

- **Symptom:** 10,943 live G1 sub-tokens (6.0%) marked struck, on 308 of 477 pages. 9,772 of them
  sit on an underline with a rule or ruled cell beneath: red-underlined (inserted) numbers in
  tables. `G1.epa-hd2027-nprm-reg-redline.p270` alone has 247 (`5311`, `5312`), `p244` 232,
  `p250` 210, StrikeNet confirming them at 0.93 to 0.99.
- **Cause:** an out-of-band line is kept when it has ink on both sides (`scanned.py:252-262`), and
  below an underline that "ink" is the cell's rule. `promote_context_orphans` (`scanned.py:392`)
  then promotes the rest of a mostly marked row.
- **Fix:** measure two-sided ink on glyph ink only, removing long horizontal runs (rules,
  underlines) from the mask before `_ink_above_below`; skip orphan promotion in table rows; add
  underline-over-rule crops to StrikeNet's negatives.
- **Prototype:** glyph ink as `ink & ~opening(ink, 1x50 px)`: on 8 G1 pages over-marks fall from
  709 to 172, strikes found unchanged (193 of 205); G0 unchanged.
- **Check:** P-scan G1 over-deletion (marked) and mark precision; G0's N2 and N3 strata unmoved.

## 2. RapidOCR's orientation classifier is on in the released call

- **Symptom:** the classifier turns struck, underlined and some plain lines upside down, then
  reads them as stray letters or drops them. Same pages, shipped against classifier off: G0
  struck absent 147 vs 13, live absent 566 vs 6, inserted 405 vs 43; runs of three or more stray
  1-2 letter tokens 173 vs 7. `G0.dev-001.p0` "hold the deposit in a segregated account" reads
  `e ac d a ns s a s`.
- **Cause:** `rapidocr_backend()` (`ocr.py:244-265`) builds `RapidOCR()` with its defaults.
- **Fix:** default to `params={"Global.use_cls": False}`, with an opt-in; if rotated scans matter,
  decide orientation once per page. No CPU cost: timed together the two settings cost the same.
- **Check:** P-scan-shipped equals P-scan on every set. The app passes the param until a release
  makes it the default.

## 3. P-native ignores combining overlay strokes (E6)

- **Symptom:** E6 0 of 98 found; the base letters stay live in `clean_text` (`G0.dev-001.p0`
  `o̶f̶`, `w̶i̶t̶h̶i̶n̶`). P-scan finds 87 of 98 from pixels.
- **Cause:** the vector path reads drawings only (`native.horiz_strokes`, `native.py:129`), and
  U+0336 is a character.
- **Fix:** mark each base character followed by U+0334 to U+0338 struck, and drop the overlay
  characters from `clean_text`.
- **Check:** P-native G0 E6 and leakage.

## 4. P-native drops strokes leaning more than 2° (E5)

- **Symptom:** E5 0 of 100 found (`G0.dev-001.p0` `in`, `before`). P-scan finds 91.
- **Cause:** a line is kept only when it rises at most 1.5 pt or leans at most 2°
  (`MAX_STROKE_DY`, `MAX_STROKE_SLOPE`, `native.py:33-34`, test at `:176-182`).
- **Fix:** accept leans up to about 15°; the per-piece test against each word's mid band still
  keeps a steep line far from the text out. At 15°: 100 of 100, one new G1 mark (a dot leader on
  `p400`).
- **Check:** P-native G0 E5; G1 disagreements stay near zero.

## 5. P-scan rejects thick strokes as bold glyph bars (S4, E2)

- **Symptom:** S4 (2-3 pt strokes) 6 of 93 found, E2 (filled bars) 71 of 114, where P-native finds
  92 and 114. 78 of P-scan's 330 read-but-unmarked G0 sub-tokens lose their line to this test.
- **Cause:** a stitched line thicker than `MAX_STROKE_RUN_PX` = 4 px (`lines.py:31`, test at
  `:360`), about 1.44 pt at 200 dpi, is dropped; a 2 pt stroke is 5.6 px.
- **Fix:** scale the cap to the text height (a share of the OCR word's height), keeping the
  bold-crossbar rejection for runs no longer than a glyph. At 9 px: G0 found 856 → 931 (S4 6 → 55,
  E2 71 → 94), over-marks unchanged, G2 and the 8 G1 pages unchanged.
- **Check:** P-scan G0 S4 and E2; G1 over-deletion on pages with bold headings.

## 6. P-scan leaves short words in StrikeNet's unsure band

- **Symptom:** found of read by length: G0 one character 31%, two 64%, four or more 77-80%; G2
  two-letter words 21 of 53. 38 of G2's 39 misses are StrikeNet below `p_hi` on lines whose longer
  words are confirmed (`G2.BILLS-119s3211rs.p4` `of` 0.19, `a` 0.09).
- **Cause:** every candidate needs `p_hi` (0.85) (`detect.py:241-250`), and a two-letter crop is
  padded to the 160 px input with blank columns.
- **Fix:** line support: keep a short candidate (three characters or fewer) with in-band,
  two-sided strike geometry when it lies between two confirmed words on the same stroke. Longer
  term, short-word positives for StrikeNet. Prototype: G2 86.0% → 95.7%, no new G2 over-marks, G0
  over-marks 28 → 33. A lower global `p_hi` is worse (at 0.5, G1 gains 94 found for 2,758 new
  over-marks).
- **Check:** P-scan G2 found; G0 and G1 found by sub-token length.

## 7. P-scan misses partial-word strikes

- **Symptom:** S5 33 of 110 found; G1 partly struck words 55.3% against 95.6% for whole words.
  25 of P-scan's 28 G0 over-marks are the live part of a partly struck word.
- **Cause:** StrikeNet scores the whole word box (`detect.py:224`), so a few struck letters in a
  long word look clean (`aggregate` 0.008); the span comes from the line's x-fraction
  (`scanned.py:217-220`) and is promoted to the whole word at 70% cover (`FULL_CHAR_COVER`).
- **Fix:** score a crop of the struck characters, which likely needs partial-word positives in
  training; tie full-word promotion to the stroke reaching both box edges.
- **Check:** P-scan G0 S5; G1 partial-word found; over-marks on partly struck words.

## 8. P-native marks Courier underlines drawn at the baseline (N2b)

- **Symptom:** all 73 N2b live sub-tokens marked; they are every one of P-native's G0 over-marks.
- **Cause:** the mid band is a fixed share of PyMuPDF's word box (`MID_BAND`, `native.py:37`), and
  Courier's box puts the baseline inside it.
- **Fix:** test the stroke against the glyph baseline (rawdict character origins) and x-height.
- **Check:** P-native G0 N2b over-deletion.

## 9. P-native drops strokes shorter than 6 pt

- **Symptom:** 6 S7 single digits (4.7-5.8 pt wide) and one S4 word (`if`) missed; every S7 word
  6 pt or wider is found.
- **Cause:** `MIN_STROKE_LEN` = 6 pt (`native.py:32`); P-scan has the same floor
  (`MIN_LINE_LEN_IN`, `lines.py:22`).
- **Fix:** gate on the stroke covering most of a character's width in its mid band, with a floor
  near 3 pt. At 3 pt: S7 101 of 101, S4 93 of 93, G2 unchanged. On G1 it adds 14 marks the ground
  truth calls live, and the 3 inspected are real one-letter deletions the ground truth lacks
  (`p140` `values`, `p168` `reports`): G1's error-rate sample should find them too.
- **Check:** P-native G0 S7.

## 10. One off-page OCR box makes the package refuse the page

- **Symptom:** `G1.epa-hd2027-nprm-reg-redline.p111` fails, scored worst case. With the classifier
  off, RapidOCR places the last word of an equation line at x 0.778-1.569.
- **Cause:** `Word.__post_init__` raises past 1.5 (`ocr.py:45`), inside `rapidocr_backend`, so
  `detect_pdf` loses the whole page.
- **Fix:** in `rapidocr_backend`, clip each word box to its line box or the page and drop a word
  left empty; keep the check for words a caller supplies.
- **Check:** P-scan failed pages, 1 → 0.

## 11. P-native copies a garbled math-font text layer into `clean_text`

- **Symptom:** 70 of 477 G1 dev pages carry words with unassigned, Ethiopic or Indic code points
  (`p300` `⋅ሺ0.955ሻെ` for `·(0.955) −`): 957 output tokens, almost all in `Cambria` spans.
- **Cause:** the font's glyph-to-Unicode map is wrong, and `clean_text` takes the words as they are.
- **Fix:** detect it per line (the benchmark's `bench.score.garbled` test), warn and flag the
  words; with an OCR backend, optionally OCR those lines. Flagging is the safer default, as OCR
  misreads equations too.
- **Check:** no benchmark score moves, since the scorer leaves these lines unscored; count the
  flagged words.

## 12. Stray CJK tokens from the recogniser

- **Symptom:** `斗` 145 times on 45 G1 pages, RapidOCR's reading of a superscript footnote marker
  in tables (`p221`: `67.8 ( 斗 ) 17.38`).
- **Cause:** the default recogniser is a Chinese and English model.
- **Fix:** offer a Latin recogniser in `rapidocr_backend`, or drop lone CJK characters on a page
  with no other CJK text.
- **Check:** P-scan G1 inserted per 1,000.

## 13. Thin or coloured strikes vanish in binarisation

- **Symptom:** where a line was found over a missed word, the line is often the text's baseline
  and the strike itself rendered too light (`G0.dev-002.p0` `in`, E3). On G1, strokes under 0.5 pt
  are found 90.2% of the time against 94.4% at 0.5-1 pt.
- **Cause:** one global threshold (`OTSU_OFFSET`, `lines.py:120`) on a luminance render.
- **Fix:** find lines on a local threshold, or on the darkest colour channel.
- **Check:** P-scan G0 E3, E4 and S3; G1 strokes under 0.5 pt.

## Where P-scan loses G0's read-but-unmarked strikes

| Stage | G0 | G2 | Items |
|---|---|---|---|
| StrikeNet below `p_hi`, in the unsure band | 65 | 32 | 6, 7 |
| StrikeNet at 0.15 or below | 47 | 6 | 6, 7 |
| Line rejected as too thick | 78 | 0 | 5 |
| Line kept, then dropped by `classify_lines` | 127 | 1 | 13, 7 |
| Line too short or too sparse | 6 | 0 | 9 |
| No line at all | 5 | 0 | 7 |

With the ground truth's own word boxes in place of the OCR's, the scanned path finds about as many:
the losses are in stroke detection and StrikeNet, not in the OCR boxes. RapidOCR is over 90% of
P-scan's CPU time (recognition grows with the number of text lines).

## Running an improved release through the benchmark

The free arms run offline in hours, so a later release can go through the same pages. Three rules
keep that comparison honest:
- **Develop on dev pages only.** Every item above comes from dev pages; a fix tuned on what the
  test pages show is no longer a test of it. Never train StrikeNet on G5's BRESSAY test split or
  on the corpus's test documents.
- **Run it as its own arm.** `cached()` serves only records made under the current
  `requirements.txt`, so installing a new release in place would hide every pre-registered
  free-arm output and rerun them all under the new one. Give the release its own environment and
  arm names (`P-native@0.13` beside `P-native`), or its own copy of `runs/`, and leave the
  pre-registered arms as they ran.
- **Report it apart.** The pre-registered endpoints compare the release that was frozen. A later
  release on the test pages is an exploratory row beside them; pre-registering that run at
  `prereg-2` (its arms, and that it is developed on dev pages only) makes it a planned comparison
  rather than a post hoc one.
