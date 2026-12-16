from typing import NamedTuple


class ClipRequest(NamedTuple):
    video_id: str
    start_ms: int
    end_ms: int
