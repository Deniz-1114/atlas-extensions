#!/usr/bin/env python3
"""Fixed launcher for the reviewed, extracted yt-dlp wheel; proposal only.

Run as: absolute-python.exe -I absolute-yt_dlp_launcher.py [fixed yt-dlp args].
Isolated mode ignores host Python environment and user site configuration. The
only added import root is this package's own reviewed site-packages directory.
"""

from pathlib import Path
import sys

_PROGRAM = Path(__file__).resolve(strict=True).parent.parent.parent
_SITE_PACKAGES = _PROGRAM / "python" / "Lib" / "site-packages"
if _SITE_PACKAGES.is_symlink() or not _SITE_PACKAGES.is_dir():
    raise RuntimeError("reviewed yt-dlp site-packages directory is missing or unsafe")
for _parent in (_SITE_PACKAGES.parent, _SITE_PACKAGES.parent.parent):
    if _parent.is_symlink():
        raise RuntimeError("reviewed yt-dlp import root contains a symbolic link")
sys.path.insert(0, str(_SITE_PACKAGES))

from yt_dlp import main as _yt_dlp_main  # noqa: E402

raise SystemExit(_yt_dlp_main())
