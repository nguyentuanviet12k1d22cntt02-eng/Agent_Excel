import { expect, test } from "vitest";

import type { AuthoringDoc, AuthoringIssue } from "./authoring";
import { freshIssues } from "./freshIssues";

function docWith(range: string, extra = false): AuthoringDoc {
  const blocks = [
    ...(extra ? [{ id: "new", kind: "task", text: "Mới" }] : []),
    { id: "a", kind: "range", range, role: "target" },
    { id: "b", kind: "range", range: "", role: "target" },
  ];
  return {
    exercise: { title: "Bài", sheet: "Sheet1" },
    groups: [{ id: "g", steps: [{ id: "s", title: "Bước", blocks }] }],
  } as unknown as AuthoringDoc;
}

const issue = (block: string, index: number) =>
  ({
    level: "error",
    code: "range_invalid",
    path: `/groups/0/steps/0/blocks/${String(index)}/range`,
    message: "Chưa nhập vùng ô.",
    block_id: block,
  }) as AuthoringIssue;

test("sửa ô nào thì lỗi cũ của ô đó ẩn ngay, lỗi ô khác giữ nguyên dù vị trí khối đổi", () => {
  const issues = [issue("a", 0), issue("b", 1)];
  const checked = docWith("");
  expect(freshIssues(docWith("B2", true), checked, issues)).toEqual([issues[1]]);
  expect(freshIssues(checked, checked, issues)).toBe(issues);
});
