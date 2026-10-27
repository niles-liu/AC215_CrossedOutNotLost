# Labeling

Hand labels are made in [Label Studio](https://labelstud.io), as in the course's data-labeling
tutorial (`dlops-io/data-labeling`), running beside the pipeline in `docker-compose.yml`. This
folder turns the pipeline's output into Label Studio tasks, sets a project up, and reads the
labels back.

| Project | Config | What gets labelled |
|---|---|---|
| Z0 audit | `configs/z0-cells.xml` | All 835 cells Z0 scored, its 36 flags among them: struck or not, and what else crosses it |
| G4 (draft) | `configs/g4-cells.xml` | The frontier benchmark's logbook pages: a box per dry-bulb cell with its row, values, correction and strike type |

## Set up once

1. Start Docker Desktop.
2. In `.env`, set `LABEL_STUDIO_USERNAME` (an email), `LABEL_STUDIO_PASSWORD`, and
   `LABEL_STUDIO_USER_TOKEN` (any long random string, e.g. `openssl rand -hex 20`), and `DATA_DIR`
   if the pipeline's output isn't in `./data`. Label Studio reads these on its first start only.
3. Start it, and leave it running while you label:

   ```bash
   docker compose --profile labeling up -d label-studio
   ```

   It serves on http://localhost:8080, on this machine only. Later, `docker start
   ac215-label-studio` and `docker stop ac215-label-studio` work from anywhere. Its database lives
   in the `ac215-label-studio` Docker volume, so labels survive restarts and are shared by every
   checkout; `docker volume rm ac215-label-studio` deletes them.

## Z0's audit

Every cell Z0 scored is labelled, not a sample. A trial ruling filter (uncommitted, not yet on
`main`) drops 19 of Z0's 36 flags and adds 12, none of which the old sample of the flags and
100 random cells held; and when strikes are rare, 100 random cells can't bound the misses (none
struck in 100 still allows about 30 among the 799 unflagged). The labels are a **test set**: from
10/27 nothing is trained, tuned or selected on these 40 pages (`CLAUDE.md`, held-out data). The
ruling filter's settings were picked on them on 10/24, so its score here will be optimistic.

The tasks come from Z0's unfiltered run (commit `34d5313`; `src/pipeline` is unchanged since).
From the repo root, with the pipeline's output and ingest's scans in `data/`:

```bash
set -a; . ./.env; set +a
uv run python -m src.labeling z0-tasks --baseline data/baseline --preprocess data/preprocess \
    --pages data/ingest/uos/pages --all --out data/labels/z0
uv run python -m src.labeling setup --title "Z0 audit" --config src/labeling/configs/z0-cells.xml \
    --tasks data/labels/z0/tasks.json --storage labels/z0/images
```

`z0-tasks` writes `tasks.json`, `key.json` and `images/`: `crops/`, each cell exactly as the CNN
scored it, and `context/`, the same cell boxed on the scan with the rows above and below and a
cell's width either side. It checks each scan against the sha256 preprocess recorded, and won't
replace an existing `key.json` without `--force`; a project imported from the old tasks then has to
be made again. The task order comes from a seed drawn fresh for each build and kept only in
`key.json`: Label Studio keeps that order, and a seed in the code could be replayed to find the
flags. Local-files URLs are relative to `--data-root`, which defaults to `DATA_DIR`, as in
`docker-compose.yml`.

Then label at http://localhost:8080: keys 1, 2 and 3 pick Struck, Not struck and Can't tell. Flags
and the other cells are shuffled together, and no task shows a score.

- **Struck:** a line or mark drawn through the reading to cancel it, through all of it or part
  (one digit of two).
- **Not struck:** anything else. Tick what crosses it: printed ruling, a cell border, ink from
  another row, show-through, an archivist's mark. A digit written over another is not a strike;
  tick "Overwritten digit", so overwrites can be counted.
- **Can't tell:** only when neither image settles it. It is left out of the rates and counted.
- When the crop is ambiguous, the context decides. A printed line, straight and in line with the
  rules above and below, is ruling; a hand-drawn line is a strike even when it runs across the row.

Who labels is still open (ROADMAP.md). Two independent passes need two Label Studio instances, one
on each labeller's machine: an instance shows every project to every account. Export each pass
into its own folder with a copy of `key.json`, and run `z0-summary` on each. Labellers leave
`key.json` unopened until the labels are in. Whoever made Z0's visual pass over its flags
(`experiments/2026-10-18-z0-uos.md`) has seen all 36, and three of these cells appear with their
scores in the MS2 deck (`docs/slides/ms2/main.tex`); say so when reporting. Then:

```bash
uv run python -m src.labeling export --title "Z0 audit" --out data/labels/z0/export.json
uv run python -m src.labeling z0-summary --labels data/labels/z0
```

`z0-summary` writes `labels.jsonl` (one row per labelled cell) and `summary.json`: Z0's precision
on its flags and the share of struck cells among those it didn't flag (clean or unsure), each with
a 95% interval. `key.json` records which cells are flags, the seed, and the baseline run the tasks
came from (its commit, data version and the sha256 of `scores.jsonl`). `labels.jsonl` holds every
cell's label by id, so a later run can be scored on the same cells (no command does that yet).

Once every pass is in, version the labels with DVC so the rest of the team can pull them:

```bash
dvc add data/labels/z0
dvc push
git add data/labels/z0.dvc
```

Z0's scans are already versioned with DVC (`data/ingest.dvc`); its labels join them in the
pipeline's remote, and nothing trains on either. (`data/ingest` also needs its initial `dvc push`;
see ROADMAP.md.)

## G4

The config is a draft for G4's addendum (`PREREG.md`, "G3 and G4"); fix it there before anyone
labels. G4's pages are chosen and labelled by a person with no arm's output in view: no
pre-annotations, no model scores, and no Claude session choosing or screening pages, since the
Claude models are arms. G4's images go to `gs://ac215-group8-label-studio/g4/crops/`, separate
from Z0 and from the pipeline bucket, so G4's held-out data never enters the DVC remote. As in Z0,
a digit written over another is not a strike: the draft records it as the state "Overwritten". Its
strike types are HWG's nine (one or more horizontal lines, one or more oblique ones, crossed,
circled, wavy, zigzag, blackened), which cover the project SOW's O2 types (single, double, wavy,
zigzag), so G3 and G4 compare type by type.

## Storage on GCS

Run `src/labeling/setup_gcs.sh` once to create the service account, bucket and CORS configuration.
It creates:

- **Label bucket**: `gs://ac215-group8-label-studio`, which holds the uploaded images
  (path-addressed). It is separate from the pipeline's DVC remote
  (`gs://ac215-group8-pipeline-data`), so G4's held-out data never enters the training path.
- **Service account**: `label-studio@ac215-group8.iam.gserviceaccount.com`, with Object Admin and
  Legacy Bucket Reader on the label bucket only (Label Studio reads the bucket itself when it adds
  the storage and when it signs each image URL).
- **Key**: `../secrets/label-studio-sa.json` (outside the repo)

To label from the bucket, build the tasks with GCS URLs, upload `images/` to the audit's own
prefix (`z0-audit`, so no later pipeline upload overwrites what was labelled), then set up the
project with `--gcs-bucket`:

```bash
uv run python -m src.labeling z0-tasks --baseline data/baseline --preprocess data/preprocess \
    --pages data/ingest/uos/pages --all --out data/labels/z0 --gcs-bucket ac215-group8-label-studio
gsutil -m rsync -r data/labels/z0/images gs://ac215-group8-label-studio/z0-audit
uv run python -m src.labeling setup --title "Z0 audit" --config src/labeling/configs/z0-cells.xml \
    --tasks data/labels/z0/tasks.json --storage z0-audit \
    --gcs-bucket ac215-group8-label-studio --gcs-credentials ../secrets/label-studio-sa.json
```

Tasks come only from `tasks.json`. Sync on the storage imports nothing as set up; with "Scan all
sub-folders" ticked it would add all 1,670 images as tasks of their own, so leave it off.
Labelling works locally without any of this.
