#!/usr/bin/env python3
"""Install, remove or inspect every SparkFabrik agent guard: sf-harness-guards."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness_guards.base import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv))
