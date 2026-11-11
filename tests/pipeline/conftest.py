import pytest

# A G0 build that stops once a page has a struck word and a live one under N2 or beside N3.
TINY_QUOTA = {"E1": 1, "N2+N3": 1}


@pytest.fixture(scope="session")
def hwg_out(tmp_path_factory):
    """hwg's output from test_hwg's fake zip, and the split.json it was drawn with."""
    from src.pipeline.hwg import __main__ as hwg
    from src.pipeline.hwg import data, draw

    from .test_hwg import RULE, data_md5, make_hwg_zip

    root = tmp_path_factory.mktemp("hwg")
    zip_path = root / "hwg.zip"
    make_hwg_zip(zip_path)
    (root / "split_rule.toml").write_text(RULE, encoding="utf-8")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(data, "EXPECTED_MD5", data_md5(zip_path))
        mp.setattr(data, "RULE", root / "split_rule.toml")
        mp.setattr(data, "SPLIT", root / "split.json")
        draw.run(zip_path)
        assert hwg.main(["--out", str(root / "out"), "--zip", str(zip_path)]) == 0
    return root / "out", root / "split.json"


@pytest.fixture(scope="session")
def tiny_g0():
    from src.pipeline.printed import __main__ as printed

    g0 = printed.load_generator()
    g0.QUOTA = TINY_QUOTA
    return g0


@pytest.fixture(scope="session")
def printed_out(tmp_path_factory, tiny_g0):
    from src.pipeline.printed import __main__ as printed

    out = tmp_path_factory.mktemp("printed") / "out"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(printed, "load_generator", lambda: tiny_g0)
        assert printed.main(["--out", str(out)]) == 0
    return out


@pytest.fixture(scope="session")
def printtrain_out(tmp_path_factory, tiny_g0):
    from src.pipeline.printed import __main__ as printed
    from src.pipeline.printtrain import __main__ as printtrain

    out = tmp_path_factory.mktemp("printtrain") / "out"
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(printed, "load_generator", lambda: tiny_g0)
        assert printtrain.main(["--out", str(out)]) == 0
    return out
