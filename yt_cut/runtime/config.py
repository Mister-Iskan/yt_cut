import argparse
import json
import os
import sys
from pathlib import Path

from yt_cut import const
from yt_cut.runtime.imports import import_optional
from yt_cut.system.atomic_write import write_atomic

_platformdirs = import_optional("platformdirs")


def _base_directory(variable: str, fallback: Path) -> Path:
    value = Path(os.environ.get(variable, ""))
    return value if value.is_absolute() else fallback


def private_data_directory() -> Path:
    home = Path.home()
    if os.name == "nt":
        base = _base_directory("LOCALAPPDATA", home / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        base = _base_directory("XDG_DATA_HOME", home / ".local" / "share")
    return base / const.APP_NAME


def runtime_directory() -> Path:
    return private_data_directory() / const.RUNTIME_SUBDIR


def config_file() -> Path:
    home = Path.home()
    if os.name == "nt":
        base = _base_directory("APPDATA", home / "AppData" / "Roaming") / const.APP_NAME
    elif sys.platform == "darwin":
        base = private_data_directory()
    else:
        base = _base_directory("XDG_CONFIG_HOME", home / ".config") / const.APP_NAME
    return base / const.CONFIG_FILENAME


def _check_destination(directory: Path) -> Path:
    resolved = directory.resolve()
    if resolved.is_relative_to(runtime_directory().resolve()):
        raise ValueError("Choose an output directory outside the application's runtime directory.")
    if resolved.exists() and not resolved.is_dir():
        raise ValueError(f"The output path is not a directory: {resolved}")
    return resolved


def _read_saved_directory() -> Path | None:
    path = config_file()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except ValueError as error:
        raise ValueError(f"Could not read {path}. Run {const.APP_NAME} config --reset.") from error

    configured = saved.get("output_dir") if isinstance(saved, dict) else None
    if not isinstance(configured, str):
        raise ValueError(f"{path} is missing the output_dir setting. Run {const.APP_NAME} config --reset.")
    directory = Path(configured)
    if not directory.is_absolute():
        raise ValueError(f"output_dir in {path} must be an absolute path.")
    return directory


def _downloads_directory() -> Path:
    if _platformdirs is None:
        raise RuntimeError(const.INSTALL_DEPENDENCIES_ERROR)
    return _platformdirs.user_downloads_path()


def output_directory(override: Path | None = None) -> Path:
    directory = override.expanduser() if override is not None else _read_saved_directory()
    if directory is None:
        directory = _downloads_directory()
    return _check_destination(directory)


def configure(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog=f"{const.APP_NAME} config", description="Configure the MP3 output directory.")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--output-dir", type=Path, metavar="DIRECTORY", help="Save a new output directory.")
    action.add_argument("--reset", action="store_true", help="Use the system Downloads directory again.")
    args = parser.parse_args(argv)
    path = config_file()
    if args.reset:
        path.unlink(missing_ok=True)
    elif args.output_dir is not None:
        directory = _check_destination(args.output_dir.expanduser())
        path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps({"output_dir": str(directory)}, ensure_ascii=False, indent=2)
        write_atomic(path, (data + "\n").encode())
    print(f"MP3 output directory: {output_directory()}")
    print(f"Config file: {path}")
    return 0
