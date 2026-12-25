"""AI viết lời cho bước gợi ý (T5.5): chỉ áp lời đạt kiểm tra, không đụng tới khung và điều kiện."""

import json

import pytest

from tutor_backend.ai.llm_client import LLMResponse, LLMTruncatedError
from tutor_backend.ai.step_writer import (
    MAX_TITLE,
    DraftStep,
    apply_writing,
    chunks,
    user_prompt,
    write_lesson,
)

CHANGES = [
    {
        "sheet": "Bang_luong",
        "kind": "formula",
        "range": "E4:E9",
        "before": "trống",
        "after": "=C4*D4+F2 (R1C1 =RC[-2]*RC[-1]+R2C[1])",
    }
]


def step(step_id: str, title: str, area: str = "E4:E9") -> DraftStep:
    return DraftStep(
        "Bang_luong",
        "formula",
        {
            "id": step_id,
            "title": title,
            "blocks": [
                {"id": f"{step_id}a", "kind": "task", "text": f"Nhập công thức vào {area}."},
                {"id": f"{step_id}b", "kind": "formula", "range": "E4", "formula": "=C4*D4"},
                {"id": f"{step_id}c", "kind": "fill", "from": "E4", "range": area},
                {
                    "id": f"{step_id}d",
                    "kind": "verify",
                    "criteria": [{"type": "formula_result", "range": area, "description": "bỏ"}],
                },
            ],
        },
        CHANGES,
    )


def answer(**fields: str) -> dict:
    entry = {
        "id": "s1",
        "title": "Tính cột Thành tiền",
        "task": "Bạn nhập công thức nhân Số lượng với Đơn giá ở E4 rồi sao chép xuống E9.",
        "hint1": "Thành tiền là số lượng nhân đơn giá.",
        "hint2": "Gõ dấu = rồi bấm vào ô, dùng nút điền để sao chép.",
    }
    return {"steps": [{**entry, **fields}]}


def test_ai_writes_title_task_and_hints_without_touching_blocks_and_checks():
    original = step("s1", "Nhập công thức cột E")
    (written,), report = apply_writing([original], answer())
    assert report.written == 1 and report.notes == []
    assert written.step["title"] == "Tính cột Thành tiền"
    assert written.step["blocks"][0]["text"].startswith("Bạn nhập công thức")
    assert written.step["hints"] == {
        "1": {"text": "Thành tiền là số lượng nhân đơn giá."},
        "2": {"text": "Gõ dấu = rồi bấm vào ô, dùng nút điền để sao chép."},
    }
    assert written.step["blocks"][1:] == original.step["blocks"][1:]  # khối thao tác, điều kiện giữ nguyên
    assert original.step["title"] == "Nhập công thức cột E"  # không sửa bước gốc


def test_field_mentioning_a_cell_outside_the_step_keeps_the_suggested_text():
    (written,), report = apply_writing([step("s1", "Nhập công thức cột E")], answer(task="Nhập vào F12 nhé."))
    assert written.step["blocks"][0]["text"] == "Nhập công thức vào E4:E9."
    assert written.step["title"] == "Tính cột Thành tiền"  # trường khác vẫn dùng
    assert report.notes == [
        "Bước “Nhập công thức cột E”: yêu cầu bước nhắc tới ô ngoài vùng của bước (F12), giữ lời gợi ý."
    ]


def test_too_long_empty_or_missing_fields_are_rejected_one_by_one():
    entry = answer(title="x" * (MAX_TITLE + 1), hint1="   ")["steps"][0]
    del entry["hint2"]
    (written,), report = apply_writing([step("s1", "Cũ")], {"steps": [entry]})
    assert written.step["title"] == "Cũ"
    assert "hints" not in written.step
    assert report.written == 1  # yêu cầu bước vẫn được viết
    assert [note.split(": ", 1)[1] for note in report.notes] == [
        f"tên bước dài quá {MAX_TITLE} ký tự, giữ lời gợi ý.",
        "gợi ý cấp 1 trống, giữ lời gợi ý.",
        "gợi ý cấp 2 thiếu, giữ lời gợi ý.",
    ]


def test_missing_and_unknown_steps_and_broken_answers_are_reported():
    items = [step("s1", "Một"), step("s2", "Hai")]
    out, report = apply_writing(items, {"steps": [answer()["steps"][0] | {"id": "s9"}]})
    assert out == items
    assert report.written == 0
    assert report.notes == [
        "Bước “Một”: AI không viết bước này, giữ lời gợi ý.",
        "Bước “Hai”: AI không viết bước này, giữ lời gợi ý.",
        "AI trả về bước s9 không có trong quy trình, bỏ qua.",
    ]
    _, broken = apply_writing(items, ["không phải đối tượng"])
    assert broken.notes[0] == "AI trả lời không có danh sách bước."


def test_cells_inside_the_step_and_words_with_digits_are_allowed():
    text = "Ô E4 nhân C4 với D4; xem Sheet1, Bài 01, thuế VAT 8%, giấy A4."
    (written,), report = apply_writing([step("s1", "Một")], answer(task=text))
    assert report.notes == [] and written.step["blocks"][0]["text"] == text


def test_prompt_has_the_whole_outline_but_details_only_for_the_part():
    items = [step(f"s{n}", f"Bước {n}") for n in range(1, 4)]
    prompt = user_prompt("Bảng lương", " Tính lương tháng. ", "Bang_luong", items, items[1:2])
    data = json.loads(prompt.split("\n", 1)[1])
    assert data["de_bai"] == "Tính lương tháng."
    assert data["dan_y"] == ["s1: Bước 1", "s2: Bước 2", "s3: Bước 3"]
    (detail,) = data["buoc_can_viet"]
    assert detail["id"] == "s2" and detail["loai_viec"] == "nhập công thức"
    assert detail["thao_tac"] == ["nhập công thức =C4*D4 vào E4", "sao chép công thức từ E4 tới E4:E9"]
    assert detail["dieu_kien_cham"] == [{"type": "formula_result", "range": "E4:E9"}]  # bỏ id, mô tả
    # Thay đổi đề → đáp án cho AI biết cách tính, bỏ chú thích R1C1
    assert detail["thay_doi"] == ["formula E4:E9: trống → =C4*D4+F2"]


def test_cells_from_the_solution_formula_may_be_mentioned():
    text = "Lấy Số lượng nhân Đơn giá rồi cộng phụ phí ở F2."
    (written,), report = apply_writing([step("s1", "Một")], answer(hint2=text))
    assert report.notes == [] and written.step["hints"]["2"]["text"] == text


def test_long_lessons_are_split_into_calls_of_fifteen_steps():
    assert [len(part) for part in chunks(list(range(45)))] == [15, 15, 15]


def lookup_step() -> DraftStep:
    """Bước VLOOKUP như phần gợi ý dựng: tham số cùng dòng đã có tên cột theo tiêu đề."""
    return DraftStep(
        "Bang_luong",
        "formula",
        {
            "id": "s1",
            "title": "Tính cột Phụ cấp bằng hàm VLOOKUP",
            "blocks": [
                {"id": "b1", "kind": "task", "text": "Tính cột Phụ cấp."},
                {
                    "id": "b2",
                    "kind": "formula",
                    "range": "E4",
                    "function": "VLOOKUP",
                    "arguments": [
                        {"range": "C4"},
                        {"range": "$H$4:$I$6", "absolute": True},
                        {"value": 2},
                        {"value": False},
                    ],
                    "argument_notes": {"C4": "cột Chức vụ"},
                },
                {"id": "b3", "kind": "fill", "from": "E4", "range": "E5:E9"},
            ],
        },
    )


def test_formula_steps_show_the_ai_the_typing_sub_steps_and_parameters():
    prompt = user_prompt("Bảng lương", None, "Bang_luong", [lookup_step()], [lookup_step()])
    (detail,) = json.loads(prompt.split("\n", 1)[1])["buoc_can_viet"]
    (formula,) = detail["cong_thuc"]
    assert formula["mau"] == "=VLOOKUP(C4,$H$4:$I$6,2,FALSE)"
    assert formula["cac_buoc_go"][:3] == ["Chọn ô E4", "Gõ =VLOOKUP(", "Bấm vào ô C4"]
    assert formula["ham"][0].startswith("VLOOKUP(") and "lookup_value" in formula["ham"][0]
    assert formula["tham_so"] == [
        {"tham_so": "C4", "y_nghia_hien_tai": "cột Chức vụ"},
        {"tham_so": "$H$4:$I$6"},
        {"tham_so": "2"},
        {"tham_so": "FALSE"},
    ]
    # Công thức không có hàm (=C4*D4) vẫn có các bước gõ, danh mục hàm rỗng
    plain = json.loads(user_prompt("B", None, "S", [], [step("s2", "x")]).split("\n", 1)[1])
    assert plain["buoc_can_viet"][0]["cong_thuc"][0]["ham"] == []


def test_ai_argument_meanings_go_into_the_formula_block_and_bad_ones_are_reported():
    meanings = [
        {"argument": "C4", "meaning": "chức vụ của nhân viên dòng này"},
        {"argument": "h4:i6", "meaning": "bảng phụ cấp theo chức vụ"},  # viết khác vẫn khớp $H$4:$I$6
        {"argument": "FALSE", "meaning": "tìm khớp chính xác ở Z99"},  # ô ngoài bước
        {"argument": "B7", "meaning": "không có"},
        {"argument": "2", "meaning": "   "},
    ]
    (written,), report = apply_writing([lookup_step()], answer(arguments=meanings))  # type: ignore[arg-type]
    block = written.step["blocks"][1]
    assert block["argument_notes"] == {
        "C4": "chức vụ của nhân viên dòng này",
        "$H$4:$I$6": "bảng phụ cấp theo chức vụ",
    }
    assert [note.split(": ", 1)[1] for note in report.notes] == [
        "ý nghĩa tham số FALSE nhắc tới ô ngoài vùng của bước (Z99), giữ lời gợi ý.",
        "tham số B7 không có trong công thức, bỏ qua.",
        "ý nghĩa tham số 2 trống, giữ lời gợi ý.",
    ]
    assert lookup_step().step["blocks"][1]["argument_notes"] == {"C4": "cột Chức vụ"}  # bước gốc giữ nguyên


class CutWhenLong:
    """AI giả: quá `limit` bước một lần thì câu trả lời bị cắt."""

    model = "mo-hinh-thu"

    def __init__(self, limit: int) -> None:
        self.limit, self.sizes = limit, []

    def complete_json(self, system: str, user: str, schema: dict, schema_name: str) -> LLMResponse:
        asked = json.loads(user.split("\n", 1)[1])["buoc_can_viet"]
        self.sizes.append(len(asked))
        if len(asked) > self.limit:
            raise LLMTruncatedError("bị cắt", completion_tokens=100)
        steps = [
            {"id": item["id"], "title": f"Việc {item['id']}", "task": "Làm.", "hint1": "Nhớ.", "hint2": "Gõ."}
            for item in asked
        ]
        return LLMResponse({"steps": [{**item, "arguments": []} for item in steps]}, 10, 10, 1)


def test_cut_answer_splits_the_part_instead_of_asking_again():
    client = CutWhenLong(limit=2)
    items = [step(f"s{number}", f"Bước {number}") for number in range(1, 6)]
    written = write_lesson(client, "Bài", None, "Trang", items)
    assert client.sizes == [5, 3, 2, 1, 2]
    assert [item.step["title"] for item in written.steps] == [f"Việc s{number}" for number in range(1, 6)]
    assert (written.calls, written.completion_tokens) == (5, 230)


def test_single_step_that_is_always_cut_still_fails():
    with pytest.raises(LLMTruncatedError):
        write_lesson(CutWhenLong(limit=0), "Bài", None, "Trang", [step("s1", "Bước 1")])
