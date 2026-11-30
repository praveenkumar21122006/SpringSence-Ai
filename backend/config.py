import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_URL = os.getenv("SPRINTSENSE_DATABASE_URL", f"sqlite:///{BASE_DIR / 'sprintsense.db'}")
MAX_INPUT_LENGTH = 10000

