import shlex
import shutil
import sys
from decimal import Decimal, InvalidOperation
from importlib.util import find_spec
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory

from yt_cut import const
from yt_cut.audio.timecode import seconds_arg
from yt_cut.dto.clip_request import ClipRequest
from yt_cut.runtime.config import output_directory
from yt_cut.system.tool_process import run_tool


def _is_ready_file(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return S_ISREG(info.st_mode) and info.st_size > 0


def _parse_duration(value: str) -> int:
    try:
        return round(Decimal(value.strip()) * const.MILLISECONDS_PER_SECOND)
    except (InvalidOperation, ValueError, OverflowError) as error:
        raise RuntimeError("Could not determine the audio duration.") from error


class AudioCutter:
    def __init__(self, *, output_dir: Path | None = None, mono_48k: bool = False) -> None:
        self._output_dir = output_dir
        self._mono_48k = mono_48k

    def cut(self, request: ClipRequest) -> Path:
        if request.end_ms <= request.start_ms:
            raise ValueError("The clip must end after it starts.")
        destination = output_directory(self._output_dir)
        suffix = "-mono-48k" if self._mono_48k else ""
        start, end = seconds_arg(request.start_ms), seconds_arg(request.end_ms)
        target = destination / f"{request.video_id}_{start}-{end}{suffix}.mp3"
        if _is_ready_file(target):
            return target

        ffmpeg, ffprobe = (shutil.which(tool) for tool in const.FFMPEG_TOOLS)
        if ffmpeg is None or ffprobe is None:
            raise RuntimeError("Install FFmpeg with ffprobe and add both to PATH. On macOS, run brew install ffmpeg.")

        destination.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".cut-", dir=destination) as temporary:
            directory = Path(temporary)
            clip = self._download_clip(request, directory)
            length = self._audio_length_ms(ffprobe, clip)
            requested_length = request.end_ms - request.start_ms
            if length + const.CLIP_DURATION_TOLERANCE_MS < requested_length:
                raise RuntimeError("The download ended before the requested clip end.")
            clip.replace(target)
        return target

    def _download_clip(self, request: ClipRequest, directory: Path) -> Path:
        if find_spec("yt_dlp") is None:
            raise RuntimeError(const.INSTALL_DEPENDENCIES_ERROR)

        section = f"*{seconds_arg(request.start_ms)}-{seconds_arg(request.end_ms)}"
        duration = run_tool(
            "yt-dlp",
            [
                sys.executable, "-m", "yt_dlp",
                "--ignore-config", "--no-plugin-dirs", "--no-cache-dir", "--js-runtimes", "node",
                "--no-playlist", "--no-mtime", "--no-progress",
                "--match-filter", "!is_live & !is_upcoming",
                "--socket-timeout", str(const.DOWNLOAD_TIMEOUT_SECONDS),
                "--retries", str(const.DOWNLOAD_RETRIES), "--abort-on-unavailable-fragments",
                "--format", "bestaudio", "--download-sections", section, "--force-keyframes-at-cuts",
                "--downloader-args", f"ffmpeg_i:-rw_timeout {const.DOWNLOAD_TIMEOUT_MICROSECONDS}",
                "--downloader-args", self._ffmpeg_output_args(),
                "--print", "before_dl:%(duration)s", "--no-simulate", "--output", const.CLIP_FILENAME,
                "--", const.YOUTUBE_WATCH_URL.format(video_id=request.video_id),
            ],
            cwd=directory,
        ).strip()
        if duration and duration != "NA":
            video_length = _parse_duration(duration)
            if request.end_ms > video_length:
                raise ValueError(f"The clip end exceeds the audio duration ({seconds_arg(video_length)} s).")
        clip = directory / const.CLIP_FILENAME
        if not _is_ready_file(clip):
            raise RuntimeError("Could not retrieve the audio clip. Check that the video is available and has finished.")
        return clip

    def _ffmpeg_output_args(self) -> str:
        options = ["-map_metadata", "-1", "-c:a", "libmp3lame", "-q:a", str(const.MP3_QUALITY)]
        if self._mono_48k:
            options.extend(("-ac", "1", "-ar", str(const.MONO_SAMPLE_RATE)))
        options.extend(("-f", "mp3", "-abort_on", "empty_output"))
        return f"ffmpeg_o:{shlex.join(options)}"

    @staticmethod
    def _audio_length_ms(ffprobe: str, source: Path) -> int:
        duration = run_tool(
            "ffprobe",
            [
                ffprobe, "-v", "error", "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1", str(source),
            ],
        )
        return _parse_duration(duration)
