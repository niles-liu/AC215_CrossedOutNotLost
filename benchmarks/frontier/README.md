# Frontier benchmark

Can frontier models find struck-through text as well as `pdf-strikethrough-detect`, and at what
cost? With G4, the logbook cells, it is also the SOW's prompted-VLM baseline, and its per-type
tables (accuracy, cost, speed) set the app's routing default. [PREREG.md](PREREG.md) has the
binding rules and [PLAN.md](PLAN.md) the reasons. Both are public since `prereg-1`, so course and
SOW wording stays here and in ROADMAP, and PREREG.md changes only by a logged deviation
([DEVIATIONS.md](DEVIATIONS.md)). This page has the status, what is next and the commands.

## Where it stands, as of 2026-10-17

**Stage B1 is done:** the build, the smoke tests (about $7) and `prereg-1`, tagged on `5eb0cdf`
(PREREG.md sha256 `af555b03…`), released in the package's repo on `907b6e1` (#45) and on Zenodo
as [10.5281/zenodo.23425896](https://doi.org/10.5281/zenodo.23425896) (concept DOI
10.5281/zenodo.23425895, where prereg-2 goes as a new version). The caps are $250 for stages
B1–B2 and a $150 reserve.

**Stage B2 is under way,** with $57.60 spent. Every stage below ran on 10/17; its outputs are in
`runs/<stage>/` and its choices in `config/choices.toml`.

| Stage | Commit | Answers | Cost (dry run) | Outcome |
|---|---|---|---|---|
| Pilot | `e0e1276` | 136, all `ok` | $2.70 ($6.08) | Audit labelled (125 items), scored under deviations 1–3. Routes: P-native for born-digital pages; for images of print, P-scan free and Sonnet 5.5 paid. |
| Ladder | `9e3672b` | 672, one failed | $21.25 ($25.56) | R-best is R2 for every provider; the runner-up is R5 for Anthropic and Google, none for OpenAI and xAI. |
| Ladder-tiled | `99d0b19` | 96, all `ok` | $2.00 ($3.65) | The image at R2: C2 for Anthropic and xAI, C2-tiled for Google and OpenAI. |
| Paraphrases | `a372a33` | 864, all `ok` | $15.63 ($25.04) | R2 is stable across its four wordings; R1 is not. |
| Repeats + ablation | `220d879` | 560, all `ok` | $9.16 ($18.98) | R2 moves at most 7 points run to run; low effort costs 20 to 93% less, measurably worse only for GPT-6 Sol. |

Why, with the numbers in `runs/` (`rbest.json`, `image-detail.txt`, `spread.txt`,
`repeats/summary.txt`, `ablation/ablation.json`):
- **GPT-6 Sol:** at every rung asking for marks, it marks 2.8 to 3.8% of live words on the whole
  page, against R0's 0.85%, past the one-point limit, so R2 is the rule's fallback. On tiles it
  marks 0.8% and passes.
- **Grok 4.3:** R2 is its only rung within the limit, and leaves 59% of struck sub-tokens
  unmarked. Tiles mark 12.1% of live words (R0: 3.9%), so it keeps C2.
- **Gemini 3.8 Flash:** tiles leave 5.8% unmarked against the whole page's 10.1%, past the
  two-point margin. Its failed page is R6 on G1's `p300`: the output cap, after 61k thinking
  tokens.
- **Sonnet 5.5:** nothing unmarked at R2 either way, so the cheaper C2.
- **Paraphrases:** across R2's wordings the unmarked share moves 0.4 to 9.7 points, marked live
  words more (Sol 1.0 to 4.0%, Grok 4.8 to 9.9%); across R1's it moves 27 to 58 points (Sonnet:
  0.6% to 59%). Endpoint 2 needs a flagship to pass in every R1 wording, so its weakest decides.
- **Repeats:** over three runs at R2 the unmarked share moves 0 (Sonnet), 0.5 (Sol), 6.6 (Grok)
  and 6.7 points (Gemini), about the size of R2's paraphrase spread. At R0 Gemini moves 32 points
  (23 to 55%), Grok 11.
- **Ablation,** low effort against the three runs at high: Sol leaves 1.8% unmarked against 0.9%
  (p = 0.02) for 45% less; Grok 4.1 points more (p = 0.21) for 60% less; Gemini 2.4 fewer, inside
  high's range, for 93% less ($2.52 against $36.53 per 1,000 pages); Sonnet misses one of 832
  struck sub-tokens for 20% less. Over-deletion moves by 1.1 points at most.

| Material | Status |
|---|---|
| **Models** | Ten, pinned in `config/models.toml` with IDs (each confirmed by a smoke answer), cutoffs and C1 routes; G2's cutoff is 2026-06-30. Vertex batches run in `us`, as the organization refuses `global`; Azure bills GPT-6's cache writes at 1.25 times input; xAI spends prepaid credit. |
| **G0** synthetic redlines | 21 dev and 53 test pages, byte-identical on a rebuild. |
| **G1** public redlines | 2 dev documents (477 pages), 7 test (73 pages); the error-rate sample is drawn. |
| **G2** US Congress bills | 45 test bills (6 strict), 51 pages; dev: 3 bills, 6 pages. |
| **G5** BRESSAY | 143 test pages (133 struck, 10 strike-free); R0 runs on a 50-page core. |
| **G4** logbooks | Outlined in PREREG (cell crops, about 10 dev and 50 test pages), paid from the reserve, due MS3 (Thu 11/12). |
| **Hosted OCR** | Datalab's D-track and D-plain, deferred to stage B7. |
| **Inputs** | C1, C1′, C2 and C2-tiled for G0–G2's 681 pages; C2 and C2-tiled for G5's 143. |
| **Free arms** | Run on all 504 dev pages; P-scan failed one, which the package refused (G1-dev `p111`, deviation 2). Runs on several workers are not priced. On one thread a scan arm takes about 7 to 11 CPU-seconds a page (6.8 s of wall time at default threads), the other arms a third of a second or less. |
| **Prompts** | R0–R6, three paraphrases each; R6's examples from `G0.dev-002.p0`; dev lists of 34, 24, 20 and 10 pages. |
| **Code** | Every module in [Layout](#layout), 404 tests, lint- and format-clean. |

## Next

Open items only: delete each one when it is done. Commit before any paid step: every response
records its commit, marked dirty when anything under this folder is uncommitted.

1. **Flagship-check** ($16.69): `harness submit flagship-check` (each flagship at its provider's
   R-best and any runner-up on the ladder's 24 pages); collect until `harness status` is all final,
   score, then `report flagship-check` fills `flagship` in `config/choices.toml`. Then the rest of
   stage B2 to `prereg-2`, as under [Commands](#commands).

So far actuals came to 48 to 83% of the dry runs; GPT-6 Sol's 140 to 216 requests take 28 to 60
min at 8 workers (Flex held one for 27 min), and Vertex's `us` batches take 9 to 56 min.

Needed later, with lead time:
- **Before the test run:** read each GPT-6 deployment's tokens-per-minute limit in Azure (it
  counts every request's 64k output cap, so 8 workers want about 1M), and lift any account limit
  below its models' lines in `harness dry-run b3`.
- **Stage B4's prompt:** say what M+P gives a model on a page P-scan failed; `prompts.m_plus_p`
  refuses one until then.
- **Labels:** the author labels the audits and G1's error-rate sample (PREREG, The audit), the
  sample once the test run's answers are in and before they are scored.
- **G4:** the logbook pages, set aside before any of the project's training once the team picks
  the collection (ROADMAP, decision 4), labelled in time for MS3.

## Layout

| Path | What it holds |
|---|---|
| `PLAN.md`, `PREREG.md`, `DEVIATIONS.md` | The reasons, the binding rules, and each change to a rule since `prereg-1`. |
| `requirements.in`, `requirements.txt` | The pinned environment, built into `.venv/`. |
| `corpus_manifest.json` | The corpus's 10 documents (G1 uses nine), each with its source URL and sha256. |
| `config/` | Models, prices, seeds, the budget, the B2 choices, the dev pages, and what each tag fixes (`prereg1.json`; `prereg2.json` at `prereg-2`). |
| `prompts/` | The prompt ladder and its paraphrases, the QA and stage B4 prompts, R6's worked examples. |
| `bench/` | The code: `fetch` and `corpus` (downloads), `g0`, `g1`, `g2`, `g5` (ground truth), `render` (inputs), `arms` (the free arms), `prompts` and `plans` (requests), `providers/` (one adapter each, and a fake), `harness`, `score`, `stats`, `audit`, `report`, `common`. |
| `tests/` | Golden tests for every module. |
| `results/` | Results kept in git: `dev-free-arms/`, the package zero-shot on the pilot's dev pages. |
| `data/`, `runs/` | Downloads, ground truth, inputs and responses: git-ignored, pinned by sha256. `runs/` and the held-back seed are backed up in a private repo of the author's. |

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

Stage B1 (done), free; each step ends in a check that exits non-zero on failure:

```bash
python -m bench fetch corpus            # the corpus's 10 PDFs into data/corpus/
python -m bench fetch bills             # once: Senate reported bills since 2026-07-01 (a rerun
                                        # fetches newer ones, and can change G2's bills)
python -m bench fetch bressay           # BRESSAY's archive (1.5 GB) and its test pages
python -m bench g0 build && python -m bench g0 check     # byte-identical, quotas met
python -m bench g1 build && python -m bench g1 check
python -m bench g2 build && python -m bench g2 check     # G2-test and G2-dev
python -m bench g5 build && python -m bench g5 check     # G5 (seed 20261023)
python -m bench plans draw              # the dev pages (seed 20261013)
python -m bench render build && python -m bench render check
python -m bench arms run --set G0 G1 G2 --split dev   # the free arms on every dev page (hours;
                                        # --workers 6 for P-scan's: about 6 pages a minute)
python -m bench prompts fewshot         # R6's worked examples, from G0.dev-002.p0
python -m pytest tests                  # every golden test
python -m bench g0 heldback             # done once: the private held-back seed, never redrawn
```

Then the paid stages, each priced first (`harness dry-run <stage>`): `submit` refuses a stage
whose price, with what is spent and in flight, passes the cap in force. Every stage is collected
(`harness collect`, for batches) and scored (`harness score <stage>`) before a report reads it:

```bash
python -m bench harness submit smoke    # done 10/16; again after a re-pin
python -m bench harness submit smoke-batch   # then `harness collect smoke-batch`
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
                                        # with `dropped` set to the whole drop order to see them)
python -m bench plans freeze --stage 2  # config/prereg2.json (commit first); commit it, tag that
                                        # commit prereg-2 and publish as for prereg-1 (PLAN.md,
                                        # Pre-registration): stage B3 waits for the tag
python -m bench harness submit canary-1 # stage B3: canary-1 to -3 open each model's window,
                                        # canary-4 closes it
python -m bench arms run --stage test   # the free arms' cost pass
python -m bench harness submit test     # likewise fable, qa and latency
python -m bench arms run --stage latency --latency   # the free arms' latency pass, a new process
python -m bench audit g1                # the G1 sample's page: label it before scoring the test run
python -m bench report endpoints test   # each claim, with and without failed pages
python -m bench report tables test      # every metric per arm, set and cluster, $ per 1,000
                                        # pages, the calibration and the cascade
python -m bench report tables latency   # Q5's seconds per page
python -m bench report routes test      # the app's routes per page kind, with every guard
python -m bench report canary           # drift between each model's canary runs, and its window
python -m bench audit build test        # the test audit; `audit ingest` its labels
python -m bench audit relabel           # G1 words three flagships dispute
python -m bench audit ingest runs/test/g1-relabel A.csv   # writes G1's corrections
python -m bench g1 build && python -m bench harness score test  # apply them, rescore every arm;
                                        # score fable and latency again, then the reports
```

- **Reruns and limits.** `harness status <stage>` shows what is final, pending or in a batch; a
  rerun skips every request with a final answer (the repeats and the ablation share answers and
  one lock). A rate or spend limit leaves requests pending; five request or account errors in a
  row stop that model, while a capacity limit only waits; a refused batch leaves its model pending
  while the others go; an answer from a model other than the pinned one stops the stage until it
  is re-pinned. A model sent request by request stops when the cap has no room for its next one
  (`CapReached`), so send a stage whole, one stage at a time. Past the cap at stage B3, add
  drop_order's next item to `dropped` in `config/budget.toml`.
- **GPT-6 at Flex.** Flex turns requests away when busy; they stay pending for the next `submit`,
  so run GPT-6 off-peak. `harness submit test` sends every batch first, then GPT-6 Astra, GPT-6
  Sol and Grok 4.7 at once, each within its own share of the cap (`--in-turn` sends them one after
  another; the latency sample always goes one call at a time). Five days into a model's window,
  `--standard-tier` sends the rest at the standard tier, billed and capped as served.
- **A version change mid-run.** After a re-pin, `score` refuses a stage with answers from two
  versions of a model: `harness submit test --resend-versions` resends the earlier version's test
  requests within the cap, or `harness score test --split-versions` reports each version apart,
  outside the tested families. Canaries are never resent.
- **Staleness.** A source PDF that no longer matches its ground truth is refused until the ground
  truth is rebuilt, and inputs older than that rebuild until `render build` runs again; a free
  arm's output from an earlier input or another `requirements.txt` is rerun. A test page that
  differs from what a freeze recorded is refused.
- **Timing.** The free arms' cost is CPU-seconds per page at the vCPU-hour price in
  `config/prices.toml`: `arms run` is the cost pass (onnxruntime, one thread), and `--latency`
  re-times the same calls at default threads, stopping if an output differs. Run both on the
  machine named there, overnight and alone; each pass, like the models' latency sample, turns off
  Windows' power throttling for its own process.
