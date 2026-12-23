/** Tài liệu soạn trên Web (bước 1.6): khối ↔ node, thao tác trên bước/nhóm, lỗi gắn khối, không dùng localStorage. */
import b22Doc from "@schemas/authoring/v1/examples/b22-chuyen-nguoc.json";
import twoSheets from "@schemas/authoring/v1/examples/hai-trang-tinh.json";
import { clearLegacyEditorStorage } from "@/lib/legacyEditorStorage";

import {
  type AuthoringDoc,
  type AuthoringIssue,
  blocksOfNodes,
  duplicateStep,
  errorCountByStep,
  flatSteps,
  groupLabel,
  insertStep,
  issueStepIndex,
  moveGroup,
  moveStep,
  moveStepToGroup,
  newGroupOptions,
  nodesOfStep,
  removeStep,
  renameStep,
  scriptView,
  setStepNodes,
  stepChecks,
  stepGroups,
} from "./authoring";
import { stepProblems } from "./saveReadiness";
import type { RangeNode } from "./stepContentNodes";

const doc = (value: unknown): AuthoringDoc => structuredClone(value) as AuthoringDoc;
const B22 = () => doc(b22Doc);
const TWO = () => doc(twoSheets);
const BLOCK_ID = /^b[a-z0-9]{6}$/;

test("khối của tài liệu soạn đổi thành node rồi đổi lại không mất gì", () => {
  for (const source of [B22(), TWO()]) {
    for (const { step } of flatSteps(source)) {
      expect(blocksOfNodes(nodesOfStep(step))).toEqual(step.blocks);
    }
  }
  const first = flatSteps(B22())[0]?.step;
  const kinds = nodesOfStep(first ?? { id: "", blocks: [] }).map((node) => node.kind);
  expect(kinds).toEqual(["notice", "range", "range", "function", "verify"]);
});

test("sửa một node chỉ đổi đúng khối đó, khối chỉ đọc giữ nguyên vị trí", () => {
  const source = B22();
  const nodes = nodesOfStep(flatSteps(source)[0]?.step ?? { id: "", blocks: [] });
  const range = nodes[1] as RangeNode;
  const next = setStepNodes(
    source,
    0,
    nodes.map((n) => (n === range ? { ...range, range: "F10" } : n)),
  );
  const blocks = flatSteps(next)[0]?.step.blocks ?? [];
  expect(blocks[1]).toMatchObject({ id: range.id, range: "F10" });
  expect(blocks[4]).toEqual(flatSteps(source)[0]?.step.blocks[4]);
});

test("thêm bước: mã bước, mã khối đúng mẫu; vào đúng nhóm hoặc mở nhóm mới", () => {
  const source = TWO();
  const into = insertStep(source, {
    title: "Tô nền",
    task: "Tô nền dòng tiêu đề.",
    sheet: "Ban_hang",
    range: "B2:F2",
    groupIndex: 0,
    beforeIndex: 0,
  });
  expect(flatSteps(into.doc).map(({ step }) => step.id)).toEqual(["step_3", "gop_tieu_de", "nhap_chi_nhanh"]);
  const created = flatSteps(into.doc)[0]?.step;
  expect(created?.blocks.map((b) => b.kind)).toEqual(["task", "range"]);
  for (const block of created?.blocks ?? []) expect(block.id).toMatch(BLOCK_ID);

  const fresh = insertStep(source, {
    title: "In",
    task: "In bảng.",
    sheet: "Bao_cao",
    range: "A1",
    groupIndex: -1,
  });
  expect(fresh.doc.groups.map((g) => g.sheet)).toEqual(["Ban_hang", "Danh_muc", "Bao_cao"]);
});

test("quay lại trang đã làm: mở lượt mới ở cuối, bước đổi trang vào lượt cuối của trang đó", () => {
  const source = TWO();
  const options = newGroupOptions(stepGroups(source), ["Ban_hang", "Danh_muc", "Bao_cao"]);
  expect(options.map(({ label }) => label)).toEqual([
    "Ban_hang (lượt 2) · quay lại, ở cuối bài",
    "Bao_cao · nhóm mới",
  ]);
  const { doc } = insertStep(source, {
    title: "Tính nốt",
    task: "Tính nốt.",
    sheet: "Ban_hang",
    range: "C1",
    groupIndex: -1,
  });
  expect(stepGroups(doc).map(groupLabel)).toEqual(["Ban_hang", "Danh_muc", "Ban_hang (lượt 2)"]);
  expect(new Set(doc.groups.map(({ id }) => id)).size).toBe(3);
});

test("xóa bước gỡ khỏi tiêu chí hoàn thành và bỏ nhóm rỗng; đổi thứ tự bước, nhóm, tên", () => {
  const source = TWO();
  const removed = removeStep(source, 0);
  expect(removed.groups.map((g) => g.sheet)).toEqual(["Danh_muc"]);
  expect(removed.completion).toEqual({ message: "Bạn đã hoàn thành bài.", criteria: [] });

  const two = insertStep(source, {
    title: "B2",
    task: "Làm.",
    sheet: "Ban_hang",
    range: "A1",
    groupIndex: 0,
  }).doc;
  expect(flatSteps(moveStep(two, 1, -1)).map(({ step }) => step.id)).toEqual([
    "step_3",
    "gop_tieu_de",
    "nhap_chi_nhanh",
  ]);
  expect(moveStep(two, 1, 1)).toBe(two); // không kéo sang nhóm khác
  expect(moveGroup(source, 1, 0).groups.map((g) => g.sheet)).toEqual(["Danh_muc", "Ban_hang"]);
  expect(flatSteps(renameStep(source, 1, "Nhập chi nhánh")).at(1)?.step.title).toBe("Nhập chi nhánh");
});

test("đổi trang tính của vùng mục tiêu thì bước sang nhóm của trang đó (bản có sheet_groups)", () => {
  const source = TWO();
  const nodes = nodesOfStep(flatSteps(source)[0]?.step ?? { id: "", blocks: [] });
  const moved = setStepNodes(
    source,
    0,
    nodes.map((n) => (n.kind === "range" ? { ...n, sheet: "Danh_muc" } : n)),
  );
  expect(stepGroups(moved)).toEqual([{ sheet: "Danh_muc", start: 0, end: 2 }]);
  expect(flatSteps(moved).map(({ step }) => step.id)).toEqual(["nhap_chi_nhanh", "gop_tieu_de"]);
  // Bản cũ không ghi sheet_groups: giữ nguyên nhóm
  const old = B22();
  const oldNodes = nodesOfStep(flatSteps(old)[0]?.step ?? { id: "", blocks: [] });
  const kept = setStepNodes(
    old,
    0,
    oldNodes.map((n) => (n.kind === "range" ? { ...n, sheet: "Bài 02" } : n)),
  );
  expect(kept.groups).toHaveLength(1);
});

test("phần kịch bản để vẽ sơ đồ: tên bước, vùng, nhóm và điều kiện có mã cho Red Flag", () => {
  const view = scriptView(TWO(), "thu-hai-trang");
  expect(view.steps.map((s) => s.title)).toEqual(["Gộp ô tiêu đề", "Nhập tên chi nhánh"]);
  expect(view.sheet_groups).toEqual([
    { sheet: "Ban_hang", step_ids: ["gop_tieu_de"] },
    { sheet: "Danh_muc", step_ids: ["nhap_chi_nhanh"] },
  ]);
  expect(view.steps[0]?.targets.cells[0]).toMatchObject({ sheet: "Ban_hang", range: "B2:F2" });
  expect(stepChecks(flatSteps(TWO())[0]?.step ?? { id: "", blocks: [] }).map((c) => c.id)).toEqual([
    "b000004_1",
  ]);
});

test("lỗi của Backend gắn về đúng bước, khối và ô; ô trống phát hiện trên Web không bị báo trùng", () => {
  const source = TWO();
  const issues: AuthoringIssue[] = [
    {
      level: "error",
      code: "field_missing",
      path: "/groups/1/steps/0/blocks/3/range",
      message: "Chưa nhập vùng ô.",
      block_id: "b000008",
    },
    {
      level: "warning",
      code: "hint_default_text",
      path: "/groups/0/steps/0/hints/1",
      message: "Gợi ý trống.",
    },
    { level: "error", code: "no_steps", path: "/groups", message: "Chưa có bước." },
  ];
  expect(issueStepIndex(source, issues[0]?.path ?? "")).toBe(1);
  expect(issueStepIndex(source, "/groups")).toBeUndefined();
  expect(errorCountByStep(source, issues)).toEqual(new Map([[1, 1]]));

  const step = flatSteps(source)[1]?.step ?? { id: "", blocks: [] };
  const nodes = nodesOfStep(step).map((n) =>
    n.id === "b000008" && n.kind === "range" ? { ...n, range: "" } : n,
  );
  const problems = stepProblems(nodes, issues.slice(0, 1));
  expect(problems).toHaveLength(1);
  expect(problems[0]).toMatchObject({ nodeId: "b000008", field: "range", blocking: true });
});

test("trình soạn không đọc, ghi localStorage; khóa của trình soạn cũ được dọn một lần", () => {
  const sources = import.meta.glob(["./**/*.{ts,tsx}", "!./**/*.test.*"], {
    query: "?raw",
    import: "default",
    eager: true,
  });
  const offenders = Object.entries(sources)
    .filter(([, code]) => code.includes("localStorage"))
    .map(([file]) => file);
  expect(offenders).toEqual([]);
  // Bước 2.5: không còn đường suy ngược kịch bản v1 → sơ đồ trên Web (Backend chuyển ngược khi cần)
  const derived = Object.entries(sources)
    .filter(([, code]) =>
      /resolveStepNodes|applyNodesToStep|repairStep|isFlowGuide|sheetStepGroups/.test(code),
    )
    .map(([file]) => file);
  expect(derived).toEqual([]);

  localStorage.setItem("tutor-step-nodes-v2:draft:x", "{}");
  localStorage.setItem("tutor-step-nodes-v2:v:y", "{}");
  localStorage.setItem("tutor-refresh-token", "giữ nguyên");
  expect(clearLegacyEditorStorage()).toBe(2);
  expect(localStorage.getItem("tutor-refresh-token")).toBe("giữ nguyên");
  expect(clearLegacyEditorStorage()).toBe(0);
});

test("nhân bản bước: Red Flag của bản sao trỏ tới điều kiện của chính bản sao, không trùng mã cũ", () => {
  const source = B22();
  const step = flatSteps(source)[0]?.step;
  if (!step) throw new Error("thiếu bước");
  // Thêm Red Flag dùng điều kiện có mã của khối Kiểm chứng và tiêu chí tự sinh mã
  const verify = step.blocks[4] as unknown as { criteria: { id?: string }[] };
  verify.criteria[0] = { ...verify.criteria[0], id: "co_cong_thuc" };
  step.blocks.push({
    id: "bflag01",
    kind: "checkpoint",
    criteria: [{ type: "is_formula", range: "F9" }],
    uses: ["co_cong_thuc"],
    pass_message: "Đạt.",
  });
  step.blocks.push({ id: "bflag02", kind: "checkpoint", uses: ["bflag01_1"], pass_message: "Đạt." });
  const { doc: copied, stepId } = duplicateStep(source, 0);
  const copy = flatSteps(copied)[1]?.step;
  expect(stepId).toBe("s1_first_total_2");
  expect(copy?.title).toBe("Tổng tiền ngày đầu tiên (bản sao)");
  const blocks = copy?.blocks ?? [];
  const newVerify = blocks[4] as unknown as { criteria: { id?: string }[] };
  expect(newVerify.criteria[0]?.id).toBe("co_cong_thuc_2");
  const [flag1, flag2] = blocks.slice(5) as { id: string; uses?: string[] }[];
  expect(flag1?.uses).toEqual(["co_cong_thuc_2"]);
  expect(flag2?.uses).toEqual([`${flag1?.id ?? ""}_1`]);
  for (const block of blocks) expect(block.id).toMatch(BLOCK_ID);
  expect(flatSteps(source)[0]?.step.blocks).toHaveLength(7); // bản gốc không đổi
});

test("chuyển bước sang nhóm khác: vào đúng vị trí, vùng mục tiêu sang trang mới, nhóm rỗng bị bỏ", () => {
  const source = TWO();
  const moved = moveStepToGroup(source, 0, 1, 1);
  expect(moved.groups.map((g) => [g.sheet, g.steps.map((s) => s.id)])).toEqual([
    ["Danh_muc", ["gop_tieu_de", "nhap_chi_nhanh"]],
  ]);
  const range = moved.groups[0]?.steps[0]?.blocks.find((b) => b.kind === "range") as { sheet?: string };
  expect(range.sheet).toBe("Danh_muc");
  expect(moveStepToGroup(source, 0, 0)).toBe(source);
});
