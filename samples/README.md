# Pipeline Samples

Sample outputs from one run of `docker compose up`, showing one page's artifacts through the
full pipeline (ingest → preprocess → baseline → evaluate).

## Data source

The input data comes from the
[UoS Data Rescue](https://doi.org/10.5281/zenodo.15730546) dataset (CC-BY 4.0),
created by the University of Southampton.

## Contents

After running the pipeline, copy one page's trace here:

```bash
PAGE=Tennessee-BB-43-1946-01_10

cp data/ingest/uos/pages/${PAGE}.jpg samples/
cp data/preprocess/pages/${PAGE}.png samples/
cp -r data/preprocess/crops/${PAGE}/ samples/${PAGE}/
cp data/evaluate/metrics.json samples/
cp data/evaluate/hist.png samples/
```

Capture the compose log:

```bash
GIT_COMMIT=$(git rev-parse HEAD) docker compose up --build 2>&1 | tee samples/compose.log
```
