import { describe, expect, test } from "vitest";

import conformance from "@schemas/authoring/v1/conformance/compile.json";

import type { AuthoringDoc, AuthoringStep } from "./authoring";
import { autoActions, autoHighlight, changeStep, isAuto, stepHint, withHint } from "./hints";

interface Case {
  name: string;
  doc: unknown;
  expect: { errors: unknown[]; values?: Record<string, unknown> };
}

/** Mỗi bước biên dịch được trong ca conformance: cấp 3, 4 mà bộ biên dịch Python sinh ra. */
const STEPS = (conformance.cases as Case[]).flatMap((item) => {
  const doc = item.doc as AuthoringDoc | undefined;
  const values = item.expect.values ?? {};
  if (!doc?.groups || item.expect.errors.length > 0) return [];
  return doc.groups
    .flatMap((group) => group.steps)
    .flatMap((step, i) => {
      const highlight = values[`/steps/${String(i)}/hints/2/highlight`];
      const actions = values[`/steps/${String(i)}/hints/3/actions`];
      return highlight && actions ? [{ name: `${item.name}/${step.id}`, step, highlight, actions }] : [];
    });
});

describe("xem trước gợi ý tự sinh khớp bộ biên dịch", () => {
  test("có đủ ca để so", () => {
    expect(STEPS.length).toBeGreaterThan(15);
  });

  test.each(STEPS)("$name", ({ step, highlight, actions }) => {
    if (isAuto(stepHint(step, 3))) expect(autoHighlight(step)).toEqual(highlight);
    else expect(stepHint(step, 3).highlight).toEqual(highlight);
    if (isAuto(stepHint(step, 4))) expect(autoActions(step)).toEqual(actions);
    else expect(stepHint(step, 4).actions).toEqual(actions);
  });
});

describe("ghi gợi ý vào bước", () => {
  const base: AuthoringStep = { id: "s1", blocks: [] };

  test("gợi ý rỗng bị bỏ khỏi tài liệu", () => {
    const step = withHint(base, 1, { text: "Nhắc" });
    expect(step.hints).toEqual({ "1": { text: "Nhắc" } });
    expect(withHint(step, 1, { text: "" })).toEqual(base);
  });

  test("tắt tự sinh cấp 4 giữ danh sách thao tác", () => {
    const step = withHint(base, 4, { auto: false, actions: ["Chọn B2.", "Bấm Bold."] });
    expect(stepHint(step, 4)).toEqual({ auto: false, actions: ["Chọn B2.", "Bấm Bold."] });
    expect(isAuto(stepHint(step, 4))).toBe(false);
  });

  test("changeStep chỉ đổi đúng bước theo thứ tự trên sơ đồ", () => {
    const doc: AuthoringDoc = {
      format: "authoring/1",
      exercise: {},
      groups: [
        { id: "g1", steps: [{ id: "a", blocks: [] }] },
        {
          id: "g2",
          steps: [
            { id: "b", blocks: [] },
            { id: "c", blocks: [] },
          ],
        },
      ],
    };
    const next = changeStep(doc, 2, (step) => ({ ...step, title: "Đổi" }));
    expect(next.groups[1]?.steps[1]?.title).toBe("Đổi");
    expect(next.groups[0]?.steps[0]?.title).toBeUndefined();
  });
});
