"""How train fits StrikeNet: what each batch is drawn from, how its crops are varied, and the steps.

Each batch of 64 takes `printed` crops from printtrain's print, stratified within each class, and
the rest from hwg's fit writers: uniformly over all of them as recipe 1 did, or `real` crops from
HWG-written's crops and GoBo's collected strikes and the rest from the synthetic set (GoBo
handwriting with strikes drawn on, and the same words clean). Adam runs a fixed number of steps,
its learning rate decayed to 0 along a cosine, so a tuning fold and the final fit take the same.
"""

import math
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

if TYPE_CHECKING:  # imported where it is used: train scores the shipped model alone without it
    import torch

# G0's struck words carry one strike type, and E1's one style: twelve groups between them.
STRUCK_GROUPS = ("S1", "S2", "S3", "S4", "S5", "S6", "S7", "E2", "E3", "E4", "E5", "E6")
DECOYS = ("N2", "N2b", "N3")  # live words underlined, underlined at the baseline, by a table rule


@dataclass(frozen=True)
class Recipe:
    """The defaults are the recipe tune chose at cfcf8ac (4-steps2600), which the verdict run
    trains; tune.BASE is the search's config 0."""

    steps: int = 2600
    lr: float = 1e-4  # Adam's, at step 0
    batch: int = 64
    seed: int = 0
    real: int | None = 24  # real crops a batch; None: hwg's crops drawn uniformly
    written_clean: float | None = 0.25  # of the real draws; None: as many as the real crops hold
    printed: int = 24  # print crops a batch
    augment: bool = True
    reink: bool = True  # synthetic strikes inked as their word is

    def __post_init__(self) -> None:
        if not 0 <= self.printed < self.batch:
            raise ValueError("printed must leave part of each batch to hwg")
        if self.real is not None and not 0 < self.real < self.batch - self.printed:
            raise ValueError("real must leave part of each batch to the synthetic crops")
        if self.written_clean is not None and not 0 < self.written_clean < 1:
            raise ValueError("written_clean must be a share strictly between 0 and 1")

    def params(self) -> dict[str, Any]:
        return asdict(self)


STREAMS = ("hwg", "print", "reink", "augment", "limit")


def seeds(seed: int) -> dict[str, np.random.SeedSequence]:
    """One seed sequence per random stream, spawned from `seed` in a fixed order, so a knob that
    draws from one stream never shifts another's draws."""
    return dict(zip(STREAMS, np.random.SeedSequence(seed).spawn(len(STREAMS)), strict=True))


class Stream:
    """Indices into one group of crops, a fresh seeded permutation each time it runs out."""

    def __init__(self, idx: np.ndarray, rng: np.random.Generator) -> None:
        if not len(idx):
            raise ValueError("a stream needs a crop")
        self.idx, self.rng, self.order, self.at = idx, rng, np.empty(0, np.int64), 0

    def take(self, k: int) -> np.ndarray:
        if k < 0:
            raise ValueError(f"can't take {k} crops")
        out = [np.empty(0, np.int64)]
        while k:
            if self.at == len(self.order):
                self.order, self.at = self.idx[self.rng.permutation(len(self.idx))], 0
            got = self.order[self.at : self.at + k]
            self.at += len(got)
            k -= len(got)
            out.append(got)
        return np.concatenate(out)


class Mix:
    """Draws from several streams at fixed shares, one slot at a time to the stream owed most (smooth
    weighted round-robin): over many batches each share holds to within a crop."""

    def __init__(self, streams: list[tuple["Stream | Mix", float]]) -> None:
        if not streams:
            raise ValueError("a mix needs a stream")
        self.streams = [s for s, _ in streams]
        self.share = np.array([w for _, w in streams]) / sum(w for _, w in streams)
        self.owed = np.zeros(len(streams))

    def take(self, k: int) -> np.ndarray:
        counts = np.zeros(len(self.streams), dtype=int)
        for _ in range(k):
            self.owed += self.share
            i = int(np.argmax(self.owed))
            self.owed[i] -= 1
            counts[i] += 1
        return np.concatenate([s.take(int(c)) for s, c in zip(self.streams, counts)])


def _print_short(printed: list[dict[str, Any]]) -> str | None:
    if not printed:
        return "no print crop to draw from"
    struck = [r for r in printed if r["label"] == "struck"]
    if len(struck) == len(printed) or not any(
        (r["style"] or r["strike_type"]) in STRUCK_GROUPS for r in struck
    ):
        return "the print draws need a live crop and a struck one in G0's twelve groups"
    return None


def shortfall(
    recipe: Recipe, hwg: list[dict[str, Any]], printed: list[dict[str, Any]]
) -> str | None:
    """Why the crops can't feed the recipe's draws, or None if they can."""
    real = [r for r in hwg if r["source"] != "synthetic"]
    if not len(hwg) - len(real):
        return "no synthetic crop to draw from"
    if recipe.real is None:
        return _print_short(printed) if recipe.printed else None
    written_clean = [r for r in real if r["source"] == "written" and r["label"] == "clean"]
    if recipe.written_clean is not None and not (written_clean and len(written_clean) < len(real)):
        return "the real draws need written's clean crops and other real ones"
    if not real:
        return "no real crop to draw from"
    return _print_short(printed) if recipe.printed else None


def hwg_draws(recipe: Recipe, source: np.ndarray, y: np.ndarray, rng: np.random.Generator):
    """The hwg part of each batch: uniformly over the fit crops, or `real` from the real ones."""
    k = recipe.batch - recipe.printed
    if recipe.real is None:
        everything = Stream(np.arange(len(source)), rng)
        return lambda: everything.take(k)
    real = source != "synthetic"
    synthetic = Stream(np.flatnonzero(~real), rng)
    if recipe.written_clean is None:
        reals: Stream | Mix = Stream(np.flatnonzero(real), rng)
    else:
        written_clean = real & (source == "written") & (y <= 0.5)
        reals = Mix(
            [
                (Stream(np.flatnonzero(written_clean), rng), recipe.written_clean),
                (Stream(np.flatnonzero(real & ~written_clean), rng), 1 - recipe.written_clean),
            ]
        )
    n_real = recipe.real
    return lambda: np.concatenate([reals.take(n_real), synthetic.take(k - n_real)])


def print_draws(recipe: Recipe, rows: list[dict[str, Any]], rng: np.random.Generator):
    """The print part of each batch: struck and live at their natural shares; struck crops evenly
    over the twelve strike groups, live ones half plain words and half decoys."""
    if not recipe.printed:
        return lambda: np.empty(0, np.int64)
    struck = np.array([r["label"] == "struck" for r in rows])
    group = np.array([r["style"] or r["strike_type"] for r in rows])
    decoy = np.array([any(s in DECOYS for s in r["strata"]) for r in rows])
    groups = [g for g in STRUCK_GROUPS if (struck & (group == g)).any()]
    struck_mix = Mix([(Stream(np.flatnonzero(struck & (group == g)), rng), 1.0) for g in groups])
    live = [
        Stream(np.flatnonzero(~struck & m), rng) for m in (~decoy, decoy) if (~struck & m).any()
    ]
    live_mix = Mix([(s, 1.0) for s in live])
    mix = Mix([(struck_mix, float(struck.mean())), (live_mix, float(1 - struck.mean()))])
    return lambda: mix.take(recipe.printed)


def lr_at(recipe: Recipe, step: int) -> float:
    """Adam's learning rate at `step` (from 0), along a cosine from lr to 0."""
    return recipe.lr * 0.5 * (1 + math.cos(math.pi * step / recipe.steps))


_BLUR: dict[float, torch.Tensor] = {}


def _blur_kernel(sigma: float) -> torch.Tensor:
    import torch

    if sigma not in _BLUR:
        g = torch.exp(-torch.tensor([1.0, 0.0, 1.0]) / (2 * sigma**2))
        k = torch.outer(g, g)
        _BLUR[sigma] = (k / k.sum()).view(1, 1, 3, 3)
    return _BLUR[sigma]


def augment(x: torch.Tensor, gen: torch.Generator) -> torch.Tensor:
    """Each crop (N, 1, 32, 160; ink 1, paper 0) varied as scans vary, never so as to lose a strike
    one pixel thick or merge an underline into its letters: ink a little lighter or darker, a slight
    blur, a little noise, and a vertical shift of up to 2 px (paper fills what it uncovers)."""
    import torch

    n = x.shape[0]
    gamma = torch.exp(
        torch.empty(n, 1, 1, 1).uniform_(math.log(0.8), math.log(1.25), generator=gen)
    )
    x = x.clamp(0, 1) ** gamma
    blur = torch.rand(n, generator=gen) < 0.3
    sigma = torch.empty(n).uniform_(0.3, 0.7, generator=gen)
    out = x.clone()
    for i in blur.nonzero().flatten().tolist():
        k = _blur_kernel(round(float(sigma[i]), 2))
        out[i : i + 1] = torch.nn.functional.conv2d(x[i : i + 1], k, padding=1)
    noisy = (torch.rand(n, 1, 1, 1, generator=gen) < 0.5).to(x.dtype)
    level = torch.empty(n, 1, 1, 1).uniform_(0, 0.03, generator=gen)
    out = (out + noisy * level * torch.randn(out.shape, generator=gen)).clamp(0, 1)
    dy = torch.randint(-2, 3, (n,), generator=gen).tolist()
    shifted = torch.zeros_like(out)
    for i, s in enumerate(dy):
        if s >= 0:
            shifted[i, :, s:] = out[i, :, : out.shape[2] - s]
        else:
            shifted[i, :, :s] = out[i, :, -s:]
    return shifted


def _darkest(a: np.ndarray, where: np.ndarray) -> np.ndarray:
    """Each crop's mean ink over the darkest of the pixels `where` picks, as many as 1% of the crop
    (51 of 32 x 160) or all it picks if fewer; 0 if it picks none."""
    flat = np.where(where, a, -1.0).reshape(len(a), -1)
    k = max(1, flat.shape[1] // 100)
    top = np.sort(flat, axis=1)[:, -k:]
    picked = top >= 0
    return np.where(picked, top, 0).sum(axis=1) / np.maximum(picked.sum(axis=1), 1)


def reink(struck: np.ndarray, clean: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Synthetic strikes inked as dark as their word (unpacked crops, ink 1): HWG drew them near
    black over grey handwriting, a cue no real strike carries. The strike is what its crop darkens
    over its clean twin; it is scaled so its darkest pixels match the word's (_darkest), then by
    0.75-1.25 so strikes still vary, and laid over the word as ink is, the darker of the two
    winning. A strike over a word too faint to measure keeps the ink HWG drew, so it never fades
    to nothing on a crop still labelled struck."""
    stroke = struck > clean + 0.02
    word, ink = _darkest(clean, clean > 0.02), _darkest(struck, stroke)
    scale = np.where((ink > 0.05) & (word > 0.05), word / np.maximum(ink, 1e-6), 1.0)
    scale *= rng.uniform(0.75, 1.25, len(scale))
    over = np.maximum(clean, np.minimum(scale[:, None, None] * struck, 1.0))
    return np.where(stroke, over, clean).astype(np.float32)


def param_groups(net: torch.nn.Module) -> list[torch.nn.Parameter]:
    """Every weight but BatchNorm's, which stays frozen as the shipped file folded it."""
    import torch

    for m in net.modules():
        if isinstance(m, torch.nn.BatchNorm2d):
            m.requires_grad_(False)
    return [p for p in net.parameters() if p.requires_grad]
