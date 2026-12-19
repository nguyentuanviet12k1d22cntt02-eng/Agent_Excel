/**
 * Độ phủ biểu mẫu (GĐ7 bước 7.4): mọi trường và loại của lược đồ kịch bản v1 soạn được trên trang soạn hoặc do
 * hệ thống sinh ra. Thêm trường, loại điều kiện, loại thao tác hay giá trị liệt kê vào lược đồ mà chưa có biểu
 * mẫu thì test này đỏ và chỉ ra chỗ cần làm.
 */
import v1 from "@schemas/tutor-script/v1/tutor-script.schema.json";

import { CRITERION_TYPES } from "./criteriaCatalog";
import { CHECKS_FROM_BLOCKS, FIELD_KIND_PARAMS, FORM_COVERAGE, matches } from "./formCoverage";
import { GLOBAL_CHECK_TYPES } from "./globalChecks";
import { HINT_LEVELS } from "./hints";
import { AXIS_TEXT } from "./lines";
import { REFERENCE_KINDS } from "./references";
import { type SchemaRoot, schemaFields } from "./schemaFields";
import { NODE_KIND_META, OPERATION_LABELS } from "./stepContentNodes";
import { SKILL_ORDER } from "./wholeExercise";

type Json = Record<string, unknown>;
type Root = SchemaRoot & { $defs: Record<string, Json>; properties: Json };
const ROOT = v1 as unknown as Root;
const DEFS = ROOT.$defs;
const FIELDS = schemaFields(ROOT);
const COMMON = new Set(["type", "id", "sheet", "description"]);

function def(name: string, defs = DEFS): Json {
  const found = defs[name];
  if (!found) throw new Error(`Lược đồ v1 không có $defs/${name}`);
  return found;
}

function props(schema: Json): Record<string, Json> {
  return (schema.properties ?? {}) as Record<string, Json>;
}

/** Loại điều kiện của một danh sách oneOf (`check`, `global_check`) → tên $defs. */
function checkVariants(name: string, defs = DEFS): Map<string, string> {
  return new Map(
    (def(name, defs).oneOf as { $ref: string }[]).map(({ $ref }) => {
      const target = $ref.replace("#/$defs/", "");
      return [String(props(def(target, defs)).type?.const), target];
    }),
  );
}

/** Trường của lược đồ chưa khai báo chỗ soạn trong FORM_COVERAGE. */
function uncoveredFields(root: Root): string[] {
  return schemaFields(root).filter((field) => !Object.keys(FORM_COVERAGE).some((p) => matches(p, field)));
}

/** Loại điều kiện chấm chưa có trong danh mục tiêu chí, cũng không do khối nào sinh ra. */
function uncoveredCheckTypes(root: Root): string[] {
  const catalog = CRITERION_TYPES.map(({ type }) => type);
  return [...checkVariants("check", root.$defs).keys()].filter(
    (type) => !catalog.includes(type) && !(type in CHECKS_FROM_BLOCKS),
  );
}

function params(defName: string): string[] {
  return Object.keys(props(def(defName))).filter((key) => !COMMON.has(key));
}

function enumOf(schema: Json | undefined): string[] {
  const values = (schema?.enum ?? (schema?.items as Json | undefined)?.enum) as unknown[] | undefined;
  if (!values) throw new Error("Không có enum");
  return values.map(String);
}

test("lược đồ v1 liệt kê được đủ trường, có cả gợi ý 4 cấp và từng loại thao tác", () => {
  expect(FIELDS.length).toBeGreaterThan(150);
  expect(FIELDS).toContain("steps[].hints[2].highlight[].cells.range");
  expect(FIELDS).toContain("steps[].guide[]{action=dialog}.control");
  expect(FIELDS).toContain("steps[].checks[]{type=formula_arguments}");
});

test("mọi trường và loại của lược đồ v1 có chỗ soạn hoặc do hệ thống sinh (khai báo trong formCoverage.ts)", () => {
  expect(
    uncoveredFields(ROOT),
    "Trường của lược đồ v1 chưa có biểu mẫu: làm biểu mẫu rồi khai báo trong FORM_COVERAGE (formCoverage.ts)",
  ).toEqual([]);
});

test("không khai báo thừa: mỗi mẫu trong formCoverage.ts khớp ít nhất một trường của lược đồ", () => {
  const stale = Object.keys(FORM_COVERAGE).filter((p) => !FIELDS.some((field) => matches(p, field)));
  expect(stale, "Mẫu không còn khớp trường nào của lược đồ v1: bỏ khỏi FORM_COVERAGE").toEqual([]);
});

test("khối nêu trong bảng độ phủ có thật trên sơ đồ nội dung của bước", () => {
  const blocks = [
    ...Object.values(FORM_COVERAGE).flatMap((c) => ("block" in c && c.block ? [c.block] : [])),
    ...Object.values(CHECKS_FROM_BLOCKS).map((c) => c.block),
  ];
  for (const block of blocks) expect(Object.keys(NODE_KIND_META), block).toContain(block);
});

test("mọi loại điều kiện chấm có biểu mẫu: trong danh mục tiêu chí hoặc do một khối sinh ra", () => {
  const types = [...checkVariants("check").keys()];
  const catalog = CRITERION_TYPES.map(({ type }) => type);
  expect(
    uncoveredCheckTypes(ROOT),
    "Loại điều kiện chưa có trong criteriaCatalog.ts (CRITERION_TYPES)",
  ).toEqual([]);
  const stale = [...catalog, ...Object.keys(CHECKS_FROM_BLOCKS)].filter((type) => !types.includes(type));
  expect(stale, "Danh mục tiêu chí có loại lược đồ v1 không còn").toEqual([]);
});

/** Tham số bộ biên dịch tự điền theo vị trí khối, không có ô trên biểu mẫu. */
const COMPILER_PARAMS: Record<string, readonly string[]> = { actions_done: ["through"] };

test.each(CRITERION_TYPES.map((entry) => [entry.type, entry] as const))(
  "tham số của %s trong lược đồ đúng bằng các ô của biểu mẫu tiêu chí",
  (type, entry) => {
    const schemaParams = params(checkVariants("check").get(type) ?? "").filter(
      (p) => !(COMPILER_PARAMS[type] ?? []).includes(p),
    );
    const formParams = entry.fields.flatMap((field) => FIELD_KIND_PARAMS[field.kind] ?? [field.key]);
    expect(
      schemaParams.filter((p) => !formParams.includes(p)),
      `Tham số của ${type} chưa có ô trong criteriaCatalog.ts`,
    ).toEqual([]);
    expect(
      formParams.filter((p) => !schemaParams.includes(p)),
      `Ô của ${type} không còn trong lược đồ`,
    ).toEqual([]);
  },
);

test("tham số của loại điều kiện do khối sinh ra đều có ô trên khối", () => {
  for (const [type, { params: covered }] of Object.entries(CHECKS_FROM_BLOCKS)) {
    expect(params(checkVariants("check").get(type) ?? "").sort(), type).toEqual(Object.keys(covered).sort());
  }
});

test("điều kiện toàn bài: đúng các loại của lược đồ, tham số là vùng (biểu mẫu có thêm trang tính, ghi chú)", () => {
  const variants = checkVariants("global_check");
  expect([...variants.keys()].sort()).toEqual(Object.keys(GLOBAL_CHECK_TYPES).sort());
  for (const name of variants.values()) expect(params(name)).toEqual(["range"]);
});

test("các giá trị liệt kê của lược đồ có đủ lựa chọn trên biểu mẫu", () => {
  expect(enumOf(props(def("exercise")).skills), "Kỹ năng (wholeExercise.ts)").toEqual(SKILL_ORDER);
  expect(enumOf(props(def("reference")).kind).sort(), "Loại nguồn (references.ts)").toEqual(
    Object.keys(REFERENCE_KINDS).sort(),
  );
  expect(enumOf(props(def("operation")).action).sort(), "Thao tác cấu trúc (stepContentNodes.ts)").toEqual(
    Object.keys(OPERATION_LABELS).sort(),
  );
  const select = (def("guide_item").oneOf as Json[]).find((b) => props(b).action?.const === "select");
  expect(enumOf(props(select ?? {}).axis).sort(), "Chọn cột/dòng (lines.ts)").toEqual(
    Object.keys(AXIS_TEXT).sort(),
  );
  const levels = (props(def("step")).hints?.prefixItems as unknown[] | undefined)?.length;
  expect(levels, "Số cấp gợi ý (hints.ts)").toBe(HINT_LEVELS.length);
});

test("thêm trường, loại thao tác, loại điều kiện vào lược đồ mà quên biểu mẫu thì test báo đúng chỗ", () => {
  const changed = structuredClone(ROOT);
  props(changed.$defs.step ?? {}).due_minutes = { type: "integer" };
  (changed.$defs.guide_item?.oneOf as Json[]).push({
    type: "object",
    properties: { action: { const: "zoom" }, level: { type: "integer" } },
  });
  changed.$defs.check_cell_comment = {
    type: "object",
    properties: { type: { const: "cell_comment" }, range: true, contains: { type: "string" } },
  };
  (changed.$defs.check?.oneOf as Json[]).push({ $ref: "#/$defs/check_cell_comment" });

  // Luồng thao tác của bước cần khối sinh ra loại mới; trong gợi ý cấp 4 thì bộ biên dịch dựng lại từ khối
  expect(uncoveredFields(changed)).toEqual([
    "steps[].due_minutes",
    "steps[].guide[]{action=zoom}",
    "steps[].guide[]{action=zoom}.level",
  ]);
  // Loại điều kiện mới lọt qua mẫu steps[].checks* nên đối chiếu riêng với danh mục tiêu chí
  expect(uncoveredCheckTypes(changed)).toEqual(["cell_comment"]);
});
