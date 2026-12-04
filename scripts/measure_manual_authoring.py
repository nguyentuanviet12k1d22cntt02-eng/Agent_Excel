"""Đo luồng soạn thủ công cho báo cáo mục 5.2 (GĐ10 bước 10.3, T8.6), cùng chỉ số với T5.8 (luồng AI cũ).

Trên 4 bài của bộ dữ liệu thử (b09, b22, b14, b16), dựng bài bằng "Gợi ý từ đề/đáp án" (`excel_core.authoring
.suggest`, không gọi LLM) rồi đo:

- thời gian dựng bản nháp (gợi ý bước) và tự kiểm trên file đề/đáp án, trung vị của nhiều lần;
- hợp lệ 3 tầng (lược đồ, tham chiếu chéo, tự kiểm), độ phủ diff, lỗi chữ gợi ý (số liệu không có trong file);
- với b09 và b22 (có kịch bản viết tay `schemas/tutor-script/v1/examples/`): bước đúng (vùng mục tiêu trùng,
  Jaccard >= 0,5) và điều kiện trùng (cùng loại, phủ vùng), như cách đo của T5.8.

Chạy từ gốc repo (in bảng Markdown):

    .venv\\Scripts\\python scripts/measure_manual_authoring.py [--runs 5]
"""

import argparse
import json
import statistics
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from excel_core.address import parse_range
from excel_core.authoring import compile_authoring, draft_self_check
from excel_core.authoring.suggest import suggest_steps_from_files

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "packages" / "excel_core" / "tests" / "fixtures"
HAND = ROOT / "schemas" / "tutor-script" / "v1" / "examples"
JACCARD = 0.5
NUMBER_ISSUE = "số liệu không có trong file"


@dataclass(frozen=True)
class Lesson:
    folder: str
    title: str
    sheet: str
    hand: str | None = None


LESSONS = (
    Lesson("b09", "b09 định dạng dữ liệu số", "2. Bang_Ke_Ban_Hang", "b09-du-lieu-dang-so"),
    Lesson("b22", "b22 hàm SUM", "Bài 01", "b22-ham-tinh-tong"),
    Lesson("b14", "b14 tạo bảng tính", "Bang_Diem"),
    Lesson("b16", "b16 sắp xếp dữ liệu", "Bai 01"),
)


def cells(sheet: str, address: str | None) -> set[tuple[str, str]]:
    if not address:
        return set()
    return {(sheet, cell) for cell in parse_range(address).cells()}


def targets(step: dict[str, Any], sheet: str) -> set[tuple[str, str]]:
    out: set[tuple[str, str]] = set()
    for cell in step["targets"]["cells"]:
        if cell.get("role", "target") == "target":
            out |= cells(cell.get("sheet") or sheet, cell["range"])
    return out


def checks(step: dict[str, Any], sheet: str) -> list[tuple[str, set[tuple[str, str]]]]:
    return [(c["type"], cells(c.get("sheet") or sheet, c.get("range"))) for c in step["checks"]]


def compare(made: dict[str, Any], hand: dict[str, Any]) -> tuple[float, float]:
    """(bước đúng, điều kiện trùng) của kịch bản `made` so với kịch bản tay `hand`, như T5.8."""
    sheet_made, sheet_hand = made["exercise"]["sheet"], hand["exercise"]["sheet"]
    made_targets = [targets(step, sheet_made) for step in made["steps"]]
    hand_targets = [targets(step, sheet_hand) for step in hand["steps"]]
    matched = sum(
        any(len(h & m) / len(h | m) >= JACCARD for m in made_targets if h | m) for h in hand_targets
    )
    made_checks = [check for step in made["steps"] for check in checks(step, sheet_made)]
    hand_checks = [check for step in hand["steps"] for check in checks(step, sheet_hand)]
    covered = sum(any(kind == k and area <= a for k, a in made_checks) for kind, area in hand_checks)
    return matched / len(hand_targets), covered / len(hand_checks)


def measure(lesson: Lesson, runs: int) -> dict[str, Any]:
    starter, solution = FIXTURES / lesson.folder / "de.xlsx", FIXTURES / lesson.folder / "dap-an.xlsx"
    suggest_ms, check_ms = [], []
    for _ in range(runs):
        began = time.perf_counter()
        result = suggest_steps_from_files(starter, solution)
        suggest_ms.append((time.perf_counter() - began) * 1000)
        doc = result.doc(lesson.title, lesson.sheet)
        began = time.perf_counter()
        report = draft_self_check(doc, lesson.folder, starter, solution)
        check_ms.append((time.perf_counter() - began) * 1000)
    compiled = compile_authoring(doc, lesson.folder)
    states = {item.state.value for item in report.results}
    errors = [f for f in report.findings if f.level == "error"]
    row: dict[str, Any] = {
        "lesson": lesson.title,
        "valid": compiled.script is not None and not errors and states <= {"passed", "needs_excel"},
        "steps": len(result.steps),
        "checks": len(report.results),
        "suggest_ms": statistics.median(suggest_ms),
        "self_check_ms": statistics.median(check_ms),
        "coverage": report.diff_coverage,
        "number_issues": sum(NUMBER_ISSUE in f.message for f in report.findings),
        "skipped": len(result.skipped),
    }
    if lesson.hand and compiled.script is not None:
        hand = json.loads((HAND / f"{lesson.hand}.json").read_text(encoding="utf-8"))
        row["steps_right"], row["checks_shared"] = compare(compiled.script, hand)
    return row


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f}%"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=5, help="số lần đo mỗi bài (lấy trung vị)")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(
        "| Bài | Hợp lệ (3 tầng) | Gọi LLM | Gợi ý bước (ms) | Tự kiểm (ms) | Số bước | Điều kiện"
        " | Độ phủ diff | Lỗi chữ gợi ý | Bước đúng | Điều kiện trùng |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    for lesson in LESSONS:
        row = measure(lesson, args.runs)
        print(
            f"| {row['lesson']} | {'✅' if row['valid'] else '❌'} | 0 | {row['suggest_ms']:.0f}"
            f" | {row['self_check_ms']:.0f} | {row['steps']} | {row['checks']} | {percent(row['coverage'])}"
            f" | {row['number_issues']} | {percent(row.get('steps_right'))}"
            f" | {percent(row.get('checks_shared'))} |"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
