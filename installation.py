import os
import shutil
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZipFile, is_zipfile


def runtime_directory(app: str) -> Path:
    home = Path.home()
    if sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        variable = "LOCALAPPDATA" if os.name == "nt" else "XDG_DATA_HOME"
        fallback = home / "AppData" / "Local" if os.name == "nt" else home / ".local" / "share"
        configured = Path(os.environ.get(variable, ""))
        base = configured if configured.is_absolute() else fallback
    return base / app / "runtime"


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
    if os.path.lexists(runtime):
        if runtime.is_symlink() or marker.is_symlink() or not marker.is_file() or marker.read_bytes() != owner:
            raise RuntimeError(f"Not a managed cutter directory: {runtime}")

    if command == "uninstall":
        if runtime.exists():
            if Path(sys.prefix).resolve().is_relative_to(runtime.resolve()):
                raise RuntimeError("Run uninstall with the system Python.")
            shutil.rmtree(runtime)
        print(f"Removed cutter runtime: {runtime}")
        return

    if not is_zipfile(source):
        raise ValueError("Build the .pyz first with python build_release.py.")
    with ZipFile(source) as bundle:
        requirements = bundle.read("requirements.txt")

    venv = runtime / ".venv"
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    with ExitStack() as rollback:
        if not runtime.exists():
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
