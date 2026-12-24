"""Lời nhắc gửi cho AI, mỗi việc một file `.md` (quy tắc code 2.4 mục 4): sửa lời không phải sửa logic."""

from importlib.resources import files


def load_prompt(name: str) -> str:
    """Nội dung `ai/prompts/<name>.md`, bỏ dòng trống ở cuối file."""
    return files(__name__).joinpath(f"{name}.md").read_text(encoding="utf-8").rstrip("\n")
