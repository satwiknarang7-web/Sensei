import re


def prepend_source_link(markdown: str | None, source_url: str) -> str | None:
    """
    在笔记开头添加来源链接；若首个非空行已包含来源链接，则更新该行并避免重复。
    """
    if markdown is None:
        return None

    source = (source_url or "").strip()
    if not source:
        return markdown

    header = f"> Source: {source}"  # SENSEI: English label
    lines = markdown.splitlines()
    first_non_empty_idx = None
    for idx, line in enumerate(lines):
        if line.strip():
            first_non_empty_idx = idx
            break

    if first_non_empty_idx is not None:
        first_line = lines[first_non_empty_idx].strip()
        if first_line.startswith(("> 来源链接：", "来源链接：", "> Source:")):
            lines[first_non_empty_idx] = header
            return "\n".join(lines)

    if markdown.strip():
        return f"{header}\n\n{markdown}"
    return header


def replace_content_markers(markdown: str, video_id: str, platform: str = 'bilibili') -> str:
    """
    替换 *Content-04:16*、Content-04:16 或 Content-[04:16] 为超链接，跳转到对应平台视频的时间位置
    SENSEI: also accepts h:mm:ss and uses English link text.
    """
    pattern = r"\*?Content-(?:\[(?:(\d{1,2}):)?(\d{1,3}):(\d{2})\]|(?:(\d{1,2}):)?(\d{1,3}):(\d{2}))\*?"

    def replacer(match):
        if match.group(2):
            hh, mm, ss = match.group(1), match.group(2), match.group(3)
        else:
            hh, mm, ss = match.group(4), match.group(5), match.group(6)
        total_seconds = int(hh or 0) * 3600 + int(mm) * 60 + int(ss)
        label = f"{int(hh)}:{int(mm):02d}:{ss}" if hh else f"{int(mm):02d}:{ss}"

        if platform == 'bilibili':
            parsed_video_id = video_id.replace("_p", "?p=")
            url = f"https://www.bilibili.com/video/{parsed_video_id}&t={total_seconds}"
        elif platform == 'youtube':
            url = f"https://www.youtube.com/watch?v={video_id}&t={total_seconds}s"
        elif platform == 'douyin':
            url = f"https://www.douyin.com/video/{video_id}"
        else:
            return f"({label})"

        return f"[▶ {label}]({url})"

    return re.sub(pattern, replacer, markdown)
