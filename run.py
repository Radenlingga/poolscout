#!/usr/bin/env python3
"""Convenience entry point.

Lets anyone run PoolScout straight from a clone, without installing the
package first:

    python run.py brief
    python run.py token <token-address>
    python run.py watch --cycles 1
    python run.py bot

Equivalent module form (after `pip install -e .` or with PYTHONPATH=src):
    python -m poolscout.cli brief
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from poolscout.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
