"""Where data, fonts, models and results are. Set GAUGE_DATA to keep the data on another disk."""

import os
from pathlib import Path

CODE = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("GAUGE_DATA", CODE / "data"))
HAI = DATA / "hai"
PHOTOS = DATA / "gauges" / "open"
RUNS = DATA / "runs"
RESULTS = CODE / "ai" / "results"
MODELS = CODE / "ai" / "models"
