"""Chế độ ghi nhận UIA của giảng viên (GĐ6 bước 6.4, T6.10): bổ sung mục menu con vào danh mục Ribbon.

Giảng viên mở menu trên Excel thật (menu thư viện hàm Math & Trig, menu chuột phải của ô…), công cụ
`tutor_desktop.ribbon_probe --record` đọc các mục đang hiện qua UI Automation rồi ghi vào
`excel_core/data/ribbon_catalog.json`: mỗi mục là một dòng `menu_item` có `parent` (nút mở menu hoặc menu
chuột phải), `uia_names` (tên Excel hiện, theo ngôn ngữ giao diện) và một lần kiểm trong `verified`.
Desktop tìm mục theo tên dưới menu cha đang mở như các mục menu đã có.

Phần ở đây là logic thuần (đặt mã, gộp vào danh mục, ghi file giữ định dạng một dòng một lệnh); phần đọc UIA ở
`ribbon_probe.py`.
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

type Json = dict[str, Any]


@dataclass(frozen=True)
class RecordedItem:
    name: str  # tên hiển thị trong menu ("SUM", "Format Cells...")
    type: str  # loại UIA: MenuItemControl | ListItemControl


@dataclass(frozen=True)
class RecordTarget:
    """Menu được ghi nhận: nút mở menu (`parent`) hoặc menu chuột phải, và chỗ treo trong bộ chọn của Web."""

    parent: str  # nút mở menu (FunctionsMathTrigInsertGallery) hoặc menu chuột phải (ContextMenuCell)
    prefix: str  # tiền tố mã mục: mã mục = tiền tố + "_" + tên
    tab: str | None = None
    group: str | None = None


def item_id(prefix: str, name: str) -> str:
    """Mã mục theo tên hiển thị, hợp lệ cho `guide.click.control`: "Format Cells..." → "CellMenu_FormatCells",
    "Get Data from Table/Range..." → "..._GetDataFromTableRange"; tên hàm giữ chữ hoa, dấu chấm thành "_":
    "STDEV.S" → "..._STDEV_S"."""
    words = re.findall(r"[A-Za-z0-9]+", name)
    if not words:
        raise ValueError(f"tên mục không có chữ hoặc số: {name!r}")
    if all(word.isupper() or word.isdigit() for word in words):
        return f"{prefix}_{'_'.join(words)}"
    return f"{prefix}_{''.join(word[:1].upper() + word[1:] for word in words)}"


def catalog_entries(items: Iterable[RecordedItem], target: RecordTarget, english: bool) -> list[Json]:
    """Dòng danh mục cho từng mục ghi nhận được (bỏ trùng tên, bỏ mục không có tên)."""
    entries: dict[str, Json] = {}
    for item in items:
        name = " ".join(item.name.split())
        if not name or name in {entry["uia_names"][0] for entry in entries.values()}:
            continue
        entry: Json = {"id": item_id(target.prefix, name), "kind": "menu_item"}
        if target.tab:
            entry["tab"] = target.tab
        if target.group:
            entry["group"] = target.group
        entry["parent"] = target.parent
        if english:
            entry["name_en"] = name
        entry["uia_names"] = [name]
        entries.setdefault(entry["id"], entry)
    return list(entries.values())


def merge_catalog(
    catalog: Mapping[str, Any], entries: list[Json], version: Mapping[str, str]
) -> tuple[Json, int]:
    """Gộp các mục vào danh mục: mục mới thêm vào (giữ thứ tự theo mã), mục đã có thì thêm tên UIA còn thiếu;
    ghi một lần kiểm (`verified`) theo phiên bản, ngôn ngữ Excel. Trả danh mục mới và số mục thêm mới."""
    merged: Json = json.loads(json.dumps(catalog))
    controls: list[Json] = merged["controls"]
    by_key = {(row["id"], row.get("parent")): row for row in controls if row.get("kind") == "menu_item"}
    added = 0
    for entry in entries:
        row = by_key.get((entry["id"], entry["parent"]))
        if row is None:
            controls.append(dict(entry))
            added += 1
            continue
        names = row.setdefault("uia_names", [])
        names += [name for name in entry["uia_names"] if name not in names]
        if "name_en" in entry and "name_en" not in row:
            row["name_en"] = entry["name_en"]
    controls.sort(key=lambda row: row["id"].casefold())
    batches: list[Json] = merged.setdefault("verified", [])
    key = {k: version[k] for k in ("version", "build", "language")}
    batch = next((b for b in batches if {k: b.get(k) for k in key} == key), None)
    if batch is None:
        batch = {**key, "controls": []}
        batches.append(batch)
    seen = {(c["id"], c.get("tab")) for c in batch["controls"]}
    for entry in entries:
        if (entry["id"], entry.get("tab")) not in seen:
            batch["controls"].append(
                {"id": entry["id"], **({"tab": entry["tab"]} if entry.get("tab") else {})}
            )
            seen.add((entry["id"], entry.get("tab")))
    return merged, added


def dump_catalog(catalog: Mapping[str, Any]) -> str:
    """Ghi danh mục đúng định dạng của file: mỗi khóa một dòng, mỗi lệnh trong `controls` một dòng."""
    keys = list(catalog)
    lines = ["{"]
    for key in keys:
        comma = "," if key != keys[-1] else ""
        if key == "controls":
            lines.append('  "controls": [')
            lines.append(",\n".join("    " + json.dumps(row, ensure_ascii=False) for row in catalog[key]))
            lines.append(f"  ]{comma}")
        else:
            lines.append(f'  "{key}": {json.dumps(catalog[key], ensure_ascii=False)}{comma}')
    lines.append("}")
    return "\n".join(lines) + "\n"
