"""Put scripts/verify/ on sys.path, so a probe run as a file can import `_db`."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
