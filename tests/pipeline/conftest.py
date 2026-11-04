import pytest

# A G0 build that stops once a page has a struck word and a live one under N2 or beside N3.
TINY_QUOTA = {"E1": 1, "N2+N3": 1}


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
