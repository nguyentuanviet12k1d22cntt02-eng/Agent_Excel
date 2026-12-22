"""Lỗi lược đồ JSON (jsonschema) thành câu tiếng Việt cho giảng viên, không lộ tên trường và câu kỹ thuật."""

from collections.abc import Iterable

from jsonschema import ValidationError

# Tên trường hay gặp ở biểu mẫu trình soạn; trường khác ghi chung là "một ô bắt buộc"
FIELD_LABELS = {
    "range": "vùng ô",
    "ranges": "vùng ô",
    "sheet": "trang tính",
    "key_column": "cột khóa",
    "order": "thứ tự sắp xếp",
    "expected": "giá trị mong đợi",
    "equals": "giá trị mong đợi",
    "function": "tên hàm",
    "functions": "tên hàm",
    "arguments": "tham số của hàm",
    "categories": "loại định dạng số",
    "color": "màu",
    "name_pattern": "tên trang tính",
    "lines": "danh sách cột/dòng",
    "rows": "dòng",
    "cols": "cột",
    "control": "nút lệnh",
    "dialog": "hộp thoại",
    "answer": "câu trả lời đúng",
    "prompt": "câu hỏi",
    "text": "nội dung",
    "title": "tên",
    "message": "nội dung",
    "confirm_text": "câu nhắc cạnh nút Đã xong",
    "type": "loại",
    "kind": "loại",
}
_TYPES = {
    "string": "chữ",
    "number": "số",
    "integer": "số nguyên",
    "boolean": "có hoặc không",
    "array": "danh sách",
    "object": "nhóm thông tin",
}
_DISCRIMINATORS = ("type", "kind", "action", "level", "from")


def _label(name: object) -> str | None:
    return FIELD_LABELS.get(str(name))


def _wrong_branch(error: ValidationError) -> bool:
    """Lỗi của nhánh khác loại đang khai (điều kiện "Sắp xếp" so với nhánh "Giá trị")."""
    path = list(error.relative_path)
    return error.validator in ("const", "enum") and bool(path) and path[-1] in _DISCRIMINATORS


def _best_branch(errors: Iterable[ValidationError]) -> list[ValidationError]:
    """Các lỗi của nhánh oneOf/anyOf đúng loại đang khai; không nhận ra nhánh nào thì rỗng."""
    branches: dict[object, list[ValidationError]] = {}
    for error in errors:
        branches.setdefault(error.schema_path[0], []).append(error)
    matching = [found for found in branches.values() if not any(_wrong_branch(e) for e in found)]
    return min(matching, key=len) if matching else []


def flatten(error: ValidationError) -> list[ValidationError]:
    """Lỗi "không khớp nhánh nào" thành lỗi cụ thể của nhánh đúng loại."""
    if error.validator not in ("oneOf", "anyOf"):
        return [error]
    branch = _best_branch(error.context or [])
    return [leaf for item in branch for leaf in flatten(item)] or [error]


def describe(error: ValidationError) -> str:
    """Một câu tiếng Việt nói ô nào thiếu hoặc sai."""
    path = [part for part in error.absolute_path if isinstance(part, str)]
    label = _label(path[-1]) if path else None
    what = label[0].upper() + label[1:] if label else "Một ô ở đây"
    match error.validator:
        case "required":
            missing = [name for name in error.validator_value if name not in error.instance]
            names = [text for name in missing if (text := _label(name))]
            return f"Chưa điền {', '.join(names)}." if names else "Còn thiếu một ô bắt buộc."
        case "minLength" | "minItems" | "minProperties":
            return f"{what} còn trống." if label else "Còn một ô bắt buộc chưa điền."
        case "maxLength":
            return f"{what} dài quá {error.validator_value} ký tự."
        case "maxItems":
            return f"{what} có quá {error.validator_value} mục."
        case "pattern":
            return f"{what} chưa đúng dạng." if error.instance else f"{what} còn trống."
        case "enum" | "const":
            return f"{what} có giá trị không được hỗ trợ."
        case "type":
            kinds = error.validator_value
            kinds = [kinds] if isinstance(kinds, str) else kinds
            return f"{what} phải là {' hoặc '.join(_TYPES.get(kind, 'giá trị khác') for kind in kinds)}."
        case "minimum" | "exclusiveMinimum":
            return f"{what} nhỏ hơn mức cho phép ({error.validator_value})."
        case "maximum" | "exclusiveMaximum":
            return f"{what} lớn hơn mức cho phép ({error.validator_value})."
        case "additionalProperties" | "unevaluatedProperties":
            return "Có thông tin thừa, không thuộc loại này."
        case _:
            return f"{what} chưa điền đủ hoặc chưa đúng."
