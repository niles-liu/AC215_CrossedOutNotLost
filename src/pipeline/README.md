# Pipeline

ingest → preprocess → baseline → evaluate, one container per stage. Each stage reads the previous
stage's folder and writes its own, with a `manifest.json` that names every file it read by sha256,
its parameters, and the data version carried down from ingest.

| Stage | Reads | Writes |
|---|---|---|
| ingest | UoS_Data_Rescue (Zenodo 10.5281/zenodo.15730546) | `uos/pages/<stem>.jpg`, `uos/cells.jsonl` (`{page, box: [x1,y1,x2,y2], text}`), `manifest.json` with `data_version` |
| preprocess | ingest | `pages/<stem>.png` (grey, rescaled), `crops/<stem>/<id>.png`, `crops.jsonl` |
| baseline | preprocess | `scores.jsonl` (`{id, page, p, verdict}`) |
| evaluate | baseline | `metrics.json`, `hist.png`, `log.md` (the run's experiment log) |

The baseline is **Z0**: the strike CNN of `pdf-strikethrough-detect` 0.13.0 exactly as shipped,
scoring each dry-bulb cell of the US naval logbook pages. Nothing is trained or tuned; the one
adaptation is preprocess rescaling each page so its cells meet the CNN at the 200 dpi scale its
crop margins assume. 0.13.0 ships the same model as 0.12.1, and Z0's crops and scores on its 40
pages are byte-identical under both.

## Run

All four stages at once:

```bash
GIT_COMMIT=$(git rev-parse HEAD) docker compose up --build
```

In a container, each stage is `python -m pipeline.<stage> --in /data/<previous> --out /data/<stage>`.
The ingest stage has no upstream; it downloads from Zenodo: `python -m pipeline.ingest --out /data/ingest`.
Mount the whole `data/` folder, not each stage's: a stage replaces its `--out` folder, which it
can't do to a mount point, so it refuses one. A container has no git checkout, so set `GIT_COMMIT`
for the manifests.

From the repo root, after `uv sync`:

```bash
uv run python -m src.pipeline.ingest --out data/ingest [--zip /path/to/UoS_Data_Rescue.zip]
uv run python -m src.pipeline.preprocess --in data/ingest --out data/preprocess
uv run python -m src.pipeline.baseline --in data/preprocess --out data/baseline
uv run --project src/pipeline/evaluate python -m src.pipeline.evaluate --in data/baseline --out data/evaluate
```

Each stage folder has its own `pyproject.toml` and `uv.lock` for its container. The evaluate stage
needs its own environment for the histogram (matplotlib); without it the stage still writes the
metrics and the log.

A stage writes into a fresh folder that replaces `--out` only when it succeeds, so a rerun leaves
no stale file and a crash leaves the last good output. It refuses an `--out` holding anything but
its own earlier output, and an `--in` that another stage wrote; a refusal exits 2 with the reason.

## Training data: hwg

`hwg` stands apart from the chain above. It turns HWG (Zenodo 10.5281/zenodo.21560739, CC-BY 4.0),
handwritten words with and without strikes, into StrikeNet training data, split by writer. Its
split is also the frontier benchmark's G3 split, so it was drawn once and committed, and neither
file changes:

1. `seed` in `src/pipeline/hwg/split_rule.toml` (8) was committed first.
2. `python -m src.pipeline.hwg.draw --zip /path/to/Struck-Through4ZENODO_2-0.zip.zip` then wrote
   `src/pipeline/hwg/split.json`, committed before any training run on HWG.
3. `uv run --project src/pipeline/hwg python -m src.pipeline.hwg --out data/hwg [--zip
   /path/to/the.zip]` writes `train/` and `val/` in the package's training layout (`crops.jsonl`
   beside `crops/`), `rows.jsonl` (every gt.csv row, its writer and part, and why it was dropped
   if it was) and `manifest.json`. The test writers get no crops. In a container:
   `python -m pipeline.hwg --out /data/hwg`, which downloads the 420 MB zip from zenodo.org (the
   step's one network need) and checks its md5; a failed or stalled download exits 2 with the
   reason. It writes 64,550 files, 309 MB, in under a minute once the zip is in.

Each `crops.jsonl` row carries `pixels_sha256`, so the manifest's hash of `crops.jsonl` pins every
crop. The pixels can depend a little on the machine: the package greys a colour image with a
matrix product and powers, whose last bit depends on the CPU's maths kernels. arm64 Linux greys
1,052 of HWG's crops (1 in 60, all from colour images) one level apart from a Mac. amd64 Linux,
emulated on a Mac without AVX-512, matched the Mac byte for byte, but a real x86 CPU may choose
other kernels. The hash records which crops a training run used.

Each crop is greyed as the package greys a page, its paper at 245 and above set to white, and
padded with white of 0.45 × its height above and below, to match the package's crops.

## Evaluation data: printed

`printed` checks that fine-tuning on handwriting leaves print no worse. It builds pages the size of
G0-dev from G0's generator (`bench/g0.py` on `frontier-benchmark-b1`, copied byte for byte from
commit `70bc407` into `src/pipeline/printed/g0.py`, its sha256 checked on every run) with Niles's
seed 20261104, never one of G0's: PREREG holds G0's dev, test and held-back seeds out of training
and tuning. Each page is rendered as the package renders a page (200 dpi) and every word cut with
`word_crop_px` from the generator's box, labelled `struck` if it has a struck span:

```bash
uv run --project src/pipeline/printed python -m src.pipeline.printed --out data/printed
```

It writes `crops.jsonl` beside `crops/`, as `hwg` does, each row with the word's `strike_type`
(G0's E1-E6) and `style` (S1-S7) and all its G0 `strata`, which also mark the live decoys (N2,
N2b and N3), and `manifest.json` with the generator's commit and sha256, the seed and each page's
PDF sha256. In a container: `python -m pipeline.printed --out /data/printed`. The build is the
same on macOS and on Linux (arm64 and amd64), PDFs and pixels alike. It is for evaluation only.

## Training data: printtrain

`printtrain` builds the print `train` learns from, since `printed` showed print getting worse after
recipe 1: G0's generator with the cut `printed` uses, from Niles's seed 20261106 (never the
check's 20261104, nor one of G0's), to G0-test's quotas. A running head or a page number cuts the
same pixels under any seed, so it builds the check again in-process and leaves out every crop the
check also cuts (880 of them), recording the digest of what it left out:

```bash
uv run --project src/pipeline/printed python -m src.pipeline.printtrain --out data/printtrain
```

It writes what `printed` writes. In a container it runs from `printed`'s image:
`python -m pipeline.printtrain --out /data/printtrain`. macOS and arm64 Linux build it byte for
byte alike, but amd64 Linux rasterizes 6 of its 16,632 crops a little differently from the same
PDFs (up to 17 grey levels, on 1 to 2% of their pixels); the pixel hashes in `crops.jsonl` record
which crops a `train` run learned from.

## Training: train

`train` fine-tunes StrikeNet, the package's own net (`cnn._build_torch_net` in the pinned 0.14.0),
from the shipped weights, sets the new model's thresholds on held-out writers, and scores the
shipped model and the new one on `hwg`'s validation writers and on `printed`:

```bash
uv run --project src/pipeline/train python -m src.pipeline.train --in data/hwg \
    --printed data/printed --print-train data/printtrain --out data/train
```

It follows recipe 2. Eight of `hwg`'s training writers, drawn once with Niles's seed
20261105 into `heldout.json`, never reach the fit: their crops, scored through the exported ONNX by
the package's loader, set the new model's `p_hi` and `p_lo` in its meta. `p_hi` is the highest
threshold at which the new model catches as many of their real strikes as the shipped model does at
0.85, in each source (written's, GoBo's), on p rounded to 3 decimals as the package calls; `p_lo`
matches the shipped model's clean calls at 0.15 the same way. A calibration set the shipped model
catches none of is refused. The other 29 writers and `printtrain` make up the fit. Each batch of
`--batch` crops takes `--print-per-batch` print crops, stratified within each class, and the rest
from `hwg`: uniformly (`--real uniform`), or `--real N` of them from the real crops
(`--written-clean` of those from written's clean words); `--reink` inks HWG's near-black synthetic
strikes as dark as their word, and `--augment` varies ink, blur, noise and a vertical shift. Adam
runs `--steps` steps from `--lr`, decayed to 0 along a cosine, with plain BCE; BatchNorm stays the
identity the shipped file folded into its convs, and `--seed` seeds every draw. The defaults are
the recipe `tune` chose (below): 24 print crops, 24 real crops (a quarter of them written's clean
words) and 16 synthetic ones a batch, re-inked and augmented, for 2,600 steps. `--limit N` draws at
most N crops of each input but the calibration writers' for a quick run, and `--steps 0` trains
nothing and scores the shipped model alone. A crop by one of G3's test writers, a writer the
held-out draw never saw, and a `printtrain` built against another check are refused. Each choice,
and when it was made, is in the fine-tune's
[decision record](../../experiments/2026-11-04-fine-tune-decisions.md).

It writes `strike_verdict_cnn.onnx` and its `.meta.json` (point the package at them with
`PDF_STRIKETHROUGH_MODEL_DIR`), `metrics.json` and `manifest.json` (the inputs' sha256s, the
parameters, the commit and the W&B run). `metrics.json` reports each model at its thresholds, by
source and class, per writer, AUC by source and `printed` by stratum, then `rule`: each clause of
recipe 2's rule (the new model at its `p_hi` against the shipped model at 0.85, as it ships) with
the crops it counts and whether it holds, and `beats`. `thresholds` records how `p_hi` was matched
(each source's threshold, the pooled one and each writer's own) and the package's conformal
thresholds for both models. `reported` holds the same clauses with the new model at the pooled
match and with both models at their conformal thresholds, and recipe 1's rule. The run logs to W&B
(`tracking.py`), offline into `<out>/wandb/` without `WANDB_API_KEY`; `wandb sync` uploads it,
before a rerun replaces `--out`.

In a container, with `GIT_COMMIT` set and the key for an online run:

```bash
python -m pipeline.train --in /data/hwg --printed /data/printed --print-train /data/printtrain \
    --out /data/train
```

torch comes from PyTorch's CPU-only index, so the Linux image carries no CUDA. The tests need it
too, and run in this environment, as in CI:
`uv run --project src/pipeline/train pytest tests/pipeline/test_train.py`.

Its one verdict run, at `a087b6b` on this Mac, does not beat the shipped model. At its `p_hi`,
0.654, it catches 345 of written's 384 real strikes on `hwg`'s validation writers, where the rule
asks for 350; every other clause holds. The
[experiment log](../../experiments/2026-11-04-fine-tune.md) has all three recipes' results, side by
side.

### Choosing the recipe: tune

`tune` runs recipe 2's search from a clean checkout: each config trains three times, on two of
the folds `heldout.json` deals the 29 fit writers into (and two thirds of `printtrain`'s pages),
and is scored on the third, never on `val/`, `printed` or the calibration writers, at a threshold
matched on that fold's writers as `train` matches `p_hi`. It writes each
config to `<out>/configs/` as it ends, which a rerun with the same code reuses, and `tune.json`
with every config, each stage's decision and the recipe chosen:

```bash
uv run --project src/pipeline/train python -m src.pipeline.train.tune --in data/hwg \
    --print-train data/printtrain --out data/tune
```

On this Mac, at `cfcf8ac`, it took 45 minutes at 6.7 GB and chose `4-steps2600`, `train`'s
defaults. Out of fold, at thresholds matched on each fold, it called 1 of written's 84 clean words
struck and 5,876 of GoBo's 20,363, where the shipped model at 0.85 calls 34 and 8,549, and 24 of
13,229 live print words and 6 of 1,790 decoys, where the shipped model calls 6 and 4. The
[experiment log](../../experiments/2026-11-04-fine-tune.md) records each stage's decision.
`tune.BASE` stays the search's config 0.

### Recipe 3's check: simulate

`simulate` decided whether recipe 3, with more written calibration writers, was worth a new held-out
draw. On recipe 2's 29 fit writers alone, never `val/`, `printed` or the calibration writers, it
estimates how often the chosen recipe beats the shipped model under rule v2 with k = 2, 3 or 4
written calibration writers. Recipe 3 would go on only if the better of k = 3 and 4 passes at least
half the time and at least 10 points more often than k = 2. It refuses a dirty checkout and any
`heldout.json` but recipe 2's, and prints aggregates only:

```bash
uv run --project src/pipeline/train python -m src.pipeline.train.simulate --in data/hwg \
    --print-train data/printtrain --tune data/tune > simulate.json
```

Its one run, at `cf3715f`, took 1 hour 47 minutes and said stop: 73.3% at k = 3, against 73.7% at
k = 2. Recipe 3 ended there, so `heldout.json` and `train`'s defaults stay recipe 2's.

## The training stages on Vertex AI

MS3's evidence run chains the training stages once on Vertex AI Pipelines, with `train` as a Vertex
custom job, logged to W&B online. The stages run unchanged: each is a container that reads and
writes local folders, records its commit and inputs in its `manifest.json`, and exits 0 when done
or 2 with the reason when it refuses.

| Step | Image | Command | Writes | On a Mac |
|---|---|---|---|---|
| `hwg` | `src/pipeline/hwg/Dockerfile`, 0.55 GB | the default, `python -m pipeline.hwg --out /data/hwg` | 64,550 files, 309 MB | 31 s once the 420 MB zip is in, 320 MB of memory, about 1 GB of disk |
| `printed` | `src/pipeline/printed/Dockerfile`, 481 MB | the default, `python -m pipeline.printed --out /data/printed` | 10,333 files, 42 MB | about 10 s |
| `printtrain` | `printed`'s | `python -m pipeline.printtrain --out /data/printtrain` | 16,634 files, 68 MB | about 8 s |
| `train` | `src/pipeline/train/Dockerfile`, 1.43 GB | the default, `python -m pipeline.train --in /data/hwg --printed /data/printed --print-train /data/printtrain --out /data/train` | 9 files, 1.3 MB | 3.3 minutes at a 1.9 GB peak, on CPU |
| `gate` | `train`'s | `python -m pipeline.train.gate --in /data/train --out /data/gate` | `gate.json` and `manifest.json`, and on a pass `model/` (the ONNX and its meta) | under a second |

- **Images:** build each from the repo root for amd64, `docker build --platform linux/amd64 -f
  src/pipeline/<stage>/Dockerfile .`. Beside the app's image,
  `us-central1-docker.pkg.dev/ac215-group8/climate-data-rescue/pipeline-<stage>:<sha>` fits.
- **Order:** `hwg`, `printed` and `printtrain` need no input and can run in parallel; `train` needs
  all three, and `gate` needs `train`. On Vertex the step wrapper uploads `gate.json` beside the
  run's tars and publishes a model the gate passed to
  `gs://ac215-group8-pipeline-data/models/strikenet/<run>/`, `gate.json` last, creating each file
  and never replacing one (README, "Model validation gate").
- **Network:** `hwg` downloads its zip from zenodo.org over HTTPS, and a refused, broken or stalled
  download (no bytes for 60 s) exits 2, so a rerun is the fix. `printed` and `printtrain` need no
  network, and `train` only reaches W&B.
- **Folders:** a stage builds its `--out` in a temporary folder and renames it into place, which
  Vertex's `/gcs/` mount may refuse. Run each step on local disk and copy its folder to and from
  GCS as one tar, `gs://ac215-group8-pipeline-data/training/<run>/<stage>.tar`, as the step
  wrapper does. Copy `train`'s inputs whole, manifests included: it checks every crop against the
  hash its stage recorded, and that `printtrain` left out this check's crops.
- **Environment:** `GIT_COMMIT` on every step, since the manifests record it. `WANDB_API_KEY` on
  `train`, so it logs online: Vertex can't inject a secret as an environment variable, so the
  submit script reads the key from Secret Manager and passes it. Without the key, `train` logs
  offline into `/data/train/wandb/`. `WANDB_ENTITY` and `WANDB_PROJECT` override the team's.
- **Exit codes:** 0 is done, and for `train` and `gate` whatever the verdict. 2 is a refusal, and the last log
  line says why. Anything else is a bug.
- **What it shows:** `train`'s defaults are recipe 2, so MS3's evidence run was recipe 2's verdict
  run again. Its numbers go beside the Mac run's in
  [the experiment log](../../experiments/2026-11-04-fine-tune.md) and decided nothing. Since MS5 a
  run also starts on its own when the pipeline code or the training data changes
  (`.github/workflows/retrain.yaml`). Every run ends at the gate, and no run decides a release on
  its own (README, "Model validation gate"). Expect small differences between runs:
  torch's thread count, recorded under `torch` in the manifest, and the CPU's maths kernels reach
  the weights; some CPUs grey a few of `hwg`'s crops a level apart; and amd64 rasterizes 6 of
  `printtrain`'s differently. The pixel hashes in `crops.jsonl` record which crops a run used.
- **Evidence:** `train`'s `manifest.json` holds the W&B run's URL under `wandb`.

### Running it

`src/pipeline/vertex/` holds the pipeline (`pipeline.py`, KFP v2), its submit script and the step
wrapper, with its own `pyproject.toml` and `uv.lock` like the stages. `step.py` is layered onto
each stage image (`vertex/Dockerfile`, which adds only `google-cloud-storage` to the image's system
python); it runs the stage's own command unchanged on local disk, then moves the folder to GCS as
one tar, `gs://ac215-group8-pipeline-data/training/<run>/<stage>.tar`, and `train` fetches its
three inputs the same way, manifests included. `train` runs as a Vertex custom job
(`CustomTrainingJobOp`) on an `e2-standard-4`; the data stages are pipeline steps with the same
limits, and `gate` runs from `train`'s image. Nothing is cached, so every submit runs all five.

```bash
# 1. The three images, built by Cloud Build for amd64 and tagged by commit (about 10 minutes)
gcloud builds submit --config src/pipeline/vertex/cloudbuild.yaml \
    --substitutions _TAG=$(git rev-parse HEAD) --project ac215-group8 .

# 2. A smoke run: train --steps 0 scores the shipped model alone
uv run --project src/pipeline/vertex python -m src.pipeline.vertex.submit --train-args "--steps 0" --wait

# 3. The run itself, recipe 2 at train's defaults
uv run --project src/pipeline/vertex python -m src.pipeline.vertex.submit --wait
```

`submit` compiles the pipeline for HEAD's images (`--tag <commit>` when HEAD has moved since the
build; Vertex refuses a run whose images don't exist), names the run
`<date>-<short sha>` (`--run` for another), reads the W&B key from the Secret Manager secret
`wandb-api-key` and passes it to `train` as a pipeline parameter, submits as
`vertex-pipelines@ac215-group8.iam.gserviceaccount.com` and prints the console URL. The pipeline's
own artifacts go under `gs://ac215-group8-pipeline-data/vertex/`. `train`'s nine files also land
unpacked under `training/<run>/train/`, so `metrics.json` and `manifest.json` (with the W&B run's
URL under `wandb`) can be read without the tar:

```bash
gsutil cat gs://ac215-group8-pipeline-data/training/<run>/train/manifest.json
```

The same build and submit run in CI as `.github/workflows/retrain.yaml`, on a push to `main` that
touches the training stages or the files that define their data, or by hand with
`gh workflow run retrain.yaml` (`-f train_args="--steps 0"` for a smoke run). There the run is
named `<date>-<short sha>-<run number>`, so two runs of one commit never share a name: a published
model is never replaced, so a second publish under one name is refused. The workflow waits for the
run, then writes the verdict and each clause from `training/<run>/gate.json` to its summary on
GitHub. `tests/test_retrain_trigger.py` holds the workflow's path list to what the stage
Dockerfiles copy.

The service account needs `roles/aiplatform.user` and `roles/artifactregistry.reader` on the
project, `roles/storage.objectAdmin` on the pipeline bucket and `roles/iam.serviceAccountUser` on
itself, which is how `ac215-group8` has it. The test suite covers the wrapper and the compiled
pipeline without Google Cloud:
`uv run --project src/pipeline/vertex pytest tests/pipeline/test_vertex.py`.

Checked on 11/5 at `cbd03f2`, on this Mac emulating amd64:

- **The images** built from a clean export. `train`'s default command parses to recipe 2, its torch
  is the CPU build with no CUDA package, and its pinned hashes hold.
- **The data stages:** in their images, `hwg` (from the zip, in 76 s), `printed` (11 s) and
  `printtrain` (19 s) wrote the Mac's outputs byte for byte, but for `printtrain`'s 6 amd64 crops.
- **`train --steps 0`,** which trains nothing and scores the shipped model alone, ran on those
  outputs in 68 s at a 2.2 GB peak (page cache included). All 156 of the shipped model's numbers
  matched the verdict run's.
- **`test_train.py`** passed inside the `train` image, training loop and ONNX export included: 132
  tests as an unprivileged user. As root, one check of `tune` can't fail, since root writes through
  a read-only folder.

Training at full size in a container is left to the evidence run itself, the one rerun recipe 2's
plan allows.

Run on 11/9 from main's `3ab73f9` images, after a smoke run with `--steps 0` (`smoke3-3ab73f9`): the
run `2026-11-10-3ab73f9` succeeded end to end. The data steps took 1 to 4 minutes each, mostly
Vertex's provisioning (`hwg` wrote its 418 MB tar without a download retry), and `train` 13 minutes
on the `e2-standard-4` with torch at 2 threads, download and upload included. Its `metrics.json`
matches the Mac's verdict run on every count, down to `p_hi` 0.654 and the one failing clause,
while its ONNX differs in its bits; the
[experiment log](../../experiments/2026-11-04-fine-tune.md#the-verdict-run-on-vertex-ai-119) has
the numbers and the W&B run.
