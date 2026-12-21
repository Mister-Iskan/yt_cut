import os
import shutil
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import BadZipFile, ZipFile


def runtime_directory(app: str) -> Path:
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / app / "runtime"
    if os.name == "nt":
        variable, fallback = "LOCALAPPDATA", home / "AppData" / "Local"
    else:
        variable, fallback = "XDG_DATA_HOME", home / ".local" / "share"
    configured = Path(os.environ.get(variable, ""))
    return (configured if configured.is_absolute() else fallback) / app / "runtime"


def write_atomic(path: Path, data: bytes) -> None:
    temporary = NamedTemporaryFile(dir=path.parent, delete=False)
    staged = Path(temporary.name)
    try:
        with temporary:
            temporary.write(data)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def manage_runtime(app: str, source: Path, command: str) -> None:
    runtime = runtime_directory(app)
    marker = runtime / ".managed"
    owner = f"managed by {app}".encode()
    exists = os.path.lexists(runtime)
    if exists and (runtime.is_symlink() or marker.is_symlink() or not marker.is_file() or marker.read_bytes() != owner):
        raise RuntimeError(f"Not a managed cutter directory: {runtime}")

    if command == "uninstall":
        if exists and Path(sys.prefix).resolve().is_relative_to(runtime.resolve()):
            raise RuntimeError("Run uninstall with the system Python.")
        if exists:
            shutil.rmtree(runtime)
        print(f"Removed cutter runtime: {runtime}")
        return

    try:
        with ZipFile(source) as bundle:
            requirements = bundle.read("requirements.txt")
    except (BadZipFile, KeyError):
        raise ValueError("Build the .pyz first with python build_release.py.") from None

    venv = runtime / ".venv"
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    with ExitStack() as rollback:
        if not exists:
            runtime.mkdir(parents=True)
            rollback.callback(shutil.rmtree, runtime)
            marker.write_bytes(owner)
        if not python.is_file():
            subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], check=True)
        with TemporaryDirectory() as work:
            dependencies = Path(work) / "requirements.txt"
            dependencies.write_bytes(requirements)
            subprocess.run([
                str(python), "-I", "-m", "pip", "--isolated", "install",
                "--disable-pip-version-check", "--no-cache-dir", "-r", str(dependencies),
            ], check=True)
        target = runtime / f"{app}.pyz"
        if target.resolve() != source:
            write_atomic(target, source.read_bytes())
        rollback.pop_all()
    print(f"Installed: {target}")
