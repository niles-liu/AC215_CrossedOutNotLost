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
from .data import unpack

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


def fine_tune(
    net: torch.nn.Module,
    x: np.ndarray,
    y: np.ndarray,
    *,
    epochs: int,
    lr: float,
    batch: int,
    seed: int,
    log: Callable[[int, float, float], None],
) -> list[float]:
    """Adam on every weight but BatchNorm's, with plain BCE, on packed crops x and labels y; each
    epoch's mean loss. The net stays in eval mode, so BatchNorm stays the identity the shipped
    weights were folded with (train mode moves the logits by up to 19 at the first step); it has
    no dropout, so eval mode changes nothing else."""
    order_rng = torch.Generator().manual_seed(seed)
    for m in net.modules():
        if isinstance(m, torch.nn.BatchNorm2d):
            m.requires_grad_(False)
    opt = torch.optim.Adam([p for p in net.parameters() if p.requires_grad], lr=lr)
    loss_fn = torch.nn.BCEWithLogitsLoss()
    targets = torch.from_numpy(y)
    net.eval()
    losses, step = [], 0
    for epoch in range(epochs):
        order = torch.randperm(len(x), generator=order_rng)
        total = 0.0
        for start in range(0, len(x), batch):
            idx = order[start : start + batch]
            crops = torch.from_numpy(unpack(x[idx.numpy()]))[:, None]
            loss = loss_fn(net(crops), targets[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            step += 1
            total += loss.item() * len(idx)
            log(step, epoch + (start + len(idx)) / len(x), loss.item())
        losses.append(total / len(x))
    return losses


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
