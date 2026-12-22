/**
 * Lỗi máy chủ trả về là của bản đã lưu gần nhất. Trong lúc chờ lưu bản mới, lỗi ở ô vừa sửa không còn đúng: ẩn
 * ngay thay vì để dấu đỏ thêm vài giây. Ô vẫn còn thiếu thì trình soạn tự phát hiện (`nodeProblems`).
 */
import type { AuthoringDoc, AuthoringIssue } from "./authoring";

function at(root: unknown, path: string): unknown {
  let value = root;
  for (const part of path.split("/").filter(Boolean)) {
    if (typeof value !== "object" || value === null) return undefined;
    value = (value as Record<string, unknown>)[part];
  }
  return value;
}

function blockById(doc: AuthoringDoc, id: string): unknown {
  for (const group of doc.groups) {
    for (const step of group.steps) {
      const found = step.blocks.find((block) => block.id === id);
      if (found) return found;
    }
  }
  return undefined;
}

export function freshIssues(
  doc: AuthoringDoc,
  checked: AuthoringDoc | null,
  issues: AuthoringIssue[],
): AuthoringIssue[] {
  if (checked === null || checked === doc) return issues;
  return issues.filter((issue) => {
    if (!issue.block_id) return true;
    // Khối tìm theo mã: thêm, xóa, đổi chỗ khối khác không làm lệch vị trí lỗi
    const block = blockById(doc, issue.block_id);
    if (block === undefined) return false;
    const inside = /\/blocks\/\d+(.*)$/.exec(issue.path)?.[1] ?? "";
    const before = at(blockById(checked, issue.block_id), inside);
    return JSON.stringify(at(block, inside)) === JSON.stringify(before);
  });
}
