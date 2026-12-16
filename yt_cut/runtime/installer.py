import os
import shlex
import shutil
import subprocess
import sys
from contextlib import ExitStack, suppress
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from yt_cut import const
from yt_cut.run import main as run_cli
from yt_cut.runtime.config import config_file, private_data_directory, runtime_directory
from yt_cut.system.atomic_write import write_atomic


class Installation:
    def __init__(self) -> None:
        self.runtime = runtime_directory()
        self.venv = self.runtime / const.VENV_SUBDIR
        interpreter = Path("Scripts", "python.exe") if os.name == "nt" else Path("bin", "python")
        self.python = self.venv / interpreter
        self.archive = self.runtime / const.ARCHIVE_NAME
        self.settings = config_file()
        self.launcher = (
            private_data_directory() / "bin" / f"{const.APP_NAME}.cmd" if os.name == "nt"
            else Path.home() / ".local" / "bin" / const.APP_NAME
        )

    def install(self, source: Path) -> None:
        with ZipFile(source) as bundle:
            requirements = bundle.read(const.REQUIREMENTS_FILENAME)

        if os.path.lexists(self.launcher) and not self._owns_launcher():
            raise RuntimeError(f"Another file already exists at {self.launcher}.")

        with ExitStack() as rollback:
            if os.path.lexists(self.runtime):
                self._check_runtime_owner()
            else:
                self.runtime.mkdir(parents=True)
                rollback.callback(shutil.rmtree, self.runtime)
                (self.runtime / const.RUNTIME_MARKER).write_bytes(const.OWNER)

            self._install_dependencies(requirements)
            if source.resolve() != self.archive.resolve():
                write_atomic(self.archive, source.read_bytes())
            self.launcher.parent.mkdir(parents=True, exist_ok=True)
            write_atomic(self.launcher, self._launcher_content(), const.LAUNCHER_MODE)
            rollback.pop_all()

        print(f"Installed: {self.launcher}")
        if shutil.which(const.APP_NAME) is None:
            print(f"Add {self.launcher.parent} to PATH or run the launcher by its full path.")
        if not all(shutil.which(executable) for executable in const.FFMPEG_TOOLS):
            print("Install FFmpeg with ffprobe and add both to PATH.")
        if not any(shutil.which(executable) for executable in const.YOUTUBE_JS_RUNTIMES):
            print("Install Deno 2.3+ or Node.js 22+ and add it to PATH.")

    def uninstall(self) -> None:
        if os.path.lexists(self.runtime):
            self._check_runtime_owner()
            if Path(sys.prefix).resolve().is_relative_to(self.runtime.resolve()):
                raise RuntimeError("Run uninstall through the launcher or system Python.")
            shutil.rmtree(self.runtime)

        if self._owns_launcher():
            self.launcher.unlink()
        self.settings.unlink(missing_ok=True)
        parents = [self.settings.parent, self.runtime.parent]
        if os.name == "nt":
            parents.insert(0, self.launcher.parent)
        for parent in parents:
            with suppress(OSError):
                parent.rmdir()
        print("Removed the application and its settings.")

    def run(self, source: Path, arguments: list[str]) -> int:
        info_request = len(arguments) == 1 and arguments[0] in ("--help", "-h", "--version")
        if info_request or Path(sys.prefix).resolve() == self.venv.resolve():
            return run_cli(arguments)
        if not self.python.is_file():
            print(f'Install the application first with python "{source}" install.', file=sys.stderr)
            return 2
        command = [str(self.python), "-I", str(self.archive), *arguments]
        if os.name != "nt":
            os.execv(self.python, command)
        return subprocess.run(command).returncode

    def _launcher_content(self) -> bytes:
        owner = const.OWNER.decode()
        if os.name == "nt":
            interpreter = "py -3" if shutil.which("py") else "python"
            script = (
                f"@rem {owner}\r\n"
                "@setlocal DisableDelayedExpansion\r\n"
                f'@{interpreter} -I "%~dp0..\\{const.RUNTIME_SUBDIR}\\{const.ARCHIVE_NAME}" %*\r\n'
            )
        else:
            interpreter = shlex.quote(getattr(sys, "_base_executable", sys.executable))
            target = shlex.quote(str(self.archive))
            script = f'#!/bin/sh\n# {owner}\nexec {interpreter} -I {target} "$@"\n'
        return script.encode()

    def _owns_launcher(self) -> bool:
        if self.launcher.is_symlink() or not self.launcher.is_file():
            return False
        with self.launcher.open("rb") as stream:
            first = stream.readline(256).strip()
            second = stream.readline(256).strip()
        return first == b"@rem " + const.OWNER or second == b"# " + const.OWNER

    def _check_runtime_owner(self) -> None:
        marker = self.runtime / const.RUNTIME_MARKER
        if self.runtime.is_symlink() or marker.is_symlink() or not marker.is_file() or marker.read_bytes() != const.OWNER:
            raise RuntimeError(f"The runtime directory has no valid installer marker: {self.runtime}")

    def _install_dependencies(self, requirements: bytes) -> None:
        if not self.python.is_file():
            subprocess.run([sys.executable, "-I", "-m", "venv", str(self.venv)], check=True)
        with TemporaryDirectory(prefix=f"{const.APP_NAME}-") as temporary:
            requirements_file = Path(temporary) / const.REQUIREMENTS_FILENAME
            requirements_file.write_bytes(requirements)
            subprocess.run([
                str(self.python), "-I", "-m", "pip", "--isolated", "install",
                "--disable-pip-version-check", "--no-cache-dir", "-r", str(requirements_file),
            ], check=True)


def main(source: Path, arguments: list[str]) -> int:
    if sys.version_info < const.MIN_PYTHON:
        version = ".".join(map(str, const.MIN_PYTHON))
        print(f"Python {version} or newer is required.", file=sys.stderr)
        return 2

    installation = Installation()
    commands = {"install": partial(installation.install, source), "uninstall": installation.uninstall}
    command = commands.get(arguments[0]) if len(arguments) == 1 else None
    try:
        if command is not None:
            command()
            return 0
        return installation.run(source, arguments)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Could not run the command: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[0]).resolve(), sys.argv[1:]))
