"""StrikeNet as the package builds it, holding the shipped weights, fine-tuned and exported in the
shipped file's shape. Needs torch and onnx, which only this stage's environment has."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import onnx
import onnxruntime as ort
import torch
from onnx import numpy_helper
from pdf_strikethrough import cnn

from ..common import StageError
from .data import labels, unpack
from .recipe import Recipe, augment, hwg_draws, lr_at, param_groups, print_draws, reink, seeds

# The shipped ONNX folds each BatchNorm into the conv before it, under these initializer names.
FOLDED = {
    0: ("onnx::Conv_46", "onnx::Conv_47"),
    4: ("onnx::Conv_49", "onnx::Conv_50"),
    8: ("onnx::Conv_52", "onnx::Conv_53"),
}
UNFOLDED = ("net.12.weight", "net.12.bias", "net.16.weight", "net.16.bias")
INPUT, OUTPUT = "crops", "logits"  # the shipped file's names
OPSET = 17


def load_shipped(onnx_path: Path) -> torch.nn.Module:
    """cnn._build_torch_net() with the shipped weights: each folded conv's into net.0, net.4 and
    net.8, the BatchNorm after it set to the identity, the rest by name. In eval mode it scores
    as ONNX Runtime scores the file, to about 2e-5."""
    weights = {
        t.name: torch.from_numpy(numpy_helper.to_array(t).copy())
        for t in onnx.load(onnx_path).graph.initializer
    }
    net = cnn._build_torch_net()
    state = net.state_dict()
    for i, (w, b) in FOLDED.items():
        state[f"net.{i}.weight"], state[f"net.{i}.bias"] = weights[w], weights[b]
        bn = net.net[i + 1]
        state[f"net.{i + 1}.weight"] = torch.ones_like(bn.weight)
        state[f"net.{i + 1}.bias"] = torch.zeros_like(bn.bias)
        state[f"net.{i + 1}.running_mean"] = torch.zeros_like(bn.running_mean)
        state[f"net.{i + 1}.running_var"] = torch.full_like(bn.running_var, 1 - bn.eps)
    for k in UNFOLDED:
        state[k] = weights[k]
    net.load_state_dict(state)
    return net.eval()


def twins(rows: list[dict[str, Any]]) -> np.ndarray:
    """For each synthetic strike, the row of its clean twin (the same file under clean/), else -1.
    HWG drew each synthetic strike over a copy of a clean word, pixel for pixel."""
    clean = {
        (r["writer"], r["name"].rsplit("/", 1)[-1]): i
        for i, r in enumerate(rows)
        if r["source"] == "synthetic" and r["label"] == "clean"
    }
    return np.array(
        [
            clean.get((r["writer"], r["name"].rsplit("/", 1)[-1]), -1)
            if r["source"] == "synthetic" and r["label"] == "struck"
            else -1
            for r in rows
        ],
        dtype=np.int64,
    )


def fit(
    net: torch.nn.Module,
    hwg: tuple[np.ndarray, list[dict[str, Any]]],
    printed: tuple[np.ndarray, list[dict[str, Any]]] | None,
    recipe: Recipe,
    *,
    log: Callable[[int, float, float], None] = lambda step, lr, loss: None,
) -> list[float]:
    """Adam with plain BCE on every weight but BatchNorm's, for the recipe's steps over batches it
    draws from hwg's packed fit crops and printtrain's, each with its rows; the mean loss of each
    tenth of the steps. The net stays in eval mode, so BatchNorm stays the identity the shipped
    weights were folded with (train mode moves the logits by up to 19 at the first step); it has
    no dropout, so eval mode changes nothing else."""
    hx, hrows = hwg
    px, prows = printed if printed is not None else (np.empty((0, *hx.shape[1:]), np.uint8), [])
    if recipe.printed and not prows:
        raise StageError("the recipe draws print crops, but there are none")
    hy, py = labels(hrows), labels(prows)
    source = np.array([r["source"] for r in hrows])
    twin = twins(hrows) if recipe.reink else None
    rng = {name: np.random.default_rng(s) for name, s in seeds(recipe.seed).items()}
    draw_hwg = hwg_draws(recipe, source, hy, rng["hwg"])
    draw_print = print_draws(recipe, prows, rng["print"])
    gen = torch.Generator().manual_seed(int(rng["augment"].integers(2**62)))
    opt = torch.optim.Adam(param_groups(net), lr=recipe.lr)
    bce = torch.nn.BCEWithLogitsLoss()
    net.eval()
    window, losses = max(1, recipe.steps // 10), []
    total = 0.0
    for step in range(recipe.steps):
        ih, ip = draw_hwg(), draw_print()
        hc = unpack(hx[ih])
        if twin is not None and (has := twin[ih] >= 0).any():
            hc[has] = reink(hc[has], unpack(hx[twin[ih][has]]), rng["reink"])
        crops = torch.from_numpy(np.concatenate([hc, unpack(px[ip])]))[:, None]
        if recipe.augment:
            crops = augment(crops, gen)
        target = torch.from_numpy(np.concatenate([hy[ih], py[ip]]))
        loss = bce(net(crops), target)
        lr = lr_at(recipe, step)
        for group in opt.param_groups:
            group["lr"] = lr
        opt.zero_grad()
        loss.backward()
        opt.step()
        total += loss.item()
        log(step + 1, lr, loss.item())
        if (step + 1) % window == 0 or step + 1 == recipe.steps:
            losses.append(total / ((step % window) + 1))
            total = 0.0
    return losses


def scores(net: torch.nn.Module, x: np.ndarray, chunk: int = 4096) -> np.ndarray:
    """The net's p for each packed crop, in eval mode."""
    net.eval()
    with torch.no_grad():
        return np.concatenate(
            [
                torch.sigmoid(net(torch.from_numpy(unpack(x[i : i + chunk]))[:, None])).numpy()
                for i in range(0, len(x), chunk)
            ]
        )


def export(net: torch.nn.Module, out_dir: Path, meta: dict[str, Any]) -> Path:
    """The net as out_dir/strike_verdict_cnn.onnx beside its meta, in the shipped file's shape:
    TorchScript's exporter at opset 17 (the dynamo one, torch's default since 2.9, needs
    onnxscript), so BatchNorm folds back into the convs. Refuses a graph that keeps a BatchNorm or
    scores unlike the net."""
    path = out_dir / "strike_verdict_cnn.onnx"
    net.eval()
    torch.onnx.export(
        net,
        (torch.zeros(1, 1, cnn.CROP_H, cnn.CROP_W),),
        str(path),
        input_names=[INPUT],
        output_names=[OUTPUT],
        opset_version=OPSET,
        dynamic_axes={INPUT: {0: "batch"}, OUTPUT: {0: "batch"}},
        dynamo=False,
    )
    if any(node.op_type == "BatchNormalization" for node in onnx.load(path).graph.node):
        raise StageError(f"{path.name} kept a BatchNormalization node; it must fold into the convs")
    x = np.random.default_rng(0).random((64, 1, cnn.CROP_H, cnn.CROP_W), dtype=np.float32)
    with torch.no_grad():
        want = net(torch.from_numpy(x)).numpy()
    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    drift = float(np.abs(sess.run(None, {INPUT: x})[0] - want).max())
    # The package's own export allows this much: float32's rounding grows with the logits.
    if not drift < 1e-3:
        raise StageError(
            f"{path.name} scores unlike the trained net (max |dlogit| {drift:.1e}); a loss that "
            "diverged does this too, so check the epoch losses"
        )
    (out_dir / "strike_verdict_cnn.meta.json").write_text(
        json.dumps(meta, indent=1) + "\n", encoding="utf-8"
    )
    return path
