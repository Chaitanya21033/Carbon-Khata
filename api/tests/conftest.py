import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "api", ROOT, ROOT / "sim"):
    sys.path.insert(0, str(p))
# Tests always run against the separate test database (they truncate it), never the demo database.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or "postgresql+psycopg://carbonkhata:carbonkhata@localhost:5432/carbonkhata_test"
assert os.environ["DATABASE_URL"] == "embedded-test" or os.environ["DATABASE_URL"].rstrip("/").endswith("_test"), "TEST_DATABASE_URL must point at a *_test database"
os.environ["MQTT_ENABLED"] = "false"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["OPEN_METEO_ENABLED"] = "false"
# External APIs point at a test instance of the dummy-API hub (started by the integration tests; elsewhere unreachable → fallbacks).
os.environ["MOCK_HUB_URL"] = "http://127.0.0.1:19099"
os.environ["MOCK_FAST"] = "1"
import tempfile  # noqa: E402
os.environ["STORAGE_DIR"] = tempfile.mkdtemp(prefix="ck-captures-")   # test uploads never land in the real captures/ folder
