"""Đo chất lượng AI soạn hướng dẫn trên một bộ bài, so các mô hình (T5.8, kế hoạch AI soạn quy trình GĐ2).

Mỗi mô hình soạn mỗi bài `--runs` lần, kết quả ghi vào `<thư mục ra>/<mô hình>.json` kèm nguyên văn lời để
người đọc xem lại. Bảng điểm gộp mọi tệp trong thư mục ra, nên đo mô hình của nhà cung cấp khác ở lần chạy sau
vẫn vào cùng bảng.

Chạy từ gốc repo, khóa API nhập khi được hỏi (chỉ hiện dấu *, không ghi ra đâu):

    .venv\\Scripts\\python scripts/evaluate_ai_authoring.py ket-qua --base-url https://…/v1 --model mercury-3
    .venv\\Scripts\\python scripts/evaluate_ai_authoring.py ket-qua --baseline   # lời gợi ý, không gọi AI
    .venv\\Scripts\\python scripts/evaluate_ai_authoring.py ket-qua --table      # chỉ in bảng điểm

Bộ bài mặc định là bài nhóm tự soạn (`scripts/data/ai_eval_set.json`). Bài của trung tâm chỉ được đo khi trung
tâm đồng ý gửi cho nhà cung cấp AI: viết một tệp cùng dạng để ngoài git rồi truyền `--set`.
"""

import argparse
import getpass
import json
import re
import statistics
import sys
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

from tutor_backend.ai.claude_client import ClaudeClient, is_claude
from tutor_backend.ai.evaluation import Flaw, Lesson, evaluate_lesson, load_lessons
from tutor_backend.ai.llm_client import LLMClient, LLMError, LLMOutputError, OpenAICompatibleClient

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SET = ROOT / "scripts" / "data" / "ai_eval_set.json"
WORDS_ONLY = "+words"  # đuôi tên mô hình: không lập dàn ý, chỉ viết lời trên khung mặc định
BASELINE = "Lời gợi ý (không AI)"
ATTEMPTS = 3  # dịch vụ giới hạn lượt gọi hoặc lỗi mạng thì chờ rồi thử lại
WAIT_SECONDS = 15
TIMEOUT_SECONDS = 120
MAX_TOKENS = 24_000  # như mặc định của Backend

Json = dict[str, Any]


def ask_key() -> str:
    """Hỏi khóa API, mỗi ký tự hiện một dấu * để biết đã dán được. Bỏ ký tự điều khiển (Ctrl+V) lẫn vào."""
    while True:
        text = getpass.getpass("Dán khóa API rồi nhấn Enter: ", echo_char="*")
        if key := "".join(ch for ch in text if ch.isprintable()).strip():
            print(f"Đã nhận khóa ({len(key)} ký tự), bắt đầu đo.", flush=True)
            return key
        print("Chưa nhận được khóa, dán lại giúp.", flush=True)


def attempt(
    lesson: Lesson,
    client: LLMClient | None,
    run: int,
    wait: float = WAIT_SECONDS,
    *,
    words_only: bool = False,
) -> Json:
    """Một lần soạn. Lỗi dịch vụ sau `ATTEMPTS` lần thì ghi `error`, không dừng cả bộ đo."""
    for turn in range(1, ATTEMPTS + 1):
        try:
            return {"run": run, **asdict(evaluate_lesson(lesson, client, words_only=words_only))}
        except LLMError as exc:
            error = str(exc)
            if turn < ATTEMPTS:
                time.sleep(wait)
    return {"run": run, "lesson": lesson.id, "held_out": lesson.held_out, "error": error}


def measure(
    lessons: Sequence[Lesson],
    client: LLMClient | None,
    runs: int,
    workers: int,
    progress: Callable[[str], None] = lambda _: None,
    *,
    words_only: bool = False,
) -> list[Json]:
    jobs = [(lesson, run) for run in range(1, runs + 1) for lesson in lessons]
    # Lần gọi đầu chạy riêng, không thử lại: sai khóa, sai tên mô hình thì dừng ngay. AI có trả lời nhưng hỏng
    # (bài đầu quá dài) không phải lỗi khóa: thử lại như các bài khác
    first, *rest = jobs
    try:
        results = [{"run": first[1], **asdict(evaluate_lesson(first[0], client, words_only=words_only))}]
    except LLMOutputError:
        results = [attempt(first[0], client, first[1], words_only=words_only)]
    progress(f"1/{len(jobs)} {first[0].id}")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for row in pool.map(lambda job: attempt(job[0], client, job[1], words_only=words_only), rest):
            results.append(row)
            progress(f"{len(results)}/{len(jobs)} {row['lesson']}{' LỖI' if 'error' in row else ''}")
    return results


def summary(rows: Sequence[Json]) -> Json:
    """Điểm của một nhóm bài. Tỷ lệ bước sạch tính theo từng lượt chạy để thấy cả lượt thấp nhất."""
    good = [row for row in rows if "error" not in row]
    by_run: dict[int, list[Json]] = {}
    for row in good:
        by_run.setdefault(row["run"], []).append(row)
    clean = [
        sum(row["clean_steps"] for row in part) / steps
        for part in by_run.values()
        if (steps := sum(row["steps"] for row in part))
    ]
    reviewed_rows = [row for row in good if "reviewed_steps" in row]
    reviewed_total = sum(row["steps"] for row in reviewed_rows)
    reviewed = (
        sum(row["reviewed_steps"] for row in reviewed_rows) / reviewed_total if reviewed_total else None
    )
    leaked_rows = [row for row in good if "leaked" in row]
    missing_rows = [row for row in good if "missing_criteria" in row]
    return {
        "runs": len(rows),
        "errors": len(rows) - len(good),
        "valid": _mean([float(row["valid"]) for row in good]),
        "steps_right": _mean([row["steps_right"] for row in good]),
        "order": _mean([row.get("order") for row in good]),
        "checks_shared": _mean([row["checks_shared"] for row in good]),
        "coverage": _mean([row["coverage"] for row in good]),
        "reviewed": reviewed,
        "doubts": _mean([float(row["doubts"]) for row in good if "doubts" in row]),
        "leaked": sum(row["leaked"] for row in leaked_rows) if leaked_rows else None,
        "missing_criteria": sum(row["missing_criteria"] for row in missing_rows) if missing_rows else None,
        "clean": _mean(clean),
        "clean_min": min(clean, default=None),
        "seconds": _mean([row["duration_ms"] / 1000 for row in good]),
        "tokens": _mean([float(row["tokens"]) for row in good]),
        "steps": sum(row["steps"] for row in good),
        "flaws": {flaw.value: sum(row["flaws"].get(flaw.value, 0) for row in good) for flaw in Flaw},
    }


def table(files: Sequence[Json]) -> str:
    lines = []
    for title, held_out in (("Bài giữ kín", True), ("Bài để chỉnh lời nhắc", False)):
        groups = [
            (data["model"], summary([row for row in data["results"] if row["held_out"] == held_out]))
            for data in files
        ]
        groups = [(model, points) for model, points in groups if points["runs"]]
        if not groups:
            continue
        lines += [
            f"### {title}",
            "",
            "| Mô hình | Bước sạch (thấp nhất) | Kịch bản hợp lệ | Bước đúng | Đúng thứ tự | Điều kiện trùng"
            " | Độ phủ | Đã kiểm | Bước cần xem | Lọt | Thiếu mốc"
            " | Giây mỗi bài | Token mỗi bài | Lần lỗi |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {model} | {_percent(p['clean'])} ({_percent(p['clean_min'])}) | {_percent(p['valid'])}"
            f" | {_percent(p['steps_right'])} | {_percent(p['order'])} | {_percent(p['checks_shared'])}"
            f" | {_percent(p['coverage'])} | {_percent(p['reviewed'])} | {_number(p['doubts'], 1)}"
            f" | {_count(p['leaked'])} | {_count(p['missing_criteria'])}"
            f" | {_number(p['seconds'], 1)} | {_number(p['tokens'], 0)} | {p['errors']}/{p['runs']} |"
            for model, p in groups
        ]
        lines += [
            "",
            "| Mô hình | Số bước | " + " | ".join(flaw.value for flaw in Flaw) + " |",
            "|---" * (len(Flaw) + 2) + "|",
        ]
        lines += [
            f"| {model} | {p['steps']} | " + " | ".join(str(p["flaws"][flaw.value]) for flaw in Flaw) + " |"
            for model, p in groups
        ]
        lines.append("")
    return "\n".join(lines)


def _mean(values: Sequence[float | None]) -> float | None:
    known = [value for value in values if value is not None]
    return statistics.mean(known) if known else None


def _percent(value: float | None) -> str:
    return "—" if value is None else f"{value * 100:.0f}%"


def _number(value: float | None, digits: int) -> str:
    return "—" if value is None else f"{value:,.{digits}f}".translate(str.maketrans(",.", ".,"))


def _count(value: int | None) -> str:
    return "—" if value is None else str(value)


def _save(folder: Path, model: str, results: list[Json]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    name = "khong-ai" if model == BASELINE else re.sub(r"[^A-Za-z0-9.-]+", "-", model)
    text = json.dumps({"model": model, "results": results}, ensure_ascii=False, indent=1)
    (folder / f"{name}.json").write_text(text, encoding="utf-8")


def _read_all(folder: Path) -> list[Json]:
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, help="thư mục ghi kết quả")
    parser.add_argument("--base-url", help="địa chỉ API của Claude hoặc API tương thích OpenAI")
    parser.add_argument(
        "--model",
        action="append",
        default=[],
        help="tên mô hình, kèm mức suy luận (tên@high); thêm +words để chỉ viết lời, không lập dàn ý",
    )
    parser.add_argument("--baseline", action="store_true", help="chấm cả lời gợi ý, không gọi AI")
    parser.add_argument("--table", action="store_true", help="chỉ in bảng điểm từ kết quả đã có")
    parser.add_argument("--runs", type=int, default=3, help="số lượt mỗi bài (mặc định 3)")
    parser.add_argument("--workers", type=int, default=3, help="số bài soạn cùng lúc (mặc định 3)")
    parser.add_argument("--set", type=Path, default=DEFAULT_SET, help="tệp bộ bài")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    if args.model and not args.base_url:
        parser.error("đo mô hình thì cần --base-url")
    if not args.table:
        lessons = load_lessons(args.set)
        if args.baseline:
            _save(args.out, BASELINE, measure(lessons, None, 1, 1))
        if args.model:
            key = ask_key()
            for model in args.model:
                print(f"{model}: {len(lessons)} bài × {args.runs} lượt")
                spec = model.removesuffix(WORDS_ONLY)
                name, _, effort = spec.partition("@")
                connect = ClaudeClient if is_claude(args.base_url) else OpenAICompatibleClient
                client = connect(
                    base_url=args.base_url,
                    api_key=key,
                    model=name,
                    timeout=TIMEOUT_SECONDS,
                    max_tokens=MAX_TOKENS,
                    reasoning_effort=effort or None,
                )
                try:
                    results = measure(
                        lessons, client, args.runs, args.workers, print, words_only=spec != model
                    )
                except LLMError as exc:
                    print(f"Dừng {model}: {exc}")
                    continue
                _save(args.out, model, results)
    print("\n" + table(_read_all(args.out)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
