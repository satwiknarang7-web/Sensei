import re
from typing import List, Tuple

# SENSEI: also accept h:mm:ss so markers work on videos longer than an hour.
_TIME = r"(?:(\d{1,2}):)?(\d{1,3}):(\d{2})"
_PATTERN = re.compile(rf"(\*?Screenshot-(?:\[{_TIME}\]|{_TIME})\*?)")


def extract_screenshot_timestamps(markdown: str) -> List[Tuple[str, int]]:
    results: List[Tuple[str, int]] = []
    for match in _PATTERN.finditer(markdown):
        hh, mm, ss = (match.group(2), match.group(3), match.group(4)) if match.group(3) else (
            match.group(5), match.group(6), match.group(7))
        total_seconds = int(hh or 0) * 3600 + int(mm) * 60 + int(ss)
        results.append((match.group(1), total_seconds))
    return results
