"""Phản hồi lúc học viên đang gõ công thức (GĐ5 bước 5.7, theo kết luận spike S1).

Desktop đọc thanh công thức qua UI Automation khi bước đang dẫn `enter_formula`; hàm ở đây so chuỗi đang gõ
với mẫu công thức của bước và chỉ báo **lỗi chắc chắn**: gõ xong tên hàm khác (đã mở ngoặc), hoặc một tham số
đã gõ xong (có dấu phân cách hay ngoặc đóng sau nó) khác vùng/giá trị mong đợi, kể cả thiếu dấu `$`. Đang gõ
dở một tham số thì chưa nói gì; kết quả cuối vẫn do điều kiện của bước chấm sau Enter.
"""

from excel_core.formula import FormulaArgument, FormulaError, FunctionCall, function_calls


def _bare(text: str) -> str:
    """Vùng so được: bỏ $, in hoa địa chỉ, tên trang tính không phân biệt hoa thường."""
    sheet, bang, address = text.rpartition("!")
    return f"{sheet.strip(chr(39)).casefold()}{bang}{address.replace('$', '').upper()}"


def _value(argument: FormulaArgument) -> str:
    text = argument.text.strip()
    if argument.kind == "string":
        return text.casefold()
    if argument.kind == "boolean":
        return text.upper()
    return text.replace(",", ".")


def _argument_problem(position: int, got: FormulaArgument, want: FormulaArgument) -> str | None:
    if want.kind == "reference":
        if got.kind != "reference" or _bare(got.text) != _bare(want.text):
            return f"Tham số thứ {position} nên là vùng {want.text.replace('$', '')}."
        if "$" in want.text and "$" not in got.text:
            return f"Tham số thứ {position} cần cố định bằng dấu $: {want.text}."
        return None
    if want.kind in {"number", "string", "boolean"} and _value(got) != _value(want):
        return f"Tham số thứ {position} nên là {want.text}."
    return None


def typing_problem(typed: str, expected: str, separator: str = ",") -> str | None:
    """Câu nhắc khi chuỗi đang gõ `typed` chắc chắn lệch mẫu `expected`; cả hai theo dấu phân cách của máy
    (`separator`, như GuideItem.formula). None khi chưa thấy lệch hoặc không phải công thức."""
    if not typed.startswith("="):
        return None
    try:
        got_calls = function_calls(typed, separator)
        want_calls = function_calls(expected, separator)
    except FormulaError:
        return None
    if not got_calls or not want_calls:
        return None
    got: FunctionCall = got_calls[0]
    want: FunctionCall = want_calls[0]
    if got.name != want.name:
        return f"Bước này dùng hàm {want.name}, không phải {got.name}."
    # Tham số đã gõ xong: mọi tham số trừ tham số cuối khi lời gọi chưa đóng ngoặc
    finished = got.arguments if got.complete else got.arguments[:-1]
    for position, (have, need) in enumerate(zip(finished, want.arguments, strict=False), start=1):
        if problem := _argument_problem(position, have, need):
            return problem
    if got.complete and len(got.arguments) < len(want.arguments):
        return f"{want.name} cần {len(want.arguments)} tham số, mới có {len(got.arguments)}."
    return None
