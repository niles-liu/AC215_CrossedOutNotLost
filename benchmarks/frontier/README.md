# Frontier benchmark

Can frontier models find struck-through text as well as `pdf-strikethrough-detect`, and at what
cost? With G4, the logbook cells, it is also the SOW's prompted-VLM baseline, and its per-type
tables (accuracy, cost, speed) set the app's routing default. [PREREG.md](PREREG.md) has the
binding rules and [PLAN.md](PLAN.md) the reasons. Both are public since `prereg-1`, so course and
SOW wording stays here and in ROADMAP, and PREREG.md changes only by a logged deviation
([DEVIATIONS.md](DEVIATIONS.md)). This page has the status, what is next and the commands.

## Where it stands, as of 2026-10-19

**Stage B1 is done:** the build, the smoke tests (about $7) and `prereg-1`, tagged on `5eb0cdf`
(PREREG.md sha256 `af555b03…`), released in the package's repo on `907b6e1` (#45) and on Zenodo
as [10.5281/zenodo.23425896](https://doi.org/10.5281/zenodo.23425896) (concept DOI
10.5281/zenodo.23425895). The caps are $250 for stages B1–B2 and a $150 reserve.

**Stage B2 is done,** all on 10/17, $67.84 spent in all: `prereg-2` tags the commit holding
`config/prereg2.json` (PREREG.md sha256 `3d3c5d44…`), released in the package's repo on `fb06166`
(#46) and on Zenodo as [10.5281/zenodo.23442237](https://doi.org/10.5281/zenodo.23442237);
outputs in `runs/<stage>/`, choices in `config/choices.toml`. Stage B3's cap is $1,150.

| Stage | Commit | Answers | Cost (dry run) | Outcome |
|---|---|---|---|---|
| Pilot | `e0e1276` | 136, all `ok` | $2.70 ($6.08) | Audit labelled (125 items), scored under deviations 1–3. Routes: P-native for born-digital pages; for images of print, P-scan free and Sonnet 5.5 paid. |
| Ladder | `9e3672b` | 672, one failed | $21.25 ($25.56) | R-best is R2 for every provider; the runner-up is R5 for Anthropic and Google, none for OpenAI and xAI. |
| Ladder-tiled | `99d0b19` | 96, all `ok` | $2.00 ($3.65) | The image at R2: C2 for Anthropic and xAI, C2-tiled for Google and OpenAI. |
| Paraphrases | `a372a33` | 864, all `ok` | $15.63 ($25.04) | R2 is stable across its four wordings; R1 is not. |
| Repeats + ablation | `220d879` | 560, all `ok` | $9.16 ($18.98) | R2 moves at most 7 points run to run; low effort costs 20 to 93% less, measurably worse only for GPT-6 Sol. |
| Flagship-check | `46f170c` | 144, all `ok` | $10.19 ($16.69) | Each flagship runs R2, except Gemini 4 Argon at R5. |

Why (the numbers are in each stage's `runs/` folder):
- **Rung:** R2 is GPT-6 Sol's fallback (every marking rung marks 2.8 to 3.8% of live words, R0
  0.85%, past the one-point limit) and Grok 4.3's only rung within the limit.
- **Image:** tiles cut Gemini 3.8 Flash's unmarked share from 10.1% to 5.8% and Sol's marked live
  words to 0.8%, so C2-tiled; Grok's tiles mark 12.1% of live words and Sonnet 5.5 leaves nothing
  unmarked either way, so C2.
- **Wording and noise:** at R2 the unmarked share moves up to 9.7 points across wordings and 6.7
  across repeat runs; at R1 wordings move it 27 to 58 points, so Endpoint 2's weakest R1 wording
  decides.
- **Low effort:** 20 to 93% cheaper, measurably worse only for Sol (1.8% unmarked against 0.9%,
  p = 0.02); Gemini drops from $36.53 to $2.52 per 1,000 pages with no loss.
- **Flagships:** Gemini 4 Argon leaves 9.1% unmarked at R2 and 1.1% at R5, so R5; Opus 5.5 0.1%
  and 0%, so the cheaper R2.
- **Notations** (`runs/ladder/notations.csv`): of the bracketed labels Gemini 3.8 Flash wrote at
  R0, `[red strikethrough: …]` and `[blue strikethrough: …]` wrap only struck words on dev and
  joined the scorer; `[DEL: …]` wraps 8 live words, so it stays out. One repeats answer changes.
- **M+P on a page P-scan failed:** the same prompt and page, with the detector's block saying it
  produced no reading.
- **G2 span check** (`runs/g2-audit/`): the author passed all 100 aligned spans of G2-test, so the
  alignment rule stands and no G2 page is rebuilt.
- **B3's cap, $1,150:** the dry run prices B3 at $910.27 ($669.82 never dropped), plus $67.79
  spent and room for the canaries' R0 answers repricing R0. A rung no dev run answered now prices
  from the model's R2, else R0 (a JSON rung from all of its rungs): Opus R1 at its R2, not R5.
  Expected spend is about $520 (likely $450–650). Lines with spent: Anthropic $94, Google $282
  (gross charges about twice, against the trial credit), Azure $338, xAI $264.
- **GPT-6's prompt cache** (`runs/cache-probe/`, $0.05): with it off, both models answered at Flex
  writing nothing to Azure's cache; the same request in the smoke test wrote 4,487 of its 4,490
  input tokens, at 1.25 times input. B3 sends GPT-6 with it off; the stages before kept theirs.

**Stage B3 is sent and scored,** 10/18–10/19 (UTC): all 12,973 requests final, $492.90 recorded ($618.78
at list price; B1–B3 $560.75 against the $1,150 cap). The test cells' 11,833 answers hold 2
`length`, 2 `parse_error` and 2 `refusal`. No model drifted, and each used 0.96 days of its window.
The free arms' cost and latency passes ran 10/18 on an otherwise idle machine. G1's error-rate
sample, labelled before anything was scored, has 0 of 200 struck and 0 of 200 live words wrong (95%
up to 1.9%; one misclick corrected, `runs/g1-audit/correction.txt`). Deviation 4 fixed the canary
report. Every B3 stage was rescored on `c29474f`, with deviation 5 and G1's relabel, for results 1,
and again on `dd559fc` under deviation 7 for results 2 (below; the table is results 2's):

| Page kind | Free default (misses) | Paid option (misses, $ per 1,000 pages at list) |
|---|---|---|
| Born-digital | P-native (11.3%) | Opus 5.5, R2 on C1 (0.1%, $18.52) |
| Images of print | P-scan (22.3%) | Haiku 5.5, R2 on C2 (1.3%, $0.78) |
| Handwriting | P-scan (98.4%) | Gemini 4 Argon, R5 on C2 (17.6%, $156.72) |

On G2: endpoint 1 holds for Grok 4.7 alone (no model leaks less than the package, which leaves
nothing live); endpoint 2 for Opus 5.5 and GPT-6 Astra; on endpoint 3 Opus 5.5, Gemini 4 Argon and GPT-6 Astra
beat P-scan's F1 by about 6 points and P-scan beats Grok 4.7; endpoint 4 holds for GPT-6 Astra.

The test audit is labelled (160 items; 24 answers changed after a check against whole pages and
outputs, each in `runs/test/audit/review.txt`). The scorer read 52 outputs wrong: deviation 5 fixes
32, which changes no endpoint's verdict and no route's system; 18 read text the key doesn't hold.
The key was wrong on two G1 words. G1's relabel corrected both and kept the key's label on the one
word three flagships dispute; it moves none of the numbers above (`runs/test/g1-relabel/`;
`review.txt` there has one answer the author confirmed, rewritten with tildes).

**The results are published,** 10/19, after three review agents and two verifiers:
[RESULTS.md](RESULTS.md), DEVIATIONS.md (deviation 6 logs the audit answers changed after
labelling), the tables in `results/` and the prompts went to the package's repo (#48, release
`results-1` on `402c750`, immutable, not latest), with the run's summary in its README; the
requests, responses, scores, audit pages and labels, G0's pages and a RapidOCR mirror went to the
HF dataset's `frontier/` (revision `ba024df`; the two account IDs scrubbed, logs and batch records
left out), and the release's files to Zenodo as
[10.5281/zenodo.23481018](https://doi.org/10.5281/zenodo.23481018), a new version of the same
record (its nine MD5s match `runs/zenodo-results-1/md5.txt`). **The code results 1 was scored
with** went out 10/19 as the package's PR #50, rebase-merged (each change its own commit; tree
identical to `5e705de`'s code), and release `results-1-code` on `695a16e` (immutable, not latest),
its README listing deviation 7's two errors as known issues.

**Results 2, 10/19, not yet published.** A review of the code before its release found two scorer
errors: deviation 7 fixes them (`dd559fc`), and every B3 stage and B4 is rescored on that commit
(the tables now in `results/`). No verdict changes, and each page kind keeps its free default and
paid option (the born-digital reference becomes Opus 5.5 at R0 on C1′), but the package's 0.24% G2
leakage was an artefact, so the README sentence's "Claude Opus 5.5 left less" becomes "not shown to
differ". **Stage B4** ran 10/19 (416 requests, $25.43; the first send stopped at xAI's empty
balance, resent after a top-up): given P-scan's reading, Opus 5.5, Gemini 4 Argon and GPT-6 Astra
leave almost nothing live, as they do alone, and Grok 4.7 cuts its leakage by two fifths to a half
but stays worse than P-scan on the bills (RESULTS.md, Stage B4).

| Material | Status |
|---|---|
| **Models** | Ten, pinned in `config/models.toml` (IDs confirmed by smoke answers, cutoffs, C1 routes); G2's cutoff is 2026-06-30. Vertex batches run in `us` (`global` is refused); Azure bills GPT-6's cache writes at 1.25 times input, so B3 sends GPT-6 with the cache off (`prompt_cache`); xAI spends prepaid credit. |
| **G0** synthetic redlines | 21 dev and 53 test pages, byte-identical on a rebuild. |
| **G1** public redlines | 2 dev documents (477 pages), 7 test (73 pages); the error-rate sample is drawn; the relabel corrected two test words (`data/gt/G1-corrections.jsonl`). |
| **G2** US Congress bills | 45 test bills (6 strict), 51 pages; dev: 3 bills, 6 pages. |
| **G5** BRESSAY | 143 test pages (133 struck, 10 strike-free); R0 runs on a 50-page core. |
| **G4** logbooks | Outlined in PREREG (cell crops, about 10 dev and 50 test pages), paid from the reserve, due MS3 (Thu 11/12). |
| **Hosted OCR** | Datalab's D-track and D-plain, deferred to stage B7. |
| **Inputs** | C1, C1′, C2 and C2-tiled for G0–G2's 681 pages; C2 and C2-tiled for G5's 143. |
| **Free arms** | Run on all 504 dev pages; P-scan failed G1-dev `p111` (deviation 2). On one thread a scan arm takes 7 to 11 CPU-seconds a page, the others a third of a second or less; runs on several workers are not priced. The test pages' cost and latency passes ran 10/18. |
| **Prompts** | R0–R6, three paraphrases each; R6's examples from `G0.dev-002.p0`; dev lists of 34, 24, 20 and 10 pages. |
| **Code** | Every module in [Layout](#layout), 444 tests, lint- and format-clean. |

## Next

Open items only: delete each one when it is done. Commit before any paid step, score or report:
each records its commit, marked dirty when anything under this folder is uncommitted.

1. **Zenodo results-1, a metadata edit** (no new version): a dated correction paragraph, the code's
   new home in the last sentence and a link to `results-1-code`; text in
   `runs/zenodo-results-1/correction.md`, pasted by hand.
2. **Results 2, held** for one Zenodo version with G4 and the open-weights models (his call): the
   package's local branch `frontier-results-2` adds deviation 7's commit and "Benchmark: results
   2" (reviewed by three agents, fixes in); the HF staging script and card are in
   `scratch/frontier-results-2/`. GitHub and HF can go before Zenodo; the README's `HF_REVISION`
   waits for the upload.

Needed later, with lead time:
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
| `figures.py` | The scatter and the failure gallery, outside `bench/` so scores keep recording the code `prereg-2` froze. |
| `tests/` | Golden tests for every module. |
| `RESULTS.md`, `results/` | The test run's results, and its report tables kept in git (`test/`, `latency/`, `fable/`, `qa/`); `results/dev-free-arms/` holds the package zero-shot on the pilot's dev pages. |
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
python -m bench audit ingest runs/pilot/audit runs/pilot/audit/A.csv   # the author's labels back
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
python -m bench harness submit cache-probe   # done 10/17: GPT-6 with its prompt cache off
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
python -m bench audit ingest runs/g1-audit runs/g1-audit/A.csv   # its error rates; then score
                                        # every B3 stage (canary-1 to -4, test, fable, qa, latency)
python -m bench report endpoints test   # each claim, with and without failed pages
python -m bench report tables test      # every metric per arm, set and cluster, $ per 1,000
                                        # pages, the calibration and the cascade; likewise fable, qa
python -m bench report tables latency   # Q5's seconds per page
python -m bench report routes test      # the app's routes per page kind, with every guard
python -m bench report canary           # drift between each model's canary runs, and its window
                                        # (endpoints, routes and canary print: runs/test/ keeps
                                        # them as endpoints.json, routes.txt and canary.json)
python -m bench audit build test        # the test audit; `audit ingest` its labels
python -m bench audit relabel           # G1 words three flagships dispute, and the audit's key errors
python -m bench audit ingest runs/test/g1-relabel runs/test/g1-relabel/A-read.csv   # G1's
                                        # corrections (A-read.csv: one answer retyped, review.txt)
python -m bench g1 build && python -m bench harness score test  # apply them, rescore every arm;
                                        # likewise every other B3 stage, then the reports
python figures.py scatter test          # the leakage-against-cost scatter -> runs/test/scatter.svg
python figures.py gallery test          # each arm's worst failures -> runs/test/gallery.html
python -m bench harness submit b4       # stage B4, from the reserve (done 10/19); then collect,
                                        # score and `report tables b4`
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
