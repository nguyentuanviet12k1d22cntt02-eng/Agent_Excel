/** Điều kiện gửi duyệt (GĐ8 bước 8.4): hộp thoại gửi duyệt và bằng chứng cho người duyệt. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import type { ScriptVersion } from "@/api/types";
import { installFakeApi, problem } from "@/test/fakeApi";
import { exercise, VERSION_ID, versionSummary } from "@/test/fixtures";
import { signIn } from "@/test/renderApp";

import { ReviewActions } from "./ReviewActions";
import { SubmissionEvidence } from "./SubmissionEvidence";
import type { SubmissionCheck, SubmissionItem } from "./submission";

const STEPS = [
  { id: "s1_first_total", title: "Tính ô đầu" },
  { id: "s2_copy_down", title: "Sao chép xuống" },
];

function item(overrides: Partial<SubmissionItem>): SubmissionItem {
  return {
    key: "/steps/0/checks/0",
    kind: "check",
    path: "/groups/0/steps/0/blocks/1/criteria/0",
    block_id: "b1",
    step_id: "s1_first_total",
    type: "is_formula",
    self_check: "passed",
    excel: "not_run",
    requirement: "ok",
    message: "Đạt trên đáp án, chưa đạt trên file đề.",
    waiver: null,
    ...overrides,
  };
}

const FAILED = item({
  key: "/steps/0/checks/1",
  type: "formula_uses_function",
  self_check: "failed",
  requirement: "needs_waiver",
  message: "Không đạt trên file đáp án: wrong_function.",
});
const SELECTION = item({
  key: "/steps/1/checks/3",
  step_id: "s2_copy_down",
  type: "range_selected",
  self_check: "needs_excel",
  requirement: "needs_preview",
  message: "Chỉ chấm được khi chạy thử trên Excel (Desktop).",
});
const FINDING = item({
  key: "finding:bước s1_first_total: mọi điều kiện đã đạt sẵn trên file đề",
  kind: "finding",
  type: null,
  self_check: null,
  requirement: "needs_waiver",
  message: "bước s1_first_total: mọi điều kiện đã đạt sẵn trên file đề",
});

function result(items: SubmissionItem[], overrides: Partial<SubmissionCheck> = {}): SubmissionCheck {
  return {
    version_id: VERSION_ID,
    ready: items.every((i) => i.requirement === "ok" || i.requirement === "waived"),
    schema_ok: true,
    blocking: [],
    items,
    warnings: [],
    preview_runs: 0,
    submission: null,
    ...overrides,
  };
}

function setup(check: SubmissionCheck) {
  const api = installFakeApi();
  signIn();
  api.on("GET", "/scripts/:id/submission-check", check);
  api.on("POST", "/scripts/:id/submit", versionSummary({ status: "pending_review" }));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return { api, client };
}

function renderReview(check: SubmissionCheck, onOpenStep = vi.fn()) {
  const { api, client } = setup(check);
  const version = { ...versionSummary({ status: "draft" }), content: {} } as unknown as ScriptVersion;
  render(
    <QueryClientProvider client={client}>
      <ReviewActions version={version} exercise={exercise()} steps={STEPS} onOpenStep={onOpenStep} />
    </QueryClientProvider>,
  );
  return api;
}

async function openDialog() {
  await userEvent.click(screen.getByRole("button", { name: "Gửi duyệt" }));
  return screen.getByRole("dialog", { name: "Gửi duyệt bản 1" });
}

const submits = (api: ReturnType<typeof installFakeApi>) =>
  api.callsTo("POST", `/scripts/${VERSION_ID}/submit`);

test("điều kiện chỉ chấm được trên Excel chưa đạt khi chạy thử: chặn, không có ô miễn trừ", async () => {
  const onOpenStep = vi.fn();
  const api = renderReview(result([item({}), SELECTION]), onOpenStep);
  const dialog = await openDialog();
  const region = await within(dialog).findByRole("region", { name: "Cần chạy thử trên Excel" });
  expect(region).toHaveTextContent("Bước 2 “Sao chép xuống” · Đã chọn đúng vùng — chưa chạy thử tới");
  expect(within(region).queryByRole("textbox")).not.toBeInTheDocument();
  expect(dialog).toHaveTextContent("1/2 điều kiện đạt trên file đề và đáp án");
  expect(dialog).toHaveTextContent("1 điều kiện cần chạy thử trên Excel");
  expect(within(dialog).getByRole("button", { name: "Gửi duyệt" })).toBeDisabled();
  await userEvent.click(within(region).getByRole("button", { name: "Mở bước" }));
  expect(onOpenStep).toHaveBeenCalledWith("s2_copy_down");
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(submits(api)).toHaveLength(0);
});

test("chỗ chưa đạt trên file cần ghi chú miễn trừ mới gửi được, gửi kèm ghi chú", async () => {
  const api = renderReview(result([item({}), FAILED, FINDING]));
  const dialog = await openDialog();
  const region = await within(dialog).findByRole("region", { name: "Cần sửa hoặc ghi chú miễn trừ" });
  expect(region).toHaveTextContent("Không đạt trên file đáp án: wrong_function.");
  const send = within(dialog).getByRole("button", { name: "Gửi duyệt" });
  expect(send).toBeDisabled();
  expect(dialog).toHaveTextContent("2 chỗ cần ghi chú miễn trừ");

  await userEvent.type(
    within(region).getByLabelText("Ghi chú miễn trừ: Bước 1 “Tính ô đầu” · Dùng hàm"),
    "Đề cho dùng AVERAGE",
  );
  // Ghi chú chỉ có khoảng trắng không tính
  await userEvent.type(within(region).getByLabelText("Ghi chú miễn trừ: Bước 1 “Tính ô đầu”"), "   ");
  expect(send).toBeDisabled();
  await userEvent.type(within(region).getByLabelText("Ghi chú miễn trừ: Bước 1 “Tính ô đầu”"), "Bước đọc đề");
  expect(send).toBeEnabled();
  await userEvent.click(send);
  await vi.waitFor(() => expect(submits(api)).toHaveLength(1));
  expect(submits(api)[0]?.body).toEqual({
    waivers: [
      { key: FAILED.key, note: "Đề cho dùng AVERAGE" },
      { key: FINDING.key, note: "Bước đọc đề" },
    ],
  });
});

test("ghi chú đã lưu ở lần gửi trước được điền sẵn; Backend chặn thì hiện lỗi trong hộp thoại", async () => {
  const api = renderReview(result([item({ ...FAILED, requirement: "waived", waiver: "Lý do cũ" })]));
  api.on("POST", "/scripts/:id/submit", () =>
    problem(409, "submission_blocked", "Chưa đủ điều kiện gửi duyệt", [
      { path: "/steps/1/checks/3", message: "cần chạy thử" },
    ]),
  );
  const dialog = await openDialog();
  const note = await within(dialog).findByLabelText("Ghi chú miễn trừ: Bước 1 “Tính ô đầu” · Dùng hàm");
  expect(note).toHaveValue("Lý do cũ");
  await userEvent.click(within(dialog).getByRole("button", { name: "Gửi duyệt" }));
  expect(await within(dialog).findByText("Chưa gửi duyệt được")).toBeInTheDocument();
  expect(screen.getByRole("dialog", { name: "Gửi duyệt bản 1" })).toBeInTheDocument();
});

test("lỗi lược đồ hoặc tham chiếu: liệt kê, không gửi được", async () => {
  renderReview(result([], { ready: false, schema_ok: false, blocking: ["/steps/0/hints: thiếu gợi ý"] }));
  const dialog = await openDialog();
  expect(await within(dialog).findByText("/steps/0/hints: thiếu gợi ý")).toBeInTheDocument();
  expect(within(dialog).getByRole("button", { name: "Gửi duyệt" })).toBeDisabled();
});

test("người duyệt thấy đủ bằng chứng: tầng 1–3, chạy thử trên Excel, ghi chú miễn trừ kèm vị trí", async () => {
  const onOpenStep = vi.fn();
  const waived = item({ ...FAILED, requirement: "waived", waiver: "Đề cho dùng AVERAGE" });
  const check = result([item({}), waived, item({ ...SELECTION, requirement: "ok", excel: "passed" })], {
    preview_runs: 2,
    warnings: ["độ phủ diff 90%: chưa kiểm Bài 01!H9"],
    submission: { submitted_at: "2026-12-03T08:30:00Z", waivers: { [FAILED.key]: "Đề cho dùng AVERAGE" } },
  });
  const { client } = setup(check);
  render(
    <QueryClientProvider client={client}>
      <SubmissionEvidence versionId={VERSION_ID} steps={STEPS} onOpenStep={onOpenStep} />
    </QueryClientProvider>,
  );
  const region = screen.getByRole("region", { name: "Bằng chứng gửi duyệt" });
  await within(region).findByText("✓ Qua kiểm lược đồ và tham chiếu chéo.");
  expect(region).toHaveTextContent("1/3 điều kiện đạt trên file đề và đáp án.");
  expect(region).toHaveTextContent(
    "1/1 điều kiện chỉ chấm được trên Excel đã đạt khi chạy thử. 2 lần chạy thử bản này.",
  );
  expect(region).toHaveTextContent("độ phủ diff 90%");
  const waivers = within(region).getByRole("list", { name: "Ghi chú miễn trừ" });
  expect(waivers).toHaveTextContent("Bước 1 “Tính ô đầu” · Dùng hàm");
  expect(waivers).toHaveTextContent("Đề cho dùng AVERAGE");
  await userEvent.click(within(waivers).getByRole("button", { name: "Mở bước" }));
  expect(onOpenStep).toHaveBeenCalledWith("s1_first_total");
  expect(within(region).queryByRole("list", { name: "Chỗ còn chặn" })).not.toBeInTheDocument();
});
