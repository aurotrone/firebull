#!/usr/bin/env python3
"""python scripts/channels.py discord|slack|whatsapp"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import channels, registry  # noqa: E402
from agent.env import load_env  # noqa: E402

load_env()
registry.boot()
channels.serve(sys.argv[1] if len(sys.argv) > 1 else "")
