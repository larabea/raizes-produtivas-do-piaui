from pathlib import Path

import pytest

SAIDA = Path(__file__).resolve().parent.parent / "_saida"


def pytest_collection_modifyitems(config, items):
    if not (SAIDA / "www-fixture").exists():
        pular = pytest.mark.skip(reason="rode antes: python tests/e2e/preparar.py")
        for item in items:
            if "e2e" in str(item.fspath):
                item.add_marker(pular)
