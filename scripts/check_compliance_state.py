#!/usr/bin/env python3
"""Check the private-deployment compliance boundary.

The project owner confirmed on 2026-10-21 that this is a private, internal tool:
the repository and demo are collaboration/preview surfaces, not a public
distribution or open-source grant.  This check therefore verifies that the
statement keeps the private boundary and that third-party notices are present;
it does not require public license/trademark consistency.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LICENSE_DOC = ROOT / "docs" / "license-and-usage-compliance.md"
README = ROOT / "README.md"
SITE = ROOT / "site" / "index.html"


def main() -> int:
    problems: list[str] = []
    doc = LICENSE_DOC.read_text("utf-8")

    # The owner's confirmed boundary.  These are the load-bearing clauses; if a
    # future edit silently turns this into a public grant, release checks fail.
    required = {
        "私有、内部部署": "private/internal deployment boundary",
        "不公开分发": "no public distribution",
        "不做开源授权": "no open-source grant",
        "第三方版权声明": "third-party notices retained",
    }
    for phrase, label in required.items():
        if phrase not in doc:
            problems.append(f"compliance statement lost required clause: {label}")

    if "MediaCrawler" not in doc or "NON-COMMERCIAL" not in doc:
        problems.append("MediaCrawler non-commercial notice is missing")

    if problems:
        for item in problems:
            print(f"!! {item}", file=sys.stderr)
        return 1
    print("private-deployment compliance boundary is intact")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
