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
| **G5** BRESSAY | Planned, not built: about 50 handwritten pages in the test run. |
| **G4** logbooks | Planned: about 50 held-out pages, by addendum once labelled. |
| **Hosted OCR** | Planned: Datalab's D-track and D-plain, set up at stage B2. |
| **Inputs** | C1, C1′, C2 and C2-tiled for all 675 pages, identical on a rebuild and tied to their sources' sha256; C3 comes at stage B5. |
| **Free arms** | Run on the pilot's 30 dev pages, both timing passes, outputs identical. |
| **Prompts** | R0–R6 drafted with three paraphrases each, R6's examples from G0-dev; tuned on dev until `prereg-2`. |
| **Code** | Every module in [Layout](#layout), with 172 tests. |

## Before kickoff

Kickoff starts the paid steps: the smoke tests, the `prereg-1` tag, then the stage B2 pilot. Open
items only: delete each one when it is done.

Build work, at no API cost (any session):

1. **G5** (step 4): fetch BRESSAY with a sha256 manifest, build its ground truth, draw its pages
   (seed `20261023`), render its inputs, and add it to `plans` (its cells, and `plans freeze`).
2. **Prices** in `config/prices.toml`, each with its date and source, with the `batch` and `flex`
   multipliers; and a vCPU-hour price for the free arms (a named cloud on-demand rate) for the
   author to approve.
3. **The held-back G0 seed:** `python -m bench g0 heldback`.
4. **Step 6:** `python -m bench arms run`, the free arms on every dev page (hours of CPU). Start it
   only when the author says the machine is free overnight, with nothing else running.

The author:

5. **`.env`:** `AZURE_OPENAI_DEPLOYMENT_SOL` (GPT-6 Sol's deployment) and
   `BENCH_GCS_BUCKET=strikethrough-benchmark-batches`.
6. **Azure, ideally:** the account's owner confirms the GPT-6 deployments are Global Standard,
   which Flex needs (the smoke test shows it otherwise), and turns version upgrades off until the
   run ends.
7. **Zenodo's GitHub integration** on the package's public repo, where the tags go.

At kickoff, in order:

8. **Lock the money:** the cap in `config/budget.toml` (drafted there) and a spend limit on every
   provider account (Anthropic's shows only in its Console).
9. **The smoke tests,** on the author's go: `harness submit smoke` and `smoke-batch`. Then pin each
   `expect`, settle what PREREG leaves to them (Gemini's `ultra_high` in a batch, Sol's
   `detail: original`, Grok 4.3's batch and PDF input, GPT-6's C1, Flex), and clear the adapters'
   `# B1 smoke test checks:`.
10. **`prereg-1`:** `plans freeze`, the stage B2 dry run against the cap, every TBD (B1) filled;
    then `PREREG.md` released in the package's public repo (PLAN.md, Pre-registration). Then the
    pilot.

Needed later, with lead time: two annotators, named with their consent, by the pilot audit; a
Datalab account (`DATALAB_API_KEY`) by stage B2; and G4's logbook pages, set aside before any of
the project's training once the team picks the collection (ROADMAP, decision 4).

## Layout

| Path | What it holds |
|---|---|
| `PLAN.md`, `PREREG.md` | The reasons, and the binding rules; `DEVIATIONS.md` appears with the first deviation. |
| `requirements.in`, `requirements.txt` | The pinned environment, built into `.venv/`. |
| `corpus_manifest.json` | G1's 10 documents, each with its source URL and sha256; byte-identical to the package repo's `benchmarks/manifest.json`, so the two can't drift unseen. |
| `config/` | Models (IDs, settings, stated cutoffs), prices, seeds, the budget, R-best choices, the dev pages, and `prereg1.json`. |
| `prompts/` | The prompt ladder with its paraphrases, the QA and stage B4 prompts, R6's worked examples. |
| `bench/` | The code: `fetch` and `corpus` (downloads), `g0`, `g1`, `g2` (ground truth and checks), `render` (inputs), `arms` (the free arms), `prompts` and `plans` (requests), `providers/` (one adapter each, and a fake), `harness`, `score`, `stats`, `audit`, `report`, and `common`. |
| `tests/` | Golden tests: the scorer, the statistics, the ground truth, the free arms, the providers, the harness and the audit. |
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
python -m bench fetch corpus            # G1's 10 PDFs into data/corpus/
python -m bench fetch bills             # Senate reported bills since 2026-07-01 into data/bills/
python -m bench g0 build                # G0-dev and G0-test, with the QA items
python -m bench g0 check                # step 2: byte-identical, quotas met, P-native on G0-dev
python -m bench g1 build && python -m bench g1 check     # step 3
python -m bench g2 build && python -m bench g2 check     # step 4
python -m bench render build && python -m bench render check   # step 5
python -m bench plans draw              # the dev pages (seed 20261013)
python -m bench arms run               # step 6: the free arms on every dev page (hours of CPU)
python -m bench prompts fewshot         # R6's worked examples, from G0-dev
python -m pytest tests                  # steps 7–10: every golden test
python -m bench g0 heldback             # the private held-back seed; prints its sha256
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
python -m bench harness submit ladder   # R0–R6 on C2; score it, then:
python -m bench report rbest ladder     # R-best and the runner-up, for config/choices.toml
python -m bench harness submit ladder-tiled   # R-best on C2-tiled; score it, and `report rbest`
                                              # again gives the image condition
python -m bench harness submit paraphrases    # likewise flagship-check, repeats, ablation
python -m bench audit g1 && python -m bench audit g2   # the G1 sample's and G2 spans' labels
python -m bench arms run --stage test   # stage B3, after prereg-2: the free arms' cost pass
python -m bench harness submit test     # likewise fable, qa, canary-1 to canary-4 and latency
python -m bench arms run --stage latency --latency   # the free arms' latency pass, a new process
python -m bench report endpoints test   # --without-failures for the sensitivity analysis
python -m bench report tables test      # every metric per arm and set, $ per 1,000 pages included
python -m bench report tables latency   # Q5's seconds per page
python -m bench audit relabel           # G1 words three flagships dispute
python -m bench audit ingest runs/test/g1-relabel A.csv B.csv   # writes G1's corrections
python -m bench g1 build && python -m bench harness score test  # apply them, rescore every arm
```

- **Reruns and limits.** `harness status <stage>` shows what is final, pending or in a batch, and
  a rerun calls nothing for a request that already has a final answer. A rate limit or a spend
  limit leaves requests pending rather than failing them; five request errors in a row stop
  sending to that model; a response reporting a model other than the pinned one stops the stage
  until it is resolved.
- **GPT-6 at Flex.** Azure has no batch for GPT-6, so its requests carry `service_tier: flex`:
  half price, sent like sequential requests (`--workers`). Flex turns requests away when busy;
  they stay pending for the next `submit`, so run GPT-6 off-peak (nights, weekends), and nothing
  falls back to the full-price tier. Each response records the tier that served it, and is billed
  at that tier's price.
- **Staleness.** A source PDF that no longer matches its ground truth is refused until the ground
  truth is rebuilt, and inputs built before that rebuild until `render build` runs again; a free
  arm's output made from an earlier input is rerun. Once `plans freeze` has run, a test page that
  differs from what it froze is refused.
- **Timing.** The free arms' cost is CPU-seconds per page at the vCPU-hour price in
  `config/prices.toml`; until it is set, cost reads as unknown. `arms run` is the cost pass, with
  onnxruntime pinned to one thread; `--latency` re-times the same calls at default threads and
  stops if an output differs. Run both on the machine named in `config/prices.toml`, overnight
  with nothing else running.
