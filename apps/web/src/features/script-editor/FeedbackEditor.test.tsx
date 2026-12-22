/** Phản hồi theo mã lỗi (GĐ3 bước 3.3): gợi ý đúng mã của bước, khớp tầng 2 của excel_core. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import conformance from "@schemas/authoring/v1/conformance/compile.json";

import type { AuthoringDoc, AuthoringStep } from "./authoring";
import { feedbackCodes, type FeedbackItem, stepCheckTypes, stepFeedback, withFeedback } from "./feedback";
import { FeedbackEditor } from "./FeedbackEditor";

interface Case {
  name: string;
  doc: unknown;
  expect: { errors: [string, string][] };
}

const CASES = conformance.cases as Case[];

const STEP: AuthoringStep = {
  id: "s1",
  blocks: [
    { id: "b000001", kind: "task", text: "Gộp B2:F2." },
    { id: "b000002", kind: "range", range: "B2:F2" },
    { id: "b000003", kind: "verify", criteria: [{ type: "merged", range: "B2:F2", merged: true }] },
  ],
};
const DOC: AuthoringDoc = {
  format: "authoring/1",
  exercise: { sheet: "S" },
  global_checks: [{ type: "data_unchanged", range: "A3:F9" }],
  groups: [{ id: "g1", sheet: "S", steps: [STEP] }],
};

describe("mã lỗi soạn được phản hồi", () => {
  test("gồm mã của điều kiện trong bước rồi mã của điều kiện chung", () => {
    expect(feedbackCodes(DOC, STEP).map(({ code, global }) => [code, global])).toEqual([
      ["not_merged", false],
      ["still_merged", false],
      ["source_modified", true],
      ["formula_overwritten", true],
    ]);
  });

  test("bước không có điều kiện thì chỉ có mã của nút Đã xong; câu hỏi có mã của câu hỏi", () => {
    expect(stepCheckTypes({ id: "a", blocks: [] })).toEqual(["observation_only"]);
    const question: AuthoringStep = { id: "q", blocks: [{ id: "b000009", kind: "question", prompt: "?" }] };
    expect(feedbackCodes({ ...DOC, global_checks: [] }, question).map((o) => o.code)).toEqual([
      "answer_required",
      "wrong_answer",
    ]);
  });

  test.each(CASES.filter((item) => (item.doc as AuthoringDoc | undefined)?.groups))(
    "khớp tầng 2 trên ca conformance $name",
    (item) => {
      const doc = item.doc as AuthoringDoc;
      doc.groups.forEach((group, g) =>
        group.steps.forEach((step, s) =>
          stepFeedback(step).forEach((feedback, i) => {
            const path = `/groups/${String(g)}/steps/${String(s)}/feedback/${String(i)}/code`;
            const rejected = item.expect.errors.some(
              ([code, at]) => code === "script_cross_reference" && at === path,
            );
            const allowed = feedbackCodes(doc, step).some((option) => option.code === feedback.code);
            expect(allowed).toBe(!rejected);
          }),
        ),
      );
    },
  );

  test("ghi phản hồi: mức lỗi là mặc định nên không ghi, danh sách rỗng bỏ khỏi bước", () => {
    const step = withFeedback(STEP, [
      { code: "not_merged", message: "Chưa gộp.", severity: "error" },
      { code: "source_modified", message: "Đừng sửa.", severity: "info" },
    ]);
    expect(step.feedback).toEqual([
      { code: "not_merged", message: "Chưa gộp." },
      { code: "source_modified", message: "Đừng sửa.", severity: "info" },
    ]);
    expect(withFeedback(step, [])).toEqual(STEP);
  });
});

let latest: FeedbackItem[] = [];

function Harness({ initial = [] }: { initial?: FeedbackItem[] }) {
  const [items, setItems] = useState(initial);
  return (
    <FeedbackEditor
      stepIndex={0}
      items={items}
      codes={feedbackCodes(DOC, STEP)}
      readOnly={false}
      onChange={(next) => {
        latest = next;
        setItems(next);
      }}
    />
  );
}

describe("biểu mẫu phản hồi theo mã", () => {
  beforeEach(() => {
    latest = [];
  });

  test("thêm phản hồi, chọn mã chưa dùng, viết lời và đổi mức độ", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    expect(screen.getByText(/Chưa có phản hồi riêng/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "+ Viết phản hồi cho lỗi khác" }));
    await user.type(screen.getByLabelText("Lời phản hồi 1"), "Tiêu đề chưa gộp.");
    await user.click(screen.getByRole("button", { name: "+ Viết phản hồi cho lỗi khác" }));
    const second = screen.getByLabelText("Tình huống lỗi 2");
    // Tình huống đã có phản hồi không hiện lại ở dòng khác; chọn bằng câu tiếng Việt
    expect(within(second).queryByRole("option", { name: /Vùng chưa được gộp ô/ })).not.toBeInTheDocument();
    expect(
      within(second).getByRole("option", { name: /Dữ liệu gốc của đề bị sửa.*\(điều kiện chung\)/ }),
    ).toBeInTheDocument();
    await user.selectOptions(second, "source_modified");
    const severityGroup = screen.getByRole("radiogroup", { name: "Mức độ của phản hồi 2" });
    await user.click(within(severityGroup).getByRole("radio", { name: "Nhắc nhẹ, vẫn cho qua" }));
    await user.type(screen.getByLabelText("Lời phản hồi 2"), "Đừng sửa dữ liệu gốc.");
    expect(latest).toEqual([
      { code: "not_merged", message: "Tiêu đề chưa gộp." },
      { code: "source_modified", message: "Đừng sửa dữ liệu gốc.", severity: "info" },
    ]);
    await user.click(screen.getByRole("button", { name: "Xóa phản hồi 1" }));
    expect(latest.map((item) => item.code)).toEqual(["source_modified"]);
  });

  test("hết mã thì không thêm được nữa", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    for (let i = 0; i < 4; i++)
      await user.click(screen.getByRole("button", { name: "+ Viết phản hồi cho lỗi khác" }));
    expect(latest.map((item) => item.code)).toEqual([
      "not_merged",
      "still_merged",
      "source_modified",
      "formula_overwritten",
    ]);
    expect(screen.getByRole("button", { name: "+ Viết phản hồi cho lỗi khác" })).toBeDisabled();
  });

  test("mã không thuộc bước (ví dụ sau khi xóa khối kiểm chứng) báo đỏ ngay trên dòng", async () => {
    const user = userEvent.setup();
    render(<Harness initial={[{ code: "wrong_value", message: "Sai giá trị." }]} />);
    const trigger = screen.getByRole("button", { name: /Tình huống không còn thuộc bước \(wrong_value\)/ });
    await user.click(trigger);
    expect(screen.getByRole("alert")).toHaveTextContent("Không điều kiện nào của bước trả mã wrong_value");
  });
});
