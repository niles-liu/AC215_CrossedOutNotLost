# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-10. Each item has one owner.
Notes under an item come from a review of the repo on 11/1, from checks of HWG and the shipped
model on 11/3, from the training runs of 11/4 (in `experiments/`), from a check of the repo and
`ac215-group8` on 11/7, and from Wilson's Cloud Run and Vertex work of 11/9.

- **Wilson:** done. MS3's training, pipeline and serverless boxes all landed on 11/9 (PR #28):
  one Vertex AI Pipelines run, `2026-11-10-3ab73f9`, with `train` a Vertex custom job logged to
  W&B; Cloud Run serving the API at `https://climate-data-rescue-407207039939.us-central1.run.app`,
  deployed by CI from `cloudrun/service.yaml`, with GKE retired; README, `MONITORING.md`, `API.md`
  and `openapi.yaml` updated. The two screenshots, `docs/evidence/cloud-run-curl.png` and
  `docs/evidence/wandb-train-run.png`, are in PR #26.
- **Vivian:**
  - PR #26, the benchmark tab: Niles's three review changes are in (0.14.2 package rows at
    `df1323e`, `main`'s README lines), with `openapi.yaml` regenerated for the new title and
    metrics schema and the two evidence screenshots; CI passes. Left: Niles's approval, then merge.
  - A clean-checkout check on her laptop of README's MS3 sections: the tests, the app with no
    cloud credentials and the pipeline. Fix the docs, or file what breaks, by Mon 11/9.
    - Note: `uv sync` fails on an Intel Mac: onnxruntime 1.31.0 has no `macosx_x86_64` wheel, so
      neither the tests nor `uv run uvicorn` start there. File it, or have README say so.
    - Note: the pipeline from a clean clone is not yet tried, nor #26's "Run the app locally" as
      written.
  - The MS3 deck (`docs/slides/ms3/main.tex`), drafted but not committed. Its one placeholder, the
    W&B screenshot, can now use `docs/evidence/wandb-train-run.png`.
    - Note: the fine-tune's results are in `experiments/2026-11-04-fine-tune.md`, Niles's whole
      delivery for the deck: its numbers, and any chart made from its tables.
- **All:** on Mon 11/9 each owner walks the other two through their part; run-through Tue 11/10;
  `milestone3` at `main`'s final commit on Wed 11/11, and its hash on Canvas by Thu 11/12.

Moved to MS4, the frontend milestone: the upload worker and the text as reviewed in the export
(each file's result saved with package 0.14.0's `page_words`, rebuilt with `render_text`) (Niles);
the whole review API (batch list, items, page images, decisions, undo, export) and its frontend, to
the contract in `model/review.py` (Vivian); the upload flow pointed at the real `/api/detect`;
`pytest-cov` toward MS4's 50%.

Cut: Z0's hand-label audit. `src/labeling/` stays as tooling, though its README still reads as if
the audit were owed. Also cut from MS3: a separate `score` stage (`train` scores both models, and
MS5's deploy gate is where one belongs) and `train --smoke`'s self-drawn crops (`--limit` covers
quick runs). Also cut: a package release with fine-tuned weights, since MS3's fine-tune did not beat
the shipped model.
