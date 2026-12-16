import argparse
import json
import sys
from pathlib import Path

from yt_cut import const
from yt_cut.audio.clip_parser import parse_clip_request
from yt_cut.audio.cutter import AudioCutter
from yt_cut.dto.clip_request import ClipRequest
from yt_cut.runtime.config import configure


def _configure(arguments: list[str]) -> int:
    try:
        return configure(arguments)
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Could not apply the settings: {error}", file=sys.stderr)
        return 1


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Save a clip from a YouTube video as MP3.",
        epilog=f"Use {const.APP_NAME} config --help for settings and {const.APP_NAME} uninstall to remove the app.",
    )
    parser.add_argument("--version", action="version", version=f"{const.APP_NAME} {const.VERSION}")
    parser.add_argument("--output-dir", type=Path, help="Use this output directory for the current run.")
    parser.add_argument("--mono-48k", action="store_true", help="Save a mono MP3 at 48 kHz.")
    parser.add_argument("--json", action="store_true", help="Print the output filename as JSON.")
    parser.add_argument("url", nargs="?", help="YouTube video URL")
    parser.add_argument("start", nargs="?", help="Start timecode")
    parser.add_argument("end", nargs="?", help="End timecode")
    return parser


def _read_clip_request(args: argparse.Namespace) -> ClipRequest:
    if args.url is not None:
        return parse_clip_request(args.url, args.start, args.end)
    return parse_clip_request(input("YouTube URL: "), input("Start: "), input("End: "))


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments[:1] == ["config"]:
        return _configure(arguments[1:])

    parser = _argument_parser()
    args = parser.parse_args(arguments)
    if args.url is not None and (args.start is None or args.end is None):
        parser.error("provide a URL and both timecodes, or run without positional arguments")

    try:
        request = _read_clip_request(args)
        result = AudioCutter(output_dir=args.output_dir, mono_48k=args.mono_48k).cut(request)
    except (ValueError, RuntimeError, OSError, EOFError) as error:
        print(f"Could not save MP3: {str(error) or 'Input ended unexpectedly.'}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    print(json.dumps({"file": result.name}) if args.json else f"MP3: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
