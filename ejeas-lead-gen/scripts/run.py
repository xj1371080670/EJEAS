#!/usr/bin/env python3
"""
Entry point for the EJEAS lead-gen pipeline.

Usage:
  python scripts/run.py
  python scripts/run.py --keywords config/keywords.yaml \\
                        --out output/leads.csv \\
                        --scoring config/scoring.yaml \\
                        -v

Loads .env automatically.
"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

# Make package importable when running as a script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

from ejeas_leads.pipeline import run as run_pipeline


def main() -> int:
    load_dotenv()
    root = Path(__file__).resolve().parent.parent

    p = argparse.ArgumentParser(description="EJEAS Silver-Agent lead-gen pipeline")
    p.add_argument("--keywords", default=str(root / "config" / "keywords.yaml"))
    p.add_argument("--scoring", default=str(root / "config" / "scoring.yaml"))
    p.add_argument(
        "--out",
        default=str(root / "output" / f"leads_{datetime.now():%Y%m%d_%H%M}.csv"),
    )
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    out_path = run_pipeline(
        keywords_path=Path(args.keywords),
        out_path=Path(args.out),
        scoring_cfg_path=Path(args.scoring),
    )
    print(f"\n[OK] Leads exported to: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
