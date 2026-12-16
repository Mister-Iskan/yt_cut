from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from yt_cut import const
from yt_cut.system.atomic_write import write_atomic


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    dist = root / "dist"
    dist.mkdir(exist_ok=True)
    archive = dist / const.ARCHIVE_NAME
    checksum_file = dist / f"{const.ARCHIVE_NAME}.sha256"
    buffer = BytesIO()
    with ZipFile(buffer, "w") as bundle:
        for target, source in const.ARCHIVE_FILES.items():
            bundle.writestr(ZipInfo(target), (root / source).read_bytes(), compress_type=ZIP_DEFLATED)
    content = buffer.getvalue()
    checksum = sha256(content).hexdigest()
    write_atomic(archive, content)
    write_atomic(checksum_file, f"{checksum}  {archive.name}\n".encode("ascii"))
    print(archive)
    print(checksum_file)


if __name__ == "__main__":
    main()
