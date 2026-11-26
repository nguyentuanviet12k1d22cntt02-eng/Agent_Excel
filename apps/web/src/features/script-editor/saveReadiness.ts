/**
 * Vì sao sơ đồ chưa lưu được: gom lỗi lược đồ của kịch bản (chặn lưu) và các khối chưa hoàn chỉnh trên Sơ đồ
 * nội dung (không chặn lưu nhưng không được ghi vào kịch bản), gắn về đúng bước và đúng khối để giảng viên sửa.
 */
import type { Step } from "@/api/types";
import { parseRange } from "@/lib/a1";

import { criterionIssues } from "./criteriaCatalog";
import { describePath } from "./scriptPaths";
import type { ScriptIssue } from "./scriptSchema";
import {
  checkpointPrefix,
  normalizeCheckpoint,
  type StepContentNode,
  summarizeNode,
} from "./stepContentNodes";

const CONTROL_PATTERN = /^[A-Za-z][A-Za-z0-9_]{1,63}$/;

/** Chỉ số bước của một lỗi ("/steps/2/checks/0" → 2), hoặc `undefined` khi lỗi thuộc cả kịch bản. */
export function stepIndexOf(path: string): number | undefined {
  const match = /^\/steps\/(\d+)(?:\/|$)/.exec(path);
  return match?.[1] !== undefined ? Number(match[1]) : undefined;
}

/** Cách sửa một lỗi lược đồ, theo mục bị lỗi (câu ngắn, chỉ đúng chỗ trên giao diện). */
export function fixHint(path: string): string {
  const parts = path.split("/").filter(Boolean);
  const named = parts.filter((p) => !/^\d+$/.test(p));
  const last = named.at(-1) ?? "";
  const parent = named.at(-2) ?? "";
  if (named.length === 2 && last === "task") {
    return "Bước chưa có yêu cầu cho học viên: thêm khối “Hiển thị thông báo thường” và nhập yêu cầu.";
  }
  if (named.length === 2 && last === "title") return "Bước chưa có tên: đặt tên cho bước.";
  if (last === "task_anchor" || parent === "task_anchor") {
    return "Mở khối thông báo Yêu cầu bước, sửa “Vị trí thông báo” thành địa chỉ ô hợp lệ (hoặc để trống).";
  }
  if (parent === "notices" || last === "notices" || parent === "anchor") {
    return "Mở khối thông báo thường được khoanh đỏ, nhập nội dung hoặc sửa vị trí thông báo.";
  }
  if (named.includes("checkpoints")) {
    if (last === "pass_message") return "Mở khối Red Flag, nhập “Câu báo khi PASS”.";
    return "Mở khối Red Flag được khoanh đỏ, kiểm lại tiêu chí và thứ tự cờ trong luồng.";
  }
  if (named.includes("guide")) {
    return "Mở khối Vùng / Chức năng được khoanh đỏ: nhập vùng ô hợp lệ, chọn lại nút Ribbon hoặc nhập lời dẫn.";
  }
  if (named.includes("highlight")) {
    return "Gợi ý cấp 3 đang khoanh một vùng không còn thuộc bước: tải lại trang để hệ thống tự khoanh theo vùng hiện tại, hoặc sửa địa chỉ ở khối Chọn vùng.";
  }
  if (named.includes("hints")) return "Gợi ý của bước còn thiếu nội dung: nhập lời gợi ý cho cấp bị báo.";
  if (named.includes("checks")) {
    return "Điều kiện chấm của bước chưa hợp lệ: mở khối Red Flag chứa tiêu chí này và sửa tiêu chí có nhãn “Cần sửa”.";
  }
  if (named.includes("targets")) return "Mở khối Chọn vùng, nhập địa chỉ vùng ô hợp lệ (ví dụ E7:E10).";
  return "Sửa mục được nêu rồi lưu lại.";
}

/** Vị trí lỗi trong bước, bỏ phần "Bước N “…”" ở đầu (đã hiện ở tên bước). */
export function issuePlace(path: string, script: unknown): string {
  const where = describePath(path, script);
  return stepIndexOf(path) === undefined ? where : where.split(" › ").slice(1).join(" › ") || "Bước";
}

/** Số lỗi chặn lưu theo từng bước (chỉ số bước → số lỗi). */
export function issueCountByStep(issues: ScriptIssue[]): Map<number, number> {
  const counts = new Map<number, number>();
  for (const issue of issues) {
    const index = stepIndexOf(issue.path);
    if (index !== undefined) counts.set(index, (counts.get(index) ?? 0) + 1);
  }
  return counts;
}

/** Ô trong bảng cấu hình khối có thể bị thiếu / sai (để tô đỏ đúng ô). */
export type NodeField =
  "message" | "anchor" | "sheet" | "range" | "control" | "criteria" | "passMessage" | "failMessage";

export interface NodeProblem {
  field: NodeField;
  message: string;
}

/** Những gì một khối còn thiếu nên chưa được ghi vào kịch bản (rỗng là khối đã đủ). */
export function nodeProblems(node: StepContentNode): NodeProblem[] {
  if (node.kind === "notice") {
    const problems: NodeProblem[] = [];
    if (!node.message.trim()) problems.push({ field: "message", message: "Chưa nhập nội dung thông báo." });
    if (node.anchor?.trim() && !parseRange(node.anchor.trim().toUpperCase())) {
      problems.push({
        field: "anchor",
        message: "Vị trí thông báo không phải địa chỉ ô hợp lệ (ví dụ B2 hoặc B2:D4).",
      });
    }
    return problems;
  }
  if (node.kind === "sheet") {
    return node.sheet.trim() ? [] : [{ field: "sheet", message: "Chưa chọn trang tính cần mở." }];
  }
  if (node.kind === "range") {
    return parseRange(node.range.trim().toUpperCase())
      ? []
      : [{ field: "range", message: "Chưa nhập vùng ô hợp lệ (ví dụ E7:E10)." }];
  }
  if (node.kind === "function") {
    return CONTROL_PATTERN.test(node.control.trim())
      ? []
      : [{ field: "control", message: "Chưa chọn chức năng trên Ribbon." }];
  }
  const flag = normalizeCheckpoint(node);
  const invalid = flag.criteria.filter((c) => criterionIssues(c).length > 0).length;
  const valid = flag.criteria.length - invalid + flag.existing.length;
  const problems: NodeProblem[] = [];
  if (valid === 0) problems.push({ field: "criteria", message: "Chưa có tiêu chí hợp lệ nào." });
  if (invalid > 0) {
    problems.push({ field: "criteria", message: `${String(invalid)} tiêu chí còn lỗi (nhãn “Cần sửa”).` });
  }
  if (!flag.passMessage.trim()) problems.push({ field: "passMessage", message: "Thiếu câu báo khi PASS." });
  return problems;
}

/** Ô của khối ứng với một lỗi lược đồ của bước. */
export function fieldOfIssue(path: string): NodeField {
  const named = path.split("/").filter((p) => p && !/^\d+$/.test(p));
  const last = named.at(-1) ?? "";
  if (named.includes("task_anchor") || named.includes("anchor")) return "anchor";
  if (last === "pass_message") return "passMessage";
  if (last === "fail_message") return "failMessage";
  if (last === "control" || last === "tab") return "control";
  if (last === "task" || (named.includes("notices") && last === "text")) return "message";
  if (named.includes("checkpoints") || named.includes("checks")) return "criteria";
  if (last === "range" || last === "guide" || named.includes("cells")) return "range";
  return "message";
}

/** Khối trên Sơ đồ nội dung gây ra lỗi lược đồ của bước (theo đường dẫn lỗi), nếu xác định được. */
export function nodeForIssue(step: Step, stepIndex: number, nodes: StepContentNode[], path: string) {
  const rest = path.slice(`/steps/${String(stepIndex)}`.length);
  const [, field = "", position = ""] = rest.split("/");
  const at = Number(position);
  const nth = (kind: StepContentNode["kind"], filter: (n: StepContentNode) => boolean = () => true) =>
    nodes.filter((n) => n.kind === kind && filter(n))[at];
  switch (field) {
    case "task":
    case "task_anchor":
      return nodes.find((n) => n.kind === "notice" && n.role === "task");
    case "notices":
      return nth("notice", (n) => n.kind === "notice" && n.role === "note" && Boolean(n.message.trim()));
    case "checkpoints":
      return nth("checkpoint");
    case "checks": {
      const id = step.checks[at]?.id ?? "";
      const flags = nodes.filter((n) => n.kind === "checkpoint");
      return flags.find((_, index) => id.startsWith(checkpointPrefix(step, index)));
    }
    case "guide":
      return nodes.filter(
        (n) =>
          (n.kind === "sheet" && Boolean(n.sheet)) ||
          (n.kind === "range" && n.role === "target") ||
          (n.kind === "function" && Boolean(n.control)),
      )[at];
    case "targets": {
      const [, , kind = "", index = ""] = rest.split("/");
      const list = nodes.filter((n) => n.kind === (kind === "ui" ? "function" : "range"));
      return list[Number(index)];
    }
    default:
      return undefined;
  }
}

export interface StepProblem {
  /** Ô của khối bị thiếu / sai. */
  field?: NodeField;
  /** Đường dẫn lỗi lược đồ (rỗng với khối chưa hoàn chỉnh). */
  path?: string;
  /** Cách sửa. */
  fix?: string;
  /** Khối liên quan (để chọn và khoanh đỏ), nếu xác định được. */
  nodeId?: string;
  /** Tên khối hoặc vị trí trong bước. */
  where: string;
  message: string;
  /** true: lỗi chặn lưu; false: khối chưa hoàn chỉnh, sẽ không được ghi vào kịch bản. */
  blocking: boolean;
}

/** Lỗi theo từng khối và từng ô (id khối → ô → câu báo), để tô đỏ trong bảng cấu hình. */
export function fieldErrorsByNode(problems: StepProblem[]): Map<string, Partial<Record<NodeField, string>>> {
  const map = new Map<string, Partial<Record<NodeField, string>>>();
  for (const problem of problems) {
    if (!problem.nodeId || !problem.field) continue;
    const errors = map.get(problem.nodeId) ?? {};
    errors[problem.field] = errors[problem.field]
      ? `${errors[problem.field] ?? ""} ${problem.message}`
      : problem.message;
    map.set(problem.nodeId, errors);
  }
  return map;
}

/** Mọi vấn đề của một bước: lỗi lược đồ (chặn lưu) và khối chưa hoàn chỉnh. */
export function stepProblems(
  step: Step,
  stepIndex: number,
  nodes: StepContentNode[],
  issues: ScriptIssue[],
): StepProblem[] {
  const label = (node: StepContentNode) =>
    `Khối ${String(nodes.indexOf(node) + 1)} · ${summarizeNode(node).tag}`;
  const blocking = issues
    .filter((issue) => stepIndexOf(issue.path) === stepIndex)
    .map((issue): StepProblem => {
      const node = nodeForIssue(step, stepIndex, nodes, issue.path);
      const base = {
        path: issue.path,
        field: fieldOfIssue(issue.path),
        fix: fixHint(issue.path),
        message: issue.message,
        blocking: true,
      };
      const place = issue.where.split(" › ").slice(1).join(" › ");
      return node
        ? { ...base, nodeId: node.id, where: `${label(node)}${place ? ` (${place})` : ""}` }
        : { ...base, where: place || issue.where };
    });
  const incomplete = nodes.flatMap((node) =>
    nodeProblems(node).map(({ field, message }) => ({
      nodeId: node.id,
      field,
      where: label(node),
      message,
      blocking: false,
    })),
  );
  return [...blocking, ...incomplete];
}

/** Báo cáo tự kiểm (tầng 3) Backend lưu kèm mỗi bản: chạy các điều kiện trên file đề và file đáp án. */
export interface SelfCheckLines {
  errors?: string[];
  warnings?: string[];
}

const REPORT_CHECK = /^bước (\S+), điều kiện (\d+) \([^)]*\): (.*)$/;
const REPORT_FLAG = /^bước (\S+): cờ Red Flag (\d+) (.*)$/;
const REPORT_STEP = /^bước (\S+): (.*)$/;

/**
 * Đổi các dòng lỗi của báo cáo tự kiểm thành lỗi có đường dẫn trong kịch bản, để khoanh đúng bước và khối
 * (điều kiện → khối Red Flag chứa nó, cờ → khối Red Flag). Dòng không gắn được bước thì để ở "/".
 */
export function reportIssues(lines: string[], script: { steps: { id: string }[] }): ScriptIssue[] {
  const indexOf = (id: string) => script.steps.findIndex((step) => step.id === id);
  return lines.map((line) => {
    const check = REPORT_CHECK.exec(line);
    const flag = REPORT_FLAG.exec(line);
    const step = REPORT_STEP.exec(line);
    let path = "/";
    let message = line;
    if (check?.[1] && indexOf(check[1]) >= 0) {
      path = `/steps/${String(indexOf(check[1]))}/checks/${check[2] ?? "0"}`;
      message = `Tự kiểm: ${check[3] ?? line}`;
    } else if (flag?.[1] && indexOf(flag[1]) >= 0) {
      path = `/steps/${String(indexOf(flag[1]))}/checkpoints/${String(Number(flag[2] ?? "1") - 1)}`;
      message = `Tự kiểm: cờ ${flag[3] ?? ""}`.trim();
    } else if (step?.[1] && indexOf(step[1]) >= 0) {
      path = `/steps/${String(indexOf(step[1]))}`;
      message = `Tự kiểm: ${step[2] ?? line}`;
    }
    return { path, where: path, message };
  });
}
