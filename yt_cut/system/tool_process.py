import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryFile

from yt_cut import const


def run_tool(label: str, command: list[str], *, cwd: Path | None = None) -> str:
    with TemporaryFile() as logs:
        result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=logs, text=True, errors="replace")
        logs.seek(max(0, logs.tell() - const.TOOL_DIAGNOSTIC_BYTES))
        diagnostics = logs.read().decode("utf-8", errors="replace").strip()
    if diagnostics:
        print(diagnostics, file=sys.stderr)
    if result.returncode == 0:
        return result.stdout

    lines = [line.strip() for line in diagnostics.splitlines() if line.strip() not in ("", "ERROR:")]
    fallback = lines[-1] if lines else f"exit status {result.returncode}"
    detail = next((line for line in lines if const.TOOL_ERROR_PATTERN.search(line)), fallback)
    detail = const.TOOL_URL_PATTERN.sub("[URL]", detail)[:const.TOOL_DIAGNOSTIC_CHARS]
    raise RuntimeError(f"{label} failed: {detail}")
