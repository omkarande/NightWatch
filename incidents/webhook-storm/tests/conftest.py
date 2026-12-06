"""Put this incident's snapshot on sys.path before importing mintlane."""

import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "source"


def load_mintlane():
    sys.path.insert(0, str(SOURCE))
    for name in list(sys.modules):
        if name == "mintlane" or name.startswith("mintlane."):
            del sys.modules[name]
