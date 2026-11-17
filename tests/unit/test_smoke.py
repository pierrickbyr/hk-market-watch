import importlib


def test_package_is_importable():
    module = importlib.import_module("hkmw")
    assert module.__name__ == "hkmw"
