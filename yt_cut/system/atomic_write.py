from pathlib import Path
from tempfile import NamedTemporaryFile


def write_atomic(path: Path, content: bytes, mode: int | None = None) -> None:
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
    try:
        temp_path.write_bytes(content)
        if mode is not None:
            temp_path.chmod(mode)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
