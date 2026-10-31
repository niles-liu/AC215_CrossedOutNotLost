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

## Held-out data

`g4_ineligible.json` lists the pages Z0 has scored. Their flags have been seen, so none can be
labelled blind for the frontier benchmark's logbook set G4. Add pages to it whenever a run covers
new ones.
