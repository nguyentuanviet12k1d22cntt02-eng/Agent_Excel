"""AI viết lời cho bước gợi ý (T5.5): chỉ áp lời đạt kiểm tra, không đụng tới khung và điều kiện."""

import json

from tutor_backend.ai.step_writer import (
    MAX_TITLE,
    DraftStep,
    apply_writing,
    chunks,
    user_prompt,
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
