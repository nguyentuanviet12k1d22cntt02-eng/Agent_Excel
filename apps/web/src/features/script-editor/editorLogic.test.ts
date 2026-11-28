import b09 from "@schemas/tutor-script/v1/examples/b09-du-lieu-dang-so.json";
import b22 from "@schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json";
import type { Check, Script } from "@/api/types";
import { colIndex, colLetter, parseRange } from "@/lib/a1";

import {
  CRITERION_TYPES,
  criteriaForControl,
  criterionIssues,
  newCriterion,
  sameCriterion,
  summarizeCriterion,
} from "./criteriaCatalog";
import { codesForCheckType, describePath, formIssues, stepCodes, validateScript } from "./scriptSchema";
import { type CheckpointNode, normalizeCheckpoint } from "./stepContentNodes";

const clone = <T>(value: T): T => structuredClone(value);

test("kịch bản mẫu viết tay hợp lệ theo lược đồ v1 (cùng file Backend dùng)", () => {
  expect(validateScript(b09)).toEqual([]);
  expect(validateScript(b22)).toEqual([]);
});

test("chuỗi gợi ý được quay lại vùng nhập sau khi định dạng đạt", () => {
  const script = clone(b22) as unknown as Script;
  const step = script.steps[0];
  if (!step) throw new Error("Thiếu bước mẫu");
  const format = { type: "number_format", range: "F9", categories: ["number"] };
  step.checks.push(format);
  step.hints[3].guide = [
    { action: "select_cells", range: "F9", text: "Chọn vùng." },
    { action: "click", control: "NumberFormatGallery", text: "Mở Định dạng số." },
    { action: "click", control: "NumberFormatNumber", text: "Chọn Số." },
    { action: "select_cells", range: "F9", text: "Nhập vào ô được khoanh." },
  ];
  expect(validateScript(script)).toEqual([]);
  step.checks = step.checks.filter(({ type }) => type !== "number_format");
  const issue = validateScript(script).find(({ path }) => path === "/steps/0/hints/3/guide");
  expect(issue?.message).toContain("Thêm điều kiện Định dạng số");
});

test("đưa lỗi giá trị kỳ vọng về đúng ô đang nhập", () => {
  const check = { type: "value_equals", range: "A1", expected: { from: "range" } };
  expect(formIssues("check", check, check.type)).toEqual([
    { path: "/expected/range", message: "Cần điền mục này." },
  ]);
  expect(formIssues("check", { ...check, expected: { from: "literal", value: false } }, check.type)).toEqual(
    [],
  );
});

test("lỗi trong điều kiện chỉ báo theo đúng loại điều kiện, câu tiếng Việt, vị trí dễ đọc", () => {
  const script = clone(b09) as unknown as Script;
  const check = script.steps[1]?.checks[0] as unknown as Record<string, unknown>;
  check.range = "F10:F14,G1";
  (script.global_checks?.[0] as unknown as Record<string, unknown>).type = "font";
  script.steps[2]!.hints[3].actions = [];

  const messages = validateScript(script).map((i) => `${i.where}: ${i.message}`);

  expect(messages).toEqual([
    "Điều kiện toàn bài 1 › Loại: Giá trị không nằm trong danh sách cho phép.",
    "Bước 2 “Định dạng Số lượng” › Điều kiện 1 › Vùng: Địa chỉ vùng không hợp lệ (ví dụ F10:F14 hoặc H10, không ghi tên sheet, không ghép nhiều vùng).",
    "Bước 3 “Nhập và định dạng Đơn giá” › Gợi ý cấp 4 › Các thao tác: Cần ít nhất một mục.",
  ]);
});

test("thiếu trường bắt buộc, sai mã bước trong tiêu chí", () => {
  const script = clone(b22) as unknown as Record<string, unknown> & Script;
  delete (script.steps[0] as Partial<Script["steps"][number]>).task;
  script.completion!.criteria![0]!.step_ids = ["Bước 1"];

  const issues = validateScript(script);

  expect(issues.map((i) => i.message)).toEqual([
    "Mã chỉ gồm chữ thường không dấu, số, gạch dưới và bắt đầu bằng chữ (ví dụ nhap_so_luong).",
    "Thiếu mục bắt buộc “task”.",
  ]);
  expect(describePath("/steps/0/hints/3/actions/1", b22)).toBe(
    "Bước 1 “Tổng tiền ngày đầu tiên” › Gợi ý cấp 4 › Thao tác 2",
  );
});

test("mã lỗi lấy từ lược đồ: danh sách đóng cho phản hồi theo lỗi", () => {
  expect(codesForCheckType("value_equals")).toEqual(["stored_as_text", "wrong_value", "empty"]);
  expect(codesForCheckType("khong_co")).toEqual([]);
  expect(stepCodes((b22 as unknown as Script).steps[0]!)).toContain("used_operator_instead");
});

test("địa chỉ ô A1", () => {
  expect(parseRange("$F$10:F14")).toEqual({ c1: 6, r1: 10, c2: 6, r2: 14 });
  expect(parseRange("H10")).toEqual({ c1: 8, r1: 10, c2: 8, r2: 10 });
  expect(parseRange("5:7")).toBeNull();
  expect(parseRange("F10:F14,G1")).toBeNull();
  expect([colIndex("AA"), colLetter(27), colLetter(702), colLetter(703)]).toEqual([27, "AA", "ZZ", "AAA"]);
});

test("danh mục tiêu chí Red Flag phủ mọi loại điều kiện của lược đồ (trừ quan sát)", async () => {
  const { default: schema } = await import("@schemas/tutor-script/v1/tutor-script.schema.json");
  const types = Object.keys(schema.$defs)
    .filter((key) => key.startsWith("check_") && key !== "check_common")
    .map((key) => key.slice("check_".length))
    .filter((type) => type !== "observation_only");
  expect(CRITERION_TYPES.map((entry) => entry.type).sort()).toEqual(types.sort());
  // Mỗi trường của form là thuộc tính có thật trong lược đồ của loại đó
  const defs = schema.$defs as unknown as Record<string, { properties?: Record<string, unknown> }>;
  for (const entry of CRITERION_TYPES) {
    const props = Object.keys(defs[`check_${entry.type}`]?.properties ?? {});
    for (const field of entry.fields) {
      const keys = field.kind === "axis" ? ["rows", "cols"] : [field.key];
      for (const key of keys) expect(props, `${entry.type}.${key}`).toContain(key);
    }
  }
});

test("tiêu chí mới điền sẵn trang tính, vùng; gộp ô kiểm được ngay", () => {
  const scope = { sheet: "Bài 01", range: "a1:e1" };
  const merged = newCriterion("merged", scope);
  expect(merged).toEqual({ type: "merged", sheet: "Bài 01", range: "A1:E1", merged: true });
  expect(criterionIssues(merged)).toEqual([]);
  expect(summarizeCriterion(merged)).toBe("Gộp ô · A1:E1 · gộp thành một ô");
  expect(newCriterion("row_col_hidden", { sheet: "", range: "C5:D9" })).toMatchObject({
    cols: "C:D",
    hidden: true,
  });
  expect(criterionIssues(newCriterion("formula_uses_function", scope))).not.toEqual([]);
  expect(criterionIssues({ type: "observation_only", confirm_text: "x" })).not.toEqual([]);
  expect(sameCriterion(merged, { range: "A1:E1", merged: true, sheet: "Bài 01", type: "merged" })).toBe(true);
});

test("gợi ý tiêu chí theo nút Ribbon", () => {
  const scope = { sheet: "S", range: "A1:E1" };
  expect(criteriaForControl("MergeCenter", scope).map((c) => c.type)).toEqual([
    "merged",
    "alignment",
    "value_equals",
  ]);
  for (const c of criteriaForControl("MergeCenter", scope)) expect(criterionIssues(c)).toEqual([]);
  expect(criteriaForControl("Bold", scope)).toEqual([
    { type: "font", sheet: "S", range: "A1:E1", bold: true },
  ]);
  expect(criteriaForControl("PercentStyle", scope)[0]).toMatchObject({ categories: ["percent"] });
  expect(criteriaForControl("ColumnsHide", { sheet: "S", range: "C2:D9" })[0]).toMatchObject({
    type: "row_col_hidden",
    cols: "C:D",
    hidden: true,
  });
  expect(criteriaForControl("RowsUnhide", { sheet: "S", range: "C2:D9" })[0]).toMatchObject({
    rows: "2:9",
    hidden: false,
  });
  expect(criteriaForControl("AutoSumAverage", scope)[0]).toMatchObject({ functions: ["AVERAGE"] });
  expect(criteriaForControl("SortDescendingExcel", scope)[0]).toMatchObject({ order: "desc" });
  expect(criteriaForControl("ChartTypePieInsertGallery", scope)[0]).toMatchObject({ chart_types: ["pie"] });
  expect(criteriaForControl("Copy", scope)).toEqual([]);
});

test("khối Red Flag dạng cũ (3 ô tick) đổi sang danh sách tiêu chí", () => {
  const legacy = {
    id: "checkpoint_1",
    kind: "checkpoint",
    sheet: "S",
    range: "E7:E10",
    value: true,
    formula: false,
    format: "number",
    existing: [],
    passMessage: "Đạt",
    failMessage: "",
  } as unknown as CheckpointNode;
  const node = normalizeCheckpoint(legacy);
  expect(node.criteria.map((c) => c.type)).toEqual(["value_equals", "number_format"]);
  expect(node).not.toHaveProperty("value");
});

test("chọn vùng lần hai cần Red Flag ngay trước", () => {
  const script = clone(b22) as unknown as Script;
  const step = script.steps[0];
  if (!step) throw new Error("thiếu bước");
  step.guide = [
    { action: "select_cells", range: "F9", text: "Chọn F9." },
    { action: "click", control: "AutoSum", text: "Bấm AutoSum." },
    { action: "select_cells", range: "F9", text: "Chọn lại F9." },
    { action: "click", control: "AutoSum", text: "Bấm lại." },
  ];
  expect(validateScript(script).map((i) => i.path)).toEqual(["/steps/0/guide/2"]);
  step.checkpoints = [{ after: 2, checks: [step.checks[0]?.id ?? "x"], pass_message: "Đạt." }];
  step.checks[0] = { ...(step.checks[0] as Check), id: "x" };
  expect(validateScript(script)).toEqual([]);
});

describe("bộ ca kiểm tầng 2 dùng chung với excel_core (Backend, Desktop)", async () => {
  const { default: suite } = await import("@schemas/tutor-script/v1/conformance/cross-reference.json");
  const setAt = (root: unknown, pointer: string, value: unknown) => {
    const parts = pointer.slice(1).split("/");
    const last = parts.pop() ?? "";
    let node = root as Record<string, unknown> | unknown[];
    for (const part of parts) {
      node = (Array.isArray(node) ? node[Number(part)] : node[part]) as Record<string, unknown> | unknown[];
    }
    const copy = structuredClone(value);
    if (Array.isArray(node)) {
      if (last === "-") node.push(copy);
      else node[Number(last)] = copy;
    } else node[last] = copy;
  };
  for (const item of suite.cases) {
    test(item.name, () => {
      const script = clone(b22) as unknown as Script;
      for (const [pointer, value] of item.set as [string, unknown][]) setAt(script, pointer, value);
      const paths = validateScript(script).map((issue) => issue.path);
      if (item.expect.length === 0) expect(paths).toEqual([]);
      for (const expected of item.expect) {
        expect(
          paths.some((p) => p === expected || (expected !== "/" && p.startsWith(`${expected}/`))),
          `${expected} trong ${JSON.stringify(paths)}`,
        ).toBe(true);
      }
    });
  }
});
