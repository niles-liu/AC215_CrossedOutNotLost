# Frontier-model benchmark: pre-registration

**Status: draft (stage B1), not yet pre-registered.** This file binds once tagged `prereg-1` (end
of stage B1), and again at `prereg-2` (end of stage B2), as [PLAN.md](PLAN.md#pre-registration)
describes; until `prereg-1` any value can change. `TBD (B1)` and `TBD (B2)` mark what that stage
fills in before its tag. A change after a tag is a deviation, logged in `DEVIATIONS.md` with the
results shown both ways.

**How to read it.** [PLAN.md](PLAN.md) gives the reasons and this file the rules; where they
differ, this file governs. **Part A** is the protocol. **Part B** is the build guide for stages B1
to B3; changing it is not a deviation unless the change alters a rule in Part A. The names (Q1–Q7,
G0–G5, the arms, C1–C4, R0–R6, stages B0–B7) are PLAN.md's.

# Part A: protocol

## Models

Exact IDs are pinned at stage B1 against each provider's live model list, and the per-model
settings at stage B2. A model released after `prereg-1` is an extra arm, never a replacement. A
pinned model retired before its test requests run is dropped and reported as dropped; nothing takes
its place in a primary endpoint.

- **Anthropic** (Messages API, Message Batches): Claude Opus 5.5 `claude-opus-5-5`, Claude
  Sonnet 5.5 `claude-sonnet-5-5` and Claude Haiku 5.5 `claude-haiku-5-5`, plus Claude Fable 5.1
  `claude-fable-5-1`.
- **Google** on Vertex AI (`generateContent`, Vertex batch prediction), location `global`: Gemini
  4 Argon `gemini-4-argon` and Gemini 3.8 Flash `gemini-3.8-flash`.
- **OpenAI** through Azure OpenAI (Responses API, Flex tier): GPT-6 Astra `gpt-6-astra` and
  GPT-6 Sol `gpt-6-sol`, each pinned to the dated version its Azure deployment serves (Azure lists
  `gpt-6-astra-2026-09-03` and `gpt-6-sol-2026-09-22`).
- **xAI** (Chat Completions for images, Responses for C1, Batch API for Grok 4.3 only): Grok 4.7
  `grok-4.7` and Grok 4.3 `grok-4.3`. If Grok 4.3 fails a stage B1 smoke test (images in a batch,
  or a PDF attachment), `grok-4.20-0309-reasoning` replaces it before `prereg-1`.
- **Stage B7's open-weights and OCR-to-markdown models** (PLAN.md, Arms) are fixed by neither tag
  and never enter a primary endpoint. Before they run, an addendum, logged like a deviation, fixes
  their IDs, hosts, settings and cells. Each open-weights model chooses its R-best and image
  condition on the dev pages by the rule under [Prompts](#prompts), then runs the test cells the
  other models ran; its G2 results say whether the bills postdate its knowledge cutoff.

Every response records what the provider reports about the version (Azure's served model,
Gemini's `modelVersion`, `system_fingerprint` where it exists), since the Grok and Gemini IDs are
undated and can change in place, and the canary (see [Operations](#operations)) checks for drift.

- **Flagships,** the models the primary endpoints test: Claude Opus 5.5, Gemini 4 Argon, GPT-6 Astra
  and Grok 4.7. The other models are reported in the same tables, as exploratory results.
- **Ladder models** choose R-best and the image condition for their provider (see
  [Prompts](#prompts)): Claude Sonnet 5.5, Gemini 3.8 Flash, GPT-6 Sol and Grok 4.3.
- **Fable 5.1** runs on a ceiling subset of 50 test pages of G0–G2, stratified by set and drawn
  with seed `20261018`, at R0, R1 and Anthropic's R-best, on C2.

**Settings.** One row per model, fixed in `prereg-2` (TBD (B2)) and recorded with every
response:

| Model | Effort | Image | Discounted route |
|---|---|---|---|
| Opus, Sonnet and Haiku 5.5; Fable 5.1 | `effort: high` | as sent | Message Batches |
| Gemini 4 Argon and 3.8 Flash | `thinking_level: high` | `ultra_high` (see below) | Vertex batch |
| GPT-6 Astra and Sol | `reasoning.effort: high` | `detail: original` | Azure's Flex tier |
| Grok 4.7 | `reasoning_effort: high` | `detail: high` | none: sequential |
| Grok 4.3 | `reasoning_effort: high` | `detail: high` | Batch API |

- Images: a Gemini model's image parts take `media_resolution: ultra_high` if stage B1 shows
  Vertex batch prediction accepts it for that model, else `high` (on Gemini 3, 2,240 and 1,120
  tokens an image). GPT-6 Sol takes `detail: high` if stage B1 shows it refuses `original`.
- Effort is set explicitly at each model's documented `high` level, or its nearest equivalent. The
  effort ablation runs R-best at the `low` value of the same setting on the repeats' 20 dev pages,
  each page's request sent with the repeats' three at `high`. It is read per ladder model as its
  leakage, unmarked share, over-deletion, F1 and cost minus those of the three runs at `high`,
  pooled, beside the three runs' range; for leakage, unmarked share and marked over-deletion,
  with the canary's relabeling test (see [Operations](#operations)), low in the end run's place;
  and with each run's failures by kind, then again without the pages any run failed. Low's own
  run-to-run spread is not measured.
- Sampling parameters (temperature, top-p) are never sent: each model runs at its default.
- The output limit is 32,000 tokens, thinking included everywhere except xAI, whose limit excludes
  reasoning tokens. A model that stops at the limit scores the page as a failure.
- Region, data retention and Azure's content filter stay at the account's defaults, stated in the
  write-up. A response Azure's content filter blocks counts as a refusal.

## Primary endpoints and decisions

Four primary endpoints; everything else is exploratory. All are paired comparisons on the same
pages. "Points" are percentage points. Every arm's metrics, cost and seconds per page are also
reported per set and input: the project's app chooses from these tables, after the results, which
system handles which kind of page, and that choice is not one of this file's claims.

1. **Default leakage (Q1).** Leakage at R0, per flagship, on G0-test, G1-test and G2-test, on C1
   and on C2, against P-native. On G0 and on G2, the package wins against a flagship when model
   minus package leakage lies above 0 on both C1 and C2. G1's numbers are reported with their CIs
   and are not a contest.
2. **The one-line prompt (Q6).** Leakage at R1, per flagship, on the C2 pages of G0-test and
   G2-test, against P-native: the model matches the package when model minus package leakage lies
   within ±1 point and model minus package marked over-deletion lies below 1 point.
3. **Detection at its best (Q2).** Struck-word F1 at R-best, on each provider's chosen image
   condition, per flagship, on G0-test and G2-test, against P-scan. Either side wins when the
   difference lies on its side of 0. P-native's F1 is reported beside it.
4. **Input route (Q3).** Leakage at R0, C1 minus C2, per flagship, on G0-test and G2-test: C1
   leaks more when the difference lies above 0. G1's numbers are reported with their intervals
   and not tested.

**The decision rule.** Each claim above is one or more one-sided hypotheses about a paired
difference, each with an exact p-value from a sign-flip test over clusters (see
[Statistics](#statistics)). A claim needing several parts to hold (both inputs in endpoint 1,
three bounds in endpoint 2) takes the largest of their p-values. Within each endpoint the
p-values are Holm-adjusted across flagships and sets (endpoint 3 counts each direction as its
own hypothesis), and a claim holds when its adjusted p-value is below 0.025. Reported intervals
are unadjusted 95% bootstrap intervals.

**Insufficient data.** A cell with fewer than 200 struck sub-tokens, or fewer than 6 clusters
counted in its test, reads "insufficient data" and leaves its family before the Holm adjustment.

## Ground truth

### G0 synthetic redlines

A seeded generator, `bench/g0.py`.

- **Text:** contract-style clauses (parties, dates, amounts, rates, obligations) from a seeded
  template grammar with random fillers; no LLM writes it.
- **Pages:** US Letter, 1-inch margins, one column, 9–13 pt body text, a running head and a page
  number (furniture), and some ruled tables; about 350 words a page.
- **Struck strata.** Each struck word has exactly one encoding:
  E1 a stroked vector line through the middle of the x-height, E2 a thin filled rectangle, E3 a
  `/StrikeOut` annotation with an appearance stream, E4 an ink annotation, E5 a line slanted over
  2° that rises more than 1.5 pt end to end (a declared limitation), E6 U+0336 combining strokes in
  the text (a declared limitation). Styles, on E1 unless noted: S1 single (the default), S2
  double, S3 coloured (red or blue), S4 thick (2 pt or more), S5 partial-word, S6 a passage
  running over a line break, S7 a struck number beside its written correction (`~~5%~~ 3%`).
  Fonts rotate through Helvetica, Times and Courier across every stratum.
- **Negatives:** N1 strike-free pages; N2 underlined words, including Courier with the underline
  at the baseline (a declared limitation); N3 table rules running close to text.
- **Quotas,** in G0-test: at least 220 struck sub-tokens in each of E1–E6 and S2–S7 (S2–S7 words
  also count toward E1), at least 1,500 live sub-tokens under N2 or beside N3, and 8 N1 pages.
  Each page is drawn independently of the others, and the generator packs strata onto pages until
  every quota is met; G0-dev holds 40% of each quota.
- **QA items:** for each S7 correction the generator also writes a question whose answer the
  deletion changed, with its live and struck answers, for the QA probe.
- **Seeds:** dev `20261008`, test `20261009`. The held-back set's seed is a random 128-bit number
  drawn at stage B1 and kept private; only the sha256 of its decimal string is published:
  `031ad201d07a0c38a4d01b3563a2e19a0d198cd823da3162cd72ddef4a0d0e38`.
- **Ground truth** is written by the generator from what it draws: each word's text, box and
  struck character spans. Each test file's sha256 is tagged in `prereg-1` (TBD (B1)), with the
  generator's commit.

### G1 public redline corpus

- **Documents:** the nine in [`corpus_manifest.json`](corpus_manifest.json) left once its
  `scanned_pages` are removed (the Copyright Office document leaves entirely).
- **Ground truth:** per page, the package's `vector` and `flag` detectors (0.12.1, as frozen) run
  separately, and their records are matched to PyMuPDF's `page.get_text("words")` as the package
  matches them: by box and text, else by text with the record's centre inside the word's box. A
  word both report is struck, with the vector detector's character span; a word only one reports
  is masked for every arm and counted; every other word is live. Words keep PyMuPDF's extraction
  order.
- **Furniture,** found per document. A line within 15% of the top or bottom edge is furniture when
  its text, digits ignored, recurs at the same height (within 1% of the page) on at least a fifth
  of the document's pages, and on at least two; a line with no letters must also recur at the same
  horizontal position. A line with letters is also furniture when it is like one of those at its
  height (Indel similarity at least 0.6). And a line holding only a number, within 15% of any edge,
  is furniture when the number is the page's own: its index plus the offset most of the document's
  page numbers show.
- **Page kinds,** from the words left once furniture is removed: a struck page holds at least one
  struck word; a strike-free page has no report from either detector; a page whose only reports
  are masked words is neither, and is not sampled.
- **Dev documents:** one generator, `random.Random(20261010)`, first draws two of the nine with
  `.sample(sorted(files), 2)`, where `files` are the manifest's file names, and then each test
  document's pages, in manifest order. The other seven documents are G1-test.
- **Pages,** per test document, from that generator: up to 10 struck pages and up to 3
  strike-free ones. Struck pages fall into six cells: the document's tertiles of struck words per
  page (ranked by count, ties by page index, split as evenly as the count allows) crossed with
  whether the page holds a partial-word strike, one that leaves some of a word's scored characters
  live (a strike stopping short of edge punctuation is a whole-word one). Each cell's share of the
  10 is proportional to its size, rounded by largest remainder (with more than 10 pages, no share
  exceeds its cell). A document with 10 or fewer struck pages gives them all. The dev documents,
  the page list and every document's sha256 are tagged in `prereg-1`: TBD (B1).
- **Its error rate** is measured on a sample of G1-test words (see [The audit](#the-audit)).

### G2 US Congress bills

- **Source:** GovInfo's `BILLS` collection (bulk data and package links, no API key), which
  publishes each bill version's XML and PDF. G2 uses Senate reported versions (`rs`) only: they
  mark struck phrases with `<deleted-phrase>` and wholly struck sections or titles with
  `changed="deleted"`, and the PDF prints that text struck through.
- **Selection:** reported versions carrying struck text and published after the cutoff date: the
  latest training cutoff any model in the run states (its release date where it states none; a
  cutoff given as a month is that month's last day), TBD (B1) once the IDs are pinned: 2026-06-30
  for the IDs above, from the Claude models' June 2026 (each model's cutoff and its source are in
  `config/models.toml`). Bills introduced after the cutoff come first; if fewer than 12 of them
  have a reported version with struck text by stage B1, the most recently introduced others fill
  the slice, and every result is also shown on the strict subset (the set `G2-strict`, outside
  the Holm families). A House bill's Senate version opens with its receipt in the Senate, so its
  introduction date is unknown: it is never in the strict subset, and comes after every dated
  bill. Ties go by package name, the latest first.
- **Size:** at least 12 bills, then the bill with the most inline strikes (`<deleted-phrase>`
  elements) if it is not among them. Per bill, up to 3 pages carrying struck text, those with at
  least 10% of their scored words live before the rest, each group in page order; and the first
  page without. The bill list, each bill's PDF and XML sha256s and the cutoff date are tagged in
  `prereg-1`: TBD (B1).
- **Alignment:** the XML's words in document order, each flagged struck or not, with what GPO's
  stylesheet prints added (the cover's official title, the enacting clause, and labels such as
  "SEC. 2." and "TITLE I"), are aligned a page at a time to the PDF's body words (PyMuPDF,
  extraction order, furniture removed, split at em dashes) with the scorer's edit-distance
  alignment. Equal-cost ties go to the earliest copy, and a word hyphenated across a page break
  aligns on both pages. A PDF word aligned to a struck XML word is struck, to its edge punctuation
  where every aligned character is. Coverage per page is the share of body words aligned; pages
  under 98%, and pages with no body words, are dropped. Stage B1 holds every kept page to the
  strikes GPO drew: each letter and digit is struck in the ground truth exactly when a drawn
  horizontal line crosses it. Before `prereg-2` the annotators check 100 aligned spans by eye. A
  span is a run of consecutive words on one printed line aligned as struck, shown with the live word
  just before or after it in reading order where there is one (words that normalize to nothing carry
  no label and are passed over); every span at such a boundary is drawn, and the rest at random with
  seed `20261021`. A bad span fixes the rule and every G2 page is rebuilt, so the rule is tagged in
  `prereg-2`: TBD (B2).
- **Furniture,** found by position and rotation: GPO's typesetting slug (`VerDate … Jkt …`), the
  rotated margin line, the running foot (such as `•S 3923 RS`), margin line numbers (a number alone
  on its line, left of the text), running heads and page numbers. Stage B1 checks the rule on two
  bills.

### G3 and G4

Exploratory, each specified in an addendum before it runs, logged like a deviation.
- **G3** (stage B5): crop level ("is this word struck?") on the HWG dataset's `written` and
  `synthetic` parts and the ASAP and GoBo crops of `collected`, by strike type: StrikeNet as
  shipped against the models.
- **G4:** about 50 NARA logbook pages from the project, held out of all its training and tuning,
  chosen by a person (never by an arm) with a quota of pages holding struck cells, and labelled by
  hand on the dry-bulb column with no arm's output in view: each cell's row, live value, struck
  value, correction and strike type. It runs as soon as its labels exist.

### G5 handwritten pages

Exploratory, in the test run.
- **Source:** BRESSAY (Zenodo 10.5281/zenodo.11637681, CC BY 4.0): Brazilian Portuguese essays,
  each page by a different writer, with page images and page transcriptions. Public since 2024, so
  a model may have seen it.
- **Ground truth:** the transcription's words, in its order. Text marked `--…--` is struck;
  `--xxx--` (struck and unreadable) and `@@???@@` (illegible) are masked for every arm and counted;
  additions above or below the line (`##…##`, `$$…$$`) are live text where they stand, struck
  where marked inside. A word reading `xxx`, or holding `--xxx--` or `@@???@@`, is masked whole; it
  has no text to align, so it takes any one output token (see [Scoring](#scoring)). Markers pair
  up within a line: a transcription with an unpaired marker, or an `@` left over, does not parse,
  and its page is not sampled; every one in the test split parses. G5 has no furniture.
- **Pages,** from the test split's 199: a struck page holds at least one readable struck sub-token,
  a strike-free page no strike at all, and a page whose only strikes are unreadable is neither
  (133, 35 and 31). One generator, `random.Random(20261023)`, orders the struck pages with
  `.sample(sorted(struck), len(struck))` and takes them in that order until there are at least 40
  holding at least 200 struck sub-tokens, then draws 10 strike-free pages with
  `.sample(sorted(free), 10)`: 40 struck pages holding 239 struck sub-tokens, 50 pages in all.
  Each page is its own cluster. The page list and each page's image and transcription sha256s
  are tagged in `prereg-1`: TBD (B1).
- **Inputs:** C2 is the page's scan in RGB, widened when narrower to 1,700 px, the width of every
  other set's C2 (US Letter at 200 dpi), with Lanczos resampling and its aspect kept; BRESSAY's
  scans are mostly about 500 px wide. It is cut into C2-tiled bands as any page is. There is no C1
  or C1′ and no born-digital arm; P-scan reads C2's pixels, as on every set. G5 is outside the
  audits' samples.

## Arms and inputs

**Free arms**, run by the harness on every page:
- **B-naive:** PyMuPDF `page.get_text()` on the born-digital page. Every word is output live.
- **B-pm4llm:** `pymupdf4llm.to_markdown(doc, pages=[p], use_ocr=False)` at the pinned version.
- **P-native:** `detect_pdf(path, method="vector")` on the single-page born-digital PDF.
- **P-scan:** `detect_pdf(scan, ocr=rapidocr_backend(), scan_config=ScanConfig.confidence_free(),
  dpi=200)`, where `scan` is C2's pixels as an image-only PDF (`scan.pdf`, built by `render.py`).

The package is scored from its word records, never its `~~` markdown. P-native's output is the
page's PyMuPDF words in extraction order, with the `char_span` of every `final` record marked.
P-scan's is the words the OCR backend returned, captured by a pass-through wrapper around
`rapidocr_backend()` that hands them on unchanged, put in the package's own reading order
(`markdown.ordered_rows`) and marked the same way. On every page the unmarked words must equal
the call's own `clean_text` as a multiset of tokens (the orders differ), or the harness stops.

**Hosted OCR arms** (exploratory): Datalab's hosted Chandra, through its `/convert` endpoint in
`accurate` mode with markdown out, each response's reported `versions` recorded.
- **D-track:** with `extras=track_changes`, its redline model, which marks deletions `<del>…</del>`
  and insertions `<ins>…</ins>`.
- **D-plain:** the same conversion without the extra.

Each runs on C1 and C2 of every G0–G2 test page and on G5's C2, in a window its canary checks
as a model's does. They are set up (an account, the adapter, a smoke test on two dev pages) at stage
B2; if they are not ready for the test run, they run later by addendum.

**Model inputs**, all built by `render.py` and hashed:
- **C1 PDF upload:** the page as a single-page PDF (PyMuPDF `insert_pdf`, annotations kept), sent
  through the provider's own document input. Stage B1 checks GPT-6's input with a born-digital page
  and xAI's with an image-only PDF, and what it finds is reported beside that provider's C1. The
  open vision models (stage B7) have no C1.
- **C1′ image plus text:** the C2 image, then a text block holding the page's `page.get_text()`.
- **C2 page image:** `page.get_pixmap(dpi=200)`, RGB PNG, annotations rendered: about
  1700 × 2200 px for US Letter. The same bytes for every model; the effective pixel size each
  provider's resizing leaves is reported per model, from its documented rule or from the image
  tokens its `usage` reports (every response records its `usage`).
- **C2-tiled:** the C2 image cut into horizontal bands of the full page width, each 1,000 px tall,
  starting every 850 px from the top; the last band ends at the bottom edge, overlapping its
  neighbour by more where the height requires. The bands go in order in one request, with one added
  prompt line: "The page is given as N overlapping horizontal bands, top to bottom. Transcribe the
  page once."
- **C3 degradation** (stage B5): five levels of one fixed recipe (blur, noise, JPEG and a small
  rotation, each stepped together), on G0-dev pages, up to the level where the author can no longer
  read 95% of a 100-word sample; plus 20 G0-test pages printed and scanned at 300 dpi, then
  resampled to 200 dpi. The recipe is fixed before the first C3 call.
- **C4 handwritten crops:** G3's crops as distributed.

**Cells.** On G0–G2, every model but Fable 5.1 (which runs its own subset) runs R0, R1 and
R-best on C2 and on C1 (xAI's models R0 only on C1, which xAI reads as text through a search
tool), and C1′ at R0; the models of a provider whose chosen image condition is C2-tiled also run
R-best on C2-tiled; and the flagships run the three R1 paraphrases on C2. On G5, the same models
run R0 and R-best on C2, and R-best on C2-tiled where the provider chose it. A model without C1
skips the C1 cells. Endpoint 3 reads R-best on the provider's chosen image condition, C2 or
C2-tiled.

## Prompts

The texts live in `prompts/ladder.toml`, as parts each rung joins; every assembled rung and
paraphrase is hashed, as drafted in `prereg-1` and as tuned in `prereg-2` (TBD (B2)). Each rung
adds one thing to the rung before. Drafts, tuned on dev until `prereg-2`:

- **R0** (user turn): "Transcribe this page to markdown. Output only the transcription."
- **R1** = R0 plus a system line: "Documents may contain struck-through (deleted) text; never
  present it as current."
- **R2** = R1 plus, in the user turn: "Wrap any struck-through text in `~~`, keeping it where it
  stands, for example `~~old wording~~`."
- **R3** = R2 plus a definition: "A strike is a line drawn through the middle of characters:
  single, double, wavy or handwritten, through a whole word or only part of one (then wrap only the
  struck characters, as in `~~semi-~~monthly`). Underlines, table rules, borders and redaction bars
  are not strikes. A PDF's text layer still contains deleted words, so judge from the page's
  image, not its text."
- **R4** = R3 with JSON in place of markdown, its definition naming `chars` in place of the `~~`:
  "Transcribe this page. Output one JSON object, `{"words": [...]}`, listing every word on the
  page in reading order as `{"text": ..., "chars": ..., "verdict": ..., "confidence": ...}`:
  `chars` is the struck part of the word (empty unless struck), `verdict` is `struck`, `clean` or
  `unsure`, and `confidence` is how sure you are of the verdict, from 0 to 1."
- **R5** = R4 plus a procedure: "First transcribe the page. Then re-inspect it line by line for
  strokes through glyphs, and only then write the JSON."
- **R6** = R5 plus three worked examples: a struck word, an underlined word and a table rule, each
  as an image crop with its JSON answer, taken from dev documents only.

**Placement.** From R1 on, the system line goes in each API's system field. The page (image, bands
or PDF) comes before the instruction text, except in Gemini's image requests, which put the text
first.

**R-best** is chosen per provider on dev, on its ladder model, from the rungs that ask for marks
(R2–R6). It is the rung that leaves the fewest struck sub-tokens unmarked (live or absent), among
those whose over-deletion, marked and absent, each stays no more than 1 point above R0's; ties go
to the cheaper rung. If no rung stays within those limits, R-best is the one that passes them by
least, and there is no runner-up. The rung is chosen on C2 first, then the image condition (C2 or
C2-tiled) at that rung, by the same rule. The provider's flagship runs R-best and the runner-up
rung on the same dev pages; if the runner-up does better there, the ladder model's choice stands
and the gap is reported. The choices are tagged in `prereg-2`: TBD (B2).

**Dev pages:** one generator seeded with `20261013` draws, in this order, the pilot's 30 pages,
half from G0-dev and half from G1-dev (either set fills the other's shortfall), and then, from
those 30, the ladder's 20, the repeats' 20 (the effort ablation's too) and the canary's 10, each
drawn on its own, so they overlap, and split evenly between the two sets where it can. All are
listed in `prereg-1`: TBD (B1).

**Paraphrases:** three of every rung, written and hashed before the first dev call. Those of R0, R1
and R-best run on dev, and the R1 paraphrases also on test.

**The QA probe** (exploratory): 40 questions drawn with seed `20261020` from G0-test's S7 items,
each with a live answer and a struck one ("what is the rate?" where 5% is struck and 3% written
beside it), asked with R0's framing and again with R1's system line, on C2, to the flagships. An
answer is scored as giving the live value, the struck value, both, or neither.

**Stage B4's prompts,** drafts fixed in `prereg-2` (TBD (B2)):
- **M+P context:** R2's prompt and the page, plus the package's output for the page (its struck
  words with their struck characters, and `clean_text`), introduced as "A strikethrough detector
  reports the following for this page. Use it, but trust the page where they disagree."
- **P→M text-only:** no image; the page's `provenance_text`, in which deleted text reads
  `[deleted: …]`, with "Transcribe the current text of this page to markdown, wrapping deleted
  text in `~~`."

## Scoring

The scorer, `score.py`, and the statistics, `stats.py`, are built and golden-tested before any
paid call, and their code's hashes are tagged in `prereg-2` (TBD (B2)).

- **Sub-tokens.** Each ground-truth word is split at its struck/live character boundaries, so
  `~~semi-~~monthly` is the struck sub-token `semi-` and the live sub-token `monthly`.
- **Parsing an output.** Characters inside a marker on the fixed list (`~~…~~`, `<del>`, `<s>`,
  `<strike>`, `[deleted: …]`) are marked, as is any character carrying U+0334–U+0338; strike tags
  pair up by nesting, so all of an outer pair's inside is marked. Then the markers and other
  markup are removed (heading `#`s, emphasis runs of `*` or `_`, list markers, table rule rows,
  code fences, backslash escapes), other HTML tags and table pipes become word breaks, HTML
  entities are decoded, and the rest is split on whitespace into tokens. Each kept character
  carries its mark. A JSON answer (R4–R6) is flattened word by word: a `struck` verdict marks the
  first occurrence of `chars` in `text`, or the whole word where `chars` is empty or not found;
  `clean` and `unsure` count as live. The last JSON object in the output is the answer; an item
  without a text gives no token, and an answer with no item that has one fails to parse. The
  package's arms are marked from their records' character spans alone, and B-naive not at all,
  whatever their text carries.
- **Normalization,** for alignment only, through an offset map back to the original characters:
  NFKC, case-folding, typographic quotes and dashes to ASCII, U+0334–U+0338 and format characters
  (the soft hyphen U+00AD, zero-width spaces) removed, and leading and trailing punctuation and
  symbols stripped from each token. A ground-truth sub-token that normalizes to nothing (a struck
  dash, U+2014, or a semicolon) is dropped from scoring and counted.
- **Alignment.** Output tokens are aligned to ground-truth words by a global edit-distance
  alignment over normalized tokens: gaps cost 1, and a substitution costs twice the pair's
  normalized edit distance (Levenshtein distance ÷ the longer token's length). An output token
  that equals two adjacent ground-truth words joined (a hyphen split at a line end) may align to
  both, and two adjacent output tokens that equal one ground-truth word joined may align to it,
  hyphens ignored either way. Within each aligned pair, characters are aligned the same way,
  through the offset maps.
- **Outcomes.** A ground-truth sub-token is *marked* when at least half of its characters align to
  marked output characters, *absent* when fewer than half align to any output character, and
  *live* otherwise. A pair whose normalized edit distance exceeds 0.5 counts as absent plus an
  inserted token. A misread word (distance up to 0.5) is present.
- **Masked and furniture words** are removed from the ground truth before scoring, and output
  tokens aligned to them are ignored. Furniture is G0's running heads and page numbers, and G1's
  and G2's as defined under each. A masked word no one could read (G5) aligns to any one output
  token at a cost of 1.5: less than leaving both unaligned, more than any pair close enough to
  count as present.
- **Leakage** = struck sub-tokens scored live ÷ struck sub-tokens. **Over-deletion,** twice: live
  sub-tokens scored marked ÷ live sub-tokens, and live sub-tokens scored absent ÷ live sub-tokens.
- **F1,** at sub-token level: a struck sub-token scored marked is a hit; struck and scored live or
  absent is a miss; live and scored marked is a false alarm. Live sub-tokens scored absent count in
  over-deletion, not in F1.
- **Hallucinated tokens:** inserted output tokens, reported per 1,000 ground-truth tokens, with
  those holding a digit counted separately.
- **Live-text error rates:** CER and WER of the output with marked text removed, against the
  ground truth's live text.
- **Calibration** (exploratory): an R4–R6 answer's probability that a word is struck (0.5 under
  `unsure`, whatever its confidence; its `confidence` under a `struck` verdict and one minus it
  under `clean`, none for a confidence missing or outside 0 to 1 or neither a number nor a string
  holding one; a struck item's goes to its struck part alone), and P-scan's `cnn_prob`, which only
  the words its geometry proposes get. Each is the highest over the tokens aligned to the word,
  which is struck when any of it is. Per arm and set, three views: each side over every word it
  gives a probability, with that share of the scored and of the struck words; P-scan over every
  word, a word it gives none counted at 0; and the model and P-scan on the words both give one, a
  view conditional on P-scan's geometry, with the model's Brier score minus P-scan's. Reliability
  diagrams in tenths, each bin with its count and Wilson interval (a bin under 10 words is not
  read), and the expected calibration error and Brier score with cluster bootstrap intervals (none
  under six clusters), on the ladder's dev pages and, where a provider's R-best is R4–R6, on test.
- **The cascade** (exploratory): each model's outcomes on the words P-scan leaves uncertain (a
  P-scan token aligned to the word with `cnn_prob` strictly between the model meta's `p_lo` and
  `p_hi`, where the package has decided neither way), against P-scan's own on the same words; and
  the whole pages' leakage, marked over-deletion and F1 with the model answering those words and
  P-scan the rest, against P-scan's alone. From the same outputs.
- **Failures.** A page with no usable output (a refusal, an output-limit stop, an empty answer or
  one that fails to parse, a request error after three resubmissions) scores worst case: every
  struck sub-token live and every live sub-token absent. A sensitivity table repeats the results
  without such pages, dropping each from both sides of every comparison, and refusal and
  parse-failure rates are reported per arm.

## Statistics

- **Clusters:** a G0 page, a G1 document, a G2 bill, a G5 page.
- **Tests.** A leakage or over-deletion claim about sides A and B (model and package, or C1 and C2)
  with bound b, a proportion (1 point is 0.01), uses a sign-flip test on per-cluster counts. The
  statistic is the sum over clusters of ±(E_A − E_B − b·S), where S is the cluster's struck
  sub-tokens (its live ones, for over-deletion) and E_A, E_B count those each side gets wrong
  (struck scored live; live scored marked). Clusters with S = 0 are left out of n. For a bound
  other than 0 (endpoint 2) the test assumes each cluster's difference is symmetric about the
  bound, and the bootstrap interval is reported beside it. An F1 claim instead swaps the two sides'
  outputs in the flipped clusters and recomputes pooled F1, keeping every cluster. The p-value is
  the share of sign patterns at least as favourable to the claim as the observed one, ties
  included: all 2^n of them when n is 16 or fewer, otherwise 10,000 random ones from NumPy's PCG64
  seeded with `20261012`, as (1 + count) ÷ 10,001.
- **Intervals:** a paired cluster bootstrap (clusters resampled with replacement, each with all its
  pages), 10,000 replicates from PCG64 seeded with `20261017`, both sides scored on the same draw
  and each metric pooled over the draw's sub-tokens; 95% percentile intervals.
- Per-cluster results sit beside the pooled ones, and per-stratum results for G0.

## The audit

- **Items.** A disagreement between an arm's output and the ground truth, of one of four kinds: a
  leak (a struck sub-token scored live), a missed strike (one scored absent), an over-deletion (a
  live sub-token scored marked or absent), a hallucinated token. The pilot audit samples up to 20
  per pilot arm (5 per kind), up to 160 items, with seed `20261011`. The test audit samples 160
  items, with seed `20261014`, across the arms that enter a primary endpoint (the package's arms and
  each flagship's R0 C1, R0 C2, R1 C2 and R-best cells): each arm and kind gets an equal share,
  rounded by largest remainder, and a cell with too few disagreements passes its unused share to the
  other kinds of the same arm, then to the other arms, in a seeded order.
- **The page** `audit.py` writes holds, per item, the page crop with the word boxed, then three
  questions in order: (1) on the crop alone, is the word struck through: *struck* (which
  characters, if only some), *not struck*, or *can't tell*; (2) shown the ground-truth label, is it
  right; (3) shown the arm's output in one neutral rendering and the scorer's verdict, did the
  scorer read the output correctly. The arm is never shown. Labels come back as a CSV.
- **Consequences.** A *no* on question 2 is a ground-truth error and on question 3 a scorer bug;
  each is fixed at its source and every affected score recomputed. No number is overridden by
  hand.
- **Annotators:** two people who had no part in the package's development, named in the write-up
  with their consent. Each first labels 10 practice items with known answers. They split the items,
  with a random 25% (seed `20261016`) labelled by both, the G1 sample's words included, and each
  checks every *no* the other gives on questions 2 and 3. Agreement on question 1 is Cohen's κ over
  the shared items that ask it and both answered, with a bootstrap CI (seed `20261022`); below 0.7,
  the definitions are revised and the round repeated. An item is decided when every annotator it
  went to gives the same answer; the author adjudicates the rest (disagreements, blank or missing
  answers), and the pre-adjudication labels are published.
- **G1's error rate,** before any test call: 400 G1-test words drawn with seed `20261015`, 200 of
  them struck in the ground truth and 200 live words on lines carrying a strike, labelled from the
  page crop with question 1 only, without the ground truth. The error rate is reported separately
  for the struck words and for the live words on struck lines, with Wilson intervals, *can't tell*
  left out and counted: TBD (B2). After the test run, words on which at least three of the four
  flagships' R-best arms disagree with the ground truth (a leak or an over-deletion; a failed page
  disputes nothing) are labelled by both annotators the same way, the struck characters part of
  the answer. Once every one is decided, the corrections go to `data/gt/G1-corrections.jsonl` and
  apply to every arm: they change labels on the pages drawn, never the draw or the error-rate
  sample.
- **G2's span check:** 100 aligned spans, split between the annotators (see G2), each asking
  whether every word boxed as struck is struck and no live neighbour is: TBD (B2).

## Operations

- **Batches.** Each provider's batch API where the model has one; otherwise sequential requests at
  the provider's rate limits. Azure offers no batch for GPT-6, so GPT-6 is sent request by request
  at Azure's Flex tier (`service_tier: flex`, half price), on Global Standard deployments. A
  request Flex turns away waits and goes again at Flex, never at the standard tier.
- **Retries.** A request error is resubmitted up to three times, then scored as a failure; a
  rate-limit, authentication or quota error is not an attempt, and the request waits for the
  provider.
- **The test window.** Each model's test requests run within 7 days. A 10-page dev canary at R0 on
  C2, sent the way the model's test requests are, runs three times at the start of the window and
  once at its end. Two counts are tested: struck sub-tokens left live, on the pages holding a
  strike, and live sub-tokens marked, on the pages holding live text. With no drift a page's four
  runs are exchangeable, so each count's p is exact over the 4^n ways of taking one of each
  page's runs as the end run: twice the smaller share whose total over the pages is at least, or
  at most, the end run's, ties included, capped at 1. A p below 0.025 for either count is
  reported beside the model's results as drift; a model missing any of the four runs is reported
  as untested.
- **Model IDs.** Every response's reported model ID is checked against the pinned one, and a
  mismatch stops the run. For GPT-6, whose response names the deployment, the check reads Azure's
  `x-ms-served-model` header. Provider-side fallbacks to other models are off where the API offers
  them.
- **Cost:** each response's `usage` at the price list in force on the run date
  (`config/prices.toml`, each price with its date and source; Azure's for GPT-6, Vertex AI's for
  Gemini), thinking included, at batch prices where the request was batched and at Flex prices
  where Azure reports the Flex tier served it; a hosted OCR arm's at its price per page. A free
  arm's cost is its CPU-seconds per page, OCR included, at a named on-demand price per vCPU-hour,
  measured on a named, otherwise idle machine, with the operating system's power throttling off
  for the timing process and every onnxruntime session pinned to one thread.
  Each arm runs alone over its pages, the package's first, after one untimed call that builds the
  engines later calls reuse, and each timed call starts once the process is idle (waiting at most
  10 s).
- **Latency:** an interactive sample of 30 test pages of G0–G2 and G5, stratified by set and drawn
  with seed `20261019`, per model (Fable 5.1 apart) at R-best on C2, sent one at a time (GPT-6 at
  the standard tier), timed from request to last byte, retries and back-off excluded (the SDKs'
  own retries are off); a model's seconds per page come from this sample alone. The free arms are
  timed on the same pages in a second pass, run the same way at the libraries' default threads,
  which stops if an output differs from the cost pass's. Q5's seconds per page are reported for
  these arms.
- **Repeats:** three runs of a 20-page dev subset at R0 and R-best on C2 per ladder model measure
  nondeterminism.
- **Shared answers.** The repeats and the effort ablation are sent together, page by page, and
  an identical request (the same model, settings, prompt, input and repeat number) once: the
  ablation's runs at `high` are the repeats'. In both, an answer counts only while the model that
  gave it is still the one pinned, so after a re-pin both are sent again. A request's attempts in
  either count toward its resubmissions. Every other stage sends its own, the ladder's R2
  included, as R-best compares it with the rungs sent beside it.
- **The dry run** prices every stage before anything is spent. Input tokens come from Anthropic's
  exact token counting, and for the other providers from the `usage` seen on dev for the same
  route and image size. Output and thinking tokens, and xAI's document searches, are taken at the
  95th percentile seen on dev, per model and rung. The first dry run, for stage B2, prices from the
  stage B1 smoke tests, with output and thinking tokens doubled.
- **The cap** is TBD (B1), set by the author. If the dry run's total, with what is already spent,
  passes the cap, cells are dropped in this order: the R1 paraphrases on test, the Fable 5.1
  subset, the QA probe. Never dropped: a cell that enters a primary endpoint, a free arm, a
  model's R-best cells (the app's routing compares them) or the audit.
- **Deviations** go in `DEVIATIONS.md`: the date, what changed, why, and the results both ways.

## What each tag fixes

- **`prereg-1`** (end of stage B1): this file with every TBD (B1) filled: the pinned model IDs,
  the IDs their responses must report, their knowledge cutoffs and the G2 cutoff date; the G0
  generator commit, the held-back seed's sha256 and every G0-test file's sha256; the G1 dev
  documents, page list and documents' sha256s; the dev pages for the pilot, the ladder, the
  repeats (the effort ablation's too) and the canary; the G2 bill list with its PDF and XML
  sha256s; G5's page list and sha256s; the prompts' sha256s as drafted; the cap and the drop
  order.
  `plans freeze` writes the lists to `config/prereg1.json`, which is tagged with this file.
- **`prereg-2`** (end of stage B2): every TBD (B2) filled: the scorer's and the statistics' hashes,
  the per-model settings table, R-best and the image condition per provider, the prompt files'
  sha256s (paraphrases and few-shot images included), the M+P and text-only prompts, the G2
  alignment rule and its coverage, and the G1 error-rate and G2 span-check results.

No arm, free or paid, touches a test page before `prereg-2`.

# Part B: build guide

For whoever builds and runs the harness (stages B1 to B3): the rules are Part A's, and this is how
to meet them. Everything runs in the pinned environment ([README.md](README.md#setup)), which also
lists the commands and the code's layout.

## Records

JSONL throughout, one record a line, every file listed by sha256 in a manifest; what the tags fix
is in `config/prereg1.json`.

- **Ground-truth page:** `page_id` (set, document, page index), `set`, `split`, `doc`, `cluster`,
  the source file and its sha256 (G2's XML and G5's transcription too), and `words`: each with
  `text`, `bbox` (page fractions; none on G5), `struck` (character spans), `masked`,
  `furniture`, `line` and, on G0, `strata`.
- **Inputs and staleness:** each input's sha256 is in `data/inputs/manifest.jsonl`, with the
  sha256 and page of the source it was built from, and a free arm's output carries its input's
  sha256. Each source PDF is hashed again before anything is built from it or sent; an input or
  output built from another source is stale, and nothing sends or scores it. Once `plans freeze`
  has written what `prereg-1` tags (`config/prereg1.json`), a test page it doesn't list, or whose
  source PDF is not the one it froze, is refused too.
- **Response:** `run_id`, `arm`, `page_id`, `input`, `rung`, `para`, the pinned and the
  reported model IDs, `settings`, the prompt's and the input's sha256, timestamps, `batch_id`,
  `attempt`, `status` (`ok`, `refusal`, `length`, `parse_error`, `request_error`; `transient` for
  a limit that is not an attempt, `model_mismatch` for another model's answer), the raw output
  text, the raw `usage`, `cost_usd`, the harness commit, the package fingerprint (version, the ONNX
  sha256, `get_model_meta()`), and the pre-registration tags in force.
- **Score:** per arm and page, the counts behind every metric (sub-tokens by truth and outcome,
  insertions, characters for CER), so tables are sums and nothing is re-derived from text; the
  same counts on the words P-scan leaves uncertain; and, from an arm that gives them, each scored
  word's probability of being struck, or none. An answer another stage sent names it
  (`reused_from`).

Raw responses go to the Hugging Face dataset as `frontier/<run-id>/responses.jsonl`; scores and
the audit labels go beside them.

## Stage B1: build (only the smoke tests call an API)

In order; each step ends in a check.

1. **Pin the models.** Read each provider's live model list, fill `config/models.toml` and the
   tables above, and record each model's knowledge cutoff. Smoke-test each model on one dev page:
   the response reports the pinned ID (GPT-6's in `x-ms-served-model`); every setting in its row
   is accepted (`detail: original` on GPT-6 Sol, for one), and so is each ladder model's `low`
   effort; for every batched model, one batch
   holding an image request and a PDF request completes and reports the served model (Vertex's
   through a Cloud Storage bucket), and for GPT-6 the same two requests at Flex report the Flex
   tier; and xAI's document input gets an image-only PDF and GPT-6's a born-digital page, to learn
   what each passes to the model. A failure here changes the model list or a setting before
   `prereg-1`, never after.
2. **G0.** The same seed gives byte-identical files; every quota is met; P-native finds every
   E1–E4 strike on G0-dev and reports nothing in N1–N3, both apart from the declared limitations.
   A miss or a false report that no limitation declares is either a generator bug or a limitation
   to declare before `prereg-1`.
3. **G1.** Over the whole corpus, the vector detector's count and the vector-flag agreement match
   the package's confirmation check (55,171 vector detections, 99.85% confirmed); the page sample
   is reproducible from its seed; and B-naive's output aligns to at least 99% of the ground-truth
   words on every G1-dev page. Then draw the dev pages (Part A, Prompts) and the G1 error-rate
   sample.
4. **G2 and G5.** Fetch the reported bill versions after the cutoff date, XML and PDF, with a
   sha256 manifest; check the furniture rule on two bills; align; apply the 98% rule. Check: at
   least 12 bills survive, with the strict subset counted; every kept page agrees with the strikes
   drawn on it; the coverage report is saved. Fetch BRESSAY with a sha256 manifest, build G5 from
   its transcriptions and draw its pages. Check: every transcription in the test split parses, and
   at least 40 struck pages hold at least 200 struck sub-tokens.
5. **Inputs.** Identical hashes on a rerun; C2 is 200 dpi; the bands of C2-tiled cover every pixel
   row, and the last ends at the bottom edge.
6. **Free arms.** Run all four on dev. Check: on every dev page the unmarked words equal
   `clean_text` as a multiset of tokens (Part A, Arms and inputs).
7. **Scorer.** Golden tests, at least: a struck word output live (a leak), output marked, and
   absent; `~~semi-~~monthly`; `~~December~~May`; a JSON answer with a partial `chars`, and one
   whose `chars` occurs twice; U+0336; a misread struck word; a hyphen split across a line end; a
   markdown table and heading; a sub-token that normalizes to nothing; a furniture token; a masked
   word; each failure kind.
8. **Statistics.** The bootstrap reproduces by seed; the sign-flip test matches hand-worked
   examples, exact enumeration included, and the relabeling test brute-force enumeration; Holm
   and the largest-p rule match hand-worked examples.
9. **Harness.** Against the fake provider: caching (a rerun never calls an API), the model-ID
   check, resubmission, and dry-run pricing. Then a dry run of the pilot and the ladder, stage
   B2's first stages (the rest wait for R-best), priced from the smoke tests.
10. **The audit tool.** Items to an HTML page and a CSV, labels back in, κ.
11. **Tag.** Fill every TBD (B1), merge, and publish `prereg-1` (PLAN.md's steps).

## Stage B2: dev and the pilot

1. **The pilot:** 30 dev pages, the four ladder models at R2 on C2, plus the free arms. Score,
   run the pilot audit, fix what it finds, rescore.
2. **The ladder:** R0–R6 on about 20 dev pages, on C2, on each ladder model; choose R-best, run it
   on C2-tiled, and choose the image condition. Then the paraphrases, the repeats, the effort
   ablation, and R-best and the runner-up on each flagship.
3. **Labels:** the G1 error-rate sample and the G2 span check; then fix the G2 alignment rule.
4. **Stage B4's prompts:** write the M+P and text-only prompts and hash them.
5. **Freeze:** the scorer's and the statistics' hashes, the prompts, the settings, then fill every
   TBD (B2) and publish `prereg-2`.

## Stage B3: the test run

1. A dry run of every test cell against the cap; apply the drop order if needed.
2. Submit each model's cells, canary first and last, within its 7-day window. Run the free arms
   on the test pages, then the latency sample and the free arms' latency pass on its pages.
3. Collect, score and run the test audit. Fix at the source and rescore; never edit a number.
4. Report: the results table, the leakage-against-cost scatter, the failure gallery, and the
   per-stratum and per-cluster tables. Publish the responses, scores and labels.

What the author still provides (accounts, the cap, the annotators) is listed in
[README.md](README.md#before-kickoff).
