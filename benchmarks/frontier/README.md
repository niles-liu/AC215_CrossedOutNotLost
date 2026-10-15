# Frontier benchmark

Can frontier models find struck-through text as well as `pdf-strikethrough-detect`, and at what
cost? It is also the SOW's prompted-VLM baseline, and its per-type tables (accuracy, cost, speed)
are what the app's routing is chosen from. The reasons are in [PLAN.md](PLAN.md) and the binding
rules in [PREREG.md](PREREG.md); this page has where the work stands, what is left before kickoff,
and how to run it.

## Where it stands, as of 2026-10-15

Stage B1, the build. No paid call has been made.

| Material | Status |
|---|---|
| **Models** | Pinned in `config/models.toml` with their stated cutoffs; the latest is June 2026 (Claude), so G2's cutoff is 2026-06-30. |
| **G0** synthetic redlines | 21 dev and 53 test pages; every quota met, byte-identical on a rebuild; P-native finds every E1–E4 strike on G0-dev, the declared limitations apart. |
| **G1** public redline corpus | 2 dev documents (477 pages) and 7 test documents (73 pages), furniture found per document; the confirmation check reproduces (55,171, 99.85%); the error-rate sample is drawn, for labelling at stage B2. |
| **G2** US Congress bills | 13 bills (6 strict), 51 pages: per bill, pages mixing struck and live text first, plus the bill with the most inline strikes; coverage 98–100% on every kept page, and all 45,270 letters and digits agree with the strikes GPO drew; the 100-span check comes at stage B2. |
| **G5** BRESSAY | 50 test pages drawn from BRESSAY's test split: 40 struck (239 struck sub-tokens) and 10 strike-free; every transcription parses, and the archive is pinned by Zenodo's md5 and its sha256. |
| **G4** logbooks | Planned: about 50 held-out pages, by addendum once labelled. |
| **Hosted OCR** | Planned: Datalab's D-track and D-plain, set up at stage B2. |
| **Inputs** | C1, C1′, C2 and C2-tiled for all 675 pages of G0–G2, and C2 and C2-tiled for G5's 50, identical on a rebuild and tied to their sources' sha256; C3 comes at stage B5. |
| **Free arms** | Run on all 498 dev pages with power throttling off: every page passes the `clean_text` check, and pages run twice give identical outputs. P-scan takes about 10.5 CPU-seconds a page on one thread (6.4 s at default threads, on the pilot's 30 pages), the other arms under a quarter of a second. |
| **Prompts** | R0–R6 drafted with three paraphrases each, R6's examples from G0-dev; tuned on dev until `prereg-2`. |
| **Code** | Every module in [Layout](#layout), with 224 tests. |

## Before kickoff

Kickoff starts the paid steps: the smoke tests, the `prereg-1` tag, then the stage B2 pilot. Open
items only: delete each one when it is done. The build work is done.

The author:

1. **`.env`:** `AZURE_OPENAI_DEPLOYMENT_SOL` (GPT-6 Sol's deployment) and
   `BENCH_GCS_BUCKET=strikethrough-benchmark-batches`.
2. **Azure, ideally:** the account's owner confirms the GPT-6 deployments are Global Standard,
   which Flex needs (the smoke test shows it otherwise), and turns version upgrades off until the
   run ends.
3. **Zenodo's GitHub integration** on the package's public repo, where the tags go.
4. **Approve or change:** the vCPU-hour rate in `config/prices.toml` (GCP's n2-standard-2 per
   vCPU); G5's two build choices in PREREG (G5): C2 widened to 1,700 px, and the draw's floor of
   40 struck pages; and two rules the review pass added: R-best's fallback when no rung stays
   within the limits (PREREG, Prompts), and G1's partial-word strike counted on scored characters
   (PREREG, G1), which redrew G1-test.

At kickoff, in order:

5. **Lock the money:** the cap in `config/budget.toml` (drafted there) and a spend limit on every
   provider account (Anthropic's shows only in its Console). Google bills Gemini 3.8 Flash at
   twice the rate in `config/prices.toml` and credits half back.
6. **The smoke tests,** on the author's go: `harness submit smoke` and `smoke-batch`. Then pin each
   `expect` (GPT-6's are pre-filled from Azure's list: a mismatch stops the smoke stage until
   re-pinned), settle what PREREG leaves to them (Gemini's `ultra_high` in a batch, Sol's
   `detail: original`, Grok 4.3's batch and PDF input, GPT-6's C1, Flex), and clear every
   `# B1 smoke test checks:` note, `harness.searches`'s included.
7. **`prereg-1`:** every TBD (B1) filled and `plans freeze` (it refuses while one is left), then a
   dry run of the pilot and the ladder against the cap; then `PREREG.md` and the frozen lists
   released in the package's public repo, and the tag mirrored here (PLAN.md, Pre-registration).
   Then the pilot.

Needed later, with lead time: two annotators, named with their consent, by the pilot audit; a
Datalab account (`DATALAB_API_KEY`) by stage B2; and G4's logbook pages, set aside before any of
the project's training once the team picks the collection (ROADMAP, decision 4).

## Layout

| Path | What it holds |
|---|---|
| `PLAN.md`, `PREREG.md` | The reasons, and the binding rules; `DEVIATIONS.md` appears with the first deviation. |
| `requirements.in`, `requirements.txt` | The pinned environment, built into `.venv/`. |
| `corpus_manifest.json` | The corpus's 10 documents (G1 uses nine), each with its source URL and sha256; byte-identical to the package repo's `benchmarks/manifest.json`. |
| `config/` | Models (IDs, settings, stated cutoffs), prices, seeds, the budget, R-best choices, the dev pages, and `prereg1.json`. |
| `prompts/` | The prompt ladder with its paraphrases, the QA and stage B4 prompts, R6's worked examples. |
| `bench/` | The code: `fetch` and `corpus` (downloads), `g0`, `g1`, `g2`, `g5` (ground truth and checks), `render` (inputs), `arms` (the free arms), `prompts` and `plans` (requests), `providers/` (one adapter each, and a fake), `harness`, `score`, `stats`, `audit`, `report`, and `common`. |
| `tests/` | Golden tests: the scorer, the statistics, the ground truth, the free arms, the providers, the plans, the harness, the report, the audit and the shared guards. |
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
python -m bench g2 build && python -m bench g2 check     # step 4
python -m bench g5 build && python -m bench g5 check     # step 4, G5 (seed 20261023)
python -m bench render build && python -m bench render check   # step 5
python -m bench plans draw              # the dev pages (seed 20261013)
python -m bench arms run               # step 6: the free arms on every dev page (hours of CPU)
python -m bench prompts fewshot         # R6's worked examples, from G0-dev
python -m pytest tests                  # steps 7–10: every golden test
python -m bench g0 heldback             # done once: the private held-back seed (never redrawn)
```

Then the paid stages, each priced by a dry run first (the smoke tests apart). Every submitted
stage is collected (`harness collect`, for batches) and scored (`harness score <stage>`) before a
report reads it:

```bash
python -m bench harness submit smoke    # step 1: one dev page per model, sequential
python -m bench harness submit smoke-batch   # a batch per batched model, and GPT-6 at Flex; then
                                             # `harness collect smoke-batch` once it is done
python -m bench plans freeze            # config/prereg1.json, what prereg-1 tags, once the
                                        # smoke tests have settled the models
python -m bench harness dry-run pilot ladder --smoke   # stage B2, priced from the smoke test
python -m bench harness submit pilot    # batched where the model allows, GPT-6 at Flex
python -m bench harness score pilot && python -m bench audit build pilot
python -m bench audit ingest runs/pilot/audit A.csv B.csv   # the labels back: κ and the noes
python -m bench harness submit ladder   # R0–R6 on C2; score it, then:
python -m bench report rbest ladder     # R-best and the runner-up, for config/choices.toml
python -m bench harness submit ladder-tiled   # R-best on C2-tiled; score it, and `report rbest`
                                              # again gives the image condition
python -m bench harness submit paraphrases    # likewise flagship-check, repeats, ablation
python -m bench report flagship-check   # each flagship's R-best against its runner-up
python -m bench audit g1 && python -m bench audit g2   # the G1 sample's and G2 spans' pages;
                                        # `audit ingest` each folder's labels
python -m bench prompts hash            # prereg-2: every assembled prompt's sha256
python -m bench harness submit canary-1 # stage B3, after prereg-2: canary-1 to -3 open each
                                        # model's window, canary-4 closes it
python -m bench arms run --stage test   # the free arms' cost pass
python -m bench harness submit test     # likewise fable, qa and latency
python -m bench arms run --stage latency --latency   # the free arms' latency pass, a new process
python -m bench report endpoints test   # --without-failures for the sensitivity analysis
python -m bench report tables test      # every metric per arm, set and cluster, $ per 1,000 pages
python -m bench report tables latency   # Q5's seconds per page
python -m bench report canary           # drift between each model's canary runs
python -m bench audit build test        # the test audit; `audit ingest` its labels
python -m bench audit relabel           # G1 words three flagships dispute
python -m bench audit ingest runs/test/g1-relabel A.csv B.csv   # writes G1's corrections
python -m bench g1 build && python -m bench harness score test  # apply them, rescore every arm;
                                        # score fable and latency again, then the reports
```

- **Reruns and limits.** `harness status <stage>` shows what is final, pending or in a batch, and
  a rerun calls nothing for a request that already has a final answer. A rate limit or a spend
  limit leaves requests pending rather than failing them; five request errors or rate limits in a
  row stop sending to that model; a response reporting a model other than the pinned one stops the
  stage until it is resolved. A dry run over the cap, with what is spent, fails: drop cells in
  `config/budget.toml`.
- **GPT-6 at Flex.** GPT-6's requests go at Azure's Flex tier, sent like sequential requests
  (`--workers`). Flex turns requests away when busy; they stay pending for the next `submit`, so
  run GPT-6 off-peak (nights, weekends).
- **Staleness.** A source PDF that no longer matches its ground truth is refused until the ground
  truth is rebuilt, and inputs built before that rebuild until `render build` runs again; a free
  arm's output made from an earlier input, or under another `requirements.txt`, is rerun. Once
  `plans freeze` has run, a test page that differs from what it froze is refused.
- **Timing.** The free arms' cost is CPU-seconds per page at the vCPU-hour price in
  `config/prices.toml`. `arms run` is the cost pass, with onnxruntime pinned to one thread;
  `--latency` re-times the same calls at default threads and stops if an output differs. Run both
  on the machine named in `config/prices.toml`, overnight with nothing else running. Each pass
  turns Windows' power throttling off for its own process: launched with no window, a throttled
  pass took ten times the CPU-seconds.
