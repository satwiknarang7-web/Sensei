"""YouTube helpers: strict link parsing, video details and captions.

Only public YouTube watch/short/embed links are accepted; anything else is refused before the server
contacts any website.
"""

import os
import re
from dataclasses import dataclass
from typing import List, Optional
from urllib.parse import parse_qs, urlsplit

import requests

from app.utils.logger import get_logger

logger = get_logger(__name__)

VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be",
         "www.youtube-nocookie.com", "youtube-nocookie.com"}


class NotYouTube(ValueError):
    """The message is shown to the student."""


def parse_video_id(url: str) -> str:
    text = (url or "").strip()
    if VIDEO_ID.match(text):
        return text
    if not re.match(r"^https?://", text, re.IGNORECASE):
        text = "https://" + text
    parts = urlsplit(text)
    host = (parts.hostname or "").lower()
    if host not in HOSTS:
        raise NotYouTube("That isn't a YouTube link. Paste a link like https://www.youtube.com/watch?v=…")
    candidate = ""
    if host == "youtu.be":
        candidate = parts.path.strip("/").split("/")[0]
    elif parts.path == "/watch":
        candidate = (parse_qs(parts.query).get("v") or [""])[0]
    else:
        m = re.match(r"^/(?:shorts|embed|live|v)/([^/?#]+)", parts.path)
        candidate = m.group(1) if m else ""
    if not VIDEO_ID.match(candidate):
        raise NotYouTube("That YouTube link doesn't point to a single video. Open the video and copy its link.")
    return candidate


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def cover_url(video_id: str) -> str:
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


@dataclass
class VideoInfo:
    video_id: str
    title: str
    duration: Optional[int]
    channel: str
    cover: str
    is_live: bool = False


def ytdlp_options(**extra) -> dict:
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True}
    proxy = (os.getenv("SENSEI_YTDLP_PROXY") or "").strip()
    if proxy:
        opts["proxy"] = proxy
    opts.update(extra)
    return opts


def video_info(video_id: str) -> VideoInfo:
    """Title, length and channel. yt-dlp first (gives the length); YouTube's oEmbed as a fallback."""
    try:
        import yt_dlp

        with yt_dlp.YoutubeDL(ytdlp_options()) as ydl:
            info = ydl.extract_info(watch_url(video_id), download=False, process=False)
        return VideoInfo(
            video_id=video_id,
            title=(info.get("title") or video_id)[:300],
            duration=int(info["duration"]) if info.get("duration") else None,
            channel=(info.get("channel") or info.get("uploader") or "")[:200],
            cover=cover_url(video_id),
            is_live=bool(info.get("is_live")),
        )
    except Exception as exc:
        logger.warning(f"[youtube] yt-dlp lookup failed for {video_id}: {exc}")
    title, channel = video_id, ""
    try:
        r = requests.get("https://www.youtube.com/oembed",
                         params={"url": watch_url(video_id), "format": "json"}, timeout=15)
        if r.status_code in (401, 403, 404):
            raise NotYouTube("That video is private, removed or can't be embedded, so Sensei can't read it.")
        if r.ok:
            data = r.json()
            title = data.get("title") or title
            channel = data.get("author_name") or ""
    except NotYouTube:
        raise
    except Exception as exc:
        logger.warning(f"[youtube] oEmbed lookup failed for {video_id}: {exc}")
    return VideoInfo(video_id=video_id, title=title[:300], duration=None, channel=channel[:200],
                     cover=cover_url(video_id))


PREFERRED_LANGS = ["en", "en-US", "en-GB", "hi", "es", "fr", "de", "pt", "ja", "ko", "zh-Hans", "zh"]


def _field(snip, name: str):
    return snip.get(name) if isinstance(snip, dict) else getattr(snip, name, None)


def fetch_captions(video_id: str) -> Optional[dict]:
    """Captions as {"language", "segments": [{start, end, text}]}, or None when there are none."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        proxy = (os.getenv("SENSEI_YTDLP_PROXY") or "").strip()
        if proxy:
            session = requests.Session()
            session.proxies = {"http": proxy, "https": proxy}
            api = YouTubeTranscriptApi(http_client=session)
        else:
            api = YouTubeTranscriptApi()
        listing = api.list(video_id)
        transcript = None
        for finder in (listing.find_manually_created_transcript, listing.find_generated_transcript):
            try:
                transcript = finder(PREFERRED_LANGS)
                break
            except Exception:
                continue
        if transcript is None:
            transcript = next(iter(listing), None)
        if transcript is None:
            return None
        segments: List[dict] = []
        for snip in transcript.fetch():
            text = str(_field(snip, "text") or "").strip()
            if not text:
                continue
            start = float(_field(snip, "start") or 0)
            dur = float(_field(snip, "duration") or 0)
            segments.append({"start": round(start, 2), "end": round(start + dur, 2), "text": text})
        if not segments:
            return None
        return {"language": transcript.language_code, "segments": segments, "from": "captions"}
    except Exception as exc:
        logger.info(f"[youtube] no captions for {video_id}: {exc}")
        return None
