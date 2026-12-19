import re
import struct
from pathlib import Path

import requests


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

    box = header[position:position + size]
    if len(box) < 32 or box[8] not in (0, 1):
        raise NoIndex
    layout = struct.Struct(">IQQ2xH" if box[8] else ">III2xH")
    if len(box) < 16 + layout.size:
        raise NoIndex
    scale, timestamp, offset, count = layout.unpack_from(box, 16)
    entries = box[16 + layout.size:]
    if not scale or len(entries) != count * 12:
        raise NoIndex

    cursor = position + size + offset
    first = None
    for length, ticks in struct.iter_unpack(">II4x", entries):
        if not 0 < length < 2**31 or not ticks:
            raise NoIndex
        if first is None and (timestamp + ticks) * 1000 > (start_ms - 100) * scale:
            first = cursor
            seek = start_ms / 1000 - timestamp / scale
        cursor += length
        timestamp += ticks
        if timestamp * 1000 >= end_ms * scale:
            if first is None or seek < 0 or cursor - first > 8 * 1024 * 1024:
                raise NoIndex
            return position, first, cursor, seek
    raise NoIndex


def fetch(session, url, start, stop, report):
    for attempt in range(5):
        try:
            with session.get(url, headers={"Range": f"bytes={start}-{stop - 1}"},
                             stream=True, timeout=(5, 8), allow_redirects=False) as response:
                if response.status_code in (401, 403, 404, 429):
                    raise RuntimeError(f"YouTube отклонил запрос аудио (HTTP {response.status_code}).")
                response.raise_for_status()
                match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", ""))
                if not match or response.status_code != 206:
                    raise NoIndex
                begin, last, total = map(int, match.groups())
                if begin != start or last + 1 != min(stop, total) or last < begin:
                    raise NoIndex
                expected = last - begin + 1
                data = bytearray()
                for block in response.iter_content(64 * 1024):
                    data.extend(block)
                    if len(data) > expected:
                        raise NoIndex
                    if start:
                        report("download", len(data) * 100 // expected)
                if len(data) == expected:
                    return bytes(data)
        except requests.RequestException:
            pass
        if attempt < 4:
            report("retry", attempt + 2)
    raise RuntimeError("YouTube прервал передачу аудио. Проверьте соединение и повторите попытку.")


def download_segments(stream: dict, source: Path, start_ms: int, end_ms: int, report) -> float:
    with requests.Session() as session:
        session.headers.update(stream["http_headers"])
        session.headers["Accept-Encoding"] = "identity"
        report("index")
        header = fetch(session, stream["url"], 0, 65536, report)
        init, first, stop, seek = segment_range(header, start_ms, end_ms)
        report("download", 0)
        audio = fetch(session, stream["url"], first, stop, report)
        if len(audio) != stop - first:
            raise NoIndex
        source.write_bytes(header[:init] + audio)
        return seek
