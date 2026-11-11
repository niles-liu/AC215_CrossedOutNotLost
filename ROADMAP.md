# Roadmap

What is open for MS3, due Thu 11/12 at 10:00 PM ET, as of 2026-11-10. Each item has one owner.

- **Vivian:**
  - The MS3 deck in `docs/slides/ms3/`, for Thu 11/12. The fine-tune's numbers, and any chart made
    from its tables, are in `experiments/2026-11-04-fine-tune.md`; the W&B and Cloud Run
    screenshots are in `docs/evidence/`.
  - A clean-checkout run of README's tests and backend. Her Intel Mac can't install onnxruntime
    1.31.0 (no `macosx_x86_64` wheel), so it runs on Apple Silicon, Linux or a Linux container.
- **Niles:** `milestone3`'s full hash on Canvas by Thu 11/12, 10:00 PM ET. The branch is cut at
  `main` as of 11/10; if a graded file changes on `main` before the deadline, move `milestone3` to
  it and submit the new hash.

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
