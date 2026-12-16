from yt_cut import const


def parse_timecode(value: str) -> int:
    match = const.TIMECODE_PATTERN.fullmatch(value.strip())
    if match is None:
        raise ValueError(const.TIMECODE_ERROR)

    parts = [int(part) for part in match["whole"].split(":")]
    if any(part >= const.SECONDS_PER_MINUTE for part in parts[1:]):
        raise ValueError(const.TIMECODE_ERROR)

    seconds = 0
    for part in parts:
        seconds = seconds * const.SECONDS_PER_MINUTE + part
    fraction = (match["fraction"] or "").ljust(3, "0")
    return seconds * const.MILLISECONDS_PER_SECOND + int(fraction)


def seconds_arg(milliseconds: int) -> str:
    seconds, fraction = divmod(milliseconds, const.MILLISECONDS_PER_SECOND)
    return f"{seconds}.{fraction:03d}"
