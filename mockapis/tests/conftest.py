import os
import sys
from pathlib import Path

os.environ["MOCK_FAST"] = "1"   # no sleeping, no random failures
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
