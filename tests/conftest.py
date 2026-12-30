"""Load the sample repo under its own name, because both it and the project have an `app` package."""
import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_package(name, folder):
    spec = importlib.util.spec_from_file_location(name, folder / "__init__.py",
                                                  submodule_search_locations=[str(folder)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def sample_api():
    load_package("sample_auth_app", ROOT / "samples" / "sample-auth-api" / "app")
    yield importlib.import_module("sample_auth_app.main")
    for name in [n for n in sys.modules if n.startswith("sample_auth_app")]:
        del sys.modules[name]
