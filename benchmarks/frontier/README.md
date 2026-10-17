# Frontier benchmark

Can frontier models find struck-through text as well as `pdf-strikethrough-detect`, and at what
cost? With G4, the logbook cells, it is also the SOW's prompted-VLM baseline, and its per-type
tables (accuracy, cost, speed) set the app's routing default. The binding rules are in
[PREREG.md](PREREG.md) and the reasons in [PLAN.md](PLAN.md); this page has the status, what is
next and the commands. Both went public at `prereg-1`, so course, milestone and SOW wording stays
here and in ROADMAP, and PREREG.md now changes only by a logged deviation (`DEVIATIONS.md`).

## Where it stands, as of 2026-10-17

Stage B1 is done: the build, the smoke tests (about $7) and `prereg-1`. The tag is on `5eb0cdf`
(PREREG.md sha256 `af555b03…`), the release is in the package's public repo on `907b6e1` (#45),
and the files are on Zenodo as [10.5281/zenodo.23425896](https://doi.org/10.5281/zenodo.23425896)
(all versions: 10.5281/zenodo.23425895, where prereg-2 goes as a new version). The caps are $250
for stages B1–B2 (about $40–70 expected) and a $150 reserve.

Stage B2 has started: the pilot ran on 10/17 at `e0e1276`, 136 answers, all `ok`, for $2.70 (the
dry run priced it at $6.08). Its audit is labelled (125 items, `runs/pilot/audit/labels.jsonl`),
and it is scored (`runs/pilot/results.csv`) under three deviations ([DEVIATIONS.md](DEVIATIONS.md)): how a page is scored, P-scan's OCR
setting, and what is reported (the strike columns and the routing rule).
The pilot's routes (`runs/pilot/routes.csv`): P-native for born-digital pages; for images of
print, P-scan free and Sonnet 5.5 paid.

The ladder ran on 10/17 at `9e3672b`: 672 answers, all final, for $21.25 (dry run $25.56), so
$30.81 is spent in all. One is a failed page: Gemini 3.8 Flash at R6 on G1's `p300` stopped at
the output cap after 61k thinking tokens. `report rbest ladder` (`runs/ladder/rbest.json`), now in
`config/choices.toml`: R-best is R2 for every provider; the runner-up is R5 for Anthropic and
Google and none for OpenAI and xAI. GPT-6 Sol's R2 is the rule's fallback: every rung asking for
marks marks 2.8 to 3.8% of live words, against R0's 0.85%, past the one-point limit, and R2 goes
least past it. Grok 4.3 leaves 59% of struck sub-tokens unmarked at R2, the only rung within the
limit (R3 to R6 mark 6 to 13% of live words).

Ladder-tiled ran on 10/17 at `99d0b19`: R2 on C2-tiled, 96 answers, all `ok`, for $2.00 (dry
run $3.65), so $32.81 is spent in all. `report rbest` (`runs/ladder-tiled/rbest.json`, the
numbers behind it in `image-detail.txt`), now in `config/choices.toml`: the image condition is C2
for Anthropic and xAI and C2-tiled for Google and OpenAI. Sonnet 5.5 leaves nothing unmarked
either way, so the cheaper C2 holds. Gemini 3.8 Flash leaves 5.8% of struck sub-tokens unmarked
on tiles against 10.1% on the whole page, more than the two-point margin. GPT-6 Sol marks 2.8% of
live words on the whole page and 0.8% on tiles, against R0's 0.85%, so tiles are the first of
Sol's options within the limit. Grok 4.3 marks 12.1% of live words on tiles, against R0's 3.9%,
so it keeps C2.

| Material | Status |
|---|---|
| **Models** | Ten, pinned in `config/models.toml`: IDs (each confirmed by a smoke answer), cutoffs and C1 routes; G2's cutoff is 2026-06-30. Vertex batches run in the `us` multi-region, as the project's organization refuses `global`; Azure bills GPT-6's cache writes at 1.25 times the input price; xAI's team spends prepaid credit. |
| **G0** synthetic redlines | 21 dev and 53 test pages, byte-identical on a rebuild. |
| **G1** public redline corpus | 2 dev documents (477 pages) and 7 test documents (73 pages); the error-rate sample is drawn. |
| **G2** US Congress bills | 45 test bills (6 strict), 51 pages; G2-dev: 3 bills, 6 pages. |
| **G5** BRESSAY | 143 test pages (133 struck, 10 strike-free); R0 runs on a 50-page core. |
| **G4** logbooks | Outlined in PREREG (cell crops, about 10 dev and 50 test pages), paid from the reserve, due MS3 (Thu 11/12). |
| **Hosted OCR** | Datalab's D-track and D-plain, deferred to stage B7. |
| **Inputs** | C1, C1′, C2 and C2-tiled for G0–G2's 681 pages; C2 and C2-tiled for G5's 143. |
| **Free arms** | Run on all 504 dev pages. P-scan's 470 beyond the pilot ran on 6 to 8 workers, so their timings are not priced; it failed one page, which the package refused (G1-dev `p111`, deviation 2). On one thread a scan arm takes about 7 to 11 CPU-seconds a page, the same with the classifier on or off when timed together (P-scan's 19 came from a slower run), and about 6.8 s of wall time at default threads; the other arms a third of a second or less. |
| **Prompts** | R0–R6, three paraphrases each; R6's examples from `G0.dev-002.p0`; dev lists of 34, 24, 20 and 10 pages. |
| **Code** | Every module in [Layout](#layout), 404 tests, lint- and format-clean. |

## Next

Open items only: delete each one when it is done. Commit before any paid step: every response
records the commit it ran at, marked dirty when anything under this folder is uncommitted.

1. **Paraphrases:** `harness dry-run paraphrases` ($25.04), `harness submit paraphrases` (R0, R1
   and R2, three paraphrases each), `harness collect` until `harness status` shows every request
   final, then `harness score paraphrases`. Then repeats with the ablation ($17.09) and
   flagship-check ($16.69), as under [Commands](#commands), to `prereg-2`. Actuals so far came to
   55 to 83% of their dry runs; GPT-6 Sol sent 168 requests in 28 min at 8 workers, and Vertex's
   `us` batches took 9 to 56 min. The tree must be clean when each starts.

Needed later, with lead time:
- **Before the test run:** read each GPT-6 deployment's tokens-per-minute limit in Azure (Azure
  counts every request's 64k output cap against it, so 8 workers want about 1M), and lift any
  account limit below its models' lines in `harness dry-run b3`.
- **Stage B4's prompt:** say what M+P gives a model on a page P-scan failed;
  `prompts.m_plus_p` refuses one until then.
- **Labels:** the author labels the audits and G1's error-rate sample (PREREG, The audit), the
  G1 sample once the test run's answers are in and before they are scored.
- **G4:** the logbook pages, set aside before any of the project's training once the team picks
  the collection (ROADMAP, decision 4), labelled in time for MS3.

## Layout

| Path | What it holds |
|---|---|
| `PLAN.md`, `PREREG.md`, `DEVIATIONS.md` | The reasons, the binding rules, and each change to a rule since `prereg-1`. |
| `requirements.in`, `requirements.txt` | The pinned environment, built into `.venv/`. |
| `corpus_manifest.json` | The corpus's 10 documents (G1 uses nine), each with its source URL and sha256. |
| `config/` | Models, prices, seeds, the budget, R-best choices, the dev pages, and what the tags fix (`prereg1.json`, and `prereg2.json` at `prereg-2`). |
| `prompts/` | The prompt ladder with its paraphrases, the QA and stage B4 prompts, R6's worked examples. |
| `bench/` | The code: `fetch` and `corpus` (downloads), `g0`, `g1`, `g2`, `g5` (ground truth and checks), `render` (inputs), `arms` (the free arms), `prompts` and `plans` (requests), `providers/` (one adapter each, and a fake), `harness`, `score`, `stats`, `audit`, `report`, and `common`. |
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

Stage B1 (done); each step ends in a check that exits non-zero on failure, and nothing calls a
model:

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

Then the paid stages, each priced first (the smoke tests apart): `submit` refuses a stage whose
price, with what is spent and in flight, passes the cap in force. Every submitted stage is
collected (`harness collect`, for batches) and scored (`harness score <stage>`) before a report
reads it:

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

- **Reruns and limits.** `harness status <stage>` shows what is final, pending or in a batch, and a
  rerun calls nothing for a request that already has a final answer; the repeats and the effort
  ablation share answers and one lock. A rate limit or a spend limit leaves requests pending; five
  request or account errors in a row stop sending to that model, while a capacity limit waits
  longer and never stops it; a batch the provider refuses leaves that model's requests pending
  while the others go; a response reporting a model other than the pinned one stops the stage
  until it is re-pinned. A model sent request by request stops once the cap leaves no room for its
  next request (`CapReached`), so send a stage whole, and one stage at a time. Past the cap at
  stage B3, add drop_order's next item to `dropped` in `config/budget.toml`.
- **GPT-6 at Flex.** Flex turns requests away when busy; they stay pending for the next `submit`,
  so run GPT-6 off-peak (nights, weekends). A whole `harness submit test` sends every batch first,
  then GPT-6 Astra, GPT-6 Sol and Grok 4.7 at once, each at its own rate limits, with the cap's
  room shared so no model's overrun takes another's price (`--in-turn` sends them one after
  another; the latency sample always goes one call at a time). Five days into a model's window,
  `harness submit test --standard-tier` sends what is left at the standard tier, billed and
  capped as served.
- **A version change mid-run.** After a re-pin, `score` refuses a stage holding answers from two
  versions of a model: `harness submit test --resend-versions` sends the earlier version's test
  requests again, within the cap, or `harness score test --split-versions` reports each version
  apart, outside the tested families. Canaries are never sent again.
- **Staleness.** A source PDF that no longer matches its ground truth is refused until the ground
  truth is rebuilt, and inputs built before that rebuild until `render build` runs again; a free
  arm's output made from an earlier input, or under another `requirements.txt`, is rerun. A test
  page that differs from what a freeze recorded is refused.
- **Timing.** The free arms' cost is CPU-seconds per page at the vCPU-hour price in
  `config/prices.toml`: `arms run` is the cost pass, onnxruntime on one thread, and `--latency`
  re-times the same calls at default threads, stopping if an output differs. Run both on the
  machine named there, overnight with nothing else running. Each pass, like the models' latency
  sample, turns Windows' power throttling off for its own process.
