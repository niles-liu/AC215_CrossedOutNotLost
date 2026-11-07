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
