# Frontier benchmark

Can frontier models find struck-through text as well as `pdf-strikethrough-detect`, and at what
cost? With G4, the logbook cells, it is also the SOW's prompted-VLM baseline, and its per-type
tables (accuracy, cost, speed) are what the app's routing default is chosen from. The reasons are
in [PLAN.md](PLAN.md) and the binding rules in [PREREG.md](PREREG.md); this page has where the
work stands, what is left before kickoff, and how to run it. PLAN.md and PREREG.md go public at
`prereg-1`, so course, milestone and SOW wording stays here and in ROADMAP.

## Where it stands, as of 2026-10-16

Stage B1, the build, is done; the smoke tests ran on 10/16 ($6.07), all but xAI's.

| Material | Status |
|---|---|
| **Models** | Pinned in `config/models.toml` with their stated cutoffs and C1 routes; the latest cutoff is June 2026 (Claude), so G2's is 2026-06-30. The smoke tests confirmed every model's ID but Grok 4.3's, `ultra_high`, Sol's `detail: original`, `low` effort and Flex (images and PDFs). They also found that Vertex runs batches only in the `us` multi-region for this project, that Gemini 3.8 Flash reads a PDF as its page image alone, and that Azure bills GPT-6's cache writes at 1.25 times the input price. |
| **G0** synthetic redlines | 21 dev and 53 test pages; every quota met, byte-identical on a rebuild; P-native finds every E1–E4 strike on G0-dev, the declared limitations apart. |
| **G1** public redline corpus | 2 dev documents (477 pages) and 7 test documents (73 pages), furniture found per document; the confirmation check reproduces (55,171, 99.85%); the error-rate sample is drawn, for the annotators to label alongside the test run. |
| **G2** US Congress bills | 45 test bills (6 strict), one struck page each, plus the strict bills' strike-free pages: 51 pages. G2-dev: 3 more bills, 6 pages. Coverage 98–100% on every kept page, and all 45,104 letters and digits agree with the strikes GPO drew; the 100-span check is the author's, at stage B2. |
| **G5** BRESSAY | All 133 struck test pages and 10 strike-free, 143; R0 runs on a 50-page core (40 struck pages holding 239 struck sub-tokens, and the 10). Every transcription parses; the archive is pinned by Zenodo's md5 and its sha256. |
| **G4** logbooks | Outline in PREREG (cell crops, about 10 dev and 50 test pages), paid from the $80 reserve, target MS3 (Thu 11/12); waits on the collection and its labels. |
| **Hosted OCR** | Datalab's D-track and D-plain: deferred to stage B7, after the frontier models. |
| **Inputs** | C1, C1′, C2 and C2-tiled for all 681 pages of G0–G2, and C2 and C2-tiled for G5's 143, identical on a rebuild and tied to their sources' sha256; C3 waits for an addendum. |
| **Free arms** | Run on all 504 dev pages with power throttling off: every page passes the `clean_text` check. P-scan takes about 11.3 CPU-seconds a page on one thread (a mean over the 504; about 6.8 s of wall time at default threads, over an earlier 30-page pilot list), the other arms a third of a second or less. The pilot's 34 pages, scored offline: [results/dev-free-arms/](results/dev-free-arms/). |
| **Prompts** | R0–R6 drafted with three paraphrases each (the JSON rungs offer `struck` and `clean` only); R6's examples from `G0.dev-002.p0`, which no dev list draws; the dev lists drawn (34, 24, 20 and 10 pages). |
| **Code** | Every module in [Layout](#layout), with 360 tests, lint- and format-clean. |

## Before kickoff

Kickoff starts the paid steps: the smoke tests, the `prereg-1` tag, then the stage B2 pilot. Open
items only: delete each one when it is done. Commit before the smoke tests: every response records
the commit it ran at, marked dirty when anything under this folder is uncommitted.

At kickoff, in order:

1. **The rest of the smoke tests.** The xAI team was out of prepaid credit and had zero data
   retention on; both were fixed on 10/16.
   - **Re-send what is pending,** with `harness submit smoke` and `smoke-batch`, then
     `collect smoke-batch`:
     - the Groks;
     - Gemini's two batches, whose `bench_line` labels Vertex refused while they looked like
       numbers;
     - GPT-6's image-only PDF (`C1-scan`), which settles its `c1_route`.
   - **Settle the open checks:** pin Grok 4.3's `expect`, and clear the `# B1 smoke test checks:`
     notes in `xai.py` and `harness.searches`.
2. **The stage B1–B2 cap:** `harness dry-run b2 --smoke` prices stage B2 from the smoke tests,
   every choice not yet made at its costliest; set `cap_b2_usd` from it. It overstates: PLAN's
   token model puts stages B1–B2 at about $30–115. If the smoke tests think nearer 4k tokens a
   request than 1.5k, raise `reserve_usd` to about $150, and the $80 in PREREG, PLAN and the G4
   row above.
3. **`prereg-1`:** settle who labels the test audit and G1's error-rate sample, which PREREG
   fixes (two annotators as written, the author, or an addendum after the run); fill every
   `TBD (B1)` in PREREG.md (the cap, GPT-6's route, the G2 cutoff once the IDs are pinned, the
   lists by reference to `config/prereg1.json`) and commit; then `plans freeze`, which refuses a
   dirty tree, a `TBD (B1)` left, an `expect` no smoke answer reported, a held-back seed that
   doesn't match, a cap that isn't a number or a drop order other than PREREG's; then commit
   `config/prereg1.json` and tag that commit `prereg-1` here (the harness refuses a tag on a
   commit without it, and stage B2 without the tag). Release PREREG.md, PLAN.md,
   `corpus_manifest.json` and `config/prereg1.json` in the package's public repo, links to this
   README as plain text, and upload them to Zenodo (PLAN.md, Pre-registration). Then the pilot.

Needed later, with lead time: the annotators, if PREREG keeps them, named with their consent by
the start of stage B3 (they label the G1 sample alongside the test run, then the test audit); and
G4's logbook pages, set aside before any of the project's training once the team picks the
collection (ROADMAP, decision 4), labelled in time for MS3.

## Layout

| Path | What it holds |
|---|---|
| `PLAN.md`, `PREREG.md` | The reasons, and the binding rules; `DEVIATIONS.md` appears with the first deviation. |
| `requirements.in`, `requirements.txt` | The pinned environment, built into `.venv/`. |
| `corpus_manifest.json` | The corpus's 10 documents (G1 uses nine), each with its source URL and sha256; byte-identical to the package repo's `benchmarks/manifest.json`. |
| `config/` | Models (IDs, settings, stated cutoffs, C1 routes), prices, seeds, the budget, R-best choices, the dev pages, and what the tags fix (`prereg1.json`, `prereg2.json`). |
| `prompts/` | The prompt ladder with its paraphrases, the QA and stage B4 prompts, R6's worked examples. |
| `bench/` | The code: `fetch` and `corpus` (downloads), `g0`, `g1`, `g2`, `g5` (ground truth and checks), `render` (inputs), `arms` (the free arms), `prompts` and `plans` (requests), `providers/` (one adapter each, and a fake), `harness`, `score`, `stats`, `audit`, `report`, and `common`. |
| `tests/` | Golden tests: the scorer, the statistics, the ground truth, the free arms, the providers, the prompts, the plans, the harness, the report, the audit and the shared guards. |
| `results/` | Results kept in git: `dev-free-arms/`, the package zero-shot on the pilot's dev pages. |
| `data/`, `runs/` | Downloads, ground truth, inputs and responses: git-ignored, pinned by sha256. |

## Setup

From the repo root:

```bash
uv venv benchmarks/frontier/.venv --python 3.14
uv pip sync --python benchmarks/frontier/.venv benchmarks/frontier/requirements.txt
```

Everything else runs from `benchmarks/frontier/` with that environment's Python, as
`python -m bench <command>` (`-h` at any level lists the options). Paid calls need the keys in the
repo's `.env` (see `.env.example`).

## Commands

Stage B1, in order; each step ends in a check that exits non-zero on failure, and nothing calls a
model:

```bash
python -m bench fetch corpus            # the corpus's 10 PDFs into data/corpus/
python -m bench fetch bills             # once: Senate reported bills since 2026-07-01 (a rerun
                                        # fetches newer ones, and can change G2's bills)
python -m bench fetch bressay           # BRESSAY's archive (1.5 GB) and its test pages
python -m bench g0 build                # G0-dev and G0-test, with the QA items
python -m bench g0 check                # step 2: byte-identical, quotas met, P-native on G0-dev
python -m bench g1 build && python -m bench g1 check     # step 3
python -m bench g2 build && python -m bench g2 check     # step 4: G2-test and G2-dev
python -m bench g5 build && python -m bench g5 check     # step 4, G5 (seed 20261023)
python -m bench plans draw              # the dev pages (seed 20261013), G2-dev's among them
python -m bench render build && python -m bench render check   # step 5
python -m bench arms run --set G0 G1 G2 --split dev   # step 6: the free arms on every dev page
                                        # (hours of CPU)
python -m bench prompts fewshot         # R6's worked examples, from G0.dev-002.p0
python -m pytest tests                  # steps 7–10: every golden test
python -m bench g0 heldback             # done once: the private held-back seed (never redrawn)
```

Then the paid stages, each priced first (the smoke tests apart): `submit` refuses a stage whose
price, with what is spent and in flight, passes the cap in force. Every submitted stage is
collected (`harness collect`, for batches) and scored (`harness score <stage>`) before a report
reads it:

```bash
python -m bench harness submit smoke    # step 1: one dev page per model, sequential
python -m bench harness submit smoke-batch   # a batch per batched model, and GPT-6 at Flex; then
                                             # `harness collect smoke-batch` once it is done
python -m bench harness dry-run b2 --smoke   # stage B2 from the smoke tests: set cap_b2_usd
python -m bench plans freeze            # config/prereg1.json, what prereg-1 tags (commit first);
                                        # commit it, then tag that commit prereg-1 and release
                                        # (PLAN.md, Pre-registration): stage B2 waits for the tag
python -m bench harness submit pilot    # batched where the model allows, GPT-6 at Flex
python -m bench harness score pilot && python -m bench audit build pilot   # the author's page
python -m bench audit ingest runs/pilot/audit A.csv   # the author's labels back
python -m bench harness submit ladder   # R0–R6 on C2; score it, then:
python -m bench report rbest ladder     # R-best and the runner-up, for config/choices.toml
python -m bench harness submit ladder-tiled   # R-best on C2-tiled; score it, and `report rbest`
                                              # again gives the image condition
python -m bench harness submit paraphrases    # likewise flagship-check, and repeats with
                                              # ablation (either sends both)
python -m bench report flagship-check   # each flagship's rung: `flagship` in config/choices.toml
python -m bench report ablation         # low effort against the repeats' runs at high
python -m bench audit notations ladder paraphrases repeats   # struck words left live at R0, R1
python -m bench audit g2                # the author's span check; `audit ingest` its labels
python -m bench prompts hash            # every assembled prompt's sha256
python -m bench harness dry-run b3      # the test run, priced from local files: set cap_b3_usd,
                                        # no lower than the cells never dropped (run it again
                                        # with `dropped` set to the whole drop order to see them),
                                        # and lift any account limit below its models' lines plus
                                        # their reserve share (monthly: plus that month's spend)
python -m bench plans freeze --stage 2  # config/prereg2.json, what prereg-2 tags (commit first);
                                        # commit it, then tag that commit prereg-2 and release:
                                        # stage B3 and the test pages wait for the tag
python -m bench audit g1                # the G1 sample's pages, for the annotators
python -m bench harness submit canary-1 # stage B3, after prereg-2: canary-1 to -3 open each
                                        # model's window, canary-4 closes it
python -m bench arms run --stage test   # the free arms' cost pass
python -m bench harness submit test     # likewise fable, qa and latency
python -m bench arms run --stage latency --latency   # the free arms' latency pass, a new process
python -m bench report endpoints test   # each claim, with and without failed pages
python -m bench report tables test      # every metric per arm, set and cluster, $ per 1,000
                                        # pages, the calibration and the cascade
python -m bench report tables latency   # Q5's seconds per page
python -m bench report canary           # drift between each model's canary runs, and its window
python -m bench audit build test        # the test audit; `audit ingest` its labels
python -m bench audit relabel           # G1 words three flagships dispute
python -m bench audit ingest runs/test/g1-relabel A.csv B.csv   # writes G1's corrections
python -m bench g1 build && python -m bench harness score test  # apply them, rescore every arm;
                                        # score fable and latency again, then the reports
```

- **Reruns and limits.** `harness status <stage>` shows what is final, pending or in a batch, and a
  rerun calls nothing for a request that already has a final answer; the repeats and the effort
  ablation are sent together and share answers to identical requests, and one lock. A rate limit or
  a spend limit leaves requests pending rather than failing them; five request or account errors in
  a row (an account error is a key, a quota or a spend limit) stop sending to that model, while a
  capacity limit waits longer and never stops it; a response reporting a model other than the pinned
  one stops the stage until it is resolved. A model sent request by request stops once the cap
  leaves no room for its next request (`CapReached`); only the models after it in the same
  `submit` keep their price, so send a stage whole, and one stage at a time. Past the cap at
  stage B3, add drop_order's next item to `dropped` in `config/budget.toml`.
- **GPT-6 at Flex.** GPT-6's requests go at Azure's Flex tier, sent like sequential requests
  (`--workers`). Flex turns requests away when busy; they stay pending for the next `submit`, so
  run GPT-6 first in stage B3 (a whole `harness submit test` sends every batch first, then GPT-6
  ahead of Grok 4.7), and off-peak (nights, weekends). Once five days of a model's window
  have passed, `harness submit test --standard-tier` sends what is left at the standard tier,
  billed as served (and priced so against the cap).
- **A version change mid-run.** After a re-pin, `score` refuses a stage holding answers from two
  versions of a model: `harness submit test --resend-versions` sends the earlier version's test
  requests again, within the cap, or `harness score test --split-versions` reports each version
  apart, outside the tested families. Canaries are never sent again.
- **Staleness.** A source PDF that no longer matches its ground truth is refused until the ground
  truth is rebuilt, and inputs built before that rebuild until `render build` runs again; a free
  arm's output made from an earlier input, or under another `requirements.txt`, is rerun. Once
  `plans freeze` has run, a test page that differs from what it froze is refused, and once
  `plans freeze --stage 2` has, so is one whose ground truth differs.
- **Timing.** The free arms' cost is CPU-seconds per page at the vCPU-hour price in
  `config/prices.toml`. `arms run` is the cost pass, with onnxruntime pinned to one thread;
  `--latency` re-times the same calls at default threads and stops if an output differs. Run both
  on the machine named in `config/prices.toml`, overnight with nothing else running. Each pass,
  like the models' latency sample (`harness submit latency`), turns Windows' power throttling off
  for its own process: launched with no window, a throttled pass took ten times the CPU-seconds.
