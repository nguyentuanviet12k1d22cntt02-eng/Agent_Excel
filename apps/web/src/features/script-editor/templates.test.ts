/** Mẫu kịch bản (GĐ9 bước 9.1): tạo tài liệu mẫu, áp dụng bằng bản sao với mã mới, mẫu gốc không đổi. */
import b22Doc from "@schemas/authoring/v1/examples/b22-chuyen-nguoc.json";
import formulaDoc from "@schemas/authoring/v1/examples/b22-cong-thuc.json";

import { type AuthoringDoc, flatSteps, MAX_STEPS } from "./authoring";
import { docFromScriptTemplate, insertTemplateSteps, scriptTemplateDoc, stepTemplateDoc } from "./templates";

const b22 = () => structuredClone(b22Doc) as AuthoringDoc;
const ids = (doc: AuthoringDoc) => flatSteps(doc).map(({ step }) => step.id);
const blockIds = (doc: AuthoringDoc) => flatSteps(doc).flatMap(({ step }) => step.blocks.map((b) => b.id));

function inserted(doc: AuthoringDoc, template: AuthoringDoc, group?: number) {
  const result = insertTemplateSteps(doc, template, group);
  if ("error" in result) throw new Error(result.error);
  return result;
}

test("mẫu bước: chỉ bước đó trong nhóm trang tính của nó, kèm đúng các nguồn bước dùng", () => {
  const doc = b22();
  doc.references = [...(doc.references ?? []), { id: "ref_khac", kind: "manual", title: "Không dùng" }];
  const template = stepTemplateDoc(doc, 1);
  expect(template?.groups).toHaveLength(1);
  expect(template?.groups[0]?.sheet).toBe("Bài 01");
  expect(template && ids(template)).toEqual(["s2_copy_down"]);
  expect(template?.references?.map((ref) => ref.id)).toEqual(["ref_task"]);
  expect(template?.exercise).toEqual({ sheet: "Bài 01" });
  expect(stepTemplateDoc(doc, 9)).toBeNull();
});

test("mẫu cả bài bỏ tên bài, giữ phần còn lại", () => {
  const template = scriptTemplateDoc(b22());
  expect(template.exercise.title).toBeUndefined();
  expect(template.exercise.summary).toBe(b22().exercise.summary);
  expect(ids(template)).toEqual(ids(b22()));
});

test("áp dụng mẫu bước: chèn cuối nhóm, mã bước, khối, điều kiện mới; mẫu gốc không đổi", () => {
  const template = stepTemplateDoc(formulaDoc as AuthoringDoc, 0) as AuthoringDoc;
  const before = structuredClone(template);
  const doc = b22();
  const once = inserted(doc, template, 0);
  const twice = inserted(once.doc, template, 0);
  expect(template).toEqual(before);
  expect(ids(twice.doc).slice(0, 3)).toEqual(ids(doc));
  expect(twice.doc.groups).toHaveLength(1);
  const all = ids(twice.doc);
  expect(new Set(all).size).toBe(all.length);
  const blocks = blockIds(twice.doc);
  expect(new Set(blocks).size).toBe(blocks.length);
  // Hai lần áp dụng không dùng chung mã khối với mẫu
  const templateBlocks = new Set(blockIds(template));
  expect(
    blockIds(twice.doc)
      .slice(blockIds(doc).length)
      .some((id) => templateBlocks.has(id)),
  ).toBe(false);
  expect(twice.stepIds).toHaveLength(1);
});

test("Red Flag của bản sao trỏ tới điều kiện của chính bản sao", () => {
  const source = formulaDoc as AuthoringDoc;
  const index = flatSteps(source).findIndex(({ step }) => step.blocks.some((b) => b.kind === "checkpoint"));
  expect(index).toBeGreaterThanOrEqual(0);
  const template = stepTemplateDoc(source, index) as AuthoringDoc;
  const { doc, stepIds } = inserted(b22(), template);
  const step = flatSteps(doc).find(({ step: s }) => s.id === stepIds[0])?.step;
  const own = new Set(step?.blocks.map((b) => b.id));
  for (const block of step?.blocks ?? []) {
    if (block.kind !== "checkpoint") continue;
    for (const use of block.uses ?? []) {
      const blockId = /^(b[a-z0-9]{6})_\d+$/.exec(use)?.[1];
      if (blockId) expect(own.has(blockId)).toBe(true);
    }
  }
});

test("vùng ở trang tính của mẫu chuyển sang trang tính của nhóm nhận", () => {
  const template = stepTemplateDoc(b22(), 0) as AuthoringDoc;
  const doc: AuthoringDoc = {
    format: "authoring/1",
    exercise: { title: "Bài khác", sheet: "Sheet1" },
    groups: [],
  };
  const { doc: next } = inserted(doc, template);
  expect(next.groups.map((group) => group.sheet)).toEqual(["Sheet1"]);
  const sheets = flatSteps(next)[0]?.step.blocks.map((b) => (b as { sheet?: string }).sheet);
  expect(sheets?.filter(Boolean).every((sheet) => sheet === "Sheet1")).toBe(true);
});

test("nguồn: trùng mã và nội dung thì dùng chung, trùng mã khác nội dung thì đổi mã và bước trỏ theo", () => {
  const template = stepTemplateDoc(b22(), 0) as AuthoringDoc;
  const same = inserted(b22(), template).doc;
  expect(same.references?.map((ref) => ref.id)).toEqual(["ref_task"]);

  const other = b22();
  other.references = [{ id: "ref_task", kind: "manual", title: "Nguồn khác của bài này" }];
  const { doc, stepIds } = inserted(other, template);
  expect(doc.references?.map((ref) => ref.id)).toEqual(["ref_task", "ref_task_2"]);
  const step = flatSteps(doc).find(({ step: s }) => s.id === stepIds[0])?.step;
  expect(step?.reference_ids).toEqual(["ref_task_2"]);
  // Bước có sẵn của bài vẫn trỏ nguồn cũ
  expect(flatSteps(doc)[0]?.step.reference_ids).toEqual(["ref_task"]);
});

test("không chèn quá số bước tối đa của một bài", () => {
  const template = scriptTemplateDoc(b22());
  let doc = b22();
  while (flatSteps(doc).length + 3 <= MAX_STEPS) doc = inserted(doc, template).doc;
  const result = insertTemplateSteps(doc, template);
  expect("error" in result && result.error).toMatch(/vượt quá 30 bước/);
});

test("bài từ mẫu cả bài: tên và trang tính mặc định theo bài đang soạn", () => {
  const source = b22();
  const blocks = source.groups[0]?.steps[0]?.blocks as Record<string, unknown>[];
  blocks[1] = { ...blocks[1], sheet: "Bài 01" }; // vùng ghi rõ trang tính mặc định của mẫu
  blocks[2] = { ...blocks[2], sheet: "Tham chiếu" }; // vùng ở trang tính khác: giữ nguyên
  source.global_checks = [{ type: "data_unchanged", sheet: "Bài 01", range: "A1:B2" }];
  const template = scriptTemplateDoc(source);
  const doc = docFromScriptTemplate(template, { title: "Bài mới", sheet: "Sheet1" });
  expect(doc.exercise).toMatchObject({ title: "Bài mới", sheet: "Sheet1" });
  expect(doc.groups.map((group) => group.sheet)).toEqual(["Sheet1"]);
  const sheets = flatSteps(doc)[0]?.step.blocks.map((b) => (b as { sheet?: string }).sheet);
  expect(sheets?.slice(1, 3)).toEqual(["Sheet1", "Tham chiếu"]);
  expect(doc.global_checks?.[0]?.sheet).toBe("Sheet1");
  expect(template.exercise.sheet).toBe("Bài 01");
});
