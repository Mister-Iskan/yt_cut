from urllib.parse import SplitResult, parse_qs, urlsplit

from yt_cut import const
from yt_cut.audio.timecode import parse_timecode
from yt_cut.dto.clip_request import ClipRequest


def parse_clip_request(link: str, start: str, end: str) -> ClipRequest:
    return ClipRequest(_youtube_id(link), parse_timecode(start), parse_timecode(end))


def _id_from_url(url: SplitResult) -> str:
    host = url.hostname
    if not all((url.scheme in ("http", "https"), host == url.netloc.lower())):
        return ""
    if host in const.SHORT_HOSTS:
        return url.path.strip("/")
    if host not in const.YOUTUBE_HOSTS:
        return ""
    if url.path == "/watch":
        return parse_qs(url.query, max_num_fields=const.MAX_QUERY_FIELDS).get("v", [""])[0]
    match = const.VIDEO_PATH_PATTERN.fullmatch(url.path)
    return match[1] if match else ""


def _youtube_id(link: str) -> str:
    video_id = _id_from_url(urlsplit(link.strip()))
    if not const.VIDEO_ID_PATTERN.fullmatch(video_id):
        raise ValueError("Provide a link to a single YouTube video.")
    return video_id
