"""What each stage sends (PREREG.md, Prompts and Operations), and what prereg-1 freezes.

    python -m bench plans draw        # the dev pages (seed 20261013) -> config/dev_pages.json
    python -m bench plans show <stage>
    python -m bench plans freeze      # every TBD (B1) that is data -> config/prereg1.json

Stages: smoke and smoke-batch (stage B1), pilot, ladder, ladder-tiled, paraphrases, flagship-check,
repeats and ablation (B2), canary-1 to canary-4 (three at the start of a model's test window, one
at its end), test, fable, qa and latency (B3), and b4. The repeats and the effort ablation, sent
together, answer an identical request once (SHARED): the ablation's runs at high are the repeats'.
"""

import functools
import json
import random
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from bench.common import (
    CONFIG, DATA, GT, PREREG1, SETS, config, guard_test_pages, harness_commit, load_pages,
    read_jsonl, seed, sha256_bytes,
)  # fmt: skip
from bench.stats import largest_remainder

DEV_PAGES = CONFIG / "dev_pages.json"
DRAWS = (("pilot", 30), ("ladder", 20), ("repeats", 20), ("canary", 10))
FABLE_PAGES, QA_ITEMS, LATENCY_PAGES = 50, 40, 30
SEQUENTIAL = {"smoke", "latency"}
# every other stage sends its own: the ladder's R2 too, as R-best compares it with rungs sent then
SHARED = ("repeats", "ablation")


@dataclass(frozen=True)
class Cell:
    """One arm: a model at one prompt, input and setting. `rung` is R0–R6, QA-R0/QA-R1 (the QA
    probe's two framings), M+P or P→M; `input` is C1, C1p (C1′), C2, C2-tiled, C1-scan (the
    smoke test's image-only PDF) or text."""

    model: str
    rung: str
    input: str
    para: int = 0
    effort: str = "high"
    repeat: int = 0

    @property
    def arm(self) -> str:
        parts = [self.model, self.rung, self.input]
        if self.para:
            parts.append(f"p{self.para}")
        if self.effort != "high":
            parts.append(self.effort)
        if self.repeat:
            parts.append(f"r{self.repeat}")
        return ":".join(parts)


@dataclass(frozen=True)
class Item:
    cell: Cell
    page_id: str
    qa_id: str | None = None


def _split_draw(rng: random.Random, a: list[str], b: list[str], n: int) -> tuple[list, list]:
    """n pages split evenly between two sets, either filling the other's shortfall."""
    na = min(len(a), n - min(len(b), n // 2))
    nb = min(len(b), n - na)
    return sorted(rng.sample(sorted(a), na)), sorted(rng.sample(sorted(b), nb))


def draw_dev() -> dict[str, list[str]]:
    """PREREG, Prompts: the pilot's 30 pages, half G0-dev and half G1-dev, then from those 30 the
    ladder's, the repeats' (the effort ablation's too) and the canary's, each split evenly."""
    rng = random.Random(seed("dev_pages"))
    g0 = [p["page_id"] for p in load_pages("G0", split="dev")]
    g1 = [p["page_id"] for p in load_pages("G1", split="dev")]
    a, b = _split_draw(rng, g0, g1, 30)
    out = {"pilot": a + b}
    for name, n in DRAWS[1:]:
        x, y = _split_draw(rng, a, b, n)
        out[name] = x + y
    return out


def dev_pages() -> dict[str, list[str]]:
    if not DEV_PAGES.exists():
        raise FileNotFoundError("no dev pages; run `python -m bench plans draw`")
    return json.loads(DEV_PAGES.read_text(encoding="utf-8"))


def choice(provider: str, key: str) -> str:
    value = config("choices")[provider][key]
    if value.startswith("TBD"):
        raise ValueError(f"{provider}'s {key} is not chosen yet (config/choices.toml)")
    return value


def dropped() -> list[str]:
    """The cells dropped for the cap (PREREG, Operations): `dropped` in config/budget.toml, which
    must be the first items of its `drop_order`, in that order."""
    budget = config("budget")
    out, order = budget.get("dropped", []), budget["drop_order"]
    if out != order[: len(out)]:
        raise ValueError(f"config/budget.toml: `dropped` must start drop_order, in order: {order}")
    return out


def _subset(rng: random.Random, pages: list[dict], n: int) -> list[str]:
    """n pages stratified by set, in proportion to each set's size."""
    sets = sorted({p["set"] for p in pages})
    by_set = [sorted(p["page_id"] for p in pages if p["set"] == s) for s in sets]
    shares = largest_remainder([len(x) for x in by_set], min(n, len(pages)))
    return [pid for ids, k in zip(by_set, shares) for pid in sorted(rng.sample(ids, k))]


def items(stage: str) -> list[Item]:
    """Every (cell, page) the stage sends, in a fixed order."""
    models = config("models")
    role = {k: m["role"] for k, m in models.items()}
    prov = {k: m["provider"] for k, m in models.items()}
    ladder = [k for k in models if role[k] == "ladder"]
    flagships = [k for k in models if role[k] == "flagship"]
    runnable = [k for k in models if role[k] != "ceiling"]
    out: list[Item] = []

    def add(pages, cells) -> None:
        out.extend(Item(c, p) for c in cells for p in pages)

    def best(k: str) -> str:
        return choice(prov[k], "rbest")

    if stage == "smoke":  # every route a later dry run prices, once per model
        page = dev_pages()["pilot"][0]
        for k in models:
            cells = [Cell(k, "R0", i) for i in ("C2", "C1", "C1p", "C2-tiled")]
            cells += [Cell(k, "R6", "C2"), Cell(k, "R6", "C2-tiled")]
            cells += [Cell(k, "R0", "C1-scan")] * (prov[k] == "xai")
            cells += [Cell(k, "R0", "C2", effort="low")] * (role[k] == "ladder")  # the ablation's
            cells += [Cell(k, "M+P", "C2"), Cell(k, "P→M", "text")] * (role[k] == "flagship")
            add([page], cells)
    elif stage == "smoke-batch":  # PREREG, stage B1 step 1: an image and a PDF, batched or at Flex
        add(dev_pages()["pilot"][:1], [Cell(k, "R0", i) for k in models
                                       if mode(stage, models[k]) != "sequential"
                                       for i in ("C2", "C1")])  # fmt: skip
    elif stage == "pilot":
        add(dev_pages()["pilot"], [Cell(k, "R2", "C2") for k in ladder])
    elif stage == "ladder":  # R-best is chosen on C2, then tried on C2-tiled (ladder-tiled)
        add(dev_pages()["ladder"], [Cell(k, f"R{i}", "C2") for k in ladder for i in range(7)])
    elif stage == "ladder-tiled":
        add(dev_pages()["ladder"], [Cell(k, best(k), "C2-tiled") for k in ladder])
    elif stage == "paraphrases":
        add(dev_pages()["ladder"], [Cell(k, r, "C2", para=p) for k in ladder
                                    for r in dict.fromkeys(("R0", "R1", best(k))) for p in (1, 2, 3)])  # fmt: skip
    elif stage == "flagship-check":  # a runner-up of `none`: R-best alone qualified, or none did
        add(dev_pages()["ladder"], [Cell(k, r, "C2") for k in flagships
                                    for r in (choice(prov[k], x) for x in ("rbest", "runner_up"))
                                    if r != "none"])  # fmt: skip
    elif stage == "repeats":
        add(dev_pages()["repeats"], [Cell(k, r, "C2", repeat=n) for k in ladder
                                     for r in dict.fromkeys(("R0", best(k))) for n in (1, 2, 3)])  # fmt: skip
    elif stage == "ablation":  # low effort against the repeats' three runs at high, reused
        add(dev_pages()["repeats"], [Cell(k, best(k), "C2", **x) for k in ladder
                                     for x in ({"repeat": 1}, {"repeat": 2}, {"repeat": 3},
                                               {"effort": "low"})])  # fmt: skip
    elif stage.startswith("canary-"):
        n = int(stage.removeprefix("canary-"))
        add(dev_pages()["canary"], [Cell(k, "R0", "C2", repeat=n) for k in models])  # Fable too
    elif stage == "test":
        pages = [p["page_id"] for p in test_pages()]
        scans = [p["page_id"] for p in g5_pages()]
        paraphrases = "test:R1 paraphrases" not in dropped()
        for k in runnable:
            r = best(k)
            tiled = [Cell(k, r, "C2-tiled")] * (choice(prov[k], "image") == "C2-tiled")
            cells = [
                Cell(k, x, inp) for x in dict.fromkeys(("R0", "R1", r)) for inp in ("C1", "C2")
                if inp == "C2" or x == "R0" or prov[k] != "xai"  # xAI's PDF route is a text search
            ]  # fmt: skip
            cells.append(Cell(k, "R0", "C1p"))
            cells += tiled  # only where the provider chose it
            if role[k] == "flagship" and paraphrases:  # endpoint 2's wording check
                cells += [Cell(k, "R1", "C2", para=p) for p in (1, 2, 3)]
            add(pages, cells)
            add(scans, [Cell(k, x, "C2") for x in dict.fromkeys(("R0", r))] + tiled)
    elif stage in ("fable", "qa") and stage in dropped():
        pass  # dropped for the cap
    elif stage == "fable":
        rng = random.Random(seed("fable_subset"))
        pages = _subset(rng, test_pages(), FABLE_PAGES)
        for k in (k for k in models if role[k] == "ceiling"):
            add(pages, [Cell(k, x, "C2") for x in dict.fromkeys(("R0", "R1", best(k)))])
    elif stage == "qa":
        qa = read_jsonl(GT / "G0-qa.jsonl")
        test_ids = {p["page_id"] for p in test_pages() if p["set"] == "G0"}
        pool = sorted((q for q in qa if q["page_id"] in test_ids), key=lambda q: q["qa_id"])
        picks = random.Random(seed("qa_probe")).sample(pool, min(QA_ITEMS, len(pool)))
        for k in flagships:
            out.extend(Item(Cell(k, f"QA-{f}", "C2"), q["page_id"], q["qa_id"])
                       for f in ("R0", "R1") for q in picks)  # fmt: skip
    elif stage == "latency":  # every test set, G5 included
        rng = random.Random(seed("latency"))
        pages = _subset(rng, test_pages() + g5_pages(), LATENCY_PAGES)
        add(pages, [Cell(k, best(k), "C2") for k in runnable])  # the prompt the app would use
    elif stage == "b4":
        pages = [p["page_id"] for p in test_pages()]
        add(pages, [c for k in flagships for c in (Cell(k, "M+P", "C2"), Cell(k, "P→M", "text"))])
    else:
        raise ValueError(f"unknown stage {stage!r}")
    splits = _splits()
    guard_test_pages({"split": splits[i.page_id]} for i in out)  # dev_pages.json included
    return out


@functools.cache
def _splits() -> dict[str, str]:
    return {p["page_id"]: p["split"] for p in load_pages(*SETS)}


def test_pages() -> list[dict]:
    """G0–G2's test pages; G5's run their own cells (g5_pages)."""
    pages = load_pages("G0", "G1", "G2", split="test")
    guard_test_pages(pages)
    return pages


def g5_pages() -> list[dict]:
    pages = load_pages("G5")
    guard_test_pages(pages)
    return pages


def mode(stage: str, model: dict) -> str:
    """How a stage sends a model's requests: batch; flex, Azure's half-price tier for GPT-6, sent
    like sequential requests; or sequential, at the standard tier (the smoke test and latency)."""
    if stage in SEQUENTIAL:
        return "sequential"
    if model.get("service_tier") == "flex":
        return "flex"
    return "batch" if model["batch"] else "sequential"


# ------------------------------------------------------------------------------------- freezing


def freeze() -> dict:
    """PREREG, What each tag fixes: the data behind prereg-1, from the built ground truth, with
    the prompts' hashes as drafted before the first dev call. Refuses while any of it is TBD."""
    from bench.g2 import cutoff
    from bench.prompts import hashes

    models = config("models")
    secret = DATA / "private" / "g0_heldback_seed.txt"
    pages = {s: load_pages(s) for s in SETS}
    g1, g2 = pages["G1"], pages["G2"]
    out = {
        "commit": harness_commit(),
        "models": {
            k: {
                "id": m["id"],
                "expect": m["expect"],
                "cutoff": m["cutoff"],
                "source": m["cutoff_source"],
            }
            for k, m in models.items()
        },  # fmt: skip
        "g2_cutoff": cutoff().isoformat(),
        "g0_test": {p["pdf"]: p["pdf_sha256"] for p in pages["G0"] if p["split"] == "test"},
        "g0_heldback_seed_sha256": _seed_digest(secret),
        "g1_dev_documents": sorted({p["doc"] for p in g1 if p["split"] == "dev"}),
        "g1_documents": {p["doc"]: p["pdf_sha256"] for p in g1},
        "g1_test_pages": [p["page_id"] for p in g1 if p["split"] == "test"],
        "g2_bills": {p["doc"]: [p["pdf_sha256"], p["xml_sha256"]] for p in g2},
        "g2_pages": [p["page_id"] for p in g2],
        "g5_pages": {
            p["page_id"]: [p["pdf_sha256"], p["transcription_sha256"]] for p in pages["G5"]
        },
        "dev_pages": dev_pages(),
        "prompts": hashes(),
        "budget": config("budget"),
    }
    if tbd := list(_tbd(out)):
        raise ValueError(f"still TBD, to fill before prereg-1: {', '.join(tbd)}")
    return out


def _tbd(x, at: str = "") -> Iterator[str]:
    """Where in `x` a value still reads TBD."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _tbd(v, f"{at}.{k}" if at else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _tbd(v, f"{at}[{i}]")
    elif isinstance(x, str) and x.startswith("TBD"):
        yield at


def _seed_digest(path: Path) -> str:
    return (
        sha256_bytes(path.read_text(encoding="utf-8").strip().encode())
        if path.exists()
        else "TBD (B1)"
    )


def _draw(args) -> None:
    pages = draw_dev()
    DEV_PAGES.write_text(json.dumps(pages, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("  ".join(f"{k}: {len(v)}" for k, v in pages.items()), f"-> {DEV_PAGES}")


def _show(args) -> None:
    its = items(args.stage)
    arms = sorted({i.cell.arm for i in its})
    print(
        f"{args.stage}: {len(its)} requests, {len(arms)} arms, {len({i.page_id for i in its})} pages"
    )
    for arm in arms:
        print(f"  {arm}: {sum(i.cell.arm == arm for i in its)}")


def _freeze(args) -> None:
    PREREG1.write_text(json.dumps(freeze(), indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"-> {PREREG1}")


def register(sub) -> None:
    p = sub.add_parser("plans", help="the dev pages, each stage's requests, prereg-1's data")
    cmd = p.add_subparsers(required=True, metavar="action")
    cmd.add_parser("draw", help="draw the dev pages").set_defaults(func=_draw)
    s = cmd.add_parser("show", help="list a stage's arms")
    s.add_argument("stage")
    s.set_defaults(func=_show)
    cmd.add_parser("freeze", help="write config/prereg1.json").set_defaults(func=_freeze)
