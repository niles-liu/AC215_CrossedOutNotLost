import hashlib
import io
import json
import zipfile

import pytest
from PIL import Image

from src.pipeline.ingest import __main__ as ingest


def _tiny_jpg() -> bytes:
    buf = io.BytesIO()
    Image.new("L", (100, 80), 200).save(buf, "JPEG")
    return buf.getvalue()


def make_uos_zip(path, pages):
    """Build a synthetic UoS_Data_Rescue.zip with the nested structure the real one has."""
    tde = []
    img_bytes = _tiny_jpg()
    images_buf = io.BytesIO()
    with zipfile.ZipFile(images_buf, "w") as inner:
        for stem, cells in pages.items():
            name = f"{stem}.jpg"
            inner.writestr(f"Images/{name}", img_bytes)
            tde.append({"img_path": f"Images/{name}", "cell_info": cells})

    with zipfile.ZipFile(path, "w") as outer:
        outer.writestr("UoS_Data_Rescue/UoS_Data_Rescue_TDE_dataset.json", json.dumps(tde))
        outer.writestr("UoS_Data_Rescue/Images.zip", images_buf.getvalue())


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_md5_rejects_wrong_hash(tmp_path):
    zip_path = tmp_path / "bad.zip"
    make_uos_zip(zip_path, {"Bear-1946-01_1": [{"cell": [0, 0, 100, 50], "text": "72"}]})
    assert md5_of(zip_path) != ingest.EXPECTED_MD5
    assert ingest.main(["--out", str(tmp_path / "out"), "--zip", str(zip_path)]) == 2


def test_filters_naval_pages_only(tmp_path):
    pages = {
        "Bear-1946-01_1": [{"cell": [0, 0, 100, 50], "text": "72"}],
        "Tennessee-BB-43-1946-01_2": [{"cell": [10, 10, 90, 40], "text": "68"}],
        "OtherShip-1940-01_1": [{"cell": [0, 0, 50, 30], "text": "55"}],
    }
    zip_path = tmp_path / "uos.zip"
    make_uos_zip(zip_path, pages)

    out = tmp_path / "out"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(ingest, "EXPECTED_MD5", md5_of(zip_path))
        assert ingest.main(["--out", str(out), "--zip", str(zip_path)]) == 0

    extracted = sorted(p.stem for p in (out / "uos" / "pages").iterdir())
    assert extracted == ["Bear-1946-01_1", "Tennessee-BB-43-1946-01_2"]
    assert not (out / "uos" / "pages" / "OtherShip-1940-01_1.jpg").exists()


def test_manifest_format(tmp_path):
    pages = {
        "Bear-1946-01_1": [{"cell": [0, 0, 100, 50], "text": "72"}],
    }
    zip_path = tmp_path / "uos.zip"
    make_uos_zip(zip_path, pages)

    out = tmp_path / "out"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(ingest, "EXPECTED_MD5", md5_of(zip_path))
        assert ingest.main(["--out", str(out), "--zip", str(zip_path)]) == 0

    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["stage"] == "ingest"
    assert "zenodo:" in manifest["data_version"]
    assert "outputs" in manifest
    assert "uos/cells.jsonl" in manifest["outputs"]
    assert "uos/pages/Bear-1946-01_1.jpg" in manifest["outputs"]


def test_cells_jsonl_format(tmp_path):
    cells = [
        {"cell": [10, 20, 110, 70], "text": "72"},
        {"cell": [10, 80, 110, 130], "text": "68"},
    ]
    pages = {"Bear-1946-01_1": cells}
    zip_path = tmp_path / "uos.zip"
    make_uos_zip(zip_path, pages)

    out = tmp_path / "out"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(ingest, "EXPECTED_MD5", md5_of(zip_path))
        ingest.main(["--out", str(out), "--zip", str(zip_path)])

    rows = [json.loads(line) for line in (out / "uos" / "cells.jsonl").read_text().splitlines()]
    assert len(rows) == 2
    for row in rows:
        assert row["page"] == "Bear-1946-01_1"
        assert len(row["box"]) == 4
        assert "text" in row
