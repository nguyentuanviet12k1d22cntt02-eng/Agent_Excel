"""Thêm bước vừa ghi vào bản đang soạn (authoring/1) của bài, như nút "Chèn" của Web: bước vào cuối nhóm trang
tính của nó, chưa có nhóm thì thêm nhóm mới ở cuối. Mã khối, mã bước, mã nhóm không trùng trong cả tài liệu.
"""

import copy
import secrets
import string
from collections.abc import Callable, Iterator
from typing import Any

from excel_core.authoring.schema import FORMAT
from excel_core.snapshot import same_sheet

type Json = dict[str, Any]

ID_LETTERS = string.ascii_lowercase + string.digits
STEP_PREFIX = "ghi_"


def new_doc(title: str, sheet: str) -> Json:
    return {"format": FORMAT, "exercise": {"title": title, "sheet": sheet}, "groups": []}


def _blocks(doc: Json) -> Iterator[Json]:
    for group in doc.get("groups", []):
        for step in group.get("steps", []):
            yield from step.get("blocks", [])


def block_id_maker(doc: Json) -> Callable[[], str]:
    """Hàm sinh mã khối mới (`b` + 6 ký tự như Web), không trùng mã đã có và mã đã sinh."""
    used = {block.get("id") for block in _blocks(doc)}

    def new_id() -> str:
        while True:
            candidate = "b" + "".join(secrets.choice(ID_LETTERS) for _ in range(6))
            if candidate not in used:
                used.add(candidate)
                return candidate

    return new_id


def next_step_id(doc: Json) -> str:
    return step_id_maker(doc)()


def step_id_maker(doc: Json) -> Callable[[], str]:
    """Hàm sinh mã bước `ghi_<n>` không trùng mã đã có và mã đã sinh (một lần ghi nhận có thể ra vài bước)."""
    used = {step.get("id") for group in doc.get("groups", []) for step in group.get("steps", [])}

    def new_step_id() -> str:
        number = 1
        while f"{STEP_PREFIX}{number}" in used:
            number += 1
        used.add(f"{STEP_PREFIX}{number}")
        return f"{STEP_PREFIX}{number}"

    return new_step_id


def step_count(doc: Json) -> int:
    return sum(len(group.get("steps", [])) for group in doc.get("groups", []))


def append_step(doc: Json, step: Json, sheet: str) -> Json:
    """Tài liệu mới có thêm `step` ở cuối; quay lại trang tính đã làm trước đó thì mở lượt mới."""
    out = copy.deepcopy(doc)
    groups: list[Json] = out.setdefault("groups", [])
    group = groups[-1] if groups and same_sheet(str(groups[-1].get("sheet", "")), sheet) else None
    if group is None:
        ids = {g.get("id") for g in groups}
        number = len(groups) + 1
        while f"g{number}" in ids:
            number += 1
        group = {"id": f"g{number}", "sheet": sheet, "steps": []}
        groups.append(group)
    group.setdefault("steps", []).append(step)
    return out
