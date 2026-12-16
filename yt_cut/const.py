import re

APP_NAME = "youtube-audio-cutter"
VERSION = "0.1.0"
MIN_PYTHON = (3, 11)
ARCHIVE_NAME = f"{APP_NAME}.pyz"
OWNER = f"managed by {APP_NAME}".encode()
RUNTIME_SUBDIR = "runtime"
VENV_SUBDIR = ".venv"
CONFIG_FILENAME = "config.json"
RUNTIME_MARKER = ".managed"
REQUIREMENTS_FILENAME = "requirements.txt"
LAUNCHER_MODE = 0o755

YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"})
SHORT_HOSTS = frozenset({"youtu.be", "www.youtu.be"})
VIDEO_ID_PATTERN = re.compile(r"[a-zA-Z0-9_-]{11}")
VIDEO_PATH_PATTERN = re.compile(r"/(?:shorts|embed|live)/([^/]+)/?")
MAX_QUERY_FIELDS = 100
YOUTUBE_WATCH_URL = "https://www.youtube.com/watch?v={video_id}"

TIMECODE_PATTERN = re.compile(r"(?P<whole>[0-9]{1,9}(?::[0-9]{1,9}){0,2})(?:\.(?P<fraction>[0-9]{1,3}))?")
TIMECODE_ERROR = "Use seconds, MM:SS, or HH:MM:SS, for example 01:23.500."
SECONDS_PER_MINUTE = 60
MILLISECONDS_PER_SECOND = 1000
MONO_SAMPLE_RATE = 48_000
MP3_QUALITY = 2
CLIP_FILENAME = "clip.mp3"
CLIP_DURATION_TOLERANCE_MS = 100
FFMPEG_TOOLS = ("ffmpeg", "ffprobe")
YOUTUBE_JS_RUNTIMES = ("deno", "node")
DOWNLOAD_TIMEOUT_SECONDS = 15
DOWNLOAD_TIMEOUT_MICROSECONDS = DOWNLOAD_TIMEOUT_SECONDS * 1_000_000
DOWNLOAD_RETRIES = 2
TOOL_DIAGNOSTIC_BYTES = 4096
TOOL_DIAGNOSTIC_CHARS = 240
TOOL_ERROR_PATTERN = re.compile(r"\b(?:error|failed|timed out)\b", re.IGNORECASE)
TOOL_URL_PATTERN = re.compile(r"https?://\S+")
INSTALL_DEPENDENCIES_ERROR = f"Install the dependencies with python -m pip install -r {REQUIREMENTS_FILENAME}."

ARCHIVE_FILES = {
    "__main__.py": "yt_cut/runtime/installer.py",
    REQUIREMENTS_FILENAME: REQUIREMENTS_FILENAME,
    "yt_cut/__init__.py": "yt_cut/__init__.py",
    "yt_cut/const.py": "yt_cut/const.py",
    "yt_cut/run.py": "yt_cut/run.py",
    "yt_cut/audio/__init__.py": "yt_cut/audio/__init__.py",
    "yt_cut/audio/clip_parser.py": "yt_cut/audio/clip_parser.py",
    "yt_cut/audio/cutter.py": "yt_cut/audio/cutter.py",
    "yt_cut/audio/timecode.py": "yt_cut/audio/timecode.py",
    "yt_cut/dto/__init__.py": "yt_cut/dto/__init__.py",
    "yt_cut/dto/clip_request.py": "yt_cut/dto/clip_request.py",
    "yt_cut/runtime/__init__.py": "yt_cut/runtime/__init__.py",
    "yt_cut/runtime/config.py": "yt_cut/runtime/config.py",
    "yt_cut/runtime/imports.py": "yt_cut/runtime/imports.py",
    "yt_cut/system/__init__.py": "yt_cut/system/__init__.py",
    "yt_cut/system/atomic_write.py": "yt_cut/system/atomic_write.py",
    "yt_cut/system/tool_process.py": "yt_cut/system/tool_process.py",
}
