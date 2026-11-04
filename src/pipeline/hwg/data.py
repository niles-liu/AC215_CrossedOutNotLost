"""The HWG zip (Zenodo 21560739): its labelled rows, each crop's writer, and the split rule.

Only the synthetic, written and collected parts ship images; IAM's rows in collected and all of
SOW's are labels only. Synthetic is drawn from GoBo's writers, whose real crops are in collected,
so a GoBo writer is one group across both parts.
"""

import csv
import hashlib
import io
import re
import tomllib
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..common import StageError

ZENODO_DOI = "10.5281/zenodo.21560739"
ZENODO_URL = (
    "https://zenodo.org/api/records/21560739/files/Struck-Through4ZENODO_2-0.zip.zip/content"
)
EXPECTED_MD5 = "ab323190bcfd31633fa8a322d9ad56bd"
ROOT = "HWG-Dataset/"
SUBSETS = ("HWG-synthetic", "HWG-written", "HWG-collected")
LABELS = {"struck-out": "struck", "non-struck-out": "clean"}
PARTS = ("train", "val", "test")

HERE = Path(__file__).resolve().parent
RULE = HERE / "split_rule.toml"
SPLIT = HERE / "split.json"

# Collected's GoBo crops name their writer two ways: clean `writer_7_7-word-…`, struck `7-domain_…`.
GOBO_FILE = re.compile(r"(?:writer_)?(\d+)[_-]")


@dataclass(frozen=True)
class Row:
    subset: str
    name: str  # image_name as gt.csv gives it
    label: str  # struck | clean
    strike_type: str
    source: str  # synthetic | written | gobo | asap | iam
    writer: str | None  # the split's unit: gobo-<n>, written-<nn>, asap; None for IAM

    @property
    def member(self) -> str:
        return ROOT + self.subset + "/" + self.name.replace("\\", "/")


def writer_of(subset: str, name: str) -> tuple[str, str | None]:
    """(source, writer) for one gt.csv row; a row that names no writer is refused, never guessed."""
    parts = name.replace("\\", "/").split("/")
    if len(parts) == 4:
        if subset == "HWG-synthetic" and (m := re.fullmatch(r"writer_(\d+)", parts[2])):
            return "synthetic", f"gobo-{int(m[1])}"
        if subset == "HWG-written" and parts[2].isdigit():
            return "written", f"written-{int(parts[2]):02d}"
        if subset == "HWG-collected" and parts[0] == "datasets":
            if parts[1] == "GoBo" and (m := GOBO_FILE.match(parts[3])):
                return "gobo", f"gobo-{int(m[1])}"
            if parts[1] == "ASAP":
                return "asap", "asap"
            if parts[1] == "IAM":
                return "iam", None
    raise StageError(f"{subset}: no writer in {name!r}")


def writer_key(writer: str) -> tuple[str, int]:
    """Sorts gobo-2 before gobo-10."""
    head, _, n = writer.partition("-")
    return head, int(n) if n else -1


def read_rows(zf: zipfile.ZipFile) -> list[Row]:
    rows = []
    for subset in SUBSETS:
        try:
            raw = zf.read(f"{ROOT}{subset}/gt.csv")
        except KeyError:
            raise StageError(f"{subset}/gt.csv is not in the zip") from None
        for rec in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
            label = LABELS.get((rec.get("label") or "").strip())
            if label is None:
                raise StageError(f"{subset}: unknown label {rec.get('label')!r}")
            name = rec["image_name"].strip()
            source, writer = writer_of(subset, name)
            strike_type = (rec.get("strikeout_type") or "").strip()
            rows.append(Row(subset, name, label, strike_type, source, writer))
    return rows


def check_md5(zip_path: Path) -> None:
    h = hashlib.md5()
    with open(zip_path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    if h.hexdigest() != EXPECTED_MD5:
        raise StageError(
            f"zip md5 is {h.hexdigest()}, expected {EXPECTED_MD5}; "
            "the file may be corrupt or the wrong version"
        )


def load_rule(path: Path) -> dict[str, Any]:
    rule = tomllib.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rule.get("seed"), int):
        raise StageError(f"{path} sets no seed; Niles picks one and commits it before the draw")
    return rule
