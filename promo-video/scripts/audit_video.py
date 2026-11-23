#!/usr/bin/env python3
"""Thin wrapper around the canonical promo-video-pipeline auditor.

Historically this file was a divergent copy (missing ``--expect-res`` /
``--dur-tol`` and with different BGM lookup).  The canonical implementation
lives in ``promo-video-pipeline/scripts/audit_video.py``; this entry point only
forwards ``argv`` so existing project commands keep working.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    canonical = root / "promo-video-pipeline" / "scripts" / "audit_video.py"
    if not canonical.is_file():
        print(f"[fatal] canonical auditor missing: {canonical}", file=sys.stderr)
        return 2
    sys.argv[0] = str(canonical)
    runpy.run_path(str(canonical), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
