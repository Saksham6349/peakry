"""Shared yt-dlp command helper with optional Node.js runtime, proxy, and cookies support."""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


@contextmanager
def ytdlp_base_cmd() -> Iterator[list[str]]:
    """Yield a base ``python -m yt_dlp`` command configured from env vars.

    Supported optional environment variables:
      - ``PEAKRY_PROXY_URL``: HTTP/SOCKS proxy passed via ``--proxy``.
      - ``PEAKRY_COOKIES_FILE``: Path to a Netscape ``cookies.txt`` file.
      - ``PEAKRY_COOKIES_TXT``: Raw Netscape cookies text (written to a temp file
        for the duration of the command and deleted immediately afterward).
    """
    cmd: list[str] = [sys.executable, "-m", "yt_dlp"]
    if shutil.which("node"):
        cmd.extend(["--js-runtimes", "node"])

    proxy_url = os.environ.get("PEAKRY_PROXY_URL", "").strip()
    if proxy_url:
        cmd.extend(["--proxy", proxy_url])

    cookies_file = os.environ.get("PEAKRY_COOKIES_FILE", "").strip()
    cookies_txt = os.environ.get("PEAKRY_COOKIES_TXT", "").strip()
    temp_cookie_path: Path | None = None

    try:
        if cookies_file and Path(cookies_file).is_file():
            cmd.extend(["--cookies", cookies_file])
        elif cookies_txt:
            fd, raw_path = tempfile.mkstemp(prefix="peakry_cookies_", suffix=".txt")
            try:
                if os.name == "posix":
                    os.fchmod(fd, 0o600)
            except OSError:
                pass
            with os.fdopen(fd, "w", encoding="utf-8") as cf:
                cf.write(cookies_txt)
            temp_cookie_path = Path(raw_path)
            cmd.extend(["--cookies", str(temp_cookie_path)])

        yield cmd
    finally:
        if temp_cookie_path is not None:
            temp_cookie_path.unlink(missing_ok=True)
