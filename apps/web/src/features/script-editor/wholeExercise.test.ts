/** Phần toàn bài (GĐ7 bước 7.3): danh sách kỹ năng khớp lược đồ v1, ghi gọn tổng quan, ghi chú, màn hình hoàn thành. */
import b22Doc from "@schemas/authoring/v1/examples/b22-chuyen-nguoc.json";
import conformance from "@schemas/authoring/v1/conformance/compile.json";
import v1 from "@schemas/tutor-script/v1/tutor-script.schema.json";

import type { AuthoringDoc } from "./authoring";
import {
  docCompletion,
  metaNotes,
  SKILL_ORDER,
  skillLabel,
  withCompletion,
  withExercise,
  withMetaNotes,
  withStepSkills,
} from "./wholeExercise";

const b22 = () => structuredClone(b22Doc) as AuthoringDoc;

test("danh sách kỹ năng trên biểu mẫu đúng và đủ như enum exercise.skills của lược đồ v1 (ma trận T1.3)", () => {
  const schemaSkills = (
    v1 as unknown as { $defs: { exercise: { properties: { skills: { items: { enum: string[] } } } } } }
  ).$defs.exercise.properties.skills.items.enum;
  expect(SKILL_ORDER).toEqual(schemaSkills);
  for (const skill of SKILL_ORDER) expect(skillLabel(skill)).not.toBe(skill);
});

test("tổng quan bài: tóm tắt và kỹ năng rỗng thì bỏ trường, kỹ năng sắp theo danh sách, không trùng", () => {
  const doc = withExercise(b22(), { summary: "", skills: ["function_logical", "data_entry", "data_entry"] });
  expect(doc.exercise).toEqual({
    title: "Hàm tính tổng SUM",
    sheet: "Bài 01",
    skills: ["data_entry", "function_logical"],
  });
  expect("skills" in withExercise(doc, { skills: [] }).exercise).toBe(false);
});

test("ghi chú cho người duyệt sửa riêng meta.notes, giữ nguồn gốc của kịch bản", () => {
  const doc = withMetaNotes(b22(), "Kiểm lại số liệu.");
  expect(doc.meta).toEqual({ origin: "teacher", notes: "Kiểm lại số liệu." });
  expect(metaNotes(doc)).toBe("Kiểm lại số liệu.");
  expect(withMetaNotes(doc, "").meta).toEqual({ origin: "teacher" });
  expect("meta" in withMetaNotes({ ...doc, meta: { notes: "x" } }, "")).toBe(false);
});

test("kỹ năng của bước: chọn thì ghi đè, bỏ hết thì dùng kỹ năng của bài", () => {
  const step = b22().groups[0]?.steps[0];
  if (!step) throw new Error("b22");
  expect(withStepSkills(step, ["function_math_stat", "data_entry"]).skills).toEqual([
    "data_entry",
    "function_math_stat",
  ]);
  expect("skills" in withStepSkills({ ...step, skills: ["sort"] }, [])).toBe(false);
});

test("màn hình hoàn thành: không còn lời chúc, tiêu chí thì bỏ cả mục như ca hoan-thanh-de-trong", () => {
  const doc = b22();
  expect(docCompletion(doc).criteria).toHaveLength(3);
  const onlyMessage = withCompletion(doc, { message: "Xong!", criteria: [] });
  expect(onlyMessage.completion).toEqual({ message: "Xong!" });
  expect("completion" in withCompletion(onlyMessage, { message: "" })).toBe(false);
  // Ca biên dịch: tài liệu có completion rỗng vẫn hợp lệ, kịch bản ra không có completion
  const empty = (conformance.cases as { name: string; expect: { values: Record<string, unknown> } }[]).find(
    (item) => item.name === "hoan-thanh-de-trong",
  );
  expect(empty?.expect.values["/completion"]).toBe("<thiếu>");
});
