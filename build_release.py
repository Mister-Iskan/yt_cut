from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from installation import write_atomic
from run import APP


def main() -> None:
    root = Path(__file__).resolve().parent
    archive = root / "dist" / f"{APP}.pyz"
    archive.parent.mkdir(exist_ok=True)
    buffer = BytesIO()
    with ZipFile(buffer, "w") as bundle:
        for name in ("run.py", "segments.py", "installation.py", "requirements.txt", "LICENSE"):
            entry = "__main__.py" if name == "run.py" else name
            bundle.writestr(ZipInfo(entry), (root / name).read_bytes(), compress_type=ZIP_DEFLATED)
    content = buffer.getvalue()
    write_atomic(archive, content)
    checksum = f"{sha256(content).hexdigest()}  {archive.name}\n"
    write_atomic(archive.with_suffix(".pyz.sha256"), checksum.encode("ascii"))
    print(archive)


if __name__ == "__main__":
    main()
