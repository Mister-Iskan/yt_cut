import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

APP = "youtube-audio-cutter"
VERSION = "0.1.0"


def youtube_id(link: str) -> str:
    url = urlsplit(link.strip())
    host = url.netloc.lower()
    video_id = ""
    if host in {"youtu.be", "www.youtu.be"}:
        video_id = url.path.strip("/")
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
        if url.path == "/watch":
            video_id = parse_qs(url.query, max_num_fields=100).get("v", [""])[0]
        elif match := re.fullmatch(r"/(?:shorts|embed|live)/([^/]+)/?", url.path):
            video_id = match[1]
    if url.scheme not in {"http", "https"} or not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id):
        raise ValueError("Provide a link to a single YouTube video.")
    return video_id


def timecode_ms(value: str) -> int:
    value = value.strip()
    if not re.fullmatch(r"[0-9]{1,9}(?::[0-5]?[0-9]){0,2}(?:\.[0-9]{1,3})?", value):
        raise ValueError("Use seconds, MM:SS or HH:MM:SS, for example 01:23.500.")
    whole, _, fraction = value.partition(".")
    seconds = 0
    for part in whole.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds * 1000 + int(fraction.ljust(3, "0"))


def report(stage: str, value: int = 0) -> None:
    if os.environ.get("YTCUT_PROGRESS") == "1":
        print(f"yt-cut:{stage}:{value}", file=sys.stderr, flush=True)


def run_tool(name: str, command: list[str], directory: Path, timeout: int = 12) -> bytes:
    try:
        result = subprocess.run(command, cwd=directory, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{name}: нет ответа за {timeout} с.") from None
    if result.returncode == 0:
        return result.stdout
    error = result.stderr.decode(errors="replace").lower()
    if "not a bot" in error or "sign in" in error:
        raise RuntimeError("YouTube запросил вход или проверку. Выберите общедоступный ролик.")
    if "private video" in error or "video unavailable" in error:
        raise RuntimeError("Ролик недоступен или закрыт для просмотра.")
    if "requested format is not available" in error:
        raise RuntimeError("У этого ролика нет доступной аудиодорожки.")
    if any(token in error for token in ("ssl", "tls", "timed out", "connection", "end of file")):
        raise RuntimeError(f"{name}: соединение с YouTube прервано. Проверьте сеть и повторите попытку.")
    raise RuntimeError(f"{name}: ошибка обработки аудио (код {result.returncode}).")


def download(directory: Path, video_id: str, start_ms: int, end_ms: int, mono: bool) -> None:
    from segments import NoIndex, download_segments

    report("metadata")
    result = run_tool("yt-dlp", [
        sys.executable, "-I", "-m", "yt_dlp", "--ignore-config", "--no-plugin-dirs", "--no-cache-dir",
        "--js-runtimes", "node", "--no-playlist", "--skip-download", "--socket-timeout", "6",
        "--extractor-retries", "2", "--format", "bestaudio[protocol=https][ext=m4a]/bestaudio[protocol=https]/bestaudio",
        "--print", "%(.{url,http_headers,duration,live_status,ext,protocol})j",
        "--", f"https://www.youtube.com/watch?v={video_id}",
    ], directory, timeout=40)
    stream = json.loads(result)
    if stream.get("live_status") in ("is_live", "is_upcoming"):
        raise ValueError("Выберите завершённую запись, а не прямой эфир.")
    if stream.get("duration") is not None and stream["duration"] < end_ms / 1000:
        raise ValueError("Конец отрывка выходит за пределы ролика.")
    url = urlsplit(stream["url"])
    if url.scheme != "https" or not (url.hostname or "").endswith(".googlevideo.com"):
        raise ValueError("YouTube не предоставил прямой адрес аудиодорожки.")

    source = directory / "audio.m4a"
    try:
        if stream["ext"] != "m4a" or stream["protocol"] != "https":
            raise NoIndex
        seek = download_segments(stream, source, start_ms, end_ms, report)
        inputs = ["-protocol_whitelist", "file", "-format_whitelist", "mov,mp4,m4a,3gp,3g2,mj2",
                  "-i", source.name, "-ss", f"{seek:.6f}"]
        report("encode")
    except NoIndex:
        report("fallback")
        headers = "".join(f"{key}: {value}\r\n" for key, value in stream["http_headers"].items())
        inputs = ["-protocol_whitelist", "https,tls,tcp,crypto", "-rw_timeout", "8000000", "-headers", headers,
                  "-ss", f"{start_ms / 1000:.3f}", "-i", stream["url"]]

    run_tool("FFmpeg", [
        "ffmpeg", "-nostdin", "-v", "error", *inputs, "-t", f"{(end_ms - start_ms) / 1000:.3f}",
        "-vn", "-map_metadata", "-1", "-c:a", "libmp3lame", "-q:a", "2",
        *(["-ac", "1", "-ar", "48000"] if mono else []), "-abort_on", "empty_output", "clip.mp3",
    ], directory, timeout=22)


def measure_clip(path: Path, mono: bool) -> float:
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("No clip downloaded. Check that the video is available and has finished.")
    if not 0 < path.stat().st_size <= 8 * 1024 * 1024:
        raise RuntimeError("Expected a non-empty MP3 up to 8 MiB.")
    data = json.loads(run_tool("ffprobe", [
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", "mp3",
        "-select_streams", "a:0", "-show_entries", "stream=codec_name,channels,sample_rate:frame=nb_samples",
        "-of", "json", path.name,
    ], path.parent))
    if not data.get("streams"):
        raise RuntimeError("No audio stream in the downloaded MP3.")
    stream = data["streams"][0]
    rate = int(stream.get("sample_rate", 0))
    samples = sum(int(frame.get("nb_samples", 0)) for frame in data.get("frames", []))
    if stream.get("codec_name") != "mp3" or rate <= 0 or samples <= 0:
        raise RuntimeError("Could not decode a valid MP3.")
    if mono and (rate != 48_000 or stream.get("channels") != 1):
        raise RuntimeError("Expected a mono MP3 at 48 kHz.")
    return samples * 1000 / rate


def cut(url: str, start: str, end: str, directory: Path, mono: bool) -> tuple[Path, float]:
    video_id = youtube_id(url)
    start_ms, end_ms = timecode_ms(start), timecode_ms(end)
    requested_ms = end_ms - start_ms
    if not 3000 <= requested_ms <= 20_000:
        raise ValueError("A voice sample must be between 3 and 20 seconds.")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("Install FFmpeg with ffprobe and add both to PATH.")
    if find_spec("yt_dlp") is None or find_spec("requests") is None:
        raise RuntimeError("Install yt-dlp and requests in the cutter's Python environment.")

    section = f"{start_ms / 1000:.3f}-{end_ms / 1000:.3f}"
    case_mask = sum(1 << index for index, char in enumerate(video_id) if char.isupper())
    suffix = "-mono-48k" if mono else ""
    target = directory / f"{video_id}-{case_mask:03x}_{section}{suffix}.mp3"
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"{target.name} already exists.")
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".cut-", dir=directory) as work:
        clip = Path(work) / "clip.mp3"
        download(clip.parent, video_id, start_ms, end_ms, mono)
        report("verify")
        duration = measure_clip(clip, mono)
        if abs(duration - requested_ms) > 100:
            raise RuntimeError("The audio duration does not match the requested clip.")
        target.hardlink_to(clip)
    return target, duration


def main() -> None:
    parser = argparse.ArgumentParser(prog=APP, description="Cut a YouTube voice sample for Obsidian.")
    parser.add_argument("--version", action="version", version=f"{APP} {VERSION}")
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--mono-48k", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("url")
    parser.add_argument("start")
    parser.add_argument("end")
    args = parser.parse_args()
    path, duration = cut(args.url, args.start, args.end, args.output_dir.expanduser(), args.mono_48k)
    print(json.dumps({"file": path.name, "durationMs": duration}) if args.json else f"MP3: {path}")


if __name__ == "__main__":
    manage = sys.argv[1:] in (["install"], ["uninstall"])
    try:
        if sys.version_info < (3, 11):
            raise RuntimeError("Python 3.11 or newer is required.")
        if manage:
            from installation import manage_runtime

            manage_runtime(APP, Path(sys.argv[0]).resolve(), sys.argv[1])
        else:
            main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        prefix = "Could not update the cutter" if manage else "Could not save MP3"
        print(f"{prefix}: {error}", file=sys.stderr)
        raise SystemExit(1)
    except KeyboardInterrupt:
        raise SystemExit(130)
