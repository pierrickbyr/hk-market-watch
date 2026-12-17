"""Smoke test: checks the package is installed and importable."""

import importlib


def test_package_is_importable():
    """The hkmw package can be imported, so the install and src layout work."""
    module = importlib.import_module("hkmw")

    # If the import had failed, the line above would raise; the name check
    # confirms we loaded our own package and not another module.
    assert module.__name__ == "hkmw"
