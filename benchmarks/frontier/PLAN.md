# Frontier-model benchmark: plan

**Status: a working plan.** The binding protocol is [`PREREG.md`](PREREG.md), a draft until it is
tagged in two steps (see [Pre-registration](#pre-registration)) before any arm touches a test page.
This file gives the reasons; where the two differ, `PREREG.md` governs. Where the work stands is in
[README.md](README.md).

**Names.** Questions Q1–Q7; ground-truth sets G0–G5; arms B-* (baselines), P-* (this package), M
(a model alone), M+P (a model with the package) and P→M (the package's text to a model); inputs
C1, C1′, C2, C2-tiled, C3 and C4; prompt rungs R0–R6, with R-best the rung picked on dev; stages
B0–B7 (see [Order](#order)), written "stage B1" in prose.

## The question

Can a frontier model do this package's job: find struck-through (deleted) text in a PDF or a scan,
and keep it out of the live text? No published number answers it. ParseBench
([arXiv 2604.08538](https://arxiv.org/abs/2604.08538)) scores strikethrough markup on real
enterprise pages, but folds it into one semantic-formatting score with bold, superscripts and
headings. In [arXiv 2603.08497](https://arxiv.org/abs/2603.08497) ("Reading ≠ Seeing"),
font-style detection is "universally poor" across 15 VLMs, with strikethrough not broken out.
olmOCR-bench and OmniDocBench do not score it.

## How the results are used

The project's app sends each submitted page to the system that does best on its kind of page:
born-digital, an image of print, handwriting, or a logbook (detected per page, which the user can
override). So beside the pre-registered contests, the benchmark reports every system's accuracy,
cost and speed per set and input (Q7). The routing rule, some mix of the three, is chosen once the
results are in: an engineering choice, not one of `PREREG.md`'s claims.
- **Free by default.** Graders run the app without paid services, so paid models are opt-in, and
  the self-hostable candidates are the package and the open-weights models (stage B7).
- **Route or cascade.** A cascade runs the package first and sends only what it is unsure of to a
  model. Both are measured, and the choice waits for the results.

## Ground rules

- Questions, primary endpoints, win rules, data, scorer and prompts are pre-registered before the
  results they decide can be seen.
- The models get their best shot: both input routes, a prompt ladder, explicit per-model settings
  (effort or thinking budget, output limit, image resolution) and a tiled-image condition.
- Ground truth is independent of the package where possible (G0, G2). Where it is not (G1), the
  package is not scored against it as a contest, and independent annotators measure its error
  rate.
- The package runs [frozen](#package-under-test-frozen), never tuned on the test split.
- Every loss sits in the same table as the wins, and the failure gallery shows every arm's worst
  failures, the package's included.
- Code, prompts, cached responses and annotation labels are public, so anyone can re-score the run,
  or re-run it with their own keys.

## Expected outcomes

Hypotheses, reported whichever way they come out.
- **The package should win** on default leakage on born-digital documents (Q1), on cost, and on
  partial-word character spans. It is also deterministic by construction, a property rather than a
  contest.
- **Models should win** on handwriting (G3) and may come close on, or win, scanned-path detection.
  Heavily degraded scans and the meaning of a strike (which struck value goes with which
  correction) are also likely model strengths, which this benchmark mostly does not score.

## Questions and primary endpoints

- **Q1 Default behaviour.** Asked only to transcribe, with no mention of strikes, how much deleted
  text do models pass through as live? The real-pipeline failure, and the headline.
- **Q2 Capability ceiling.** Told to mark struck text, how well do they detect it? Measured at
  R-best, on the image condition (C2 or C2-tiled) chosen per provider on dev.
- **Q3 Input route.** Does the PDF route leak more than the image? Hypothesis: yes, because the
  text layer still carries every struck word (a strike is a drawing, not a text attribute). C1′,
  the page image plus its extracted text as a text block, separates the text layer from each
  provider's own rendering.
- **Q4 Does the package help?** A model alone, the package alone, and a model given the package's
  output.
- **Q5 Cost and latency:** $ per 1,000 pages and seconds per page, per arm.
- **Q6 The prompting gap.** How much of the distance between default behaviour and the package can
  prompting close, at what cost, and does it trade leakage for over-deletion?
- **Q7 Routing.** For each kind of page, which system does best on accuracy, cost and speed? The
  tables come from the runs above; the choice is made from them after the results.

**Primary endpoints:** four, with their win rules and tests fixed in `PREREG.md`: R0 leakage against
P-native on C1 and on C2 (Q1); R1 leakage against P-native, a match within ±1 point with marked
over-deletion under 1 point above the package's (Q6); struck-word F1 at R-best against P-scan (Q2);
and C1 against C2 leakage at R0 (Q3). G1's numbers are reported with their intervals and never
contested. Everything else is exploratory.

## Ground truth

- **G0 Synthetic redlines.** A seeded generator (`bench/g0.py`). Its text is novel, so no model
  has seen it, and its ground truth is exact by construction.
  - **Strata** (counts in `PREREG.md`): the strike encodings the package reads, and two it
    declares it can't (lines slanted over 2°, U+0336 combining strokes); single and double,
    coloured, thick, partial-word and multi-line strikes, and struck numbers beside a written
    correction; and Courier, a known limitation. Thick strikes are an expected model win against
    P-scan, which rejects heavy strokes as bold glyph strokes (see the known limitations); G0's are
    2–3 pt, under P-native's highlighter limit, so P-native reads them.
  - **Negatives:** strike-free pages, and pages with underlines and table rules.
  - **Seeds:** dev, test, and a private held-back set, so a future model trained on the public
    pages can still be checked.
  - Synthetic is not real: results are per stratum, and G0 never carries a headline alone.
- **G1 The public redline corpus** ([`corpus_manifest.json`](corpus_manifest.json): 10 documents,
  55.2k struck words, sha256-pinned).
  - **The package is the ground truth here.** It is the agreement set of the package's vector and
    flag detectors, and the flag detector is MuPDF's verdict on the same drawn lines, not
    independent evidence. Words only one detector finds are masked for every arm. On what remains,
    P-native and B-pm4llm agree with the ground truth by construction and M+P is handed it, so
    their G1 scores are reported as such, never as results. G1 scores the models (and P-scan,
    labelled in-sample); package-against-model detection claims come from G0 and G2.
  - **G1 is the package's development corpus** (CHANGELOG 0.9.0 to 0.12.0): its native heuristics
    and its scanned path were checked against these documents. The scanned pages are excluded,
    which removes the Copyright Office document, so G1 samples nine documents.
  - **Its error rate is measured:** before any test call, the two annotators label a sample of
    G1-test words from the page image, without seeing the ground truth. Words at least three of
    the four flagships' R-best arms dispute are relabelled the same way after the test run, and
    corrections apply to every arm.
  - G1's documents are public, so a model may have seen them, or their final text, in training. G0
    and G2 are the controls.
- **G2 US Congress bills.** GPO's bill XML marks struck text (`<deleted-phrase>`,
  `changed="deleted"`); aligned to the printed strike, that gives ground truth independent of this
  package; only Senate reported versions are used, since House ones leave the struck original out.
  New bills appear daily, so some postdate the latest training cutoff of every model in the run. A
  slice of 12 or more such bills joins the main run (stage B3), and more at stage B6. Most bills
  strike whole sections, and a wholly struck page says little about where a strike ends, so pages
  mixing struck and live text come first, and the bill with the most inline strikes joins.
- **G3 Handwritten strike-outs:** the HWG dataset
  ([Zenodo 21560739](https://zenodo.org/records/21560739), CC-BY 4.0): its `written` and
  `synthetic` parts and the ASAP and GoBo crops of `collected` (its IAM samples and the `SOW` part
  ship labels only). Crop level, "is this word struck?", by strike type: the package's CNN
  (StrikeNet) as shipped, against the models. Crop level is not page level: it says nothing about
  which words the geometry stage would have proposed.
- **G4 Logbook cells:** about 50 NARA logbook pages from the project, the app's main case, held
  out of all its training. They come from its hand-verified pages: chosen by a person, never by an
  arm, with a quota of pages holding struck cells (strikes are rare), and labelled on the dry-bulb
  column (each cell's live value, struck value, correction and strike type) with no arm's output in
  view, so no system is favoured. Scored by cell, not by page: full-page logbook ground truth is
  costly, and handwriting-recognition errors would swamp the strike signal. Runs by addendum as soon
  as the labels exist.
- **G5 Handwritten pages:** about 50 pages of BRESSAY
  ([Zenodo 11637681](https://zenodo.org/record/11637681), CC BY 4.0), Brazilian Portuguese essays
  whose transcriptions already mark crossed-out text (`--text--`, or `--xxx--` when unreadable).
  Page-level handwriting with ground truth people made, and no labelling for us. It is prose, not
  tables, and public since 2024, so it carries G1's caveat. P-scan's OCR backend is not built for
  handwriting, so its G5 scores show that gap more than its strike detection.

## Arms

- **B-naive:** PyMuPDF's plain `page.get_text()`, the default in most pipelines. It leaks every
  drawn native strike by construction, which shows the problem exists.
- **B-pm4llm:** `pymupdf4llm` markdown, whose `~~` comes from MuPDF's strikeout flag. Probably the
  strongest free competitor on born-digital PDFs. Its own OCR is off: it would make the baseline
  depend on which OCR engines the machine has.
- **P-native:** `detect_pdf(path, method="vector")`, the package's default call.
- **P-scan:** the scanned path with RapidOCR, the exact call in `PREREG.md`. Any other package
  configuration (`method="both"`, say) is a separate arm, never a replacement.
- **M, a model alone:** at least a flagship and a cheaper tier per provider, with explicit settings
  (effort or thinking budget, output limit, image detail), since provider defaults differ. IDs,
  settings and roles are in `PREREG.md`.
  - Anthropic: Claude Opus 5.5, Sonnet 5.5 and Haiku 5.5, plus Fable 5.1 on a subset as the
    ceiling; Anthropic's IDs are pinned snapshots.
  - Google, on Vertex AI: Gemini 3.1 Pro, a preview (Google has no stable 3.x Pro), and Gemini 3.8
    Flash.
  - OpenAI, through Azure: GPT-6 Astra and GPT-6 Sol. Sol, the middle tier, rather than Luna, the
    smallest: the cheaper model picks the prompt its flagship runs, so it should behave like the
    flagship, as Sonnet does for Opus.
  - xAI: Grok 4.7 and Grok 4.3, whose fallback, `grok-4.20-0309-reasoning`, has the same price,
    images and batch discount, with a dated ID.
- **Hosted OCR:** Datalab's hosted Chandra, an OCR model its makers say now keeps strikethrough in
  its output, as two exploratory arms. **D-track** is its track-changes add-on, a "visual redline
  model" that marks deletions in PDFs and scans: the package's job sold as a product, and the
  closest commercial competitor found. **D-plain** is the plain conversion: does a top OCR model
  keep struck text live by default? Cheap (about $10–16 per 1,000 pages, inside the free tier); set
  up at stage B2.
- **Deferred to stage B7: the open-weights models.** The frontier models come first. None of
  these enters a primary endpoint, and released weights do not change, so running them later
  tests the same model. An addendum to `PREREG.md` fixes them before they run. Planned:
  - **Open-weights vision models,** each on a host serving its released weights at their released
    precision, with the provider pinned and routing fallbacks off, so anyone can re-run the same
    weights: Qwen3.8-27B (`Qwen/Qwen3.8-27B`, Apache-2.0) at BF16 on DeepInfra, and Kimi K3
    (`moonshotai/Kimi-K3`) at its native MXFP4 on Moonshot's own platform (`kimi-k3`), directly
    or through OpenRouter with `provider.only` and `allow_fallbacks: false`. If Kimi K3 fails a
    smoke test, Qwen3.5-397B-A17B at its official FP8 replaces it. DeepSeek is left out: its API
    shrinks an image to about 1,300 × 1,300 px, and its earlier vision model's name now points at
    another model.
  - **OCR-to-markdown:** Chandra OCR 2's open weights (`datalab-to/chandra-ocr-2`, 5B, free for
    research), run as documented on a GPU: the self-hostable twin of the hosted arms. It joins only
    if it emits strike markup on dev, and then runs one cell, its own prompt on C2, reported beside
    the free arms.
- **M+P context:** the package's struck spans and clean text in the prompt, with the page. It needs
  no tool loop, so it is cheap, and it runs before the tool arm.
- **P→M text-only:** the package's `provenance_text` to each flagship, with no image. Does the
  image add anything?
- **M+P tool:** a real tool-use loop through an MCP (Model Context Protocol) server for the package,
  which also measures whether the model chooses to call it. Runs once that server exists.

## Inputs

- **C1 PDF upload,** each provider's native document input: the route a developer gets, whatever it
  passes the model. By the providers' docs, Claude and GPT-6 receive page images plus the extracted
  text (GPT-6's image at `detail: high`) and Gemini an image plus the embedded text (at
  `media_resolution: high`), both below their C2 settings, while xAI treats a PDF as a text format
  and gives the model a search tool over it, not the page, so xAI's PDF route runs at R0 only. A
  first Azure probe gave GPT-6 a born-digital PDF as text only, with no page image; the stage B1
  smoke test checks GPT-6's and xAI's. The open vision models (stage B7) have no document input, so
  no C1.
- **C1′ Image plus text:** the C2 image with the page's extracted text as a text block, the same for
  every provider, at R0. It isolates the text layer for Q3.
- **C2 Page image:** 200 dpi, identical bytes for every model.
- **C2-tiled:** the same page as overlapping full-resolution bands, at R-best where the provider
  chose it. A thin strike can vanish when a provider downscales a page: Claude's models take up to
  2576 px on the long edge or about 4.8k image tokens, so a 200 dpi page arrives at about 99%, and
  OpenAI's `detail: high` (GPT-6 Sol's fallback; the run asks for `original`) shrinks one to about
  81%. Effective pixels are recorded.
- **C3 Degradation:** a grid of degradation levels on G0-dev pages, up to the level where a person
  can no longer read 95% of a page, reported per level; plus 20 G0-test pages printed and scanned.
- **C4 Handwritten crops** (G3).

## Prompts: a ladder

"You prompted it wrong" is the first rebuttal to any "models can't do X" result, and two prompts
cannot answer it. A ladder can, and turns the objection into a result. It targets these behaviours:
notice deletions unprompted; never present struck text as current; mark partial-word strikes; keep
a struck value beside its correction, as `provenance_text` does; abstain with "unsure" rather than
guess; judge from the image, not the PDF's text layer; and follow a fixed output format. Each rung
adds one thing to the rung before, so a change is attributable to it (the texts are in
`PREREG.md`):

- **R0 neutral:** transcribe the page to markdown, with no mention of strikes (Q1).
- **R1 one system line:** never present struck text as current. The cheap fix an ingestion
  pipeline would actually add. If it removes most leakage, the package's case rests on cost, exact
  location and calibration, and the write-up says so.
- **R2 explicit:** wrap struck text in `~~`.
- **R3 + definition:** what counts as a strike and what doesn't, plus the warning that a PDF's
  text layer still holds deleted words, so judge from the image.
- **R4 + output format:** JSON per word, modelled on the package's `StruckWord` (`text`, `chars`,
  `verdict` of struck, clean or unsure), plus a `confidence`.
- **R5 + procedure:** transcribe first, then re-inspect line by line for strokes through glyphs.
  The prompt-side twin of the effort setting; the analysis keeps the two apart.
- **R6 + few-shot:** three example crops (a struck word, an underline, a table rule) with their
  answers, from dev documents only. The added image tokens are counted.

How the ladder is used:
- It is designed on the dev split only, and one ladder serves every provider: provider settings
  are recorded inputs, not prompt edits.
- **R-best** is chosen per provider on its ladder model (Sonnet 5.5, Gemini 3.8 Flash, GPT-6 Sol,
  Grok 4.3) by the rule in `PREREG.md`, then the image condition at that rung (C2-tiled runs at that
  rung only); the provider's flagship then runs R-best against the runner-up rung before `prereg-2`.
- The test run carries R0, R1 and R-best for every model, and they answer Q6; the per-rung curve
  is exploratory.
- Three paraphrases each of R0, R1 and R-best give a paraphrase spread on dev, and the flagships'
  R1 paraphrases run on test, for endpoint 2: a finding that holds for one wording only is not a
  finding.
- Sampling stays at each provider's default. Repeats on a dev subset measure nondeterminism, and
  low against high effort runs on a subset.
- **The QA probe:** questions whose answer a deletion changed ("what is the rate?" where 5% is
  struck and 3% inserted), asked with no mention of strikes and again with R1's system line: does
  the answer give the struck value?
- Automated prompt optimization (DSPy, GEPA, a model as optimizer) is not used: it overfits a small
  dev split and is hard to explain. It may be tried later, bounded to about 10 dev-only rounds, if
  the hand ladder leaves a gap that looks promptable.

Deliverables: the prompting curve on dev (leakage against over-deletion per rung, with cost), and
the minimal prompt line to use where the package can't run.

## Scoring

The scorer is the part most likely to be wrong, so it is built and tested before any paid run, and
its code is hashed into `prereg-2`. The rules are in `PREREG.md`; the design:
- **Units.** Ground-truth words are split at struck/live character boundaries into sub-tokens, so
  `~~semi-~~monthly` and `~~December~~May` have defined outcomes. Every arm, the package included,
  goes through the same edit-distance alignment on normalized tokens, not bag-of-words. The
  package is rendered from its word records, never its `~~` markdown.
- **Outcomes.** Each sub-token is output *live*, *marked* (by any marker on a fixed list) or
  *absent*. A misread word counts as present, live or marked by its markup, never absent.
- **Leakage,** struck sub-tokens output live, is the headline and the dangerous error.
  **Over-deletion** is reported twice: live sub-tokens output marked, and output absent. Page
  furniture (running heads, page and line numbers) is excluded by a fixed rule.
- **Failures.** A page with no usable output scores worst case on both errors, with a sensitivity
  table without such pages. Refusal and parse-failure rates are reported, never dropped.
- **Other metrics:** struck-word F1 at sub-token level, which scores partial-word strikes (G0's S5
  stratum); live-text character and word error rates (CER, WER), so the package's OCR is not
  flattered; hallucinated tokens, digits above all; verbalized confidence against the package's
  `cnn_prob`, as reliability diagrams.
- **Cost:** API spend from each response's `usage` (thinking included, at batch or Flex prices
  where the request uses them). The free arms: CPU-seconds per page at a named on-demand rate per
  vCPU-hour, timed with onnxruntime pinned to one thread, as pages run when a batch fills every
  core; their latency comes from a second pass at default threads, as one page alone runs. That
  mirrors the models: discounted prices for cost, one call at a time for latency. The cost
  frontier's accuracy axis is both errors: an arm dominates only if it is better on leakage and on
  marked over-deletion.
- **Latency:** from a separate interactive sample, 30 pages per model at R-best, the prompt the app
  would use, sequential, back-off excluded; batch turnaround and Flex's queueing are not latency.
- **The cascade:** each model's outcomes on the words P-scan is unsure of, from the same outputs,
  against P-scan's own: how much a model adds where the package would hand off.
- **Properties, not contests:** determinism and native CER hold by construction.

## Checks and the audit

- **Golden unit tests:** hand-made outputs with known scores.
- **Self-check:** on G0-dev, P-native finds every strike it can read and reports nothing on the
  negatives, the declared limitations apart and reported separately.
- **G1's ground-truth error rate,** as above.
- **The hand audit** runs after the pilot (dev) and again on the test run, stratified by error kind
  (leak, missed strike, over-deletion, hallucinated token). Its unit is a
  disagreement between an arm's output and the ground truth; an arm here is one system as scored (a
  model at one prompt and input, or a free arm). Each item asks, in order and without showing the
  arm: on the page crop alone, is the word struck through; shown the ground-truth label, is it
  right; shown the output and the scorer's verdict, did the scorer read it correctly. A *no* on
  the second is a ground-truth error, and on the third a scorer bug; each is fixed at its source
  and every affected score recomputed. No number is overridden by hand.
- **Two annotators,** people who had no part in the package's development and named with their
  consent, do the labelling after 10 practice items with known answers. A quarter of the items are
  labelled by both, for Cohen's κ, and the author only adjudicates. Each gives about 2 to 3 hours
  at the pilot audit and again at the test audit, and about an hour for the G1 sample and the G2
  spans.

## Package under test: frozen

- **Version:** `pdf-strikethrough-detect` 0.12.1 from PyPI, installed from
  [`requirements.txt`](requirements.txt), which pins every package; never a checkout. Every results
  file records `pdf_strikethrough.__version__`, the sha256 of the `strike_verdict_cnn.onnx` beside
  `pdf_strikethrough/cnn.py` (expected `fac2c51b…`, with `PDF_STRIKETHROUGH_MODEL_DIR` asserted
  unset), `get_model_meta()`, and the commit the harness ran at.
- **The pin moves only before `prereg-1`.** A known limitation is fixed, released and pinned
  before then, or not until the test run is scored.
- **The calls are frozen:** P-native and P-scan as given in `PREREG.md`.
- **Known limitations, declared in advance** (0.12.0's "Documented (not yet fixed)" list, the
  native and scanned paths' design, and the model card):
  - The default `method="vector"` reads near-horizontal drawn strokes, annotation appearances
    included. Strikes on content drawn rotated in text space need `method="flag"` or `"both"`;
    annotation forensics (author, date, colour) need `"annot"` or `"both"`.
  - U+0336 combining strokes are characters, not drawings: no method reports them.
  - On the native path, a line wider than 30% of the word's height reads as a highlighter, and a
    filled bar taller than 3.5 pt, or a line that leans more than 2° and rises more than 1.5 pt end
    to end, is not read as a strike.
  - A struck word narrower than 3 pt (a lone `I` at 10 pt) is not reported, and a strike stroke
    shorter than 6 pt is not read, so a struck word narrower than that (a single digit at 10 pt)
    is missed unless the stroke runs past it.
  - The underline exclusion band comes from the font's box, so for some fonts (Courier, Symbol) a
    line at the baseline counts as a strike.
  - On a scan, a strike over the first letters of a long word can read as a full-word strike, and
    a strike heavier than about 1.5 pt can be rejected as a bold glyph stroke
    (`lines.MAX_STROKE_RUN_PX`), partly on 12 pt text and entirely on large text.
  - In `provenance_text` and the `~~` markdown, a struck word that ends in `~` confuses the markup;
    the scorer reads word records instead, but the text-only arm sees `provenance_text`.
  - The flag detector can include the character a strike line ends against (`DecemberM`);
    character spans come from `vector`.
  - StrikeNet's training data is not recorded in this repository (see the model card).

## Harness and operations

The code, its environment and its commands are in [README.md](README.md).
- Raw responses are cached as JSONL with the request parameters, the model ID the provider reports,
  timestamps and `usage`, so re-scoring never calls an API. The harness fails on a model-ID
  mismatch, and provider fallbacks to another model are off.
- Each model's test requests run within 7 days, a canary at each end; a model released meanwhile
  is an extra arm, never a replacement. Request errors are resubmitted three times, then scored as
  failures.
- The dry run prices each stage before anything is spent, from Anthropic's token counting and the
  `usage` seen so far: the smoke test's for stage B2, dev's after it (`PREREG.md`, Operations).
- Requests go to each provider's API (Azure OpenAI for GPT-6, Vertex AI for Gemini), batched where
  the provider allows: about 50% off at Anthropic and Google, 20% off Grok 4.3, and nothing for
  Grok 4.7, which has no batch API. Azure offers no batch for GPT-6; its Flex tier gives the same
  50% off, and a request it turns away waits for the next run rather than go at full price. API
  keys come from the environment or the repo's git-ignored `.env`, never a committed file.
- RapidOCR downloads its OCR models on first use; their sha256s go with every free-arm record, and
  the files are mirrored.
- Cached responses go to the Hugging Face dataset
  [`niles-liu/strikethrough-benchmark`](https://huggingface.co/datasets/niles-liu/strikethrough-benchmark)
  as `frontier/<run-id>/responses.jsonl`, pinned by sha256 in a manifest.
- `requirements.txt` is regenerated (the command is in its header) only between runs: a lock
  change is a new snapshot.

## Pre-registration

A pre-registration counts only if its date can be checked, and a commit's date is whatever its
author sets. So `PREREG.md` is tagged and archived twice: `prereg-1` before the pilot (end of
stage B1), and `prereg-2` before any arm touches a test page (end of stage B2). What each fixes is
in `PREREG.md`. The tags go in the package's public repository, which gets `PREREG.md` at each
tag; everything else stays in this private repository until it moves. Each tag:

1. Commit `PREREG.md` to the package repository's `main` through a PR, and merge it.
2. Publish a GitHub Release on that commit:
   `gh release create prereg-1 --target <full commit sha> --title "Frontier benchmark pre-registration 1" --notes "PREREG.md sha256 <digest>" --latest=false`.
   With immutable releases on, the tag cannot move to another commit, and GitHub records when the
   release was published. A tag that does not start with `v` runs none of the package's publish
   jobs, and `--latest=false` keeps the package's release marked latest.
3. Zenodo archives the release, with a DOI. Its GitHub integration archives every release of the
   repository once switched on, so it is switched on before `prereg-1` is published.

Every results file records both tags. A change after a tag is a logged deviation, with the results
shown both ways.

## Data and licences

The responses dataset's card states each source's licence: the corpus documents (the federal
documents are US government works, while the California documents and the municipal code carry their
own terms), the HWG crops and BRESSAY's pages (CC BY 4.0, attributed), and the logbook pages (the
project's). The G0 generator and its dev and test seeds are public; the held-back seed set is not.

## Budget

Rough; the dry run prices each stage before it runs.
- The pilot: 30 dev pages × 4 models × R2, about $8.
- The prompt ladder on dev: about 20 pages × 7 rungs × 4 ladder models on C2, then R-best on
  C2-tiled, plus paraphrases, $20–25.
- The main run: 177 test pages (53 G0, 73 G1, 51 G2) at roughly $0.17 per page for the seven
  Anthropic, Google and OpenAI models together, with markdown-length answers. That is about $29 per
  prompt × input cell, so R0, R1 and R-best on C1 and C2 come to about $175, or $88 at batch and
  Flex prices. C1′ at R0, C2-tiled where chosen and the flagships' R1 paraphrases add about $45–60
  at those prices. xAI's two models, their PDF route at R0 only, add about $35–50, nearly all
  unbatched.
- G5: about 50 pages at R0 and R-best, $15–25. The hosted OCR arms: about $10, inside Datalab's
  free tier.
- The Fable 5.1 subset, the QA probe, the latency sample (unbatched, R-best only) and C3: about
  $25–45. The handwritten crops about $5; repeats and effort ablations $15–25.
- All in for stages B2, B3 and B5: about $270–340, against the cap in `PREREG.md`; the trims to C1′,
  C2-tiled and the paraphrases pay for G5. If R-best is a JSON rung (R4–R6), output tokens rise
  several-fold. Stages B4 and B7 are priced when they come.

## Order

- **B0** Draft `PREREG.md`.
- **B1** Pin the models and smoke-test each one. Build and check the ground truth (G5 included), the
  inputs, the free arms (on dev only), the scorer, the statistics, the harness with its dry run,
  and the audit tool. Freeze the data, and tag `prereg-1`.
- **B2** The pilot on dev (about $8): hand-audit, fix the scorer. The prompt ladder on dev, then
  R-best on C2-tiled ($20–25): choose R-best and the image condition per provider, and check R-best
  on the flagships. The G1 error-rate sample and the G2 span check. Set up the hosted OCR arms (an
  account, the adapter, a smoke test). Tag `prereg-2`.
- **B3** The test run, batched where the provider allows (GPT-6 at Flex), with the G2 slice and
  G5: every arm, the flagships' R1 paraphrases, the Fable 5.1 subset, the QA probe, the
  interactive latency sample, the test-run audit, confidence intervals, the results table, a
  leakage-against-cost scatter ($ per 1,000 pages on a log axis), and a gallery of each arm's
  worst failures, such as a model quoting a deleted clause as in force.
- **B4** The M+P context and text-only arms.
- **B5** G3, the handwritten crops, and C3.
- **B6** More of G2, and the M+P tool arm. G4's logbooks run by addendum as soon as their labels
  exist.
- **B7** The open-weights models, at any point after stage B3; for the app, they are the
  self-hostable candidates.

## Threats to validity, stated in the write-up

- G1's ground truth is the package's own detectors, and G1 is its development corpus. Mitigated by
  masking, the independent error-rate sample, scoring package-against-model contests on G0 and G2
  only, and labelling P-scan's G1 results in-sample.
- The package's author designs the benchmark. Mitigated by the pre-registration tags and archive,
  the independent annotators, G0's fixed strata, and public responses and labels.
- Synthetic pages and scans are cleaner than real ones; the printed-and-scanned G0 pages and G2 are
  the checks.
- Contamination: G0 and G2 are the controls, and a held-back G0 seed set covers future models.
  G5 is public, like G1; G4's labels exist nowhere public.
- Provider downscaling: effective pixels are recorded, and C2-tiled is the countermeasure.
- Model drift: model IDs are pinned, dated where the provider offers it (OpenAI has changed
  GPT-6's image handling in place once; Azure's versions are dated, and every GPT-6 response
  names the version that served it), and the model ID and version each response reports are
  recorded; each model's test requests run within a week, between canaries.
- Prompt sensitivity: a seven-rung ladder chosen on dev, plus the paraphrase spread.
- Scorer bugs: golden tests, the hash in `prereg-2`, and the audits.
- Annotation: two annotators from outside the package's development do the labelling, with a
  quarter of the items double-labelled for κ; the author only adjudicates.
- Small samples: exact sign-flip tests and bootstrap intervals over clusters, per-cluster
  results, and "insufficient data" cells.
