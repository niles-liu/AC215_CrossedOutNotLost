# Labeling

Hand labels are made in [Label Studio](https://labelstud.io), as in the course's data-labeling
tutorial (`dlops-io/data-labeling`), running beside the pipeline in `docker-compose.yml`. This
folder turns the pipeline's output into Label Studio tasks, sets a project up, and reads the
labels back.

| Project | Config | What gets labelled |
|---|---|---|
| Z0 audit | `configs/z0-cells.xml` | Every cell Z0 flagged plus 100 random unflagged ones: struck or not, and what else crosses it |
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

From the repo root, with the pipeline's output in `data/`:

```bash
set -a; . ./.env; set +a
uv run python -m src.labeling z0-tasks --baseline data/baseline --preprocess data/preprocess --out data/labels/z0
uv run python -m src.labeling setup --title "Z0 audit" --config src/labeling/configs/z0-cells.xml \
    --tasks data/labels/z0/tasks.json --storage preprocess/crops
```

Then label at http://localhost:8080: keys 1, 2 and 3 pick Struck, Not struck and Can't tell. The
crop is exactly what the CNN scored. Flags and sampled cells are shuffled together, and no task
shows a score. When you're done:

```bash
uv run python -m src.labeling export --title "Z0 audit" --out data/labels/z0/export.json
uv run python -m src.labeling z0-summary --labels data/labels/z0
```

`z0-summary` writes `labels.jsonl` (one row per labelled cell) and `summary.json`: Z0's precision
on its flags and the share of struck cells among those it didn't flag, each with a 95% interval.
`key.json` records which cells are flags, the sample's seed, and the baseline run the tasks came
from (its commit, data version and the sha256 of `scores.jsonl`).

Version the labels with DVC so the rest of the team can pull them:

```bash
dvc add data/labels/z0
dvc push
git add data/labels/z0.dvc data/labels/.gitignore
```

(`data/ingest` also needs its initial `dvc push` — see ROADMAP.md.)

## G4

The config is a draft for G4's addendum (`PREREG.md`, "G3 and G4"); fix it there before anyone
labels. G4's pages are chosen and labelled by a person with no arm's output in view: no
pre-annotations, no model scores, and no Claude session choosing or screening pages, since the
Claude models are arms. G4's images go to `gs://ac215-group8-label-studio/g4/crops/`, separate
from Z0 and from the pipeline bucket, so held-out data never enters the DVC remote.

## Storage on GCS

Run `src/labeling/setup_gcs.sh` once to create the service account, bucket and CORS configuration.
It creates:

- **Label bucket**: `gs://ac215-group8-label-studio` — holds both uploaded crop images
  (path-addressed) and Label Studio annotations. This is separate from the pipeline's DVC remote
  (`gs://ac215-group8-pipeline-data`), so held-out data never enters the training path.
- **Service account**: `label-studio@ac215-group8.iam.gserviceaccount.com`, with Object Admin on
  the label bucket only.
- **Key**: `../secrets/label-studio-sa.json` (outside the repo)

Upload the crops to the label bucket at their working-tree paths, then set up the project with
`--gcs-bucket`:

```bash
gsutil -m rsync -r data/preprocess/crops gs://ac215-group8-label-studio/preprocess/crops
uv run python -m src.labeling setup --title "Z0 audit" --config src/labeling/configs/z0-cells.xml \
    --tasks data/labels/z0/tasks.json --storage preprocess/crops \
    --gcs-bucket ac215-group8-label-studio --gcs-credentials ../secrets/label-studio-sa.json
```

Labelling works locally without any of this.
