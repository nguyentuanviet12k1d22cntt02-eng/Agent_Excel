/** Gợi ý bước từ đề và đáp án (GĐ9 bước 9.3): chèn bản sao vào đúng nhóm trang tính, mã mới, không quá 60 bước. */
import b22Doc from "@schemas/authoring/v1/examples/b22-chuyen-nguoc.json";

import { type AuthoringDoc, emptyDoc, flatSteps, MAX_STEPS } from "./authoring";
import { changeText, insertSuggestedSteps, MAX_GROUPS, type StepSuggestion } from "./stepSuggestions";

/** Như Backend trả cho bài công thức của bộ dữ liệu thử 0.3 (rút gọn). */
function formulaStep(sheet: string | null = "Bài 01", id = "s1_formula"): StepSuggestion {
  return {
    sheet,
    task: "formula",
    title: "Tính cột Tổng bằng hàm SUM",
    changes: [
      { sheet: sheet ?? "Bài 01", kind: "formula", range: "F4:F9", before: "trống", after: "=SUM(D4:E4)" },
    ],
    step: {
      id,
      title: "Tính cột Tổng bằng hàm SUM",
      blocks: [
        { id: "b000001", kind: "task", text: "Tính cột Tổng bằng hàm SUM." },
        { id: "b000002", kind: "formula", range: "F4", function: "SUM", arguments: [{ range: "D4:E4" }] },
        { id: "b000003", kind: "fill", from: "F4", range: "F5:F9" },
        {
          id: "b000004",
          kind: "verify",
          criteria: [{ type: "formula_uses_function", range: "F4:F9", functions: ["SUM"] }],
        },
      ],
    },
  };
}

const b22 = () => structuredClone(b22Doc) as AuthoringDoc;
const ids = (doc: AuthoringDoc) => flatSteps(doc).map(({ step }) => step.id);
const blockIds = (doc: AuthoringDoc) => flatSteps(doc).flatMap(({ step }) => step.blocks.map((b) => b.id));

function inserted(doc: AuthoringDoc, items: StepSuggestion[], options?: { ordered?: boolean }) {
  const result = insertSuggestedSteps(doc, items, options);
  if ("error" in result) throw new Error(result.error);
  return result;
}

test("bài trống: mở nhóm theo trang tính của bước, bước không ghi trang tính vào trang mặc định", () => {
  const doc = emptyDoc("Bảng lương", "Bài 01");
  const { doc: next, stepIds } = inserted(doc, [
    formulaStep(null, "s1_sheet"),
    formulaStep("Bài 02", "s2_data"),
  ]);
  expect(next.groups.map((group) => [group.sheet, group.steps.map((s) => s.id)])).toEqual([
    ["Bài 01", ["s1_sheet"]],
    ["Bài 02", ["s2_data"]],
  ]);
  expect(stepIds).toEqual(["s1_sheet", "s2_data"]);
  expect(next.exercise).toEqual(doc.exercise);
});

test("bài đã có bước: chèn cuối nhóm cùng trang tính, mã bước và mã khối mới, gợi ý gốc không đổi", () => {
  const doc = b22();
  const item = formulaStep("Bài 01", ids(doc)[0]);
  const before = structuredClone(item);
  const { doc: next } = inserted(doc, [item, item]);
  expect(next.groups).toHaveLength(doc.groups.length);
  const all = ids(next);
  expect(all.slice(0, ids(doc).length)).toEqual(ids(doc));
  expect(new Set(all).size).toBe(all.length);
  const blocks = blockIds(next);
  expect(new Set(blocks).size).toBe(blocks.length);
  // Bản sao không dùng lại mã khối của gợi ý (Backend đánh mã b000001… cho mọi lần gợi ý)
  const own = new Set(item.step.blocks.map((block) => block.id));
  expect(blocks.slice(blockIds(doc).length).some((id) => own.has(id))).toBe(false);
  expect(item).toEqual(before);
});

test("không chọn bước nào hoặc quá 60 bước thì báo lỗi", () => {
  expect(insertSuggestedSteps(b22(), [])).toEqual({ error: "Chưa chọn bước nào." });
  const many = Array.from({ length: MAX_STEPS }, (_, i) =>
    formulaStep("Bài 01", `s${String(i + 1)}_formula`),
  );
  const result = insertSuggestedSteps(b22(), many);
  expect("error" in result && result.error).toMatch(/vượt quá 60 bước/);
});

test("ghi thay đổi thành chữ", () => {
  expect(changeText(formulaStep().changes[0]!)).toBe("Công thức F4:F9: trống → =SUM(D4:E4)");
  expect(changeText({ sheet: "A", kind: "chart", range: null, before: "", after: "biểu đồ cột" })).toBe(
    "Biểu đồ: trống → biểu đồ cột",
  );
});

test("ordered=true: giữ đúng thứ tự khi quay lại trang cũ, trùng trang cuối thì nối tiếp", () => {
  const doc = emptyDoc("Bảng lương", "Bài 01");
  const { doc: next } = inserted(
    doc,
    [
      formulaStep(null, "s1"),
      formulaStep("Bài 01", "s2"),
      formulaStep("Bài 02", "s3"),
      formulaStep("Bài 01", "s4"),
    ],
    { ordered: true },
  );
  expect(next.groups.map((group) => [group.sheet, group.steps.map((s) => s.id)])).toEqual([
    ["Bài 01", ["s1", "s2"]],
    ["Bài 02", ["s3"]],
    ["Bài 01", ["s4"]],
  ]);
  // Cách cũ (ordered không bật) vẫn dồn các bước cùng trang vào một nhóm
  const { doc: grouped } = inserted(doc, [
    formulaStep(null, "s1"),
    formulaStep("Bài 02", "s2"),
    formulaStep("Bài 01", "s3"),
  ]);
  expect(grouped.groups.map((group) => [group.sheet, group.steps.map((s) => s.id)])).toEqual([
    ["Bài 01", ["s1", "s3"]],
    ["Bài 02", ["s2"]],
  ]);
});

test("ordered=true: quá 30 nhóm thì dồn theo trang như cách cũ", () => {
  const doc = emptyDoc("Bảng lương", "Bài 01");
  const items = Array.from({ length: MAX_GROUPS + 1 }, (_, i) =>
    formulaStep(i % 2 === 0 ? "Bài 01" : "Bài 02", `s${String(i + 1)}`),
  );
  const { doc: next } = inserted(doc, items, { ordered: true });
  expect(next.groups.map((group) => group.sheet)).toEqual(["Bài 01", "Bài 02"]);
  expect(flatSteps(next)).toHaveLength(MAX_GROUPS + 1);
});
