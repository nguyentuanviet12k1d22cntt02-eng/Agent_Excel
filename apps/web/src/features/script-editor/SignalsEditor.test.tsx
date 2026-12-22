/** Tín hiệu của bước (GĐ3 bước 3.4): dừng bao lâu, cấp tự đưa tối đa, mã báo ngay. */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import conformance from "@schemas/authoring/v1/conformance/compile.json";

import type { AuthoringDoc, AuthoringStep } from "./authoring";
import { feedbackCodes, type StepSignals, stepSignals, withSignals } from "./feedback";
import { SignalsEditor } from "./SignalsEditor";

interface Case {
  name: string;
  doc: unknown;
  expect: { errors: [string, string][] };
}

const STEP: AuthoringStep = {
  id: "s1",
  blocks: [
    { id: "b000001", kind: "task", text: "Tính tổng." },
    { id: "b000002", kind: "range", range: "F9" },
    { id: "b000003", kind: "verify", criteria: [{ type: "is_formula", range: "F9" }] },
  ],
};
const DOC: AuthoringDoc = {
  format: "authoring/1",
  exercise: { sheet: "S" },
  groups: [{ id: "g1", sheet: "S", steps: [STEP] }],
};

let latest: StepSignals = {};

function Harness({ initial = {} }: { initial?: StepSignals }) {
  const [signals, setSignals] = useState(initial);
  return (
    <SignalsEditor
      stepIndex={0}
      signals={signals}
      codes={feedbackCodes(DOC, STEP)}
      readOnly={false}
      onChange={(next) => {
        latest = next;
        setSignals(next);
      }}
    />
  );
}

beforeEach(() => {
  latest = {};
});

describe("tín hiệu của bước", () => {
  test("nhập thời gian dừng, chọn cấp tối đa và mã báo ngay", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.type(screen.getByLabelText("Dừng bao lâu thì gợi ý (giây)"), "30");
    await user.selectOptions(screen.getByLabelText("Cấp gợi ý cao nhất gia sư tự đưa"), "2");
    await user.click(screen.getByLabelText(/Ô chứa số gõ tay thay vì công thức.*hardcoded_value/));
    expect(latest).toEqual({ idle_seconds: 30, max_auto_level: 2, immediate_codes: ["hardcoded_value"] });
    expect(withSignals(STEP, latest).signals).toEqual(latest);
  });

  test("bỏ trống về mặc định, ngoài giới hạn báo ngay", async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ idle_seconds: 30, immediate_codes: ["empty"] }} />);
    const idle = screen.getByLabelText("Dừng bao lâu thì gợi ý (giây)");
    await user.clear(idle);
    await user.type(idle, "5");
    expect(screen.getByText(/Nhập số giây nguyên từ 15 đến 600/)).toBeInTheDocument();
    await user.clear(idle);
    await user.click(screen.getByLabelText(/empty/));
    expect(withSignals(STEP, latest)).toEqual(STEP);
    expect(stepSignals(STEP)).toEqual({});
  });

  test("mã báo ngay không còn thuộc bước hiện đỏ để bỏ chọn", () => {
    render(<Harness initial={{ immediate_codes: ["wrong_value"] }} />);
    expect(
      screen.getByLabelText(/Không điều kiện nào của bước trả tình huống này.*wrong_value/),
    ).toBeChecked();
  });

  test.each((conformance.cases as Case[]).filter((item) => item.name.startsWith("tin-hieu-")))(
    "danh sách mã báo ngay khớp tầng 2 trên ca $name",
    (item) => {
      const doc = item.doc as AuthoringDoc;
      const step = doc.groups[0]?.steps[0];
      if (!step) throw new Error("thiếu bước");
      const offered = new Set(feedbackCodes(doc, step).map((option) => option.code));
      const rejected = item.expect.errors.some(([, path]) => path.endsWith("/signals/immediate_codes"));
      const allOffered = (stepSignals(step).immediate_codes ?? []).every((code) => offered.has(code));
      expect(allOffered).toBe(!rejected);
    },
  );
});
