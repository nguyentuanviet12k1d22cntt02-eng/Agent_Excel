import { describe, expect, it } from "vitest";

import { flatSteps, insertStep, type AuthoringDoc } from "./authoring";
import { printStep } from "./printStep";

const DOC: AuthoringDoc = {
  format: "authoring/1",
  exercise: { title: "In ấn", sheet: "Bài 1" },
  groups: [{ id: "g1", sheet: "Bài 1", steps: [] }],
};

function added(options: Parameters<typeof printStep>[0]) {
  const result = insertStep(DOC, { sheet: "Bài 1", groupIndex: 0, range: "", ...printStep(options) });
  const step = flatSteps(result.doc)[0]?.step;
  if (!step) throw new Error("chưa thêm được bước");
  return step;
}

describe("printStep", () => {
  it("dựng bước in có khoảng trang, số bản, phản hồi khi in sai", () => {
    const step = added({ fromPage: 1, toPage: 2, copies: 3 });
    expect(step.title).toBe("In trang 1 đến 2 ra PDF");
    expect(step.blocks.map((b) => b.kind)).toEqual([
      "task",
      "dialog",
      "dialog",
      "dialog",
      "dialog",
      "verify",
    ]);
    expect(new Set(step.blocks.map((b) => b.id)).size).toBe(step.blocks.length);
    expect(step.blocks.at(-1)).toMatchObject({
      criteria: [{ type: "printed_to_pdf", from_page: 1, to_page: 2, copies: 3 }],
    });
    expect(step.feedback).toHaveLength(2);
  });

  it("không ghi khoảng trang, số bản khi đề không yêu cầu", () => {
    const step = added({});
    expect(step.blocks.map((b) => b.kind)).toEqual(["task", "dialog", "verify"]);
    expect(step.blocks.at(-1)).toMatchObject({ criteria: [{ type: "printed_to_pdf" }] });
    expect(step.feedback).toEqual([]);
  });
});
