"""Chuẩn hóa bảng mã Excel của Microsoft và bổ sung kết quả khảo sát UI Automation của dự án."""

import argparse
import hashlib
import json
import re
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "packages/excel_core/src/excel_core/data/ribbon_catalog.json"
UIA_DATA = ROOT / "scripts/data/ribbon_uia.json"
SPIKE = ROOT / "spikes/t2-4-uia-ribbon/danh-muc-idmso.md"
SOURCE = (
    "https://github.com/OfficeDev/office-fluent-ui-command-identifiers/blob/main/"
    "Microsoft%20365/Current%20Channel/excelcontrols.xlsx"
)
CONTROL_ID = re.compile(r"[A-Za-z][A-Za-z0-9_]{1,63}")
COLUMNS = (
    "Control Name",
    "Control Type",
    "Tab Set",
    "Tab",
    "Group/Context Menu Name",
    "Parent Control",
    "Secondary Parent Control",
)
Row = dict[str, str]


def _kind(control_type: str, parent: str | None) -> str:
    if control_type in {"tab", "group"}:
        return control_type
    if parent:
        return "menu_item"
    if "dialogBoxLauncher" in control_type:
        return "dialog_launcher"
    if control_type in {"menu", "splitButton", "gallery", "dynamicMenu", "MenuItem", "SplitButton"}:
        return "menu"
    if control_type in {"comboBox", "dropDown", "editBox", "ComboBox"}:
        return "field"
    return "button"


def _text(value: object) -> str | None:
    if value is None:
        return None
    clean = str(value).strip()
    return clean if clean and not clean.startswith("None (") else None


def _microsoft(path: Path) -> list[Row]:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook["excelcontrols"].values
        headings = next(rows)
        indexes = [headings.index(name) for name in COLUMNS]
        result = []
        for cells in rows:
            code, control_type, context, tab, group, parent, secondary = (_text(cells[i]) for i in indexes)
            if not code or not CONTROL_ID.fullmatch(code):
                continue
            if tab and not CONTROL_ID.fullmatch(tab):
                context, tab = context or tab, None
            row = {"id": code, "kind": _kind(control_type or "", secondary or parent)}
            for key, value in (
                ("tab", tab),
                ("group", group),
                ("parent", secondary or parent),
                ("outer_parent", parent if secondary else None),
                ("context", context),
            ):
                if value:
                    row[key] = value
            result.append(row)
        return result
    finally:
        workbook.close()


def _spike() -> list[Row]:
    tab = ""
    result = []
    for line in SPIKE.read_text(encoding="utf-8").splitlines():
        if title := re.match(r"^## .+? \(`(\w+)`\)", line):
            tab = title[1]
        if item := re.match(r"^\| `(\w+)` \| ([^|]*) \| (\w+) \|", line):
            code, name, control_type = item.groups()
            row = {"id": code, "tab": tab, "kind": _kind(control_type, None)}
            if name.strip() not in {"", "More Options"}:
                row["name_en"] = name.strip()
            result.append(row)
    return result


def build(source: Path) -> str:
    """Sinh JSON ổn định từ workbook công khai, bản khảo sát và dữ liệu định vị đã khai báo."""
    extra = json.loads(UIA_DATA.read_text(encoding="utf-8"))
    rows = {}
    for row in _microsoft(source):
        for field in ("parent", "outer_parent"):
            if alias := extra["parent_aliases"].get(row.get(field)):
                row[field] = alias
        rows[tuple(sorted(row.items()))] = row
    commands = list(rows.values())
    for item in [*_spike(), *extra["controls"]]:
        matches = [row for row in commands if row["id"] == item["id"] and row.get("tab") == item.get("tab")]
        preferred = next((row for row in matches if row.get("parent") == item.get("parent")), None)
        if preferred is not None:
            preferred.update(item)
        else:
            commands.append(item)
    commands.sort(key=lambda row: (row["id"].casefold(), row.get("tab", ""), row.get("parent", "")))
    meta = {"url": SOURCE, "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
    encoded = ",\n".join("    " + json.dumps(item, ensure_ascii=False) for item in commands)
    return (
        "{\n"
        f'  "source": {json.dumps(meta)},\n'
        f'  "names_vi": {json.dumps(extra["names_vi"], ensure_ascii=False, sort_keys=True)},\n'
        f'  "verified": {json.dumps(extra["verified"], ensure_ascii=False)},\n'
        f'  "screen_ids": {json.dumps(extra["screen_ids"], ensure_ascii=False, sort_keys=True)},\n'
        f'  "controls": [\n{encoded}\n  ]\n'
        "}\n"
    )


def main() -> int:
    """Tạo danh mục hoặc kiểm lại danh mục đã sinh từ đúng workbook nguồn."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = build(args.workbook)
    if args.check:
        return 0 if OUTPUT.read_text(encoding="utf-8") == result else 1
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(result, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
