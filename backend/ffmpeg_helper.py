"""Find ffmpeg. Sensei uses it only to grab diagram frames from videos; everything else works
without it, so a missing ffmpeg is a warning, not a reason to stop the server."""

import os
import shutil
import subprocess

from app.utils.logger import get_logger

logger = get_logger(__name__)


def find_ffmpeg() -> str | None:
    custom = (os.getenv("FFMPEG_BIN_PATH") or "").strip()
    if custom and os.path.isdir(custom):
        os.environ["PATH"] = custom + os.pathsep + os.environ.get("PATH", "")
    path = shutil.which("ffmpeg")
    if not path:
        return None
    try:
        subprocess.run([path, "-version"], capture_output=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return path


def check_ffmpeg() -> bool:
    path = find_ffmpeg()
    if path:
        logger.info(f"ffmpeg found: {path}")
        return True
    logger.warning("ffmpeg not found: notes will be written without the video's diagrams. "
                   "Install ffmpeg or set FFMPEG_BIN_PATH to its folder.")
    return False
