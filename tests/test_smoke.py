def test_imports():
    import numpy
    import PIL
    import scipy

    assert numpy.__version__
    assert PIL.__version__
    assert scipy.__version__
