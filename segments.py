import re
import struct
from pathlib import Path

import requests

BLOCK_SIZE = 64 * 1024
MAX_ATTEMPTS = 5
SIDX_LAYOUTS = (struct.Struct(">III2xH"), struct.Struct(">IQQ2xH"))
SEGMENT = struct.Struct(">II4x")


class NoIndex(Exception):
    """The stream needs FFmpeg's native demuxer instead of indexed byte ranges."""


def segment_range(header: bytes, start_ms: int, end_ms: int) -> tuple[int, int, int, float]:
    """Return initialization length, byte range and local seek time from an MP4 sidx box."""
    position = 0
    while position + 8 <= len(header):
        size, kind = struct.unpack_from(">I4s", header, position)
        if size < 8 or position + size > len(header):
            raise NoIndex
        if kind == b"sidx":
            break
        position += size
    else:
        raise NoIndex

    box = memoryview(header)[position:position + size]
    try:
        layout = SIDX_LAYOUTS[box[8]]
        scale, timestamp, offset, count = layout.unpack_from(box, 16)
    except (IndexError, struct.error):
        raise NoIndex from None
    entries = box[16 + layout.size:]
    if not scale or len(entries) != count * SEGMENT.size:
        raise NoIndex

    cursor = position + size + offset
    first, first_time = cursor, timestamp
    preroll = (start_ms - 100) * scale
    for length, ticks in SEGMENT.iter_unpack(entries):
        if not 0 < length < 2**31 or not ticks:
            raise NoIndex
        cursor += length
        timestamp += ticks
        if timestamp * 1000 <= preroll:
            first, first_time = cursor, timestamp
        if timestamp * 1000 >= end_ms * scale:
            break
    else:
        raise NoIndex
    seek = start_ms / 1000 - first_time / scale
    if seek < 0 or cursor - first > 8 * 1024 * 1024:
        raise NoIndex
    return position, first, cursor, seek


def read_range(response: requests.Response, start: int, stop: int, report) -> bytes:
    if response.status_code in (401, 403, 404, 429):
        raise RuntimeError(f"YouTube отклонил запрос аудио (HTTP {response.status_code}).")
    response.raise_for_status()
    match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
    if response.status_code != 206 or not match:
        raise NoIndex
    begin, last, total = map(int, match.groups())
    expected_stop = stop if start else min(stop, total)
    if begin != start or last + 1 != expected_stop or not begin <= last < total:
        raise NoIndex

    expected = last - begin + 1
    data = bytearray()
    for block in response.iter_content(BLOCK_SIZE):
        data.extend(block)
        if len(data) > expected:
            raise NoIndex
        if start:
            report("download", len(data) * 100 // expected)
    if len(data) != expected:
        raise requests.ConnectionError("Incomplete audio response")
    return bytes(data)


def fetch(session: requests.Session, url: str, start: int, stop: int, report) -> bytes:
    headers = {"Range": f"bytes={start}-{stop - 1}"}
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if attempt > 1:
            report("retry", attempt)
        try:
            with session.get(url, headers=headers, stream=True, timeout=(5, 8), allow_redirects=False) as response:
                return read_range(response, start, stop, report)
        except requests.RequestException:
            continue
    raise RuntimeError("YouTube прервал передачу аудио. Проверьте соединение и повторите попытку.")


def download_segments(stream: dict, source: Path, start_ms: int, end_ms: int, report) -> float:
    if stream.get("ext") != "m4a" or stream.get("protocol") != "https":
        raise NoIndex
    with requests.Session() as session:
        session.headers.update(stream["http_headers"])
        session.headers["Accept-Encoding"] = "identity"
        report("index")
        header = fetch(session, stream["url"], 0, BLOCK_SIZE, report)
        init, first, stop, seek = segment_range(header, start_ms, end_ms)
        report("download", 0)
        audio = fetch(session, stream["url"], first, stop, report)
        with source.open("wb") as output:
            output.write(header[:init])
            output.write(audio)
        return seek
