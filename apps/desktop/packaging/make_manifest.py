r"""Sinh `latest.json` cho một bản phát hành Desktop (T7.10). Desktop đọc file này để biết có bản mới.

    .venv\Scripts\python apps\desktop\packaging\make_manifest.py dist\desktop\GiaSuExcel-Setup-0.2.0.exe ^
        --version 0.2.0 --url <địa chỉ HTTPS của file cài đặt trên GitHub Release> ^
        --notes-file ghi-chu.md --out dist\desktop\latest.json

Workflow .github/workflows/release-desktop.yml chạy lệnh này khi phát hành.

Bản tối thiểu lấy từ `minimum-version.txt` cạnh file này nếu không truyền `--minimum`.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
MINIMUM_VERSION_FILE = HERE / "minimum-version.txt"
CHUNK_BYTES = 1024 * 1024


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(
    *, version: str, minimum_version: str, installer_url: str, sha256: str, notes: str
) -> dict[str, Any]:
    """Nội dung `latest.json`; các trường phải khớp `tutor_desktop.update.manifest.parse_manifest`."""
    return {
        "version": version,
        "minimum_version": minimum_version,
        "installer_url": installer_url,
        "sha256": sha256,
        "notes": notes.strip(),
    }


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Sinh latest.json cho bản phát hành Desktop.")
    parser.add_argument("installer", type=Path, help="file cài đặt đã build")
    parser.add_argument("--version", required=True, help="số phiên bản, ví dụ 0.2.0")
    parser.add_argument("--url", required=True, help="địa chỉ HTTPS tải file cài đặt")
    parser.add_argument("--minimum", help="bản tối thiểu còn dùng được (mặc định: minimum-version.txt)")
    parser.add_argument("--notes-file", type=Path, help="ghi chú thay đổi (Markdown)")
    parser.add_argument("--out", type=Path, required=True, help="đường dẫn ghi latest.json")
    args = parser.parse_args(argv)
    minimum = args.minimum or MINIMUM_VERSION_FILE.read_text(encoding="utf-8").strip()
    notes = args.notes_file.read_text(encoding="utf-8") if args.notes_file else ""
    manifest = build_manifest(
        version=args.version,
        minimum_version=minimum,
        installer_url=args.url,
        sha256=sha256_of(args.installer),
        notes=notes,
    )
    args.out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Đã ghi {args.out}: bản {args.version}, tối thiểu {minimum}, SHA-256 {manifest['sha256']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
