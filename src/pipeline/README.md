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
   `python -m pipeline.hwg --out /data/hwg`, which downloads the zip.

Each `crops.jsonl` row carries `pixels_sha256`, so the manifest's hash of `crops.jsonl` pins every
crop. The pixels depend a little on the machine: the package greys a colour image with
floating-point math that macOS and Linux round differently, so about 1 crop in 60 (HWG's colour
ones) comes out a grey level apart. The hash records which crops a training run used.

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

## Training: train

`train` fine-tunes StrikeNet, the package's own net (`cnn._build_torch_net` in the pinned 0.14.0),
from the shipped weights on `hwg`'s training writers, and scores the shipped model and the new
one on `hwg`'s validation writers and on `printed`:

```bash
uv run --project src/pipeline/train python -m src.pipeline.train --in data/hwg \
    --printed data/printed --out data/train
```

Its defaults were fixed before the first run: `--epochs 3`, `--lr 1e-4` (ROADMAP.md's), and the
package's own training script's `--batch 64` and `--seed 0`. Nothing is chosen on the crops the
comparison uses. Adam trains every weight but BatchNorm's with plain BCE, no augmentation and no
early stopping, and BatchNorm stays the identity the shipped file folded into its convs.
`--limit N` draws at most N crops of each input for a quick run, and `--epochs 0` trains nothing
and scores the shipped model alone. Every crop's writer must be in `split.json`, in the part its
folder names: a crop by one of G3's test writers is refused.

It writes `strike_verdict_cnn.onnx` and its `.meta.json` (the shipped meta but for `version`;
point the package at them with `PDF_STRIKETHROUGH_MODEL_DIR`), `metrics.json` and
`manifest.json` (the inputs' sha256s, the parameters, the commit and the W&B run). `metrics.json`
reports both models by source and class, per writer, AUC by source and `printed` by stratum,
then `rule`: each clause of ROADMAP.md's rule for beating the shipped model with the crops it
counts and whether it holds, and `beats`. The run logs to W&B (`tracking.py`), offline into
`<out>/wandb/` without `WANDB_API_KEY`; `wandb sync` uploads it, before a rerun replaces `--out`.

In a container, with `GIT_COMMIT` set and the key for an online run:

```bash
python -m pipeline.train --in /data/hwg --printed /data/printed --out /data/train
```

torch comes from PyTorch's CPU-only index, so the Linux image carries no CUDA. The tests need it
too, and run in this environment, as in CI:
`uv run --project src/pipeline/train pytest tests/pipeline/test_train.py`.
