/** Nguồn trích dẫn (GĐ7 bước 7.1): thêm từ giáo trình hoặc nhập tay, gắn vào bước và cấp gợi ý, xóa thì gỡ nơi dùng. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import conformance from "@schemas/authoring/v1/conformance/compile.json";

import type { AuthoringDoc, AuthoringIssue, AuthoringStep } from "./authoring";
import { HintsEditor } from "./HintsEditor";
import { stepHint } from "./hints";
import {
  addReference,
  newReferenceId,
  type Reference,
  referenceFromPassage,
  referenceUses,
  removeReference,
  updateReference,
  withHintReferences,
  withStepReferences,
} from "./references";

interface Case {
  name: string;
  doc: AuthoringDoc;
}

function caseDoc(name: string): AuthoringDoc {
  const found = (conformance.cases as unknown as Case[]).find((item) => item.name === name);
  if (!found) throw new Error(name);
  return structuredClone(found.doc);
}

const PASSAGE = {
  chunk_id: "55555555-5555-4555-8555-555555555555",
  textbook_id: "11111111-1111-4111-8111-111111111111",
  textbook_title: "Giáo trình Excel cơ bản",
  heading: "Chương 3 > Bài 22. Hàm SUM",
  page: 41,
  content: "Hàm SUM   cộng các số\ntrong vùng.",
  score: 7.5,
};

test("đoạn giáo trình thành nguồn: tên giáo trình, tiêu đề và trang, đoạn trích gọn, giữ mã đoạn", () => {
  expect(referenceFromPassage(PASSAGE, "ref_1")).toEqual({
    id: "ref_1",
    kind: "textbook",
    title: "Giáo trình Excel cơ bản",
    location: "Chương 3 > Bài 22. Hàm SUM, trang 41",
    quote: "Hàm SUM cộng các số trong vùng.",
    textbook_chunk_id: PASSAGE.chunk_id,
  });
  const long = referenceFromPassage({ ...PASSAGE, page: undefined, content: "x ".repeat(800) }, "ref_2");
  expect(long.location).toBe("Chương 3 > Bài 22. Hàm SUM");
  expect(long.quote?.length).toBe(1000);
  expect(long.quote?.endsWith("…")).toBe(true);
});

test("mã nguồn mới hợp lệ theo lược đồ và không trùng", () => {
  const doc = caseDoc("nguon-gan-buoc-va-goi-y");
  const id = newReferenceId(doc);
  expect(id).toMatch(/^[a-z][a-z0-9_]{0,39}$/);
  expect(id).toBe("ref_3");
  expect(newReferenceId(addReference(doc, { id }))).toBe("ref_4");
});

test("nơi dùng nguồn gồm bước và cấp gợi ý; sửa nguồn giữ mã nên nơi dùng không đổi", () => {
  const doc = caseDoc("nguon-gan-buoc-va-goi-y");
  expect(referenceUses(doc, "ref_gv")).toEqual([
    { stepIndex: 0, stepTitle: "Bước 1" },
    { stepIndex: 0, stepTitle: "Bước 1", level: 2 },
  ]);
  const renamed = updateReference(doc, "ref_gv", { id: "khac", title: "Ghi chú mới", location: "" });
  expect(renamed.references?.[0]).toEqual({
    id: "ref_gv",
    kind: "teacher_note",
    title: "Ghi chú mới",
    quote: "Ô A1 là ô đầu bảng.",
  });
  expect(referenceUses(renamed, "ref_gv")).toHaveLength(2);
});

test("xóa nguồn gỡ khỏi bước và mọi cấp gợi ý, không còn mã treo như ca nguon-da-xoa-van-dung-o-buoc", () => {
  const doc = caseDoc("nguon-gan-buoc-va-goi-y");
  const removed = removeReference(doc, "ref_gv");
  const step = removed.groups[0]?.steps[0] as AuthoringStep;
  expect(removed.references?.map(({ id }) => id)).toEqual(["ref_sum"]);
  expect(step.reference_ids).toBeUndefined();
  expect(stepHint(step, 2).reference_ids).toEqual(["ref_sum"]);
  // Cấp gợi ý chỉ còn mỗi nguồn thì bỏ trường, giữ lời gợi ý
  const both = removeReference(removed, "ref_sum");
  expect(both.references).toBeUndefined();
  expect(both.groups[0]?.steps[0]?.hints?.["2"]).toEqual({ text: "h2" });
});

test("gắn và bỏ nguồn của bước, của cấp gợi ý; rỗng thì bỏ trường", () => {
  const step = caseDoc("nguon-gan-buoc-va-goi-y").groups[0]?.steps[0] as AuthoringStep;
  expect(withStepReferences(step, []).reference_ids).toBeUndefined();
  expect(withHintReferences(step, 1, ["ref_sum"]).hints?.["1"]).toEqual({
    text: "h1",
    reference_ids: ["ref_sum"],
  });
  expect(withHintReferences(step, 2, []).hints?.["2"]).toEqual({ text: "h2" });
});

const REFS: Reference[] = [
  { id: "ref_gv", kind: "teacher_note", title: "Ghi chú" },
  { id: "ref_sum", kind: "textbook", title: "Giáo trình", location: "trang 41" },
];

function Harness({ start, issues = [] }: { start: AuthoringStep; issues?: AuthoringIssue[] }) {
  const [step, setStep] = useState(start);
  return (
    <HintsEditor
      step={step}
      stepIndex={0}
      readOnly={false}
      issues={issues}
      references={REFS}
      onChange={() => undefined}
      onChangeReferences={(level, ids) =>
        setStep((current) =>
          level === null ? withStepReferences(current, ids) : withHintReferences(current, level, ids),
        )
      }
    />
  );
}

test("bộ chọn nguồn của bước và cấp gợi ý; nguồn đã xóa hiện lỗi đúng chỗ, bỏ chọn được", async () => {
  const user = userEvent.setup();
  const doc = caseDoc("nguon-da-xoa-van-dung-o-buoc");
  const issue: AuthoringIssue = {
    level: "error",
    code: "script_cross_reference",
    path: "/groups/0/steps/0/reference_ids/1",
    message: "Kịch bản sai tham chiếu: không có nguồn trích dẫn ref_sum",
  };
  render(
    <Harness
      start={{ ...(doc.groups[0]?.steps[0] as AuthoringStep), reference_ids: ["ref_x"] }}
      issues={[issue]}
    />,
  );

  const ofStep = within(screen.getByRole("group", { name: "Nguồn trích dẫn của bước" }));
  expect(ofStep.getByRole("alert")).toHaveTextContent("không có nguồn trích dẫn ref_sum");
  const missing = ofStep.getByRole("checkbox", { name: /Nguồn “ref_x” không còn trong bài/ });
  await user.click(missing);
  expect(ofStep.queryByText(/ref_x/)).not.toBeInTheDocument();

  await user.click(ofStep.getByRole("checkbox", { name: "Giáo trình — trang 41" }));
  expect(ofStep.getByRole("checkbox", { name: "Giáo trình — trang 41" })).toBeChecked();
  const level1Button = screen.getByRole("button", { name: /^Cấp 1 ·/ });
  if (level1Button.getAttribute("aria-expanded") !== "true") await user.click(level1Button);
  const level1 = within(screen.getByRole("group", { name: "Nguồn trích dẫn của gợi ý cấp 1" }));
  expect(level1.getByRole("checkbox", { name: "Ghi chú" })).not.toBeChecked();
  // Lỗi nguồn của bước không lặp lại ở thẻ cấp gợi ý
  expect(screen.getAllByRole("alert")).toHaveLength(1);
});
