"""Serve the built Vite bundle from an isolated API process for acceptance.

The production package is intentionally not overwritten.  This module mounts
the already-built web/dist directory onto the normal application, so browser
checks exercise the same security headers and SPA fallback as production.
"""

import os
from pathlib import Path

from app.main import app, mount_frontend
from app.config import settings


settings.serve_frontend = True
mount_frontend(app, Path(os.environ.get("XSAI_DIST_DIR", "web/dist")).resolve())
