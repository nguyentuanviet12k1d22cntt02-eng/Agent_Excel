import b09 from "@schemas/tutor-script/v1/examples/b09-du-lieu-dang-so.json";
import b22 from "@schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json";
import type { Check, Script, Step } from "@/api/types";
import { colIndex, colLetter, parseRange } from "@/lib/a1";

import {
  CRITERION_TYPES,
  criteriaForControl,
  criterionIssues,
  newCriterion,
  sameCriterion,
  summarizeCriterion,
} from "./criteriaCatalog";
import { fixHint, nodeProblems, stepIndexOf } from "./saveReadiness";
import { codesForCheckType, describePath, formIssues, stepCodes, validateScript } from "./scriptSchema";
import {
  applyNodesToStep,
  type CheckpointNode,
  checkpointPrefix,
  createDefaultNode,
  existingCheckId,
  isGeneratedCheck,
  normalizeCheckpoint,
  type NoticeNode,
  repairStep,
  resolveStepNodes,
  type StepContentNode,
} from "./stepContentNodes";
import {
  followStepSheet,
  insertStep,
  move,
  moveSheetGroup,
  moveWithinSheet,
  withoutStep,
} from "./useScriptDraft";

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

test("xóa bước thì gỡ bước đó khỏi tiêu chí hoàn thành; đổi thứ tự", () => {
  const script = clone(b22) as unknown as Script;
  const after = withoutStep(script, 2);
  expect(after.steps.map((s) => s.id)).toEqual(["s1_first_total", "s2_copy_down"]);
  expect(after.completion?.criteria?.map((c) => c.step_ids)).toEqual([
    ["s1_first_total", "s2_copy_down"],
    ["s2_copy_down"],
  ]);
  expect(move(["a", "b", "c"], 0, 1)).toEqual(["b", "a", "c"]);
  expect(move(["a", "b"], 1, 1)).toEqual(["a", "b"]);
});

test("đổi thứ tự trong nhóm và xóa bước giữ danh sách nhóm khớp các bước", () => {
  const script = clone(b22) as unknown as Script;
  script.sheet_groups = [
    { sheet: "Bài 01", step_ids: script.steps.slice(0, 2).map((s) => s.id) },
    { sheet: "Bài 02", step_ids: [script.steps[2]!.id] },
  ];
  expect(moveWithinSheet(script, 1, 1)).toBe(script);
  const moved = moveWithinSheet(script, 0, 1);
  expect(moved.sheet_groups?.[0]?.step_ids).toEqual(["s2_copy_down", "s1_first_total"]);
  expect(moved.sheet_groups?.flatMap((g) => g.step_ids)).toEqual(moved.steps.map((s) => s.id));
  expect(withoutStep(moved, 2).sheet_groups).toEqual([moved.sheet_groups?.[0]]);
});

test("đổi trang tính chính của bước thì bước chuyển sang nhóm của trang đó", () => {
  const script = clone(b22) as unknown as Script;
  const ids = script.steps.map((s) => s.id);
  const onSheet = (s: Script, index: number, sheet: string): Script => {
    const next = clone(s);
    next.steps[index]!.targets.cells[0]!.sheet = sheet;
    return followStepSheet(s, next, index);
  };
  // Không đổi trang tính: giữ nguyên, không tự ghi nhóm cho bản cũ
  const same = clone(script);
  expect(followStepSheet(script, same, 1)).toBe(same);

  // Bản cũ chưa ghi nhóm: bước giữa sang Bài 02 thành nhóm mới ở cuối
  const moved = onSheet(script, 1, "Bài 02");
  expect(moved.steps.map((s) => s.id)).toEqual([ids[0], ids[2], ids[1]]);
  expect(moved.sheet_groups).toEqual([
    { sheet: "Bài 01", step_ids: [ids[0], ids[2]] },
    { sheet: "Bài 02", step_ids: [ids[1]] },
  ]);
  // Nhóm khớp trang tính chính (gợi ý cấp 3 do sơ đồ nội dung tự đồng bộ, không xét ở đây)
  expect(
    validateScript(moved).filter(({ path }) => path === "/sheet_groups" || path.endsWith("/targets/cells")),
  ).toEqual([]);

  // Quay lại Bài 01: nối cuối nhóm cũ, nhóm Bài 02 rỗng thì bỏ
  const back = onSheet(moved, 2, "Bài 01");
  expect(back.sheet_groups).toEqual([{ sheet: "Bài 01", step_ids: [ids[0], ids[2], ids[1]] }]);
  expect(back.steps.map((s) => s.id)).toEqual([ids[0], ids[2], ids[1]]);
});

test("đổi thứ tự ưu tiên giữa các nhóm trang tính, giữ thứ tự bước trong nhóm", () => {
  const script = clone(b22) as unknown as Script;
  const ids = script.steps.map((s) => s.id);
  script.steps[2]!.targets.cells[0]!.sheet = "Bài 02";
  // Bản cũ chưa ghi nhóm: đưa Bài 02 lên trước thì ghi nhóm ra, bước đi theo nhóm
  const moved = moveSheetGroup(script, 1, 0);
  expect(moved.steps.map((s) => s.id)).toEqual([ids[2], ids[0], ids[1]]);
  expect(moved.sheet_groups).toEqual([
    { sheet: "Bài 02", step_ids: [ids[2]] },
    { sheet: "Bài 01", step_ids: [ids[0], ids[1]] },
  ]);
  expect(validateScript(moved).filter(({ path }) => path === "/sheet_groups")).toEqual([]);
  // Ngoài phạm vi hoặc không đổi chỗ: giữ nguyên
  expect(moveSheetGroup(moved, 0, 0)).toBe(moved);
  expect(moveSheetGroup(moved, 1, 2)).toBe(moved);
  // Bản cũ quay lại cùng trang tính: chỉ đổi thứ tự bước, không ghi nhóm trùng trang
  const legacy = clone(b22) as unknown as Script;
  legacy.steps[1]!.targets.cells[0]!.sheet = "Bài 02";
  const swapped = moveSheetGroup(legacy, 1, 0);
  expect(swapped.steps.map((s) => s.id)).toEqual([ids[1], ids[0], ids[2]]);
  expect(swapped.sheet_groups).toBeUndefined();
});

test("thêm bước vào nhóm của bản cũ rồi tạo nhóm cho trang tính mới", () => {
  const script = clone(b22) as unknown as Script;
  script.steps[0]!.id = "step_4";
  script.steps[2]!.targets.cells[0]!.sheet = "Bài 02";
  const input = { sheet: "Bài 01", groupIndex: 0, title: "Bước thử", task: "Tính tổng.", range: "F16" };
  const inGroup = insertStep(script, input);
  expect(inGroup.steps[2]).toMatchObject({
    id: "step_5",
    targets: { cells: [{ sheet: "Bài 01", range: "F16" }] },
  });
  expect(inGroup.steps[3]).toBe(script.steps[2]);
  const inNewGroup = insertStep(inGroup, { ...input, sheet: "Bài 03", groupIndex: -1 });
  expect(inNewGroup.sheet_groups?.map((group) => group.sheet)).toEqual(["Bài 01", "Bài 02", "Bài 03"]);
  expect(inNewGroup.sheet_groups?.flatMap((group) => group.step_ids)).toEqual(
    inNewGroup.steps.map((step) => step.id),
  );
  expect(withoutStep(inNewGroup, 4).sheet_groups).toEqual(inGroup.sheet_groups);
});

test("khối thông báo ghi vị trí vào task_anchor / notices và đọc lại được", () => {
  const script = clone(b22) as unknown as Script;
  const step = script.steps[0];
  if (!step) throw new Error("thiếu bước");
  const sheet = script.exercise.sheet;
  const others = resolveStepNodes(step, [sheet]).filter((n) => n.kind !== "notice");
  const notices: StepContentNode[] = [
    {
      id: "notice_1",
      kind: "notice",
      title: "Yêu cầu",
      message: "Tính tổng tiền.",
      role: "task",
      sheet,
      anchor: "f9",
    },
    {
      id: "notice_2",
      kind: "notice",
      title: "Lưu ý",
      message: "Không sửa cột B.",
      role: "note",
      sheet,
      anchor: "",
    },
    {
      id: "notice_3",
      kind: "notice",
      title: "Chỗ này",
      message: "Kết quả ở đây.",
      role: "note",
      sheet,
      anchor: "B7:B10",
    },
    {
      id: "notice_4",
      kind: "notice",
      title: "Sai",
      message: "Ô sai bị bỏ.",
      role: "note",
      sheet,
      anchor: "zz",
    },
  ];
  const nodes = [...notices, ...others];
  const next = applyNodesToStep(step, nodes);
  expect(next.task_anchor).toEqual({ sheet, range: "F9" });
  expect(next.notices).toEqual([
    { text: "Không sửa cột B." },
    { text: "Kết quả ở đây.", anchor: { sheet, range: "B7:B10" } },
    { text: "Ô sai bị bỏ." },
  ]);
  script.steps[0] = next;
  expect(validateScript(script)).toEqual([]);

  const back = resolveStepNodes(next, [sheet]).filter((n): n is NoticeNode => n.kind === "notice");
  expect(back.map((n) => [n.role, n.anchor])).toEqual([
    ["task", "F9"],
    ["note", ""],
    ["note", "B7:B10"],
    ["note", ""],
  ]);

  const cleared = applyNodesToStep(next, [{ ...notices[0], anchor: "" } as StepContentNode, ...others]);
  expect(cleared).not.toHaveProperty("task_anchor");
  expect(cleared).not.toHaveProperty("notices");
});

test("nhiều cờ Red Flag: vị trí theo luồng, sinh guide, đọc lại đúng chỗ và gỡ sạch khi xóa", () => {
  const script = clone(b22) as unknown as Script;
  const step = script.steps[0];
  if (!step) throw new Error("thiếu bước");
  delete step.guide;
  const sheet = script.exercise.sheet;
  const base = resolveStepNodes(step, [sheet]);
  const flag = (extra: Partial<CheckpointNode>): CheckpointNode => {
    const node = createDefaultNode("checkpoint", base, step, [sheet]);
    if (node.kind !== "checkpoint") throw new Error("sai loại khối");
    return { ...node, ...extra };
  };
  const existingId = existingCheckId(step, step.checks[0] as Check, 0);
  const range = base.find((n) => n.kind === "range" && n.role === "target");
  const fn = base.find((n) => n.kind === "function");
  if (!range || !fn) throw new Error("thiếu khối vùng / chức năng");
  const others = base.filter((n) => n !== range && n !== fn);
  // Luồng: [vùng] → cờ 1 (công thức) → [chức năng] → cờ 2 (giá trị) → thông báo...
  const scope = { sheet, range: "F9" };
  const first = flag({
    id: "checkpoint_1",
    range: "F9",
    criteria: [newCriterion("is_formula", scope), newCriterion("merged", scope, { range: "" })],
    existing: [existingId],
  });
  const second = flag({
    id: "checkpoint_2",
    range: "F9",
    criteria: [newCriterion("value_equals", scope)],
    passMessage: "Xong bước.",
  });
  const nodes = [range, first, fn, second, ...others];

  const next = applyNodesToStep(step, nodes);
  expect(next.guide?.map((g) => g.action)).toEqual(["select_cells", "click"]);
  expect(next.checkpoints).toEqual([
    {
      after: 1,
      // Tiêu chí còn lỗi (gộp ô chưa có vùng) không được lưu
      checks: [existingId, `${checkpointPrefix(step, 0)}1`],
      pass_message: "Kết quả đã đúng. Bước này hoàn thành.",
    },
    { after: 2, checks: [`${checkpointPrefix(step, 1)}1`], pass_message: "Xong bước." },
  ]);
  script.steps[0] = next;
  expect(validateScript(script)).toEqual([]);

  // Đọc lại: hai cờ đứng đúng chỗ trong luồng
  const back = resolveStepNodes(next, [sheet]);
  const order = back.map((n) => n.kind).filter((k) => k !== "notice");
  expect(order.slice(0, 4)).toEqual(["range", "checkpoint", "function", "checkpoint"]);
  expect(back.find((n) => n.kind === "checkpoint")).toMatchObject({
    criteria: [{ type: "is_formula", sheet, range: "F9" }],
    existing: [existingId],
  });

  // Lưu lại không nhân đôi điều kiện; bỏ hết cờ thì gỡ điều kiện do cờ tạo ra
  expect(applyNodesToStep(next, back).checks).toHaveLength(next.checks.length);
  const removed = applyNodesToStep(
    next,
    back.filter((n) => n.kind !== "checkpoint"),
  );
  expect(removed).not.toHaveProperty("checkpoints");
  expect(removed.checks.some((c) => isGeneratedCheck(next, c))).toBe(false);
  expect(removed.checks).toHaveLength(step.checks.length);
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

test("khối chưa hoàn chỉnh được chỉ rõ chỗ thiếu; lỗi lược đồ gắn đúng bước", () => {
  const flag = {
    id: "checkpoint_1",
    kind: "checkpoint",
    sheet: "S",
    range: "A1",
    criteria: [newCriterion("merged", { sheet: "S", range: "" })],
    existing: [],
    passMessage: "",
    failMessage: "",
  } as CheckpointNode;
  expect(nodeProblems(flag)).toEqual([
    { field: "criteria", message: "Chưa có tiêu chí hợp lệ nào." },
    { field: "criteria", message: "1 tiêu chí còn lỗi (nhãn “Cần sửa”)." },
    { field: "passMessage", message: "Thiếu câu báo khi PASS." },
  ]);
  expect(
    nodeProblems({
      id: "range_1",
      kind: "range",
      sheet: "S",
      range: "E7:",
      role: "target",
      label: "",
      instruction: "",
    }),
  ).toHaveLength(1);
  expect(
    nodeProblems({
      ...flag,
      criteria: [newCriterion("is_formula", { sheet: "S", range: "A1" })],
      passMessage: "Đạt",
    }),
  ).toEqual([]);
  expect(stepIndexOf("/steps/3/checks/0")).toBe(3);
  expect(stepIndexOf("/exercise/sheet")).toBeUndefined();
});

test("không có khối Yêu cầu bước: yêu cầu lấy từ thông báo, rồi tên bước; gợi ý cấp 3 theo vùng mới", () => {
  const script = clone(b22) as unknown as Script;
  const step = script.steps[0];
  if (!step) throw new Error("thiếu bước");
  const sheet = script.exercise.sheet;
  const nodes = resolveStepNodes(step, [sheet]).filter((n) => n.kind !== "notice");
  expect(applyNodesToStep({ ...step, task: "" }, nodes).task).toBe(step.title);
  const note = { ...createDefaultNode("notice", nodes, step, [sheet]), role: "note", message: "Đọc kỹ đề." };
  expect(applyNodesToStep({ ...step, task: "" }, [note as StepContentNode, ...nodes]).task).toBe(
    "Đọc kỹ đề.",
  );

  // Đổi vùng ở khối Chọn vùng sang chỗ khác: gợi ý cấp 3 khoanh theo vùng mới, kịch bản vẫn hợp lệ
  const moved = nodes.map((n) => (n.kind === "range" && n.role === "target" ? { ...n, range: "H20" } : n));
  const next = applyNodesToStep(step, moved);
  expect(next.hints[2].highlight.some((mark) => mark.cells?.range === "H20")).toBe(true);
  script.steps[0] = next;
  expect(validateScript(script)).toEqual([]);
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

test("tự sửa gợi ý cấp 3 khoanh vùng cũ khi mở trang, bước đúng thì giữ nguyên", () => {
  const script = clone(b22) as unknown as Script;
  const step = script.steps[0];
  if (!step) throw new Error("thiếu bước");
  expect(repairStep(step, script.exercise.sheet)).toBe(step);
  // Vùng mục tiêu đã đổi sang B16:B17 trên trang khác nhưng gợi ý cấp 3 vẫn khoanh F9
  const stale: Step = {
    ...step,
    targets: { cells: [{ sheet: "Bài 02", range: "B16:B17", role: "target" }] },
  };
  script.steps[0] = stale;
  expect(validateScript(script).some((i) => i.path.includes("/hints/2/highlight"))).toBe(true);
  script.steps[0] = repairStep(stale, script.exercise.sheet);
  expect(script.steps[0].hints[2].highlight).toEqual([
    { cells: { sheet: "Bài 02", range: "B16:B17", role: "target" } },
  ]);
  expect(validateScript(script).filter((i) => i.path.includes("/hints/2"))).toEqual([]);
});

test("khối Chọn trang tính lưu thành thao tác select_sheet ở đầu chuỗi và đọc lại được", () => {
  const script = clone(b22) as unknown as Script;
  const step = script.steps[0];
  if (!step) throw new Error("thiếu bước");
  delete step.guide;
  const sheet = script.exercise.sheet;
  const base = resolveStepNodes(step, [sheet]);
  const open = createDefaultNode("sheet", base, step, [sheet]);
  expect(open).toMatchObject({ kind: "sheet", sheet });
  const flow = base.filter((n) => n.kind !== "notice");
  const next = applyNodesToStep(step, [...base.filter((n) => n.kind === "notice"), open, ...flow]);
  expect(next.guide?.[0]).toEqual({
    action: "select_sheet",
    sheet,
    text: `Bấm vào trang tính ${sheet} ở đáy cửa sổ Excel.`,
  });
  expect(next.guide?.map((g) => g.action)).toEqual(["select_sheet", "select_cells", "click"]);
  script.steps[0] = next;
  expect(validateScript(script)).toEqual([]);
  expect(resolveStepNodes(next, [sheet]).map((n) => n.kind)).toContain("sheet");
  expect(nodeProblems({ ...open, sheet: "" } as StepContentNode)).toEqual([
    { field: "sheet", message: "Chưa chọn trang tính cần mở." },
  ]);
});

test("bước nhiều thao tác giữ đủ chuỗi dẫn, vượt giới hạn lược đồ thì báo lỗi thay vì cắt bớt", () => {
  const script = clone(b22) as unknown as Script;
  const step = script.steps[0];
  if (!step) throw new Error("thiếu bước");
  const sheet = script.exercise.sheet;
  const base = resolveStepNodes(step, [sheet]);
  const flow = base.filter((n) => n.kind === "range" || n.kind === "function");
  const repeat = (times: number) =>
    Array.from({ length: times }, (_, round) =>
      flow.map((n) => ({ ...n, id: `${n.id}_${String(round)}` })),
    ).flat();
  // Có khối Chọn trang tính thì chuỗi dẫn luôn sinh lại từ luồng trên sơ đồ
  const notices = [
    ...base.filter((n) => n.kind === "notice"),
    createDefaultNode("sheet", base, step, [sheet]),
  ];
  const guideLength = (rounds: number) =>
    applyNodesToStep(step, [...notices, ...repeat(rounds)]).guide?.length ?? 0;
  const actionsPerRound = guideLength(1) - 1;
  expect(actionsPerRound).toBeGreaterThan(0);

  const rounds = Math.floor(15 / actionsPerRound);
  const long = applyNodesToStep(step, [...notices, ...repeat(rounds)]);
  expect(long.guide).toHaveLength(1 + rounds * actionsPerRound);
  expect(long.guide?.length).toBeGreaterThan(8);
  script.steps[0] = long;
  // (Các lỗi khác của luồng lặp — thiếu Red Flag giữa hai lần chọn vùng — không thuộc phạm vi test này)
  expect(validateScript(script).some((issue) => issue.path === "/steps/0/guide")).toBe(false);

  const tooLong = applyNodesToStep(step, [...notices, ...repeat(Math.ceil(21 / actionsPerRound))]);
  expect(tooLong.guide?.length).toBeGreaterThan(20);
  script.steps[0] = tooLong;
  expect(validateScript(script).some((issue) => issue.path === "/steps/0/guide")).toBe(true);
  expect(fixHint("/steps/0/guide")).toContain("tách bớt sang một bước mới");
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
