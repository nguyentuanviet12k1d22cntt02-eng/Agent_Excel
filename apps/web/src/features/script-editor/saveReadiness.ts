/**
 * Vì sao chưa lưu thành phiên bản được: lỗi và cảnh báo Backend trả về khi lưu dở (gắn khối, ô bằng `block_id`
 * và `path` trong tài liệu soạn), cộng các ô còn trống phát hiện ngay trên Web trong lúc chờ lần lưu kế tiếp.
 */
import { parseRange } from "@/lib/a1";

import { type AuthoringIssue, fixHint } from "./authoring";
import { criterionIssues } from "./criteriaCatalog";
import { dialogInstruction, findDialog } from "./dialogCatalog";
import { formulaText } from "./formulaText";
import { linesProblem } from "./lines";
import { normalizeCheckpoint, type StepContentNode, summarizeNode } from "./stepContentNodes";

const CONTROL_PATTERN = /^[A-Za-z][A-Za-z0-9_]{1,63}$/;

/** Ô trong bảng cấu hình khối có thể bị thiếu / sai (để tô đỏ đúng ô). */
export type NodeField =
  | "lines"
  | "sizes"
  | "message"
  | "anchor"
  | "sheet"
  | "range"
  | "control"
  | "criteria"
  | "passMessage"
  | "failMessage"
  | "answer";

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
    if (node.sheet.trim()) return [];
    const message = node.add ? "Chưa nhập tên trang tính cần thêm." : "Chưa chọn trang tính cần mở.";
    return [{ field: "sheet", message }];
  }
  if (node.kind === "range") {
    return parseRange(node.range.trim().toUpperCase())
      ? []
      : [{ field: "range", message: "Chưa nhập vùng ô hợp lệ (ví dụ E7:E10)." }];
  }
  if (node.kind === "lines") {
    const problem = linesProblem(node.lines, node.axis);
    return problem ? [{ field: "lines", message: problem }] : [];
  }
  if (node.kind === "formula") {
    if (!parseRange(node.range.trim().toUpperCase())) {
      return [{ field: "range", message: "Chưa nhập ô nhận công thức (ví dụ F9)." }];
    }
    if (!node.fn.trim() && !node.raw.trim()) return [{ field: "control", message: "Chưa chọn hàm." }];
    if (formulaText(node.fn, node.args, node.raw) === null) {
      return [{ field: "criteria", message: "Còn tham số vùng chưa nhập." }];
    }
    return [];
  }
  if (node.kind === "dialog") {
    if (!findDialog(node.dialog)) return [{ field: "control", message: "Chưa chọn hộp thoại." }];
    if (!node.tab && !node.control) {
      return [{ field: "control", message: "Chọn tab hoặc điều khiển trong hộp thoại." }];
    }
    return dialogInstruction(node.dialog, node.tab || undefined, node.control || undefined) === null
      ? [{ field: "control", message: "Điều khiển không nằm ở tab đã chọn." }]
      : [];
  }
  if (node.kind === "fill") {
    const problems: NodeProblem[] = [];
    if (!parseRange(node.from.trim().toUpperCase()))
      problems.push({ field: "anchor", message: "Chưa nhập ô nguồn." });
    if (!parseRange(node.range.trim().toUpperCase()))
      problems.push({ field: "range", message: "Chưa nhập vùng đích." });
    return problems;
  }
  if (node.kind === "operation") {
    const problem = linesProblem(node.lines, node.axis);
    if (problem) return [{ field: "lines", message: problem }];
    if (node.action === "insert" && node.lines.length !== 1) {
      return [{ field: "lines", message: "Chèn: chỉ ghi một cột/dòng (chèn vào trước cột/dòng đó)." }];
    }
    const missing = node.lines.filter((line) => !((node.sizes[line] ?? 0) > 0));
    if (node.action === "resize" && missing.length > 0) {
      return [{ field: "sizes", message: `Chưa có kích thước mong đợi của ${missing.join(", ")}.` }];
    }
    return [];
  }
  if (node.kind === "locked") return [];
  if (node.kind === "confirm") {
    return node.confirmText.trim()
      ? []
      : [{ field: "message", message: "Chưa nhập câu nhắc cạnh nút Đã xong." }];
  }
  if (node.kind === "question") {
    const missing: [boolean, NodeField, string][] = [
      [!node.prompt.trim(), "message", "Chưa nhập câu hỏi."],
      [!node.answer.trim(), "answer", "Chưa nhập câu trả lời đúng."],
      [!node.correctMessage.trim(), "passMessage", "Chưa nhập lời khen khi đúng."],
      [!node.wrongMessage.trim(), "failMessage", "Chưa nhập lời giải thích khi sai."],
    ];
    return missing.filter(([bad]) => bad).map(([, field, message]) => ({ field, message }));
  }
  if (node.kind === "verify") {
    const invalid = node.criteria.filter((c) => criterionIssues(c).length > 0).length;
    if (node.criteria.length === 0) return [{ field: "criteria", message: "Chưa có điều kiện nào." }];
    return invalid > 0
      ? [{ field: "criteria", message: `${String(invalid)} điều kiện còn lỗi (nhãn “Cần sửa”).` }]
      : [];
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

export interface StepProblem {
  /** Ô của khối bị thiếu / sai. */
  field?: NodeField;
  /** Vị trí lỗi trong tài liệu soạn (rỗng với khối chưa hoàn chỉnh phát hiện ngay trên Web). */
  path?: string;
  /** Cách sửa. */
  fix?: string;
  /** Khối liên quan (để chọn và khoanh đỏ), nếu xác định được. */
  nodeId?: string;
  /** Tên khối hoặc vị trí trong bước. */
  where: string;
  message: string;
  /** true: lỗi chặn lưu thành phiên bản; false: cảnh báo hoặc khối đang nhập dở. */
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

/** Ô của khối ứng với vị trí lỗi trong tài liệu soạn (".../blocks/3/pass_message" → passMessage). */
export function fieldOfPath(path: string): NodeField {
  const named = path.split("/").filter((p) => p && !/^\d+$/.test(p));
  const last = named.at(-1) ?? "";
  if (named.includes("anchor")) return "anchor";
  if (last === "pass_message" || last === "correct_message") return "passMessage";
  if (last === "wrong_message") return "failMessage";
  if (last === "answer") return "answer";
  if (last === "fail_message") return "failMessage";
  if (last === "control" || last === "tab" || last === "dialog") return "control";
  if (last === "lines" || last === "axis" || last === "action") return "lines";
  if (named.includes("sizes")) return "sizes";
  if (last === "sheet") return "sheet";
  if (last === "range" || last === "blocks") return "range";
  if (named.includes("criteria") || named.includes("uses") || named.includes("checks")) return "criteria";
  return "message";
}

/** Mọi vấn đề của một bước: lỗi, cảnh báo của Backend (đã lọc theo bước) và ô còn trống trên Web. */
export function stepProblems(nodes: StepContentNode[], issues: AuthoringIssue[]): StepProblem[] {
  const label = (node: StepContentNode) =>
    `Khối ${String(nodes.indexOf(node) + 1)} · ${summarizeNode(node).tag}`;
  const fromServer = issues.map((issue): StepProblem => {
    const node = issue.block_id ? nodes.find((n) => n.id === issue.block_id) : undefined;
    const base = {
      path: issue.path,
      field: fieldOfPath(issue.path),
      fix: fixHint(issue),
      message: issue.message,
      blocking: issue.level === "error",
    };
    return node ? { ...base, nodeId: node.id, where: label(node) } : { ...base, where: "Bước" };
  });
  const covered = new Set(fromServer.map((p) => `${p.nodeId ?? ""}:${p.field ?? ""}`));
  const local = nodes.flatMap((node) =>
    nodeProblems(node)
      .filter(({ field }) => !covered.has(`${node.id}:${field}`))
      .map(({ field, message }) => ({
        nodeId: node.id,
        field,
        where: label(node),
        message,
        blocking: false,
      })),
  );
  return [...fromServer, ...local];
}
