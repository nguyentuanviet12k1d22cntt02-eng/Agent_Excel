/**
 * Trình soạn thủ công trên tài liệu soạn authoring/1 (bước 1.6): mọi thứ trên sơ đồ lưu lên máy chủ, tải lại là
 * mở đúng bản đó; xung đột hai cửa sổ, mất mạng, lỗi gắn khối, chốt thành phiên bản; trang phiên bản chỉ xem.
 */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import b22Doc from "@schemas/authoring/v1/examples/b22-chuyen-nguoc.json";
import b22 from "@schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json";
import type { Script, ScriptVersion } from "@/api/types";
import { installFakeApi, json, noContent, problem } from "@/test/fakeApi";
import { exercise, EXERCISE_ID, VERSION_ID } from "@/test/fixtures";
import { renderApp, signIn } from "@/test/renderApp";

import { type AuthoringDoc, type AuthoringIssue, flatSteps } from "./authoring";
import type {
  AiComposeJob,
  AiComposeReview,
  AiRewriteStepOut,
  AiRewriteStepRequest,
  AiStepSuggestionsResult,
} from "./scriptApi";
import type { AiOptionalStep, AiStepSuggestion, StepSuggestion } from "./stepSuggestions";

// Trang soạn đầy đủ (sơ đồ, khối, phần toàn bài): mỗi test 1–2,5 s khi chạy riêng, chạy song song cả bộ có lúc
// vượt 5 s mặc định
vi.setConfig({ testTimeout: 15_000 });

const NEW_VERSION_ID = "88888888-8888-4888-8888-888888888888";
const COMPOSE = `/exercises/${EXERCISE_ID}/compose`;
const BLOCK_ID = /^b[a-z0-9]{6}$/;

/** Bản b22 chuyển ngược, ghi nhóm trang tính như bản soạn mới (emit_sheet_groups mặc định). */
function draftDoc(): AuthoringDoc {
  const doc = structuredClone(b22Doc) as AuthoringDoc;
  delete doc.emit_sheet_groups;
  return doc;
}

function version(overrides: Partial<ScriptVersion> = {}): ScriptVersion {
  return {
    id: VERSION_ID,
    exercise_id: EXERCISE_ID,
    revision: 1,
    status: "draft",
    origin: "teacher",
    created_at: "2026-11-21T03:00:00Z",
    content: b22 as unknown as Script,
    // Backend trả tài liệu soạn cho mọi bản (bản cũ: chuyển ngược khi đọc)
    authoring: b22Doc as unknown as ScriptVersion["authoring"],
    self_check_report: {
      schema_ok: true,
      cross_reference_errors: [],
      errors: [],
      warnings: [],
      hint_text_issues: [],
    },
    ...overrides,
  };
}

interface Server {
  doc: AuthoringDoc | null;
  token: string | null;
  saves: number;
  issues: AuthoringIssue[];
  format: "authoring/1" | "tutor-script/1";
}

/** `issues`: lỗi cố định, hoặc hàm tính lỗi theo nội dung (như Backend biên dịch lại mỗi lần lưu). */
function setup({
  draft = draftDoc(),
  issues = [],
}: {
  draft?: AuthoringDoc | null;
  issues?: AuthoringIssue[] | ((doc: AuthoringDoc) => AuthoringIssue[]);
} = {}) {
  const api = installFakeApi();
  const issuesOf = (doc: AuthoringDoc | null) =>
    typeof issues === "function" ? (doc ? issues(doc) : []) : issues;
  const server: Server = {
    doc: draft,
    token: draft ? "token-0" : null,
    saves: 0,
    issues: issuesOf(draft),
    format: "authoring/1",
  };
  const out = () =>
    server.doc && {
      edit_token: server.token,
      updated_at: "2026-11-28T03:00:00Z",
      format: server.format,
      content: server.doc,
      base_version_id: null,
      saved_count: server.saves,
      compiled_ok: !server.issues.some((issue) => issue.level === "error"),
      issues: server.issues,
    };
  api.on("GET", "/exercises/:id", exercise());
  api.on("GET", "/exercises/:id/sheet-preview", { sheet_names: ["Bài 01", "Bài 02"] });
  api.on("GET", "/scripts/:id", version());
  api.on("GET", "/scripts/:id/preview-runs", []);
  api.on("GET", "/exercises/:id/scripts", []);
  api.on("GET", "/exercises/:id/script-draft", () => json(out()));
  api.on("PUT", "/exercises/:id/script-draft", (_req, _params, body) => {
    const { content, expected_token } = body as { content: AuthoringDoc; expected_token: string | null };
    if (expected_token !== server.token) {
      return problem(409, "script_draft_conflict", "Bản đang soạn đã thay đổi ở một cửa sổ khác.");
    }
    server.saves += 1;
    server.doc = content;
    server.token = `token-${String(server.saves)}`;
    server.format = "authoring/1";
    server.issues = issuesOf(content);
    return out();
  });
  api.on("DELETE", "/exercises/:id/script-draft", () => {
    server.doc = null;
    server.token = null;
    return noContent();
  });
  api.on("POST", "/exercises/:id/script-draft/finalize", (_req, _params, body) => {
    const { edit_token } = body as { edit_token: string };
    if (edit_token !== server.token) return problem(409, "script_draft_conflict", "Bản đã đổi.");
    const authoring = server.doc;
    server.doc = null;
    return version({
      id: NEW_VERSION_ID,
      revision: 2,
      authoring: authoring as unknown as ScriptVersion["authoring"],
    });
  });
  signIn();
  return { api, server };
}

async function canvas() {
  return within(await screen.findByRole("region", { name: "Sơ đồ kịch bản" }, { timeout: 5000 }));
}

async function openMoreMenu(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: "Thao tác khác" }));
  return within(screen.getByRole("menu", { name: "Thao tác khác" }));
}

async function openAddStepMenu(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole("button", { name: /Thêm bước/ }));
  return within(screen.getByRole("menu", { name: "Thêm bước" }));
}

async function openStepMenu(
  diagram: Awaited<ReturnType<typeof canvas>>,
  user: ReturnType<typeof userEvent.setup>,
  name: RegExp,
) {
  await user.click(diagram.getByRole("button", { name }));
  return within(screen.getByRole("menu"));
}

async function saveNow(server: Server, user: ReturnType<typeof userEvent.setup>) {
  const before = server.saves;
  const menu = await openMoreMenu(user);
  await user.click(menu.getByRole("menuitem", { name: "Lưu ngay" }));
  await waitFor(() => expect(server.saves).toBeGreaterThan(before));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Đã lưu"));
}

const stepIds = (doc: AuthoringDoc | null) => (doc ? flatSteps(doc).map(({ step }) => step.id) : []);

async function addStep(user: ReturnType<typeof userEvent.setup>, title = "Quan sát dữ liệu") {
  const menu = await openAddStepMenu(user);
  await user.click(menu.getByRole("menuitem", { name: /Bước trống/ }));
  const modal = within(screen.getByRole("dialog", { name: "Thêm bước vào quy trình" }));
  await user.type(modal.getByLabelText("Tên bước"), title);
  await user.type(modal.getByLabelText("Vùng ô"), "F16");
  await user.type(modal.getByLabelText("Yêu cầu dành cho học viên"), "Quan sát dữ liệu trong vùng làm bài.");
  await user.click(modal.getByRole("button", { name: "Tạo bước" }));
}

async function openStep(diagram: Awaited<ReturnType<typeof canvas>>, name: RegExp, index: number) {
  await userEvent.setup().click(diagram.getByRole("button", { name }));
  return within(screen.getByRole("region", { name: `Nội dung bước ${String(index)}` }));
}

test("mở bản đang soạn trên máy chủ: chỉ đọc, không ghi gì khi chỉ mở và không dùng localStorage", async () => {
  const setItem = vi.spyOn(Storage.prototype, "setItem");
  const { api } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  expect(diagram.getByRole("button", { name: /^1\. Tổng tiền/ })).toBeInTheDocument();
  expect(diagram.getByRole("button", { name: /^3\. Dòng TỔNG CỘNG/ })).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Đã lưu");
  const reads = api.callsTo("GET", `/exercises/${EXERCISE_ID}/script-draft`);
  expect(reads[0]?.search).toContain("as_authoring=true");
  expect(
    api.calls.filter(({ method, path }) => method !== "GET" && !path.startsWith("/api/v1/auth/")),
  ).toEqual([]);
  expect(setItem.mock.calls.filter(([key]) => key.startsWith("tutor-step-nodes"))).toEqual([]);
  setItem.mockRestore();
});

test("kéo đổi thứ tự bước rồi tự lưu lên máy chủ với đúng mã lần lưu", async () => {
  const { api, server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const first = diagram.getByRole("button", { name: /^1\. Tổng tiền/ });
  const third = diagram.getByRole("button", { name: /^3\. Dòng TỔNG CỘNG/ });
  const transfer = { setData: vi.fn(), effectAllowed: "none", dropEffect: "none" };
  fireEvent.dragStart(third, { dataTransfer: transfer });
  fireEvent.dragOver(first, { dataTransfer: transfer, clientX: 0 });
  fireEvent.drop(first, { dataTransfer: transfer, clientX: 0 });
  expect(diagram.getByRole("button", { name: /^1\. Dòng TỔNG CỘNG/ })).toHaveAttribute(
    "aria-current",
    "true",
  );
  // Tự lưu (không bấm gì)
  await waitFor(() => expect(server.saves).toBe(1), { timeout: 4000 });
  const put = api.callsTo("PUT", `/exercises/${EXERCISE_ID}/script-draft`)[0]?.body as {
    expected_token: string;
  };
  expect(put.expected_token).toBe("token-0");
  expect(stepIds(server.doc)).toEqual(["s3_grand_total", "s1_first_total", "s2_copy_down"]);
});

test("thêm bước: có sẵn khối Yêu cầu bước và Chọn vùng, lưu lên máy chủ, tải lại trang vẫn còn", async () => {
  const { server } = setup();
  const view = renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  await addStep(user);
  const detail = within(screen.getByRole("region", { name: "Nội dung bước 4" }));
  expect(detail.getAllByRole("button", { name: /^\d+\. / })).toHaveLength(2);
  expect(detail.getByRole("button", { name: /^2\. Chọn vùng: F16/ })).toBeInTheDocument();
  await saveNow(server, user);
  const created = flatSteps(server.doc as AuthoringDoc).at(-1)?.step;
  expect(created?.title).toBe("Quan sát dữ liệu");
  expect(created?.blocks.map((b) => b.kind)).toEqual(["task", "range"]);
  for (const block of created?.blocks ?? []) expect(block.id).toMatch(BLOCK_ID);

  view.unmount();
  renderApp(COMPOSE);
  expect((await canvas()).getByRole("button", { name: /^4\. Quan sát dữ liệu/ })).toBeInTheDocument();
});

test("sửa Yêu cầu bước chỉ đổi đúng khối đó; khối Kiểm chứng mở biểu mẫu điều kiện và được giữ nguyên", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  expect(detail.getAllByRole("button", { name: /^\d+\. / })).toHaveLength(5);
  // Khối Chọn vùng không ghi riêng trang tính vẫn hiện tên trang tính của bước thay vì "Chưa chọn trang tính"
  expect(detail.getAllByText("Trang Bài 01").length).toBeGreaterThan(0);
  expect(detail.queryByText("Chưa chọn trang tính")).not.toBeInTheDocument();

  await user.click(detail.getByRole("button", { name: /^5\. Kiểm chứng kết quả: 3 điều kiện/ }));
  const verify = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  expect(verify.getByText("Bước cần đạt 3 điều kiện.")).toBeInTheDocument();
  expect(verify.queryByLabelText("Câu báo khi đạt")).not.toBeInTheDocument();
  expect(verify.queryByLabelText("Câu báo khi PASS")).not.toBeInTheDocument();

  await user.click(detail.getByRole("button", { name: /^1\. Lời nhắn cho học viên:/ }));
  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  const message = config.getByLabelText("Nội dung thông báo");
  await user.clear(message);
  await user.type(message, "Tính Tổng tiền bằng hàm SUM cho ngày đầu tiên.");
  expect(
    detail.getByRole("button", { name: /^1\. Lời nhắn cho học viên: Tính Tổng tiền bằng hàm SUM/ }),
  ).toBeInTheDocument();
  await saveNow(server, user);
  const before = flatSteps(draftDoc())[0]?.step.blocks ?? [];
  const after = flatSteps(server.doc as AuthoringDoc)[0]?.step.blocks ?? [];
  expect(after[0]).toEqual({ ...before[0], text: "Tính Tổng tiền bằng hàm SUM cho ngày đầu tiên." });
  expect(after.slice(1)).toEqual(before.slice(1));
});

test("thêm 3 loại node và cấu hình riêng dưới trang rồi xóa khối", async () => {
  setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detail.getByRole("button", { name: "Thêm khối" }));
  const addDialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  expect(addDialog.getByRole("radio", { name: /Lời nhắn cho học viên/ })).toBeInTheDocument();
  expect(addDialog.getByRole("radio", { name: /Chọn vùng/ })).toBeInTheDocument();
  await user.click(addDialog.getByRole("radio", { name: /Chọn chức năng/ }));
  await user.click(addDialog.getByRole("button", { name: "Thêm khối" }));

  const configRegion = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  // Bấm "Duyệt nút lệnh" tự mở ngăn kéo rộng với bộ chọn Ribbon hiện ngay
  await user.click(configRegion.getByRole("button", { name: "Duyệt nút lệnh" }));
  const wideDrawer = within(screen.getByRole("dialog", { name: "Khối đang chọn" }));
  const expandedConfig = within(wideDrawer.getByRole("region", { name: "Cấu hình khối bước 1" }));
  await user.click(expandedConfig.getByRole("radio", { name: "Tiếng Anh" }));
  expect(
    within(expandedConfig.getByRole("listbox", { name: "Tab" })).getByRole("option", { name: "Home" }),
  ).toBeInTheDocument();
  await user.click(expandedConfig.getByRole("radio", { name: "Tiếng Việt" }));
  const searchInput = expandedConfig.getByLabelText("Tìm chức năng Excel");
  await user.type(searchInput, "In đậm");
  const results = within(expandedConfig.getByRole("listbox", { name: "Kết quả tìm chức năng" }));
  await user.click(results.getByRole("button", { name: /^In đậm .*Trang đầu › Phông chữ/ }));
  await user.click(wideDrawer.getByRole("button", { name: "Đóng" }));
  expect(detail.getByRole("button", { name: /Chọn chức năng: In đậm/ })).toBeInTheDocument();

  await user.click(detail.getByRole("button", { name: "Xóa khối 6: Chọn chức năng" }));
  await user.click(
    within(screen.getByRole("dialog", { name: "Xóa Chọn chức năng" })).getByRole("button", {
      name: "Xóa khối",
    }),
  );
  expect(detail.queryByRole("button", { name: /Chọn chức năng: In đậm/ })).not.toBeInTheDocument();
  expect(detail.getAllByRole("button", { name: /^\d+\. / })).toHaveLength(5);
});

test("thêm Red Flag và cấu hình tiêu chí; cờ lưu thành khối checkpoint có tiêu chí", async () => {
  const { api, server } = setup();
  api.on("GET", "/exercises/:id/script-suggestions", {
    total: 1,
    sheets: ["Bài 01"],
    next_offset: null,
    changes: [
      {
        index: 0,
        sheet: "Bài 01",
        kind: "merged",
        range: "A1:E1",
        target_range: "A1:E1",
        before: "",
        after: "gộp",
        checks: [{ type: "merged", sheet: "Bài 01", range: "A1:E1", merged: true }],
      },
    ],
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detail.getByRole("button", { name: "Thêm khối" }));
  const dialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(dialog.getByRole("radio", { name: /^\d+\. Điểm kiểm tra/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm khối" }));

  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  expect(config.getByText(/Đang bật: 1 tiêu chí/)).toBeInTheDocument();
  // Tiêu chí hiển thị bằng câu tiếng Việt dạng Accordion
  expect(config.getByRole("button", { name: /^Ô F9 có giá trị khớp đáp án/ })).toBeInTheDocument();
  await user.click(config.getByRole("button", { name: "Thêm thủ công" }));
  const wideDrawer = within(screen.getByRole("dialog", { name: "Khối đang chọn" }));
  const expanded = within(wideDrawer.getByRole("region", { name: "Cấu hình khối bước 1" }));
  await user.click(expanded.getByRole("option", { name: "Công thức" }));
  await user.click(expanded.getByRole("button", { name: /\+ Là công thức/ }));
  expect(expanded.getByText(/Đang bật: 2 tiêu chí/)).toBeInTheDocument();
  await user.click(expanded.getByRole("tab", { name: "Lấy từ đáp án" }));
  await user.click(await expanded.findByRole("checkbox", { name: /Gộp ô · A1:E1/ }));
  await user.click(expanded.getByRole("button", { name: "Thêm 1 tiêu chí đã chọn" }));
  expect(expanded.getByText(/Đang bật: 3 tiêu chí/)).toBeInTheDocument();
  await user.click(wideDrawer.getByRole("button", { name: "Đóng" }));

  await saveNow(server, user);
  const flag = flatSteps(server.doc as AuthoringDoc)[0]?.step.blocks.find((b) => b.kind === "checkpoint");
  expect(flag?.id).toMatch(BLOCK_ID);
  expect((flag as { criteria: { type: string }[] }).criteria.map((c) => c.type)).toEqual([
    "value_equals",
    "is_formula",
    "merged",
  ]);
});

test("lấy từ đáp án cho ô công thức: ba mức chặt có nhãn, chọn mức đúng từng tham số", async () => {
  // GĐ5 bước 5.5: Backend đề xuất dùng hàm, sao chép đồng nhất, đúng từng tham số (description "Mức n")
  const { api, server } = setup();
  const scope = { sheet: "Bài 01", range: "F9:F19" };
  api.on("GET", "/exercises/:id/script-suggestions", {
    total: 1,
    sheets: ["Bài 01"],
    next_offset: null,
    changes: [
      {
        index: 0,
        sheet: "Bài 01",
        kind: "formula",
        range: "F9:F19",
        target_range: "F9:F19",
        before: "trống",
        after: "=SUM(C9:E9)",
        checks: [
          {
            ...scope,
            type: "formula_uses_function",
            functions: ["SUM"],
            description: "Mức 1: dùng hàm SUM.",
          },
          { ...scope, type: "formula_consistent", description: "Mức 2: sao chép công thức đồng nhất." },
          {
            ...scope,
            type: "formula_arguments",
            function: "SUM",
            arguments: [{ position: 1, range: "C9:E9" }],
            description: "Mức 3: đúng từng tham số như =SUM(C9:E9).",
          },
        ],
      },
    ],
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detail.getByRole("button", { name: "Thêm khối" }));
  const dialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(dialog.getByRole("radio", { name: /^\d+\. Điểm kiểm tra/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm khối" }));
  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  await user.click(config.getByRole("button", { name: "Lấy từ đáp án" }));
  const wideDrawer = within(screen.getByRole("dialog", { name: "Khối đang chọn" }));
  const expanded = within(wideDrawer.getByRole("region", { name: "Cấu hình khối bước 1" }));
  expect(await expanded.findByText("Mức 1: dùng hàm SUM")).toBeInTheDocument();
  expect(expanded.getByText("Mức 2: sao chép công thức đồng nhất")).toBeInTheDocument();
  await user.click(expanded.getByRole("checkbox", { name: /Đúng hàm và tham số · F9:F19 · SUM\(C9:E9\)/ }));
  await user.click(expanded.getByRole("button", { name: "Thêm 1 tiêu chí đã chọn" }));
  await user.click(wideDrawer.getByRole("button", { name: "Đóng" }));

  await saveNow(server, user);
  const flag = flatSteps(server.doc as AuthoringDoc)[0]?.step.blocks.find((b) => b.kind === "checkpoint");
  const criteria = (flag as { criteria: { type: string; function?: string }[] }).criteria;
  expect(criteria.at(-1)).toMatchObject({ type: "formula_arguments", function: "SUM" });
});

test("nút + chèn khối mới vào giữa hai khối", async () => {
  setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  const total = detail.getAllByRole("button", { name: /^\d+\. / }).length;
  await user.click(detail.getByRole("button", { name: "Chèn khối giữa khối 1 và 2" }));
  const dialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(dialog.getByRole("radio", { name: /^\d+\. Điểm kiểm tra/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm khối" }));
  const cards = detail.getAllByRole("button", { name: /^\d+\. / });
  expect(cards).toHaveLength(total + 1);
  expect(cards[1]).toHaveAccessibleName(/^2\. Điểm kiểm tra/);
});

test("khối thông báo có ô nhập vị trí hiển thị", async () => {
  setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detail.getByRole("button", { name: "Thêm khối" }));
  const addDialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(addDialog.getByRole("radio", { name: /Lời nhắn cho học viên/ }));
  await user.click(addDialog.getByRole("button", { name: "Thêm khối" }));
  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  await user.click(config.getByRole("button", { name: /Tùy chọn nâng cao/ }));
  const position = config.getByLabelText("Vị trí thông báo");
  await user.type(position, "zz");
  expect(config.getByText(/Địa chỉ ô không hợp lệ/)).toBeInTheDocument();
  await user.clear(position);
  await user.type(position, "f9");
  expect(position).toHaveValue("F9");
  expect(detail.getAllByText(/Tại .*F9/).length).toBeGreaterThan(0);
});

test("đổi thứ tự khối trên sơ đồ nội dung bằng nút và kéo thả", async () => {
  setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  const cardNames = () =>
    detail
      .getAllByRole("button", { name: /^\d+\. / })
      .map((card) => card.getAttribute("aria-label")?.replace(/^\d+\. /, ""));
  const before = cardNames();
  expect(detail.getByRole("button", { name: "Đưa khối 1 lên trước" })).toBeDisabled();
  await user.click(detail.getByRole("button", { name: "Đưa khối 1 ra sau" }));
  expect(cardNames()).toEqual([before[1], before[0], ...before.slice(2)]);
  const swapped = cardNames();
  const cards = detail.getAllByRole("button", { name: /^\d+\. / });
  const last = cards[cards.length - 1];
  const firstNode = cards[0]?.closest("li");
  if (!last || !firstNode) throw new Error("Thiếu khối");
  fireEvent.dragStart(last, { dataTransfer: { setData: () => undefined, effectAllowed: "" } });
  fireEvent.dragOver(firstNode, { clientX: 0, dataTransfer: { dropEffect: "" } });
  fireEvent.drop(firstNode, { clientX: 0 });
  expect(cardNames()).toEqual([swapped[swapped.length - 1], ...swapped.slice(0, -1)]);
});

test("xóa bước có hộp xác nhận; sửa tên bước bằng bút chì", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  let stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 2/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Xóa bước" }));
  const modal = within(screen.getByRole("dialog", { name: "Xóa bước khỏi kịch bản?" }));
  await user.click(modal.getByRole("button", { name: "Hủy" }));
  expect(diagram.getByRole("button", { name: /^2\. Sao chép công thức/ })).toBeInTheDocument();
  stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 2/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Xóa bước" }));
  await user.click(
    within(screen.getByRole("dialog", { name: "Xóa bước khỏi kịch bản?" })).getByRole("button", {
      name: "Xóa bước",
    }),
  );
  expect(diagram.getByRole("button", { name: /^2\. Dòng TỔNG CỘNG/ })).toBeInTheDocument();

  stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 2/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Sửa tên" }));
  const edit = within(screen.getByRole("dialog", { name: "Sửa bước 2" }));
  await user.clear(edit.getByLabelText("Tên bước"));
  await user.type(edit.getByLabelText("Tên bước"), "Cộng cả cột");
  await user.click(edit.getByRole("button", { name: "Lưu" }));
  await saveNow(server, user);
  expect(flatSteps(server.doc as AuthoringDoc).map(({ step }) => [step.id, step.title])).toEqual([
    ["s1_first_total", "Tổng tiền ngày đầu tiên"],
    ["s3_grand_total", "Cộng cả cột"],
  ]);
});

test("đổi trang tính ở khối Chọn vùng thì bước sang nhóm trang đó; kéo bước sang nhóm khác; đổi thứ tự nhóm", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^2\. Sao chép công thức/, 2);
  await user.click(detail.getAllByRole("button", { name: /Chọn vùng/ })[0]!);
  const select = within(screen.getByRole("region", { name: "Cấu hình khối bước 2" })).getByLabelText(
    "Trang tính làm việc",
  );
  await within(select).findByRole("option", { name: "Bài 02" });
  await user.selectOptions(select, "Bài 02");
  const lane = within(diagram.getByRole("region", { name: "Bài 02" }));
  expect(lane.getByRole("button", { name: /^1\. Sao chép công thức/ })).toHaveAttribute(
    "aria-current",
    "true",
  );

  // Kéo bước của nhóm Bài 01 thả trước bước đầu của nhóm Bài 02: bước sang nhóm đó, vùng mục tiêu sang trang đó
  const transfer = { setData: vi.fn(), effectAllowed: "none", dropEffect: "none" };
  fireEvent.dragStart(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }), { dataTransfer: transfer });
  fireEvent.dragOver(lane.getByRole("button", { name: /^1\. Sao chép công thức/ }), {
    dataTransfer: transfer,
    clientX: 0,
  });
  fireEvent.drop(lane.getByRole("button", { name: /^1\. Sao chép công thức/ }), {
    dataTransfer: transfer,
    clientX: 0,
  });

  await user.click(diagram.getByRole("button", { name: "Đưa nhóm Bài 02 lên trước" }));
  await saveNow(server, user);
  const doc = server.doc as AuthoringDoc;
  expect(doc.groups.map((g) => [g.sheet, g.steps.map((s) => s.id)])).toEqual([
    ["Bài 02", ["s1_first_total", "s2_copy_down"]],
    ["Bài 01", ["s3_grand_total"]],
  ]);
  const moved = doc.groups[0]?.steps[0]?.blocks.filter((b) => b.kind === "range") as {
    sheet?: string;
    role?: string;
  }[];
  expect(moved.map((b) => [b.role, b.sheet])).toEqual([
    ["target", "Bài 02"],
    ["source", undefined],
  ]);
});

test("nhân bản bước: đứng ngay sau bước gốc, mã bước, mã khối, mã điều kiện đều mới", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 1/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Nhân bản" }));
  expect(diagram.getByRole("button", { name: /^2\. Tổng tiền ngày đầu tiên \(bản sao\)/ })).toHaveAttribute(
    "aria-current",
    "true",
  );
  await saveNow(server, user);
  const steps = flatSteps(server.doc as AuthoringDoc).map(({ step }) => step);
  expect(steps.map((s) => s.id)).toEqual([
    "s1_first_total",
    "s1_first_total_2",
    "s2_copy_down",
    "s3_grand_total",
  ]);
  const ids = steps.flatMap((s) => s.blocks.map((b) => b.id));
  expect(new Set(ids).size).toBe(ids.length);
});

test("bàn phím: Alt+↓ đổi thứ tự bước, Delete hỏi xóa; chọn nhóm trong hộp sửa bước để chuyển nhóm", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  diagram.getByRole("button", { name: /^1\. Tổng tiền/ }).focus();
  await user.keyboard("{Alt>}{ArrowDown}{/Alt}");
  expect(diagram.getByRole("button", { name: /^2\. Tổng tiền/ })).toBeInTheDocument();
  diagram.getByRole("button", { name: /^2\. Tổng tiền/ }).focus();
  await user.keyboard("{Delete}");
  await user.click(
    within(screen.getByRole("dialog", { name: "Xóa bước khỏi kịch bản?" })).getByRole("button", {
      name: "Hủy",
    }),
  );

  // Tạo nhóm Bài 02 rồi chuyển bước 3 sang đó bằng hộp sửa bước (chỉ bàn phím)
  await addStep(user, "Ở trang 2");
  let stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 4/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Sửa tên" }));
  const edit = within(screen.getByRole("dialog", { name: "Sửa bước 4" }));
  expect(edit.queryByLabelText("Nhóm trang tính")).not.toBeInTheDocument(); // một nhóm thì không có lựa chọn
  await user.click(edit.getByRole("button", { name: "Hủy" }));
  const detail = await openStep(diagram, /^4\. Ở trang 2/, 4);
  await user.click(detail.getAllByRole("button", { name: /Chọn vùng/ })[0]!);
  const select = within(screen.getByRole("region", { name: "Cấu hình khối bước 4" })).getByLabelText(
    "Trang tính làm việc",
  );
  await within(select).findByRole("option", { name: "Bài 02" });
  await user.selectOptions(select, "Bài 02");
  stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 3/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Sửa tên" }));
  const move = within(screen.getByRole("dialog", { name: "Sửa bước 3" }));
  await user.selectOptions(move.getByLabelText("Nhóm trang tính"), "Bài 02");
  await user.click(move.getByRole("button", { name: "Lưu" }));
  await saveNow(server, user);
  expect((server.doc as AuthoringDoc).groups.map((g) => [g.sheet, g.steps.map((s) => s.id)])).toEqual([
    ["Bài 01", ["s2_copy_down", "s1_first_total"]],
    ["Bài 02", ["step_4", "s3_grand_total"]],
  ]);
});

test("lỗi Backend gắn khối: khoanh bước và khối, Lưu thành bản kịch bản chỉ ra chỗ sửa, không chốt", async () => {
  const issues: AuthoringIssue[] = [
    {
      level: "error",
      code: "range_invalid",
      path: "/groups/0/steps/1/blocks/1/range",
      message: "Địa chỉ 'F9:' không phải một ô hoặc vùng liền kề kiểu A1.",
      block_id: "b000007",
    },
    {
      level: "warning",
      code: "hint_default_text",
      path: "/groups/0/steps/0/hints/1",
      message: "Gợi ý trống.",
    },
  ];
  const { api } = setup({ issues });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  expect(diagram.getByRole("button", { name: /^2\. Sao chép công thức/ }).closest("li")).toHaveAttribute(
    "data-invalid",
  );
  await user.click(screen.getByRole("button", { name: "Lưu thành bản kịch bản" }));
  expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/script-draft/finalize`)).toEqual([]);
  const problems = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
  expect(problems.getByText(/không phải một ô hoặc vùng liền kề/)).toBeInTheDocument();
  await user.click(problems.getByRole("button", { name: "Đến chỗ sửa" }));
  const detail = within(screen.getByRole("region", { name: "Nội dung bước 2" }));
  expect(detail.getByRole("button", { name: /^2\. Chọn vùng/ }).closest("li")).toHaveAttribute(
    "data-invalid",
  );
});

test("lưu thành bản kịch bản: gửi nốt phần chưa lưu, chốt bằng mã lần lưu mới, sang trang phiên bản", async () => {
  const { api, server } = setup();
  const { router } = renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 1/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Chuyển xuống" }));
  await user.click(screen.getByRole("button", { name: "Lưu thành bản kịch bản" }));
  await waitFor(() => expect(router.state.location.pathname).toBe(`/scripts/${NEW_VERSION_ID}`));
  expect(server.saves).toBe(1);
  const finalize = api.callsTo("POST", `/exercises/${EXERCISE_ID}/script-draft/finalize`)[0]?.body;
  expect(finalize).toEqual({ edit_token: "token-1" });
  // Trang phiên bản nặng: chạy cả bộ test song song thì dựng gần 1 giây (mức chờ mặc định)
  expect(await screen.findByText("Đã lưu thành bản 2.", undefined, { timeout: 5000 })).toBeVisible();
});

test("xung đột hai cửa sổ: ghi đè bằng bản đang thấy hoặc tải bản mới nhất", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  server.token = "token-cua-so-khac"; // cửa sổ khác vừa lưu
  let stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 1/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Chuyển xuống" }));
  let more = await openMoreMenu(user);
  await user.click(more.getByRole("menuitem", { name: "Lưu ngay" }));
  const modal = within(
    await screen.findByRole("dialog", { name: "Bản đang soạn đã thay đổi ở cửa sổ khác" }),
  );
  await user.click(modal.getByRole("button", { name: "Ghi đè bằng bản ở cửa sổ này" }));
  await waitFor(() => expect(server.saves).toBe(1));
  expect(stepIds(server.doc)).toEqual(["s2_copy_down", "s1_first_total", "s3_grand_total"]);

  // Lần này cửa sổ khác đổi tên bài: tải bản mới nhất thì bỏ phần đang sửa ở đây
  server.token = "token-khac-nua";
  server.doc = { ...draftDoc(), exercise: { ...draftDoc().exercise, title: "Bản từ cửa sổ khác" } };
  stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 2/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Chuyển lên" }));
  more = await openMoreMenu(user);
  await user.click(more.getByRole("menuitem", { name: "Lưu ngay" }));
  const again = within(
    await screen.findByRole("dialog", { name: "Bản đang soạn đã thay đổi ở cửa sổ khác" }),
  );
  await user.click(again.getByRole("button", { name: "Tải bản mới nhất" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Đã lưu"));
  expect(diagram.getByRole("button", { name: /^1\. Tổng tiền/ })).toBeInTheDocument();
  expect(server.doc.exercise.title).toBe("Bản từ cửa sổ khác");
});

test("mất kết nối khi lưu: báo đang thử lại, giữ nguyên sơ đồ, lưu được khi có mạng", async () => {
  const { api, server } = setup();
  let down = true;
  api.on("PUT", "/exercises/:id/script-draft", (_req, _params, body) => {
    if (down) return problem(503, "unavailable", "Máy chủ đang bận.");
    const { content } = body as { content: AuthoringDoc };
    server.saves += 1;
    server.doc = content;
    server.token = "token-1";
    return {
      edit_token: "token-1",
      updated_at: "2026-11-28T03:00:00Z",
      format: "authoring/1",
      content,
      base_version_id: null,
      saved_count: 1,
      compiled_ok: true,
      issues: [],
    };
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 1/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Chuyển xuống" }));
  const more = await openMoreMenu(user);
  await user.click(more.getByRole("menuitem", { name: "Lưu ngay" }));
  expect(await screen.findByText(/Lưu chưa được/)).toBeVisible();
  expect(diagram.getByRole("button", { name: /^2\. Tổng tiền/ })).toBeVisible();
  down = false;
  await user.click(screen.getByRole("button", { name: "Thử lại ngay" }));
  await waitFor(() => expect(server.saves).toBe(1));
  expect(screen.getByRole("status")).toHaveTextContent("Đã lưu");
});

test("bản kiểu cũ còn dở: báo rõ và cho bỏ để soạn lại từ đầu", async () => {
  const { api, server } = setup();
  server.format = "tutor-script/1";
  renderApp(COMPOSE);
  expect(await screen.findByText(/lưu theo trình soạn cũ và còn dở/)).toBeVisible();
  await userEvent.setup().click(screen.getByRole("button", { name: "Bỏ bản cũ và soạn lại" }));
  await waitFor(() =>
    expect(api.callsTo("DELETE", `/exercises/${EXERCISE_ID}/script-draft`)).toHaveLength(1),
  );
  const diagram = await canvas();
  expect(diagram.queryByRole("button", { name: /^1\. / })).not.toBeInTheDocument();
});

test("dọn dữ liệu trình soạn cũ trong trình duyệt và báo một lần", async () => {
  localStorage.setItem(`tutor-step-nodes-v2:draft:${EXERCISE_ID}`, "{}");
  setup();
  renderApp(COMPOSE);
  await canvas();
  expect(screen.getByText(/Kịch bản giờ được lưu trên máy chủ/)).toBeVisible();
  expect(localStorage.getItem(`tutor-step-nodes-v2:draft:${EXERCISE_ID}`)).toBeNull();
});

test("trang phiên bản chỉ xem; Sửa bản này mở bản đang soạn (hỏi trước khi thay bản đang có) rồi sang trang soạn", async () => {
  const { api } = setup();
  let first = true;
  api.on("POST", "/exercises/:id/script-draft/from-version/:vid", (_req, _params, body) => {
    const { replace } = body as { replace: boolean };
    if (first && !replace) {
      first = false;
      return problem(409, "script_draft_exists", "Bạn đang có một bản đang soạn khác cho bài này.");
    }
    return {
      edit_token: "token-5",
      updated_at: "2026-11-28T03:00:00Z",
      format: "authoring/1",
      content: draftDoc(),
      base_version_id: VERSION_ID,
      saved_count: 0,
      compiled_ok: true,
      issues: [],
    };
  });
  const { router } = renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  expect(diagram.queryByRole("button", { name: /Thêm bước/ })).not.toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("Bản 1 (chỉ xem)");
  const user = userEvent.setup();
  // Bản cũ chưa có tài liệu soạn: vẫn xem được các khối suy ra từ kịch bản
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  expect(detail.getAllByRole("button", { name: /Chọn vùng/ }).length).toBeGreaterThan(0);
  expect(detail.queryByRole("button", { name: "Thêm khối" })).not.toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Sửa bản này" }));
  const ask = within(await screen.findByRole("dialog", { name: "Thay bản đang soạn?" }));
  await user.click(ask.getByRole("button", { name: "Thay bằng bản này" }));
  await waitFor(() => expect(router.state.location.pathname).toBe(COMPOSE));
  const calls = api.callsTo("POST", `/exercises/${EXERCISE_ID}/script-draft/from-version/${VERSION_ID}`);
  expect(calls.map((call) => call.body)).toEqual([{ replace: false }, { replace: true }]);
});

test("mở hướng dẫn chạy thử bản kịch bản trên Desktop từ trang phiên bản", async () => {
  setup();
  renderApp(`/scripts/${VERSION_ID}`);
  await canvas();
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: /Chạy thử trên Desktop/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Chạy thử trên Desktop" }));
  expect(dialog.getByRole("link", { name: "Mở ứng dụng để chạy thử" })).toHaveAttribute(
    "href",
    `giasuexcel://preview/${VERSION_ID}`,
  );
  expect(
    dialog.getByText(String.raw`.venv\Scripts\python -m tutor_desktop --version ` + VERSION_ID),
  ).toBeInTheDocument();
});

test("ghi thao tác trên Excel: nút mở app đã cài, ghi xong tải các bước Desktop vừa lưu", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const addMenu = await openAddStepMenu(user);
  await user.click(addMenu.getByRole("menuitem", { name: /Ghi thao tác trên Excel/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Ghi thao tác trên Excel" }));
  expect(dialog.getByRole("link", { name: "Mở ứng dụng để ghi thao tác" })).toHaveAttribute(
    "href",
    `giasuexcel://record/${EXERCISE_ID}`,
  );
  expect(dialog.getByRole("link", { name: "tải bản cài mới nhất" })).toHaveAttribute(
    "href",
    expect.stringContaining("/releases/latest/download/GiaSuExcel-Setup.exe"),
  );
  expect(
    dialog.getByText(String.raw`.venv\Scripts\python -m tutor_desktop --record ` + EXERCISE_ID),
  ).toBeInTheDocument();
  // Desktop lưu thẳng một bước mới lên máy chủ trong lúc trang soạn đang mở
  const doc = structuredClone(server.doc as AuthoringDoc);
  doc.groups[0]?.steps.push({
    id: "ghi_1",
    title: "Bước ghi trên Excel",
    blocks: [{ id: "bghi001", kind: "task", text: "Định dạng tiêu đề." }],
  });
  server.doc = doc;
  server.token = "token-desktop";
  await user.click(dialog.getByRole("button", { name: "Ghi xong: tải bản mới nhất" }));
  await waitFor(() =>
    expect(screen.queryByRole("dialog", { name: "Ghi thao tác trên Excel" })).not.toBeInTheDocument(),
  );
  expect((await diagram.findAllByRole("button", { name: /Bước ghi trên Excel/ })).length).toBeGreaterThan(0);
});

test("sửa rồi trả về đúng nội dung đã lưu thì không gửi lại và báo đã lưu", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  let stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 1/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Chuyển xuống" }));
  stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 2/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Chuyển lên" }));
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Đã lưu"), {
    timeout: 4000,
  });
  expect(server.saves).toBe(0);
});

test("hoàn tác và làm lại bằng nút; hoàn tác về đúng bản đã lưu thì không cần gửi lại", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const undo = screen.getByRole("button", { name: "Hoàn tác" });
  const redo = screen.getByRole("button", { name: "Làm lại" });
  expect(undo).toBeDisabled();
  const stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 1/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Chuyển xuống" }));
  expect(diagram.getByRole("button", { name: /^2\. Tổng tiền/ })).toBeInTheDocument();
  await user.click(undo);
  expect(diagram.getByRole("button", { name: /^1\. Tổng tiền/ })).toBeInTheDocument();
  expect(redo).toBeEnabled();
  await user.click(redo);
  expect(diagram.getByRole("button", { name: /^2\. Tổng tiền/ })).toBeInTheDocument();
  await user.click(undo);
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Đã lưu"), {
    timeout: 4000,
  });
  expect(server.saves).toBe(0);
});

test("Ctrl+Z hoàn tác trên sơ đồ, còn trong ô nhập thì để ô nhập tự xử lý; gõ liền một mạch là một lần hoàn tác", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const stepMenu = await openStepMenu(diagram, user, /^Thao tác bước 2/);
  await user.click(stepMenu.getByRole("menuitem", { name: "Xóa bước" }));
  await user.click(
    within(screen.getByRole("dialog", { name: "Xóa bước khỏi kịch bản?" })).getByRole("button", {
      name: "Xóa bước",
    }),
  );
  expect(diagram.queryByRole("button", { name: /Sao chép công thức/ })).not.toBeInTheDocument();
  await user.keyboard("{Control>}z{/Control}");
  expect(diagram.getByRole("button", { name: /^2\. Sao chép công thức/ })).toBeInTheDocument();
  await user.keyboard("{Control>}y{/Control}");
  expect(diagram.queryByRole("button", { name: /Sao chép công thức/ })).not.toBeInTheDocument();
  await user.keyboard("{Control>}z{/Control}");

  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detail.getByRole("button", { name: /^1\. Lời nhắn cho học viên:/ }));
  const message = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" })).getByLabelText(
    "Nội dung thông báo",
  );
  const original = (message as HTMLTextAreaElement).value;
  await user.type(message, " Dùng SUM.");
  // Ctrl+Z trong ô nhập: sơ đồ không hoàn tác (chữ vẫn còn trên khối)
  await user.keyboard("{Control>}z{/Control}");
  expect(detail.getByRole("button", { name: /Dùng SUM\./ })).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Hoàn tác" }));
  expect(detail.getByRole("button", { name: /^1\. Lời nhắn cho học viên:/ })).toHaveAccessibleName(
    new RegExp(original.slice(0, 20)),
  );
  expect(detail.queryByRole("button", { name: /Dùng SUM\./ })).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("Đã lưu"), {
    timeout: 4000,
  });
  expect(server.saves).toBe(0);
});

test("Mở chỗ cần sửa đưa con trỏ vào đúng ô lỗi; xóa khối lỗi thì lỗi biến mất sau lần lưu", async () => {
  const rangeIssue = (doc: AuthoringDoc): AuthoringIssue[] =>
    flatSteps(doc).some(({ step }) => step.blocks.some((b) => b.id === "b000007"))
      ? [
          {
            level: "error",
            code: "range_invalid",
            path: "/groups/0/steps/1/blocks/1/range",
            message: "Địa chỉ không phải vùng liền kề kiểu A1.",
            block_id: "b000007",
          },
        ]
      : [];
  const { server } = setup({ issues: rangeIssue });
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: /1 lỗi cần sửa/ }));
  const problems = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
  await user.click(problems.getByRole("button", { name: "Đến chỗ sửa" }));
  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 2" }));
  const field = config.getByLabelText("Địa chỉ vùng ô (A1)");
  expect(field).toHaveAttribute("aria-invalid", "true");
  await waitFor(() => expect(field).toHaveFocus());

  const detail = within(screen.getByRole("region", { name: "Nội dung bước 2" }));
  await user.click(detail.getByRole("button", { name: "Xóa khối 2: Chọn vùng" }));
  await user.click(
    within(screen.getByRole("dialog", { name: /^Xóa / })).getByRole("button", { name: "Xóa khối" }),
  );
  await saveNow(server, user);
  expect(screen.queryByRole("button", { name: /lỗi cần sửa/ })).not.toBeInTheDocument();
});

test("nhân bản khối: bản sao đứng ngay sau, mã khối mới; khối Yêu cầu bước không nhân bản được", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  expect(detail.queryByRole("button", { name: "Nhân bản khối 1" })).not.toBeInTheDocument();
  await user.click(detail.getByRole("button", { name: "Nhân bản khối 2" }));
  expect(detail.getAllByRole("button", { name: /^\d+\. / })).toHaveLength(6);
  await saveNow(server, user);
  const blocks = flatSteps(server.doc as AuthoringDoc)[0]?.step.blocks ?? [];
  const [, original, copy] = blocks;
  expect({ ...copy, id: original?.id }).toEqual(original);
  expect(copy?.id).toMatch(BLOCK_ID);
  expect(copy?.id).not.toBe(original?.id);
});

test("biểu mẫu Câu hỏi, Xác nhận, Kiểm chứng và tùy chọn vào luồng của Chọn vùng lưu đúng khối", async () => {
  const { server } = setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  const detail = await openStep(diagram, /^3\. Dòng TỔNG CỘNG/, 3);
  const add = async (kind: RegExp) => {
    await user.click(detail.getByRole("button", { name: "Thêm khối" }));
    const dialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 3" }));
    await user.click(dialog.getByRole("radio", { name: kind }));
    await user.click(dialog.getByRole("button", { name: "Thêm khối" }));
    return within(screen.getByRole("region", { name: "Cấu hình khối bước 3" }));
  };

  let config = await add(/Câu hỏi trả lời trên Desktop/);
  await user.type(config.getByLabelText("Câu hỏi"), "Ô TỔNG CỘNG cột Bún là ô nào?");
  await user.type(config.getByLabelText("Câu trả lời đúng"), "C20");
  await user.type(config.getByLabelText("Lời khen khi đúng"), "Đúng.");
  await user.type(config.getByLabelText("Lời giải thích khi sai"), "Xem Hộp Tên.");

  config = await add(/Học viên bấm Đã xong/);
  expect(config.getByLabelText("Câu nhắc cạnh nút Đã xong")).toHaveValue(
    "Quan sát xong thì bấm Đã xong để tiếp tục.",
  );

  config = await add(/Kiểm chứng kết quả/);
  expect(config.getByText(/Bước cần đạt 1 điều kiện/)).toBeInTheDocument();

  // Vùng nguồn C9:F19 không vào luồng; bật "dẫn học viên chọn vùng này"
  await user.click(detail.getByRole("button", { name: /^3\. Chọn vùng: C9:F19/ }));
  config = within(screen.getByRole("region", { name: "Cấu hình khối bước 3" }));
  const guided = config.getByRole("checkbox", { name: /Dẫn học viên chọn vùng này/ });
  expect(guided).not.toBeChecked();
  await user.click(guided);

  await saveNow(server, user);
  const blocks = flatSteps(server.doc as AuthoringDoc)[2]?.step.blocks ?? [];
  expect(blocks.map((b) => b.kind)).toEqual([
    "task",
    "range",
    "range",
    "verify",
    "question",
    "confirm",
    "verify",
  ]);
  expect(blocks[4]).toMatchObject({
    prompt: "Ô TỔNG CỘNG cột Bún là ô nào?",
    answer: "C20",
    correct_message: "Đúng.",
    wrong_message: "Xem Hộp Tên.",
  });
  expect(blocks[2]).toMatchObject({ range: "C9:F19", role: "source", in_guide: true });
});

test("phiên bản có kịch bản sai lược đồ (không có tài liệu soạn) thì báo, không vẽ sơ đồ", async () => {
  const { api } = setup();
  api.on("GET", "/scripts/:id", version({ authoring: null }));
  renderApp(`/scripts/${VERSION_ID}`);
  expect(await screen.findByText(/không mở được trên trình soạn/)).toBeVisible();
  expect(screen.queryByRole("region", { name: "Sơ đồ kịch bản" })).not.toBeInTheDocument();
});

test("nguồn trích dẫn: thêm đoạn giáo trình, gắn vào gợi ý cấp 2, xóa nguồn đang dùng thì gỡ khỏi mọi bước", async () => {
  const { api, server } = setup();
  api.on("GET", "/textbooks/search", [
    {
      chunk_id: "55555555-5555-4555-8555-555555555555",
      textbook_id: "11111111-1111-4111-8111-111111111111",
      textbook_title: "Giáo trình Excel cơ bản",
      heading: "Chương 3 > Bài 22. Hàm SUM",
      page: 41,
      content: "Hàm SUM cộng các số trong vùng.",
      score: 7.5,
    },
  ]);
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  await user.click(screen.getByRole("tab", { name: /Nguồn trích dẫn/ }));
  const panel = within(screen.getByRole("region", { name: "Nguồn trích dẫn của bài" }));
  expect(panel.getByText("Dùng ở: Bước 1, Bước 2, Bước 3.")).toBeInTheDocument();

  await user.type(panel.getByLabelText("Từ khóa tìm trong giáo trình"), "ham sum");
  await user.click(panel.getByRole("button", { name: "Tìm" }));
  await user.click(await panel.findByRole("button", { name: "Thêm làm nguồn: Chương 3 > Bài 22. Hàm SUM" }));
  expect(panel.getByRole("button", { name: "Thêm làm nguồn: Chương 3 > Bài 22. Hàm SUM" })).toHaveTextContent(
    "Đã thêm",
  );

  await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(screen.getByRole("tab", { name: /Gợi ý/ }));
  const level2Btn = screen.getByRole("button", { name: /^Cấp 2 ·/ });
  if (level2Btn.getAttribute("aria-expanded") !== "true") await user.click(level2Btn);
  const level2 = within(screen.getByRole("group", { name: "Nguồn trích dẫn của gợi ý cấp 2" }));
  await user.click(
    level2.getByRole("checkbox", { name: "Giáo trình Excel cơ bản — Chương 3 > Bài 22. Hàm SUM, trang 41" }),
  );
  await saveNow(server, user);
  const saved = server.doc as AuthoringDoc;
  expect(saved.references?.[1]).toMatchObject({
    id: "ref_2",
    kind: "textbook",
    textbook_chunk_id: "55555555-5555-4555-8555-555555555555",
  });
  expect(flatSteps(saved)[0]?.step.hints?.["2"]?.reference_ids).toEqual(["ref_2"]);

  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  await user.click(screen.getByRole("tab", { name: /Nguồn trích dẫn/ }));
  const panelAgain = within(screen.getByRole("region", { name: "Nguồn trích dẫn của bài" }));
  await user.click(panelAgain.getByRole("button", { name: /^Xóa nguồn Yêu cầu của đề/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Xóa nguồn đang được dùng?" }));
  expect(dialog.getAllByRole("listitem").map((item) => item.textContent)).toEqual([
    "Bước 1",
    "Bước 2",
    "Bước 3",
  ]);
  await user.click(dialog.getByRole("button", { name: "Xóa nguồn" }));
  await saveNow(server, user);
  const after = server.doc as AuthoringDoc;
  expect(after.references?.map(({ id }) => id)).toEqual(["ref_2"]);
  expect(flatSteps(after).map(({ step }) => step.reference_ids)).toEqual([undefined, undefined, undefined]);
});

test("nguồn trích dẫn khi giáo trình chưa lập chỉ mục: tìm không thấy thì nhập tay, gắn vào bước", async () => {
  const { api, server } = setup();
  api.on("GET", "/textbooks/search", []);
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  await user.click(screen.getByRole("tab", { name: /Nguồn trích dẫn/ }));
  const panel = within(screen.getByRole("region", { name: "Nguồn trích dẫn của bài" }));
  await user.type(panel.getByLabelText("Từ khóa tìm trong giáo trình"), "định dạng số");
  await user.click(panel.getByRole("button", { name: "Tìm" }));
  expect(await panel.findByText(/Không tìm thấy đoạn nào/)).toBeInTheDocument();

  await user.click(panel.getByRole("button", { name: "+ Nguồn nhập tay" }));
  const addedTrigger = panel.getByRole("button", { name: /^Nguồn chưa có tên/ });
  const addedPanel = document.getElementById(addedTrigger.getAttribute("aria-controls") ?? "");
  if (!addedPanel) throw new Error("thiếu phần nội dung nguồn vừa thêm");
  const added = within(addedPanel);
  expect(added.getByLabelText("Loại nguồn")).toHaveValue("teacher_note");
  await user.type(added.getByLabelText("Tên nguồn"), "Ghi chú của giảng viên");
  await user.type(added.getByLabelText("Đoạn trích (tùy chọn)"), "SUM bỏ qua ô chữ.");
  await openStep(diagram, /^3\. Dòng TỔNG CỘNG/, 3);
  await user.click(screen.getByRole("tab", { name: /Gợi ý/ }));
  await user.click(
    within(screen.getByRole("group", { name: "Nguồn trích dẫn của bước" })).getByRole("checkbox", {
      name: "Ghi chú của giảng viên",
    }),
  );
  await saveNow(server, user);
  const saved = server.doc as AuthoringDoc;
  expect(saved.references?.[1]).toEqual({
    id: "ref_2",
    kind: "teacher_note",
    title: "Ghi chú của giảng viên",
    quote: "SUM bỏ qua ô chữ.",
  });
  expect(flatSteps(saved)[2]?.step.reference_ids).toEqual(["ref_task", "ref_2"]);
});

test("điều kiện toàn bài: thêm giữ công thức, lỗi vùng của Backend hiện đúng điều kiện, đề xuất vùng nguồn", async () => {
  const { server } = setup({
    issues: (doc) =>
      (doc.global_checks ?? []).flatMap((check, i) =>
        check.range === "F9:F" || !check.range
          ? [
              {
                level: "error" as const,
                code: check.range ? "range_invalid" : "field_missing",
                path: `/global_checks/${String(i)}/range`,
                message: check.range
                  ? "Địa chỉ 'F9:F' không phải một ô hoặc vùng liền kề kiểu A1."
                  : "Chưa nhập vùng.",
              },
            ]
          : [],
      ),
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  await user.click(screen.getByRole("tab", { name: /Điều kiện toàn bài/ }));
  const panel = within(screen.getByRole("region", { name: "Điều kiện toàn bài" }));
  expect(panel.getByLabelText("Vùng của điều kiện 1")).toHaveValue("C9:E19");
  expect(panel.getByLabelText("Loại điều kiện 1")).toHaveDisplayValue("Dữ liệu gốc không bị sửa");

  await user.click(panel.getByRole("button", { name: "+ Giữ công thức có sẵn" }));
  await user.type(panel.getByLabelText("Vùng của điều kiện 2"), "F9:F");
  await saveNow(server, user);
  expect(
    await panel.findByText("Địa chỉ 'F9:F' không phải một ô hoặc vùng liền kề kiểu A1."),
  ).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /1 lỗi cần sửa/ }));
  const problems = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
  expect(problems.getByText(/Điều kiện toàn bài trong mục Cả bài/)).toBeInTheDocument();
  await user.click(problems.getByRole("button", { name: "Đến chỗ sửa" }));

  await user.type(panel.getByLabelText("Vùng của điều kiện 2"), "19");
  await saveNow(server, user);
  expect(server.doc?.global_checks).toEqual([
    {
      type: "data_unchanged",
      id: "source_data_kept",
      range: "C9:E19",
      description: "Không sửa số liệu tiền Bún, Thịt, Cá.",
    },
    { type: "is_formula", range: "F9:F19" },
  ]);
  expect(panel.queryByRole("alert")).not.toBeInTheDocument();

  // Xóa điều kiện giữ dữ liệu: vùng nguồn C9:E9 của bước 1 thành đề xuất, bấm Thêm là có lại điều kiện
  await user.click(panel.getByRole("button", { name: "Xóa điều kiện toàn bài 1" }));
  await user.click(panel.getByRole("button", { name: "Thêm điều kiện giữ dữ liệu vùng C9:E9" }));
  await saveNow(server, user);
  expect(server.doc?.global_checks).toEqual([
    { type: "is_formula", range: "F9:F19" },
    { type: "data_unchanged", range: "C9:E9" },
  ]);
});

test("tổng quan bài, kỹ năng của bước và màn hình hoàn thành soạn được và lưu đúng", async () => {
  const { server } = setup({
    issues: (doc) =>
      ((doc.completion as { criteria?: { text: string }[] } | undefined)?.criteria ?? []).flatMap((c, i) =>
        c.text.trim()
          ? []
          : [
              {
                level: "error" as const,
                code: "field_missing",
                path: `/completion/criteria/${String(i)}/text`,
                message: "Chưa nhập nội dung tiêu chí hoàn thành.",
              },
            ],
      ),
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();

  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  const overview = within(screen.getByRole("region", { name: "Tổng quan bài" }));
  expect(overview.getByLabelText("Tên bài")).toHaveValue("Hàm tính tổng SUM");
  expect(overview.getByTestId("exercise-sheet")).toHaveTextContent("Trang tính mặc định của bài: Bài 01");
  await user.clear(overview.getByLabelText("Tóm tắt cho học viên"));
  await user.type(overview.getByLabelText("Tóm tắt cho học viên"), "Tính tổng bằng SUM.");
  await user.click(overview.getByRole("checkbox", { name: "Nhập liệu" }));
  await user.clear(overview.getByLabelText("Ghi chú cho người duyệt (tùy chọn)"));

  await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(screen.getByRole("tab", { name: /Khác/ }));
  const stepSkills = within(screen.getByRole("region", { name: "Kỹ năng của bước 1" }));
  expect(stepSkills.getByText(/Đang dùng kỹ năng của bài: Nhập liệu, Công thức cơ bản/)).toBeInTheDocument();
  await user.click(stepSkills.getByRole("checkbox", { name: "Hàm toán học và thống kê" }));

  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  await user.click(screen.getByRole("tab", { name: /Màn hình hoàn thành/ }));
  const completion = within(screen.getByRole("region", { name: "Màn hình hoàn thành" }));
  const firstCriterion = completion.getByRole("button", { name: /^Tính Tổng tiền bằng hàm SUM/ });
  if (firstCriterion.getAttribute("aria-expanded") !== "true") await user.click(firstCriterion);
  expect(completion.getByLabelText("Tiêu chí 1")).toHaveValue("Tính Tổng tiền bằng hàm SUM");
  await user.click(completion.getByRole("button", { name: "+ Thêm tiêu chí" }));
  const fourth = within(completion.getByRole("group", { name: "Các bước của tiêu chí 4" }));
  await user.click(fourth.getByRole("checkbox", { name: "3. Dòng TỔNG CỘNG" }));
  await user.click(fourth.getByRole("checkbox", { name: /^1\. Tổng tiền/ }));
  await saveNow(server, user);
  expect(await completion.findByText("Chưa nhập nội dung tiêu chí hoàn thành.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: /1 lỗi cần sửa/ }));
  expect(
    within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" })).getByRole(
      "button",
      { name: "Đến chỗ sửa" },
    ),
  ).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Đóng danh sách lỗi" }));

  await user.type(completion.getByLabelText("Tiêu chí 4"), "Không gõ tay kết quả");
  await saveNow(server, user);
  const saved = server.doc as AuthoringDoc;
  expect(saved.exercise).toEqual({
    title: "Hàm tính tổng SUM",
    summary: "Tính tổng bằng SUM.",
    sheet: "Bài 01",
    skills: ["data_entry", "formula_basics", "function_math_stat"],
  });
  expect(saved.meta).toEqual({ origin: "teacher" });
  expect(flatSteps(saved)[0]?.step.skills).toEqual(["function_math_stat"]);
  expect((saved.completion as { criteria: unknown[] }).criteria.at(-1)).toEqual({
    text: "Không gõ tay kết quả",
    step_ids: ["s1_first_total", "s3_grand_total"],
  });
});

test("kiểm trên đề và đáp án: lưu ngay rồi kiểm, kết quả theo khối và điều kiện toàn bài, không chặn lưu", async () => {
  const { api, server } = setup();
  const report = {
    compiled: true,
    issues: [],
    results: [
      {
        path: "/global_checks/0",
        block_id: null,
        step_id: null,
        type: "data_unchanged",
        state: "failed",
        message: "Điều kiện toàn bài không đạt trên file đề (changed).",
      },
      {
        path: "/groups/0/steps/0/blocks/4/criteria/0",
        block_id: "b000005",
        step_id: "s1_first_total",
        type: "is_formula",
        state: "passed",
        message: "Đạt trên đáp án, chưa đạt trên file đề.",
      },
      {
        path: "/groups/0/steps/0/blocks/4/criteria/2",
        block_id: "b000005",
        step_id: "s1_first_total",
        type: "value_equals",
        state: "no_data",
        message: "Không chấm được trên file đáp án: chưa có giá trị công thức.",
      },
      {
        path: "/groups/0/steps/1/blocks/2/criteria/0",
        block_id: "b000008",
        step_id: "s2_copy_down",
        type: "range_selected",
        state: "needs_excel",
        message: "Chỉ chấm được khi chạy thử trên Excel (Desktop).",
      },
    ],
    findings: [
      {
        level: "warning",
        path: "/groups/0/steps/2",
        message: "bước s3_grand_total: có số 12.500 không có trong bài",
      },
    ],
    diff_coverage: 1,
    counts: { passed: 1, failed: 1, needs_excel: 1, no_data: 1 },
  };
  api.on("POST", "/exercises/:id/script-draft/self-check", (_req, _params, body) => {
    expect((body as { edit_token: string }).edit_token).toBe(server.token);
    return report;
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();

  // Có thay đổi chưa lưu: bấm Kiểm tra thì lưu trước, kiểm đúng lần lưu đó và mở khu vực Chấm thử
  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  await user.click(
    within(screen.getByRole("region", { name: "Tổng quan bài" })).getByRole("checkbox", { name: "Lọc" }),
  );
  await user.click(screen.getByRole("button", { name: "Kiểm tra" }));
  const panel = within(await screen.findByRole("region", { name: "Kết quả kiểm trên đề và đáp án" }));
  expect(server.saves).toBe(1);
  expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/script-draft/self-check`)).toHaveLength(1);
  const counts = within(panel.getByRole("list", { name: "Số điều kiện theo kết quả" }));
  expect(counts.getByText(/Chưa đạt/)).toHaveTextContent("Chưa đạt: 1");
  expect(counts.getByText(/Cần kiểm trên Excel/)).toHaveTextContent("Cần kiểm trên Excel: 1");
  expect(panel.getByRole("list", { name: "Nhận xét khi tự kiểm" })).toHaveTextContent(
    "Bước 3 “Dòng TỔNG CỘNG”: bước s3_grand_total: có số 12.500 không có trong bài",
  );
  const rows = within(panel.getByRole("list", { name: "Điều kiện cần xem lại" })).getAllByRole("listitem");
  expect(rows.map((row) => row.textContent.split(":")[0])).toEqual([
    "✕ Chưa đạt Điều kiện toàn bài · Dữ liệu gốc không bị sửa",
    "? Không đủ dữ liệu Bước 1 “Tổng tiền ngày đầu tiên” · Giá trị đúng",
    "◎ Cần kiểm trên Excel Bước 2 “Sao chép công thức xuống các ngày còn lại” · Đã chọn đúng vùng",
  ]);

  // Mở khối từ danh sách: bước 1, thẻ khối Kiểm chứng mang kết quả tự kiểm của nó
  await user.click(within(rows[1] as HTMLElement).getByRole("button", { name: "Đến chỗ sửa" }));
  const detail = within(screen.getByRole("region", { name: "Nội dung bước 1" }));
  expect(detail.getByText("Tự kiểm: 1 Không đủ dữ liệu · 1 Đạt")).toBeInTheDocument();

  // Điều kiện toàn bài: kết quả ngay trên thẻ của điều kiện
  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  await user.click(screen.getByRole("tab", { name: /Điều kiện toàn bài/ }));
  const globals = within(screen.getByRole("region", { name: "Điều kiện toàn bài" }));
  expect(globals.getByText(/không đạt trên file đề \(changed\)/)).toBeInTheDocument();

  // Sửa sau lần kiểm: kết quả đánh dấu đã cũ; lưu vẫn chạy bình thường
  await user.click(screen.getByRole("tab", { name: /Tổng quan/ }));
  await user.click(
    within(screen.getByRole("region", { name: "Tổng quan bài" })).getByRole("checkbox", { name: "Lọc" }),
  );
  await user.click(diagram.getByRole("button", { name: /Chấm thử/ }));
  expect(
    within(screen.getByRole("region", { name: "Kết quả kiểm trên đề và đáp án" })).getByText(
      /đã sửa sau lần kiểm này/,
    ),
  ).toBeInTheDocument();
  await saveNow(server, user);
  expect(server.saves).toBe(2);
});

test("kiểm trên đề và đáp án khi bản đang soạn còn lỗi biên dịch: báo chưa kiểm được", async () => {
  const { api } = setup();
  api.on("POST", "/exercises/:id/script-draft/self-check", {
    compiled: false,
    issues: [
      { level: "error", code: "range_invalid", path: "/groups/0/steps/0/blocks/1/range", message: "Sai." },
    ],
    results: [],
    findings: [],
    diff_coverage: null,
    counts: { passed: 0, failed: 0, needs_excel: 0, no_data: 0 },
  });
  renderApp(COMPOSE);
  await canvas();
  await userEvent.setup().click(screen.getByRole("button", { name: "Kiểm tra" }));
  const panel = within(await screen.findByRole("region", { name: "Kết quả kiểm trên đề và đáp án" }));
  expect(panel.getByRole("alert")).toHaveTextContent("còn 1 lỗi nên chưa kiểm được trên file");
});

test("chấm thử file bài làm theo bản đang soạn: bước đang làm, mã lỗi, ô sai, phản hồi, mở đúng khối", async () => {
  const { api, server } = setup();
  const graded = (index: number, type: string, extra: Record<string, unknown> = {}) => ({
    index,
    type,
    status: "passed",
    code: null,
    cells: [],
    detail: "",
    path: `/groups/0/steps/0/blocks/4/criteria/${String(index)}`,
    block_id: "b000005",
    ...extra,
  });
  api.on("POST", "/exercises/:id/script-draft/try-out", (_req, _params, body) => {
    const form = body as FormData;
    expect(form.get("edit_token")).toBe(server.token);
    expect((form.get("file") as File).size).toBe(4); // jsdom không giữ tên file qua Request
    return {
      compiled: true,
      issues: [],
      report: {
        current_step_id: "s1_first_total",
        global_checks: [],
        steps: [
          {
            step_id: "s1_first_total",
            title: "Tổng tiền ngày đầu tiên",
            path: "/groups/0/steps/0",
            status: "failed",
            checks: [
              graded(0, "is_formula", { status: "failed", code: "hardcoded_value", cells: ["F9"] }),
              graded(1, "formula_uses_function"),
            ],
            feedback: [{ code: "hardcoded_value", message: "Hãy gõ công thức, đừng gõ kết quả." }],
          },
          {
            step_id: "s2_copy_down",
            title: "Sao chép công thức",
            path: "/groups/0/steps/1",
            status: "failed",
            checks: [],
            feedback: [],
          },
        ],
      },
    };
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /Chấm thử/ }));
  await user.click(screen.getByRole("tab", { name: /Chấm thử file bài làm/ }));
  const panel = within(screen.getByRole("region", { name: "Chấm thử file bài làm" }));
  expect(panel.getByRole("button", { name: "Chấm thử" })).toBeDisabled();
  await user.upload(
    panel.getByLabelText("File bài làm (.xlsx)"),
    new File(["xlsx"], "bai-lam.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }),
  );
  await user.click(panel.getByRole("button", { name: "Chấm thử" }));

  expect(await panel.findByText(/Học viên đang ở bước/)).toHaveTextContent("Tổng tiền ngày đầu tiên");
  const steps = within(panel.getByRole("list", { name: "Kết quả chấm từng bước" }));
  const first = within(steps.getAllByRole("listitem")[0] as HTMLElement);
  expect(first.getByTitle(/hardcoded_value/).closest("li")).toHaveTextContent("· ô F9");
  expect(first.getByRole("list", { name: /Phản hồi gia sư/ })).toHaveTextContent(
    "Gia sư nói: “Hãy gõ công thức, đừng gõ kết quả.”",
  );
  // Điều kiện đã đạt không liệt kê
  expect(first.queryByText(/Dùng hàm/)).not.toBeInTheDocument();

  await user.click(first.getByRole("button", { name: "Đến chỗ sửa" }));
  expect(screen.getByRole("region", { name: "Nội dung bước 1" })).toBeInTheDocument();
});

test("trang phiên bản: các lần chạy thử trên Excel và khối nào đã kiểm trên Excel", async () => {
  const { api } = setup();
  const check = (step: number, block: string, index: number, type: string, status: string) => ({
    index,
    type,
    status,
    path: `/groups/0/steps/${String(step)}/blocks/${block === "b000005" ? "4" : "2"}/criteria/${String(index)}`,
    block_id: block,
  });
  const run = (id: string, finished: string, steps: unknown[], done = false) => ({
    id,
    version_id: VERSION_ID,
    user_id: null,
    started_at: "2026-12-02T01:00:00Z",
    finished_at: finished,
    excel_build: "16.0.20326",
    ui_language: "en-US",
    results: { finished: done, steps, global_checks: [] },
  });
  api.on("GET", "/scripts/:id/preview-runs", [
    // Lần sau: bước 2 còn sai sao chép công thức
    run("r2", "2026-12-02T02:10:00Z", [
      {
        step_id: "s1_first_total",
        status: "passed",
        checks: [0, 1, 2].map((i) => check(0, "b000005", i, "x", "passed")),
      },
      {
        step_id: "s2_copy_down",
        status: "failed",
        checks: [
          check(1, "b000008", 0, "is_formula", "passed"),
          check(1, "b000008", 2, "formula_consistent", "failed"),
        ],
      },
      { step_id: "s3_grand_total", status: "not_reached", checks: [] },
    ]),
    // Lần trước: chỉ tới bước 1, chưa đạt
    run("r1", "2026-12-02T01:20:00Z", [
      {
        step_id: "s1_first_total",
        status: "failed",
        checks: [check(0, "b000005", 0, "is_formula", "failed")],
      },
    ]),
  ]);
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /Chạy thử/ }));
  const panel = within(await screen.findByRole("region", { name: "Chạy thử trên Excel" }));
  expect(await panel.findByText(/Đã đạt trên Excel/)).toHaveTextContent(
    "Đã đạt trên Excel: 4/12 điều kiện qua 2 lần chạy thử.",
  );
  const runs = within(panel.getByRole("list", { name: "Các lần chạy thử" })).getAllByRole("listitem");
  expect(runs[0]).toHaveTextContent("70 phút · Excel 16.0.20326, giao diện tiếng Anh · qua 1/3 bước");
  expect(runs[1]).toHaveTextContent("qua 0/1 bước");

  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  // Đạt ở lần sau thì tính đã kiểm, dù lần trước chưa đạt
  expect(
    within(screen.getByRole("region", { name: "Nội dung bước 1" })).getByText("Trên Excel: 3 Đạt"),
  ).toBeInTheDocument();
  await user.click(diagram.getByRole("button", { name: /^2\. Sao chép/ }));
  expect(
    within(screen.getByRole("region", { name: "Nội dung bước 2" })).getByText(
      "Trên Excel: 1 Chưa đạt · 1 Đạt",
    ),
  ).toBeInTheDocument();
});

// ---------------------------------------------------------------- mẫu kịch bản (GĐ9 bước 9.1)

const TEMPLATE_ID = "77777777-7777-4777-8777-777777777777";

function templateOf(kind: "steps" | "script", title: string, authoring: AuthoringDoc) {
  return {
    id: TEMPLATE_ID,
    kind,
    title,
    description: null,
    skills: [],
    step_count: flatSteps(authoring).length,
    created_by: null,
    created_by_name: "Giảng Viên B",
    created_at: "2026-12-03T03:00:00Z",
    archived_at: null,
    authoring,
  };
}

test("lưu bước đang chọn thành mẫu: chỉ bước đó và nguồn bước dùng, tên lấy theo bước", async () => {
  const { api } = setup();
  api.on("POST", "/script-templates", (_req, _params, body) =>
    json(
      { ...templateOf("steps", "", (body as { authoring: AuthoringDoc }).authoring), ...(body as object) },
      201,
    ),
  );
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  await openStep(diagram, /^1\. Tổng tiền/, 1);
  const more = await openMoreMenu(user);
  await user.click(more.getByRole("menuitem", { name: "Lưu thành mẫu" }));
  const dialog = screen.getByRole("dialog", { name: "Lưu thành mẫu" });
  expect(within(dialog).getByLabelText("Tên mẫu")).toHaveValue("Tổng tiền ngày đầu tiên");
  await user.click(within(dialog).getByRole("button", { name: "Lưu mẫu" }));
  expect(await screen.findByText("Đã lưu mẫu “Tổng tiền ngày đầu tiên”.")).toBeInTheDocument();
  const body = api.callsTo("POST", "/script-templates")[0]?.body as {
    kind: string;
    skills: string[];
    authoring: AuthoringDoc;
  };
  expect(body.kind).toBe("steps");
  expect(stepIds(body.authoring)).toEqual(["s1_first_total"]);
  expect(body.authoring.references?.map((ref) => ref.id)).toEqual(["ref_task"]);
  expect(body.skills).toEqual(["formula_basics", "function_math_stat"]);
});

test("dùng mẫu bước: chèn bản sao vào cuối nhóm với mã mới, mẫu gốc không đổi", async () => {
  const { api, server } = setup();
  const source = draftDoc();
  const authoring: AuthoringDoc = {
    format: "authoring/1",
    exercise: { sheet: "Bài 01" },
    groups: [{ id: "g1", sheet: "Bài 01", steps: [structuredClone(flatSteps(source)[2]!.step)] }],
  };
  const template = templateOf("steps", "Dòng tổng cộng", authoring);
  const original = structuredClone(template);
  api.on("GET", "/script-templates", [template]);
  api.on("GET", "/script-templates/:id", () => json(template));
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  const addMenu = await openAddStepMenu(user);
  await user.click(addMenu.getByRole("menuitem", { name: /Dùng mẫu/ }));
  const dialog = screen.getByRole("dialog", { name: "Dùng mẫu" });
  expect(await within(dialog).findByText("Dòng tổng cộng")).toBeInTheDocument();
  expect(dialog).toHaveTextContent("1 bước · Giảng Viên B");
  await user.click(within(dialog).getByRole("button", { name: "Dùng mẫu Dòng tổng cộng" }));
  expect(await screen.findByText("Đã thêm 1 bước từ mẫu “Dòng tổng cộng”.")).toBeInTheDocument();
  await saveNow(server, user);
  const ids = stepIds(server.doc);
  expect(ids).toEqual(["s1_first_total", "s2_copy_down", "s3_grand_total", "s3_grand_total_2"]);
  const blocks = flatSteps(server.doc as AuthoringDoc).flatMap(({ step }) => step.blocks.map((b) => b.id));
  expect(new Set(blocks).size).toBe(blocks.length);
  expect(template).toEqual(original);
});

test("dùng mẫu cả bài khi đã có bước: hỏi lại, đồng ý thì bản đang soạn thành bản sao của mẫu", async () => {
  const { api, server } = setup();
  const authoring = draftDoc();
  authoring.groups[0]!.steps = authoring.groups[0]!.steps.slice(0, 1);
  delete authoring.exercise.title;
  api.on("GET", "/script-templates", [templateOf("script", "Khung bài SUM", authoring)]);
  api.on("GET", "/script-templates/:id", () => json(templateOf("script", "Khung bài SUM", authoring)));
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  const addMenu = await openAddStepMenu(user);
  await user.click(addMenu.getByRole("menuitem", { name: /Dùng mẫu/ }));
  await user.click(await screen.findByRole("button", { name: "Dùng mẫu Khung bài SUM" }));
  const confirm = await screen.findByRole("dialog", { name: "Thay bản đang soạn bằng mẫu?" });
  await user.click(within(confirm).getByRole("button", { name: "Thay bằng mẫu" }));
  expect(
    await screen.findByText("Bản đang soạn đã thành bản sao của mẫu “Khung bài SUM”."),
  ).toBeInTheDocument();
  await saveNow(server, user);
  expect(stepIds(server.doc)).toEqual(["s1_first_total"]);
  expect(server.doc?.exercise.title).toBe(exercise().title);
});

// ------------------------------------------- sao chép sang bài khác, nhập/xuất JSON (GĐ9 bước 9.2)

const OTHER_ID = "66666666-6666-4666-8666-666666666666";
const SHEET_B = "2. Bang_Ke_Ban_Hang";
const MOVED = "/groups/0/steps/0/blocks/1/range";

interface TransferBody {
  content: AuthoringDoc;
  sheet_map: Record<string, string>;
  range_map: Record<string, string>;
}

/**
 * Backend rà giả cho bài B (hai trang tính, không có "Bài 01"): chưa đổi trang tính thì lỗi ở trang mở đầu, nhóm
 * và vùng của khối; đổi rồi thì còn vùng ngoài vùng dữ liệu cho tới khi sửa địa chỉ.
 */
function transferServer(api: ReturnType<typeof setup>["api"]) {
  api.on("POST", "/exercises/:id/authoring-transfer-preview", (_req, _params, raw) => {
    const body = raw as TransferBody;
    const target = body.sheet_map["Bài 01"];
    const content = JSON.parse(
      target
        ? JSON.stringify(body.content).replaceAll('"Bài 01"', JSON.stringify(target))
        : JSON.stringify(body.content),
    ) as AuthoringDoc;
    content.exercise.title = "Bài B";
    const fixed = body.range_map[MOVED];
    if (fixed) (content.groups[0]!.steps[0]!.blocks[1] as { range: string }).range = fixed;
    const missing = (path: string, range: string | null) => ({
      path,
      sheet: "Bài 01",
      range,
      level: "error",
      message: "Trang tính “Bài 01” không có trong file đề, đáp án của bài này.",
    });
    const locations = !target
      ? [missing("/exercise/sheet", null), missing("/groups/0/sheet", null), missing(MOVED, "F9")]
      : fixed
        ? []
        : [
            {
              path: MOVED,
              sheet: target,
              range: "F9",
              level: "warning",
              message: "F9 ngoài vùng dữ liệu B2:I22.",
            },
          ];
    return {
      content,
      source_sheets: ["Bài 01"],
      starter_sheets: ["1. Thuc_Hanh_Tung_Buoc", SHEET_B],
      solution_sheets: ["1. Thuc_Hanh_Tung_Buoc", SHEET_B],
      locations,
      compiled_ok: true,
      issues: [],
    };
  });
}

test("nhập JSON của bài khác lệch trang tính: báo đúng từng chỗ, đổi trang tính và sửa địa chỉ rồi mới áp dụng", async () => {
  const { api, server } = setup();
  transferServer(api);
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  const source = draftDoc();
  await user.upload(
    screen.getByLabelText("Tệp kịch bản"),
    new File([JSON.stringify(source)], "bai-a.json", { type: "application/json" }),
  );
  const dialog = within(await screen.findByRole("dialog", { name: "Rà trước khi đưa vào bài này" }));
  expect(dialog.getByText("Nguồn: file “bai-a.json”.", { exact: false })).toBeInTheDocument();
  const list = within(await dialog.findByRole("list", { name: "Chỗ lệch" }));
  expect(list.getByText("Trang tính mở đầu của bài")).toBeInTheDocument();
  expect(list.getByText("Nhóm trang tính 1")).toBeInTheDocument();
  expect(list.getByText("Bước 1 “Tổng tiền ngày đầu tiên” · khối 2 · vùng")).toBeInTheDocument();
  expect(dialog.getByText(/3 lỗi, 0 cảnh báo/)).toBeInTheDocument();
  const apply = dialog.getByRole("button", { name: "Áp dụng vào bản đang soạn" });
  expect(apply).toBeDisabled();

  // Đổi trang tính: rà lại ngay, còn cảnh báo vùng ngoài vùng dữ liệu
  await user.selectOptions(dialog.getByLabelText("“Bài 01” của nguồn thành"), SHEET_B);
  expect(await dialog.findByText(/0 lỗi, 1 cảnh báo/)).toBeInTheDocument();
  expect(
    api.callsTo("POST", `/exercises/${EXERCISE_ID}/authoring-transfer-preview`).at(-1)?.body,
  ).toMatchObject({
    sheet_map: { "Bài 01": SHEET_B },
    range_map: {},
  });

  // Sửa địa chỉ tại chỗ: phải "Kiểm lại" mới áp dụng được
  const range = dialog.getByLabelText(`Địa chỉ mới (trang “${SHEET_B}”)`);
  await user.clear(range);
  await user.type(range, "F12");
  expect(apply).toBeDisabled();
  await user.click(dialog.getByRole("button", { name: "Kiểm lại" }));
  expect(await dialog.findByText("Không còn chỗ lệch", { exact: false })).toBeInTheDocument();
  expect(
    api.callsTo("POST", `/exercises/${EXERCISE_ID}/authoring-transfer-preview`).at(-1)?.body,
  ).toMatchObject({
    range_map: { [MOVED]: "F12" },
  });

  await waitFor(() => expect(apply).toBeEnabled());
  await user.click(apply);
  const confirm = await screen.findByRole("dialog", { name: "Thay bản đang soạn?" });
  await user.click(within(confirm).getByRole("button", { name: "Thay bản đang soạn" }));
  expect(
    await screen.findByText("Bản đang soạn đã thành tài liệu soạn từ file “bai-a.json”."),
  ).toBeInTheDocument();
  await saveNow(server, user);
  expect(server.doc?.exercise).toMatchObject({ title: "Bài B", sheet: SHEET_B });
  expect((server.doc?.groups[0]?.steps[0]?.blocks[1] as { range: string }).range).toBe("F12");
});

test("nhập file không phải tài liệu soạn thì báo lỗi, không mở hộp thoại", async () => {
  setup();
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  await user.upload(
    screen.getByLabelText("Tệp kịch bản"),
    new File([JSON.stringify(b22)], "kich-ban.json", { type: "application/json" }),
  );
  expect(await screen.findByRole("alert")).toHaveTextContent(
    /Không nhập được “kich-ban.json”: Đây là kịch bản chạy/,
  );
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
});

test("xuất JSON bản đang soạn và bản đã lưu", async () => {
  setup();
  const saved = vi.fn<(blob: Blob) => string>(() => "blob:tai-lieu-soan");
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: saved, revokeObjectURL: vi.fn() }));
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
  const view = renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  let more = await openMoreMenu(user);
  await user.click(more.getByRole("menuitem", { name: "Xuất tệp kịch bản" }));
  expect((click.mock.contexts[0] as HTMLAnchorElement).download).toBe("b22-ham-tinh-tong-tai-lieu-soan.json");
  expect(JSON.parse(await saved.mock.calls[0]![0].text())).toEqual(draftDoc());
  view.unmount();

  renderApp(`/scripts/${VERSION_ID}`);
  await canvas();
  more = await openMoreMenu(user);
  await user.click(more.getByRole("menuitem", { name: "Xuất tệp kịch bản" }));
  expect((click.mock.contexts[1] as HTMLAnchorElement).download).toBe(
    "b22-ham-tinh-tong-ban-1-tai-lieu-soan.json",
  );
  click.mockRestore();
});

test("sao chép phiên bản sang bài khác: chọn bài, trang soạn của bài đó rà tài liệu soạn của phiên bản", async () => {
  const { api } = setup();
  transferServer(api);
  api.on("GET", "/exercises", [
    exercise(),
    exercise({ id: OTHER_ID, code: "b09", title: "Bài B", sheet_name: SHEET_B }),
  ]);
  api.on("GET", "/exercises/:id", (_req, params) =>
    params.id === OTHER_ID
      ? exercise({ id: OTHER_ID, code: "b09", title: "Bài B", sheet_name: SHEET_B })
      : exercise(),
  );
  api.on("GET", "/exercises/:id/script-draft", () => json(null));
  const { router } = renderApp(`/scripts/${VERSION_ID}`);
  await canvas();
  const user = userEvent.setup();
  const more = await openMoreMenu(user);
  await user.click(more.getByRole("menuitem", { name: "Sao chép sang bài khác" }));
  const picker = within(screen.getByRole("dialog", { name: "Sao chép sang bài khác" }));
  expect(await picker.findByText("Bài B")).toBeInTheDocument();
  expect(picker.queryByText(exercise().title)).not.toBeInTheDocument();
  await user.click(picker.getByRole("button", { name: "Sao chép sang Bài B" }));

  await waitFor(() => expect(router.state.location.pathname).toBe(`/exercises/${OTHER_ID}/compose`));
  const dialog = within(await screen.findByRole("dialog", { name: "Rà trước khi đưa vào bài này" }));
  expect(dialog.getByText(/Nguồn: bản 1 của bài “Hàm tính tổng SUM”/)).toBeInTheDocument();
  expect(await dialog.findByText(/3 lỗi/)).toBeInTheDocument();
  const call = api.callsTo("POST", `/exercises/${OTHER_ID}/authoring-transfer-preview`)[0];
  expect((call?.body as TransferBody).content).toEqual(b22Doc);
  // Đã bỏ state khỏi lịch sử: tải lại trang không mở lại hộp thoại
  await waitFor(() => expect(router.state.location.state).toBeNull());
});

// ------------------------------------------------ gợi ý bước từ đề và đáp án (GĐ9 bước 9.3)

function suggestedStep(id: string, sheet: string | null, title: string) {
  return {
    sheet,
    task: "data",
    title,
    changes: [{ sheet: sheet ?? "Bài 01", kind: "value", range: "C4:C6", before: "trống", after: "số" }],
    step: {
      id,
      title,
      blocks: [
        { id: "b000001", kind: "task", text: `${title}.` },
        { id: "b000002", kind: "range", range: "C4:C6" },
        {
          id: "b000003",
          kind: "verify",
          criteria: [{ type: "value_equals", range: "C4:C6", expected: { from: "solution" } }],
        },
      ],
    },
  };
}

test("gợi ý từ đề/đáp án: bỏ chọn bước không cần, thêm phần còn lại vào đúng nhóm trang tính", async () => {
  const { api, server } = setup({ draft: null });
  api.on("GET", "/exercises/:id/step-suggestions", {
    total_changes: 4,
    steps: [
      suggestedStep("s1_data", null, "Nhập số lượng"),
      suggestedStep("s2_format", "Bài 01", "Tô màu tiêu đề"),
      suggestedStep("s3_data", "Bài 02", "Nhập bảng giá"),
    ],
    skipped: [
      {
        sheet: "Bài 02",
        kind: "row_inserted",
        range: "5:5",
        before: "",
        after: "chèn dòng",
        reason: "Chèn, xóa dòng/cột: thêm bằng khối Thao tác cấu trúc.",
      },
    ],
    global_checks: [{ type: "data_unchanged", sheet: "Bài 01", range: "B2:H3" }],
  });
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  const addMenu = await openAddStepMenu(user);
  await user.click(addMenu.getByRole("menuitem", { name: /Gợi ý từ đề\/đáp án/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Gợi ý bước từ đề và đáp án" }));
  const list = within(await dialog.findByRole("list", { name: "Bước gợi ý" }));
  expect(list.getAllByRole("checkbox")).toHaveLength(3);
  expect(list.getByText("Nhập số lượng").closest("li")).toHaveTextContent("trang “Bài 01” · 1 điều kiện");
  expect(dialog.getByText("1 thay đổi chưa thành bước")).toBeInTheDocument();
  await user.click(list.getByRole("checkbox", { name: /Tô màu tiêu đề/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm 2 bước" }));
  expect(await screen.findByText(/Đã thêm 2 bước gợi ý từ đề và đáp án/)).toBeInTheDocument();
  await saveNow(server, user);
  expect(server.doc?.groups.map((group) => [group.sheet, group.steps.map((step) => step.title)])).toEqual([
    ["Bài 01", ["Nhập số lượng"]],
    ["Bài 02", ["Nhập bảng giá"]],
  ]);
  // Kèm điều kiện giữ dữ liệu gốc, không thì bài làm ghi đè tiêu đề của đề vẫn được chấm đạt (L02)
  expect(server.doc?.global_checks).toEqual([{ type: "data_unchanged", sheet: "Bài 01", range: "B2:H3" }]);
});

// ------------------------------------------------ vào soạn khi bài đã có bản kịch bản (L03)

test("bài đã lưu bản mà không có bản soạn dở: hỏi sửa tiếp bản mới nhất, không mở trang trống", async () => {
  const { api, server } = setup({ draft: null });
  api.on("GET", "/exercises/:id/scripts", [
    version({ revision: 1 }),
    version({ id: NEW_VERSION_ID, revision: 2 }),
  ]);
  api.on("POST", "/exercises/:id/script-draft/from-version/:vid", () => {
    server.doc = draftDoc();
    server.token = "token-0";
    return {
      edit_token: "token-0",
      updated_at: "2026-11-28T03:00:00Z",
      format: "authoring/1",
      content: server.doc,
      base_version_id: NEW_VERSION_ID,
      saved_count: 0,
      compiled_ok: true,
      issues: [],
    };
  });
  const { router } = renderApp(COMPOSE);
  const user = userEvent.setup();
  expect(await screen.findByRole("heading", { name: "Bài này đã có kịch bản" })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Sơ đồ kịch bản" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Sửa tiếp bản 2" }));
  await canvas();
  expect(
    api.callsTo("POST", `/exercises/${EXERCISE_ID}/script-draft/from-version/${NEW_VERSION_ID}`),
  ).toHaveLength(1);
  expect(router.state.location.pathname).toBe(COMPOSE);
});

test("bài đã lưu bản: chọn soạn mới từ đầu thì mở trang trống", async () => {
  const { api } = setup({ draft: null });
  api.on("GET", "/exercises/:id/scripts", [version()]);
  renderApp(COMPOSE);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "Soạn mới từ đầu" }));
  await canvas();
  expect(screen.queryByRole("heading", { name: "Bài này đã có kịch bản" })).not.toBeInTheDocument();
});

const AI_JOB_ID = "99999999-9999-4999-8999-999999999999";

/** Hai bước gợi ý và bản AI viết lời bước đầu (bước sau giữ lời gợi ý, có ghi chú). */
function aiComposed(extraSteps: ReturnType<typeof suggestedStep>[] = []): AiStepSuggestionsResult {
  const plain = [
    suggestedStep("s1_data", null, "Nhập số lượng"),
    suggestedStep("s2_data", "Bài 02", "Nhập giá"),
    ...extraSteps,
  ];
  const steps = plain.map((item, index) => {
    if (index > 0) return item;
    const title = "Nhập số lượng hàng bán";
    const blocks = item.step.blocks.map((block) =>
      block.kind === "task" ? { ...block, text: "Bạn nhập số lượng vào C4:C6." } : block,
    );
    const hints = { "1": { text: "Số lượng là số đơn vị đã bán." }, "2": { text: "Gõ số." } };
    return { ...item, title, step: { ...item.step, title, blocks, hints } };
  });
  return {
    ordered: true,
    total_changes: steps.length,
    steps: steps as unknown as StepSuggestion[],
    skipped: [],
    ai: {
      model: "mo-hinh-thu",
      written: 1,
      notes: ["Bước “Nhập giá”: yêu cầu bước nhắc tới ô ngoài vùng của bước (Z9), giữ lời gợi ý."],
      calls: 1,
      duration_ms: 4200,
      prompt_tokens: 900,
      completion_tokens: 300,
    },
  };
}

function aiComposeJob(overrides: Partial<AiComposeJob> = {}): AiComposeJob {
  return {
    id: AI_JOB_ID,
    exercise_id: EXERCISE_ID,
    user_id: "00000000-0000-4000-8000-000000000001",
    status: "done",
    phase: "write",
    done_calls: 2,
    total_calls: 2,
    result: aiComposed(),
    error_code: null,
    error_message: null,
    created_at: "2026-11-28T03:00:00Z",
    updated_at: "2026-11-28T03:00:04Z",
    finished_at: "2026-11-28T03:00:04Z",
    handled_at: null,
    ...overrides,
  };
}

function setupAi(draft: AuthoringDoc | null, available = true) {
  const setupResult = setup({ draft });
  const { api } = setupResult;
  let latest: AiComposeJob | null = null;
  const jobs = new Map<string, AiComposeJob>();
  let seq = 0;
  api.on("GET", "/ai/status", { available, model: available ? "mo-hinh-thu" : null });
  api.on("GET", "/exercises/:id/scripts", []);
  api.on("GET", "/exercises/:id/ai-compose-jobs/latest", () =>
    latest ? json(latest) : problem(404, "ai_compose_job_not_found", "Chưa có lượt soạn nào"),
  );
  api.on("POST", "/exercises/:id/ai-compose-jobs", () => {
    seq += 1;
    const created = aiComposeJob({ id: `99999999-9999-4999-8999-00000000000${String(seq)}` });
    latest = created;
    jobs.set(created.id, created);
    return json(created, 202);
  });
  api.on("GET", "/ai-compose-jobs/:job_id", (_req, params) => {
    const found = jobs.get(params.job_id!);
    return found ? json(found) : problem(404, "ai_compose_job_not_found", "Không tìm thấy công việc");
  });
  api.on("PUT", "/ai-compose-jobs/:job_id/review", (_req, params, body) => {
    const id = params.job_id!;
    const current = jobs.get(id) ?? (latest?.id === id ? latest : aiComposeJob({ id }));
    const updated: AiComposeJob = { ...current, review: body as AiComposeReview };
    jobs.set(id, updated);
    if (latest?.id === id) latest = updated;
    return json(updated);
  });
  api.on("POST", "/ai-compose-jobs/:job_id/handled", (_req, params) => {
    const id = params.job_id!;
    const handledAt = "2026-11-28T03:00:05Z";
    const current = jobs.get(id);
    if (current) jobs.set(id, { ...current, handled_at: handledAt });
    if (latest && latest.id === id) latest = { ...latest, handled_at: handledAt };
    return new Response(null, { status: 204 });
  });
  return {
    ...setupResult,
    setLatest: (job: AiComposeJob | null) => {
      latest = job;
      if (job) jobs.set(job.id, job);
    },
  };
}

test("soạn bằng AI: nút cạnh Soạn thủ công, bản trống thì AI soạn xong đưa thẳng vào sơ đồ", async () => {
  const { api, server } = setupAi(null);
  renderApp(`/exercises/${EXERCISE_ID}`);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("link", { name: "Soạn bằng AI" }));
  const board = await canvas();
  expect(await screen.findByText(/AI đã soạn 2 bước: 0 bước đã kiểm, 2 bước cần xem/)).toBeInTheDocument();
  expect(screen.getByText("1 chỗ giữ lời gợi ý gốc")).toBeInTheDocument();
  expect(board.getByRole("button", { name: /^1\. Nhập số lượng hàng bán/ })).toBeInTheDocument();
  await waitFor(() =>
    expect(api.callsTo("PUT", `/ai-compose-jobs/99999999-9999-4999-8999-000000000001/review`)).toHaveLength(
      1,
    ),
  );
  await saveNow(server, user);
  const first = server.doc?.groups[0]?.steps[0];
  expect(first?.title).toBe("Nhập số lượng hàng bán");
  expect(first?.hints?.["1"]).toEqual({ text: "Số lượng là số đơn vị đã bán." });
  expect(server.doc?.groups.map((group) => group.sheet)).toEqual(["Bài 01", "Bài 02"]);
  expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/ai-compose-jobs`)).toHaveLength(1);

  // Đóng khung báo; hộp thoại gợi ý từ đề/đáp án không còn nút AI
  await user.click(screen.getByRole("button", { name: "Đóng" }));
  expect(screen.queryByText(/đã soạn 2 bước/)).not.toBeInTheDocument();
  api.on("GET", "/exercises/:id/step-suggestions", { total_changes: 0, steps: [], skipped: [] });
  const addMenu = await openAddStepMenu(user);
  await user.click(addMenu.getByRole("menuitem", { name: /Gợi ý từ đề\/đáp án/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Gợi ý bước từ đề và đáp án" }));
  await dialog.findByText(/không khác nhau/);
  expect(dialog.queryByRole("button", { name: /AI/ })).not.toBeInTheDocument();
});

test("soạn bằng AI khi bản đang soạn đã có bước: hỏi trước khi thêm vào cuối", async () => {
  const { server } = setupAi(draftDoc());
  const before = server.doc?.groups.flatMap((group) => group.steps).length ?? 0;
  renderApp(`/exercises/${EXERCISE_ID}`);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("link", { name: "Soạn bằng AI" }));
  await canvas();
  expect(
    await screen.findByText(new RegExp(`Bản đang soạn đã có ${String(before)} bước`)),
  ).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Thêm 2 bước AI soạn" }));
  expect(await screen.findByText(/AI đã soạn 2 bước: 0 bước đã kiểm, 2 bước cần xem/)).toBeInTheDocument();
  await saveNow(server, user);
  const titles = server.doc?.groups.flatMap((group) => group.steps.map((step) => step.title)) ?? [];
  expect(titles).toHaveLength(before + 2);
  expect(titles).toContain("Nhập số lượng hàng bán");
});

test("soạn bằng AI khi bản đang soạn đã có bước: thay các bước cũ, Hoàn tác lấy lại được", async () => {
  const { server } = setupAi(draftDoc());
  const before = server.doc?.groups.flatMap((group) => group.steps.map((step) => step.title)) ?? [];
  renderApp(`/exercises/${EXERCISE_ID}`);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("link", { name: "Soạn bằng AI" }));
  await canvas();
  await user.click(await screen.findByRole("button", { name: `Thay ${String(before.length)} bước cũ` }));
  expect(await screen.findByText(/AI đã soạn 2 bước/)).toBeInTheDocument();
  await saveNow(server, user);
  const titles = () => server.doc?.groups.flatMap((group) => group.steps.map((step) => step.title)) ?? [];
  expect(titles()).toHaveLength(2);
  expect(titles()).toContain("Nhập số lượng hàng bán");

  await user.click(screen.getByRole("button", { name: /Hoàn tác/ }));
  await saveNow(server, user);
  expect(titles()).toEqual(before);
});

test("soạn bằng AI: máy chủ chưa cấu hình AI thì không có nút; AI lỗi thì báo và thử lại được", async () => {
  setupAi(null, false);
  const first = renderApp(`/exercises/${EXERCISE_ID}`);
  await screen.findByRole("link", { name: "Soạn thủ công" });
  expect(screen.queryByRole("link", { name: "Soạn bằng AI" })).not.toBeInTheDocument();
  first.unmount();

  const { api } = setupAi(null);
  let calls = 0;
  api.on("POST", "/exercises/:id/ai-compose-jobs", () => {
    calls += 1;
    return calls === 1
      ? json(
          aiComposeJob({
            id: "99999999-9999-4999-8999-000000000091",
            status: "failed",
            result: null,
            error_code: "ai_failed",
            error_message: "Dịch vụ AI đang quá tải",
          }),
          202,
        )
      : json(aiComposeJob({ id: "99999999-9999-4999-8999-000000000092" }), 202);
  });
  renderApp(`/exercises/${EXERCISE_ID}`);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("link", { name: "Soạn bằng AI" }));
  expect(await screen.findByText("Dịch vụ AI đang quá tải")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Thử lại" }));
  expect(await screen.findByText(/đã soạn 2 bước/)).toBeInTheDocument();
});

test("soạn bằng AI: vào trang thấy việc đang chạy thì theo dõi tiếp, không tạo việc mới và tải lại không thêm hai lần", async () => {
  const { api, server, setLatest } = setupAi(null);
  const running = aiComposeJob({
    id: AI_JOB_ID,
    status: "running",
    phase: "write",
    done_calls: 2,
    total_calls: 5,
    result: null,
    finished_at: null,
  });
  const finished = aiComposeJob({ id: AI_JOB_ID });
  setLatest(running);
  api.on("GET", "/ai-compose-jobs/:job_id", () => {
    setLatest(finished);
    return json(finished);
  });

  const first = renderApp(COMPOSE);
  await canvas();
  expect(await screen.findByText(/AI đang viết lời \(2\/5 bước\)/)).toBeInTheDocument();
  expect(screen.getByText(/có thể rời trang, quay lại vẫn còn/)).toBeInTheDocument();
  expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/ai-compose-jobs`)).toHaveLength(0);

  expect(
    await screen.findByText(/AI đã soạn 2 bước: 0 bước đã kiểm, 2 bước cần xem/, {}, { timeout: 5000 }),
  ).toBeInTheDocument();
  const user = userEvent.setup();
  await saveNow(server, user);
  expect(flatSteps(server.doc!)).toHaveLength(2);
  first.unmount();

  // Tải lại trang khi việc gần nhất vẫn là kết quả cũ: không mở lại khung và không thêm lần hai
  renderApp(COMPOSE);
  const board = await canvas();
  await waitFor(() =>
    expect(
      api.callsTo("GET", `/exercises/${EXERCISE_ID}/ai-compose-jobs/latest`).length,
    ).toBeGreaterThanOrEqual(2),
  );
  expect(screen.queryByText(/đã soạn 2 bước/)).not.toBeInTheDocument();
  expect(board.getAllByRole("button", { name: /^\d+\. / })).toHaveLength(2);
});

test("soạn bằng AI: việc bị gián đoạn khi máy chủ khởi động lại thì hiện nút Soạn lại", async () => {
  const { setLatest } = setupAi(null);
  setLatest(
    aiComposeJob({
      id: "99999999-9999-4999-8999-000000000088",
      status: "failed",
      result: null,
      error_code: "interrupted",
      error_message: "Máy chủ khởi động lại giữa chừng: bấm Soạn lại.",
    }),
  );
  renderApp(COMPOSE);
  await canvas();
  expect(await screen.findByText("Máy chủ khởi động lại giữa chừng: bấm Soạn lại.")).toBeInTheDocument();
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: "Soạn lại" }));
  expect(await screen.findByText(/AI đã soạn 2 bước: 0 bước đã kiểm, 2 bước cần xem/)).toBeInTheDocument();
});

test("soạn bằng AI với ordered=true: quay lại trang tính cũ vẫn giữ đúng thứ tự các nhóm", async () => {
  const { api, server, setLatest } = setupAi(null);
  api.on("POST", "/exercises/:id/ai-compose-jobs", () => {
    const created = aiComposeJob({
      id: "99999999-9999-4999-8999-000000000077",
      result: aiComposed([suggestedStep("s3_data", "Bài 01", "Tổng hợp lại")]),
    });
    setLatest(created);
    return json(created, 202);
  });
  renderApp(`/exercises/${EXERCISE_ID}`);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("link", { name: "Soạn bằng AI" }));
  await canvas();
  expect(await screen.findByText(/AI đã soạn 3 bước: 0 bước đã kiểm, 3 bước cần xem/)).toBeInTheDocument();
  await saveNow(server, user);
  expect(server.doc?.groups.map((group) => group.sheet)).toEqual(["Bài 01", "Bài 02", "Bài 01"]);
});

// ------------------------------------------------ màn hình duyệt bài AI soạn (GĐ5)

function reviewedAiFixture() {
  const s1: AiStepSuggestion = {
    sheet: "Bài 01",
    task: "data",
    title: "Nhập số lượng",
    changes: [{ sheet: "Bài 01", kind: "value", range: "C4:C6", before: "", after: "10" }],
    status: "checked",
    sources: [{ id: "d1", sheet: "Bài 01", text: "Câu 1: Nhập số lượng vào bảng." }],
    doubts: [],
    step: {
      id: "step_ai_1",
      title: "Nhập số lượng",
      blocks: [
        { id: "b100001", kind: "task", text: "Nhập số lượng theo bảng dữ liệu." },
        { id: "b100002", kind: "range", range: "C4:C6" },
        {
          id: "b100003",
          kind: "verify",
          criteria: [{ type: "value_equals", range: "C4:C6", expected: { from: "solution" } }],
        },
      ],
      hints: { "1": { text: "Gõ đúng số lượng." }, "2": { text: "Điền từng dòng." } },
    },
  };
  const s2: AiStepSuggestion = {
    sheet: "Bài 01",
    task: "formula",
    title: "Tính cột Phụ cấp",
    changes: [{ sheet: "Bài 01", kind: "formula", range: "E4:E6", before: "", after: "=IF(C4>=10,500,0)" }],
    status: "review",
    sources: [{ id: "d2", sheet: "Bài 01", text: "Câu 2: Tính cột Phụ cấp theo số lượng." }],
    doubts: ["Chưa nêu rõ mốc hưởng phụ cấp."],
    step: {
      id: "step_ai_2",
      title: "Tính cột Phụ cấp",
      blocks: [
        { id: "b200001", kind: "task", text: "Tính cột Phụ cấp." },
        { id: "b200002", kind: "range", range: "E4:E6" },
        { id: "b200003", kind: "verify", criteria: [{ type: "is_formula", range: "E4:E6" }] },
      ],
      hints: { "1": { text: "Dùng hàm điều kiện." }, "2": { text: "Sao chép xuống hết cột." } },
    },
  };
  const s3: AiStepSuggestion = {
    sheet: "Bài 02",
    task: "format",
    title: "Kẻ viền bảng",
    changes: [{ sheet: "Bài 02", kind: "border", range: "A1:D6", before: "", after: "viền mỏng" }],
    status: "review",
    sources: [],
    doubts: ["Không thấy câu đề nào yêu cầu bước này."],
    step: {
      id: "step_ai_3",
      title: "Kẻ viền bảng",
      blocks: [
        { id: "b300001", kind: "task", text: "Kẻ viền mảnh cho toàn bộ bảng." },
        { id: "b300002", kind: "verify", criteria: [{ type: "border", range: "A1:D6", sides: ["outline"] }] },
      ],
    },
  };
  const optionalItem: AiOptionalStep = {
    sheet: "Bài 01",
    task: "layout",
    title: "Chỉnh độ rộng cột",
    changes: [{ sheet: "Bài 01", kind: "col_width", range: "C:C", before: "8.4", after: "15" }],
    status: "review",
    sources: [],
    doubts: [],
    reason: "Đề bài không yêu cầu đổi độ rộng cột.",
    step: {
      id: "step_opt_1",
      title: "Chỉnh độ rộng cột",
      blocks: [
        { id: "b400001", kind: "task", text: "Chỉnh lại độ rộng cột cho dễ đọc." },
        { id: "b400002", kind: "verify", criteria: [{ type: "row_col_size", cols: "C:C", autofit: true }] },
      ],
    },
  };
  const doc: AuthoringDoc = {
    format: "authoring/1",
    exercise: { title: "Bài duyệt AI", sheet: "Bài 01" },
    groups: [
      { id: "g1", sheet: "Bài 01", steps: [structuredClone(s1.step), structuredClone(s2.step)] },
      { id: "g2", sheet: "Bài 02", steps: [structuredClone(s3.step)] },
    ],
  };
  const result: AiStepSuggestionsResult = {
    ordered: true,
    total_changes: 3,
    steps: [s1, s2, s3],
    skipped: [],
    lesson_doubts: ["Kiểm tra lại thứ tự câu 2 và câu 3."],
    uncovered: [
      { id: "d9", sheet: "Bài 01", text: "Câu 4: In thử trang đầu.", reason: "Không lưu trên file." },
    ],
    optional: [optionalItem],
    ai: {
      model: "mo-hinh-thu",
      written: 3,
      notes: [],
      calls: 2,
      duration_ms: 2100,
      prompt_tokens: 600,
      completion_tokens: 200,
    },
  };
  const job = aiComposeJob({
    id: AI_JOB_ID,
    result,
    handled_at: "2026-11-28T03:00:05Z",
    review: {
      steps: {
        step_ai_1: { suggestion: 0, seen: false },
        step_ai_2: { suggestion: 1, seen: false },
        step_ai_3: { suggestion: 2, seen: false },
      },
    },
  });
  return { doc, job };
}

test("duyệt bài AI: thêm bước gửi PUT review đúng mã rồi mới handled; PUT lỗi vẫn giữ bước và cho Thử lại", async () => {
  const existing = draftDoc();
  existing.groups[0]!.steps[0]!.id = "s1_data";
  const { api } = setupAi(existing);
  let failReview = true;
  api.on("PUT", "/ai-compose-jobs/:job_id/review", (_req, params, body) => {
    if (failReview) return problem(500, "internal_error", "Máy chủ tạm bận");
    return json(aiComposeJob({ id: params.job_id!, review: body as AiComposeReview }));
  });

  renderApp(`/exercises/${EXERCISE_ID}`);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("link", { name: "Soạn bằng AI" }));
  await canvas();
  await user.click(await screen.findByRole("button", { name: "Thêm 2 bước AI soạn" }));

  // PUT review lỗi: bước vẫn đã thêm, hiện thông báo nhẹ + Thử lại và CHƯA gọi handled
  expect(await screen.findByText(/Chưa lưu được nhãn duyệt/)).toBeInTheDocument();
  expect(api.callsTo("POST", "/ai-compose-jobs/99999999-9999-4999-8999-000000000001/handled")).toHaveLength(
    0,
  );
  const firstPut = api.callsTo("PUT", "/ai-compose-jobs/99999999-9999-4999-8999-000000000001/review")[0];
  expect(firstPut?.body).toEqual({
    steps: {
      s1_data_2: { suggestion: 0, seen: false },
      s2_data: { suggestion: 1, seen: false },
    },
  });

  // Bấm Thử lại: PUT thành công rồi mới gọi handled
  failReview = false;
  await user.click(screen.getByRole("button", { name: "Thử lại" }));
  await waitFor(() =>
    expect(api.callsTo("POST", "/ai-compose-jobs/99999999-9999-4999-8999-000000000001/handled")).toHaveLength(
      1,
    ),
  );
  expect(screen.queryByText(/Chưa lưu được nhãn duyệt/)).not.toBeInTheDocument();
});

test("duyệt bài AI: tải lại vẫn có nhãn, Bước tiếp theo, đánh dấu đã xem/bỏ đánh dấu và hoàn lại khi lỗi", async () => {
  const { doc, job } = reviewedAiFixture();
  const { api, setLatest } = setupAi(doc);
  setLatest(job);

  renderApp(COMPOSE);
  const board = await canvas();
  const user = userEvent.setup();

  // Tải lại trang vẫn có thanh tiến độ duyệt và nhãn từng bước dù khung báo đã đóng
  expect(await board.findByText("Còn 2 bước cần xem")).toBeInTheDocument();
  expect(board.getByText("Đã kiểm")).toBeInTheDocument();
  expect(board.getAllByText("Cần xem")).toHaveLength(2);

  // Bước 1 là checked: mặc định thu còn một dòng
  const reviewBox1 = within(screen.getByRole("region", { name: "AI soạn bước này" }));
  expect(reviewBox1.getByText("Phần mềm đã kiểm: lời giải đạt, làm sai bị bắt.")).toBeInTheDocument();

  // Nút Bước tiếp theo nhảy sang bước 2, rồi bước 3, rồi vòng lại bước 2
  await user.click(board.getByRole("button", { name: "Bước tiếp theo" }));
  expect(screen.getByRole("heading", { level: 1, name: /Bước 2: Tính cột Phụ cấp/ })).toBeInTheDocument();
  const reviewBox2 = within(screen.getByRole("region", { name: "AI soạn bước này" }));
  expect(reviewBox2.getByText("Câu 2: Tính cột Phụ cấp theo số lượng.")).toBeInTheDocument();
  expect(reviewBox2.getByText("Chưa nêu rõ mốc hưởng phụ cấp.")).toBeInTheDocument();

  await user.click(board.getByRole("button", { name: "Bước tiếp theo" }));
  expect(screen.getByRole("heading", { level: 1, name: /Bước 3: Kẻ viền bảng/ })).toBeInTheDocument();
  expect(
    within(screen.getByRole("region", { name: "AI soạn bước này" })).getByText(
      "Không tìm thấy câu đề nào cho bước này.",
    ),
  ).toBeInTheDocument();

  await user.click(board.getByRole("button", { name: "Bước tiếp theo" }));
  expect(screen.getByRole("heading", { level: 1, name: /Bước 2: Tính cột Phụ cấp/ })).toBeInTheDocument();

  // Đánh dấu đã xem → gửi seen=true, giảm còn 1 bước cần xem; bấm Bỏ đánh dấu → quay lại 2 bước cần xem
  await user.click(screen.getByRole("button", { name: "Đã xem, bước này ổn" }));
  expect(await board.findByText("Còn 1 bước cần xem")).toBeInTheDocument();
  expect(screen.getByText("Bạn đã xem bước này.")).toBeInTheDocument();
  await waitFor(() => expect(api.callsTo("PUT", `/ai-compose-jobs/${AI_JOB_ID}/review`)).toHaveLength(1));
  const putSeen = api.callsTo("PUT", `/ai-compose-jobs/${AI_JOB_ID}/review`)[0];
  expect((putSeen?.body as AiComposeReview).steps.step_ai_2?.seen).toBe(true);

  await user.click(screen.getByRole("button", { name: "Bỏ đánh dấu" }));
  expect(await board.findByText("Còn 2 bước cần xem")).toBeInTheDocument();

  // Lỗi khi đánh dấu đã xem: hoàn lại trạng thái Cần xem
  api.on("PUT", "/ai-compose-jobs/:job_id/review", () =>
    problem(500, "internal_error", "Không lưu được lúc này"),
  );
  await user.click(screen.getByRole("button", { name: "Đã xem, bước này ổn" }));
  expect(await screen.findByText("Không lưu được lúc này")).toBeInTheDocument();
  expect(board.getByText("Còn 2 bước cần xem")).toBeInTheDocument();
});

test("duyệt bài AI: nhờ AI viết lại gửi đúng thân, Giữ lời cũ không đổi gì, Dùng lời mới giữ khối sửa tay và Hoàn tác được", async () => {
  const { doc, job } = reviewedAiFixture();
  const { api, server, setLatest } = setupAi(doc);
  setLatest(job);

  const rewrittenOut: AiRewriteStepOut = {
    step: {
      id: "step_ai_2",
      title: "Tính phụ cấp nhân viên",
      blocks: [
        { id: "b200001", kind: "task", text: "Viết công thức tính phụ cấp theo mức quy định." },
        { id: "b200002", kind: "range", range: "E4:E6" },
        { id: "b200003", kind: "verify", criteria: [{ type: "is_formula", range: "E4:E6" }] },
      ],
      hints: {
        "1": { text: "Kiểm tra số lượng đạt từ 10 trở lên." },
        "2": { text: "Sao chép xuống hết cột." },
      },
    },
    issues: ["Nhắc thêm đơn vị tiền tệ nếu cần."],
    notes: [],
    model: "mo-hinh-thu",
    duration_ms: 900,
  };
  api.on("POST", "/exercises/:id/ai-rewrite-step", () => json(rewrittenOut));

  renderApp(COMPOSE);
  const board = await canvas();
  const user = userEvent.setup();
  await user.click(await board.findByRole("button", { name: /^2\. Tính cột Phụ cấp/ }));

  const reviewBox = within(screen.getByRole("region", { name: "AI soạn bước này" }));
  await user.click(reviewBox.getByRole("button", { name: "Nhờ AI viết lại" }));
  await user.click(reviewBox.getByRole("button", { name: "Ngắn hơn" }));
  await user.click(reviewBox.getByRole("button", { name: "Gửi AI viết lại" }));

  // Kiểm thân gửi lên máy chủ
  await waitFor(() =>
    expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/ai-rewrite-step`)).toHaveLength(1),
  );
  const sent = api.callsTo("POST", `/exercises/${EXERCISE_ID}/ai-rewrite-step`)[0]
    ?.body as AiRewriteStepRequest;
  expect(sent.request).toBe("Ngắn hơn");
  expect(sent.sheet).toBe("Bài 01");
  expect(sent.task).toBe("formula");
  expect(sent.sources).toEqual(["Câu 2: Tính cột Phụ cấp theo số lượng."]);
  expect(sent.outline?.map((item) => item.id)).toEqual(["step_ai_1", "step_ai_3"]);

  // Bảng so sánh hiện đúng phần đổi và issues còn lại
  expect(await reviewBox.findByText("Tính phụ cấp nhân viên")).toBeInTheDocument();
  expect(reviewBox.getByText("Còn chỗ cần xem")).toBeInTheDocument();
  expect(reviewBox.getByText("Nhắc thêm đơn vị tiền tệ nếu cần.")).toBeInTheDocument();

  // Giữ lời cũ: không đổi tên bước
  await user.click(reviewBox.getByRole("button", { name: "Giữ lời cũ" }));
  expect(screen.getByRole("heading", { level: 1, name: /Bước 2: Tính cột Phụ cấp/ })).toBeInTheDocument();

  // Gửi lại, sửa tay một khối khác rồi bấm Dùng lời mới: giữ sửa tay và Hoàn tác được
  await user.click(reviewBox.getByRole("button", { name: "Nhờ AI viết lại" }));
  await user.click(reviewBox.getByRole("button", { name: "Gửi AI viết lại" }));
  expect(await reviewBox.findByText("Tính phụ cấp nhân viên")).toBeInTheDocument();

  // Sửa tay khối Chọn vùng của bước 2 trong lúc bảng so sánh đang mở
  const stepContent = within(screen.getByRole("region", { name: "Nội dung bước 2" }));
  await user.click(stepContent.getAllByRole("button", { name: /Chọn vùng/ })[0]!);
  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 2" }));
  const rangeInput = config.getByLabelText("Địa chỉ vùng ô (A1)");
  await user.clear(rangeInput);
  await user.type(rangeInput, "E4:E12");

  await user.click(reviewBox.getByRole("button", { name: "Dùng lời mới" }));
  expect(
    await screen.findByRole("heading", { level: 1, name: /Bước 2: Tính phụ cấp nhân viên/ }),
  ).toBeInTheDocument();
  await saveNow(server, user);
  const updatedStep = server.doc?.groups[0]?.steps[1];
  expect(updatedStep?.title).toBe("Tính phụ cấp nhân viên");
  // Khối sửa tay E4:E12 vẫn được giữ nguyên
  expect(updatedStep?.blocks[1]).toMatchObject({ id: "b200002", range: "E4:E12" });

  // Hoàn tác khôi phục lại tên bước trước khi bấm Dùng lời mới
  await user.click(screen.getByRole("button", { name: "Hoàn tác" }));
  expect(
    await screen.findByRole("heading", { level: 1, name: /Bước 2: Tính cột Phụ cấp/ }),
  ).toBeInTheDocument();
});

test("duyệt bài AI: đổi bước khi đang chờ viết lại kết quả vẫn về đúng bước, và Hủy chờ bỏ qua kết quả muộn", async () => {
  const { doc, job } = reviewedAiFixture();
  const { api, setLatest } = setupAi(doc);
  setLatest(job);

  const resolvers: ((value: Response) => void)[] = [];
  api.on("POST", "/exercises/:id/ai-rewrite-step", () => {
    return new Promise<Response>((resolve) => {
      resolvers.push(resolve);
    });
  });

  renderApp(COMPOSE);
  const board = await canvas();
  const user = userEvent.setup();
  await user.click(await board.findByRole("button", { name: /^2\. Tính cột Phụ cấp/ }));

  const reviewBox = within(screen.getByRole("region", { name: "AI soạn bước này" }));
  await user.click(reviewBox.getByRole("button", { name: "Nhờ AI viết lại" }));
  await user.click(reviewBox.getByRole("button", { name: "Gửi AI viết lại" }));
  expect(reviewBox.getByRole("button", { name: "Đang nhờ AI viết lại…" })).toBeDisabled();

  // Đổi sang bước 3 trong khi bước 2 đang chờ
  await user.click(board.getByRole("button", { name: /^1\. Kẻ viền bảng/ }));
  expect(screen.getByRole("heading", { level: 1, name: /Bước 3: Kẻ viền bảng/ })).toBeInTheDocument();

  // Kết quả bước 2 về trong lúc đang đứng ở bước 3: không hiện nhầm ở bước 3
  await waitFor(() => expect(resolvers.length).toBeGreaterThanOrEqual(1));
  resolvers[0]?.(
    json({
      step: {
        id: "step_ai_2",
        title: "Tên mới bước 2",
        blocks: [{ id: "b200001", kind: "task", text: "Lời mới" }],
      },
      issues: [],
      notes: [],
      model: "mo-hinh-thu",
      duration_ms: 500,
    }),
  );
  expect(screen.queryByText("Tên mới bước 2")).not.toBeInTheDocument();

  // Quay lại bước 2: kết quả đã sẵn sàng đúng bước
  await user.click(board.getByRole("button", { name: /^2\. Tính cột Phụ cấp/ }));
  expect(await screen.findByText("Tên mới bước 2")).toBeInTheDocument();

  // Bấm Viết lại lần nữa rồi Hủy chờ: kết quả về muộn bị bỏ qua
  await user.click(screen.getByRole("button", { name: "Viết lại lần nữa" }));
  await user.click(screen.getByRole("button", { name: "Gửi AI viết lại" }));
  await waitFor(() => expect(resolvers.length).toBeGreaterThanOrEqual(2));
  await user.click(screen.getByRole("button", { name: "Hủy chờ" }));
  resolvers[1]?.(
    json({
      step: {
        id: "step_ai_2",
        title: "Kết quả về muộn",
        blocks: [{ id: "b200001", kind: "task", text: "Muộn" }],
      },
      issues: [],
      notes: [],
      model: "mo-hinh-thu",
      duration_ms: 500,
    }),
  );
  await waitFor(() => expect(screen.queryByText("Kết quả về muộn")).not.toBeInTheDocument());
});

test("báo cáo cả bài: mở lại từ menu, thêm việc đề không yêu cầu, kết quả cũ thiếu trường và AI tắt ẩn nút viết lại", async () => {
  const { doc, job } = reviewedAiFixture();
  const { server, setLatest } = setupAi(doc);
  setLatest(job);

  const firstView = renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();

  // Mở lại "Báo cáo AI soạn" từ menu ⋯
  const more = await openMoreMenu(user);
  await user.click(more.getByRole("menuitem", { name: "Báo cáo AI soạn" }));
  expect(await screen.findByText("AI đã soạn 3 bước: 1 bước đã kiểm, 2 bước cần xem.")).toBeInTheDocument();
  expect(screen.getByText("Cần xem ở cả bài (1)")).toBeInTheDocument();
  expect(screen.getByText("Câu đề chưa thành bước (1)")).toBeInTheDocument();
  expect(screen.getByText("Việc AI cho là đề không yêu cầu (1)")).toBeInTheDocument();

  // Thêm việc AI cho là đề không yêu cầu: chèn cuối, chọn bước đó, nút đổi thành Đã thêm
  await user.click(screen.getByText("Việc AI cho là đề không yêu cầu (1)"));
  const addOptBtn = screen.getByRole("button", { name: "Thêm bước này" });
  await user.click(addOptBtn);
  expect(screen.getByRole("button", { name: "Đã thêm" })).toBeDisabled();
  expect(screen.getByRole("heading", { level: 1, name: /Bước 4: Chỉnh độ rộng cột/ })).toBeInTheDocument();
  await saveNow(server, user);
  expect(flatSteps(server.doc!)).toHaveLength(4);
  firstView.unmount();

  // Kết quả cũ thiếu optional/lesson_doubts/status + AI tắt: vẫn hiện nhãn duyệt và ẩn nút viết lại
  const legacyJob = aiComposeJob({
    id: "99999999-9999-4999-8999-000000000055",
    handled_at: "2026-11-28T03:00:05Z",
    result: {
      ordered: true,
      total_changes: 1,
      steps: [
        {
          sheet: "Bài 01",
          task: "data",
          title: "Bước cũ",
          changes: [{ sheet: "Bài 01", kind: "value", range: "C4", before: "", after: "5" }],
          step: structuredClone(doc.groups[0]!.steps[0]!),
        },
      ],
      skipped: [],
      ai: {
        model: "mo-hinh-cu",
        written: 1,
        notes: [],
        calls: 1,
        duration_ms: 1000,
        prompt_tokens: 100,
        completion_tokens: 50,
      },
    },
    review: { steps: { step_ai_1: { suggestion: 0, seen: false } } },
  });
  const second = setupAi(doc, false);
  second.setLatest(legacyJob);
  renderApp(COMPOSE);
  const board2 = await canvas();
  expect(await board2.findByText("Còn 1 bước cần xem")).toBeInTheDocument();
  const box = within(screen.getByRole("region", { name: "AI soạn bước này" }));
  expect(box.getByRole("button", { name: "Đã xem, bước này ổn" })).toBeInTheDocument();
  expect(box.queryByRole("button", { name: "Nhờ AI viết lại" })).not.toBeInTheDocument();
});

test("đề và đáp án giống nhau thì không có gì để thêm", async () => {
  const { api } = setup();
  api.on("GET", "/exercises/:id/step-suggestions", { total_changes: 0, steps: [], skipped: [] });
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  const addMenu = await openAddStepMenu(user);
  await user.click(addMenu.getByRole("menuitem", { name: /Gợi ý từ đề\/đáp án/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Gợi ý bước từ đề và đáp án" }));
  expect(await dialog.findByText(/không khác nhau/)).toBeInTheDocument();
  expect(dialog.getByRole("button", { name: "Thêm 0 bước" })).toBeDisabled();
});

// ------------------------------------------------------------ khung 3 cột & giữ state (GĐ2)

test("Đến chỗ sửa mở đúng thẻ Gợi ý, Phản hồi khi sai và Cả bài rồi đặt con trỏ vào ô lỗi", async () => {
  const issues: AuthoringIssue[] = [
    {
      level: "error",
      code: "field_missing",
      path: "/groups/0/steps/0/hints/1/text",
      message: "Thiếu lời gợi ý cấp 1.",
    },
    {
      level: "error",
      code: "field_missing",
      path: "/global_checks/0/range",
      message: "Vùng điều kiện toàn bài trống.",
    },
  ];
  setup({ issues });
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();

  await user.click(screen.getByRole("button", { name: /2 lỗi cần sửa/ }));
  const problems = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
  const buttons = problems.getAllByRole("button", { name: "Đến chỗ sửa" });
  await user.click(buttons[0]!);
  expect(screen.getByRole("tab", { name: /Gợi ý/ })).toHaveAttribute("aria-selected", "true");
  await waitFor(() => expect(screen.getByLabelText("Lời gợi ý cấp 1")).toHaveFocus());

  await user.click(screen.getByRole("button", { name: /2 lỗi cần sửa/ }));
  const problemsAgain = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
  await user.click(problemsAgain.getAllByRole("button", { name: "Đến chỗ sửa" })[1]!);
  expect(screen.getByRole("tab", { name: /Điều kiện toàn bài/ })).toHaveAttribute("aria-selected", "true");
  await waitFor(() => expect(screen.getByLabelText("Vùng của điều kiện 1")).toHaveFocus());
});

test("đổi thẻ và đổi khối không làm mất chữ đang gõ trong ô tìm Hàm và file Chấm thử", async () => {
  setup();
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();

  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detail.getByRole("button", { name: "Thêm khối" }));
  const dialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(dialog.getByRole("radio", { name: /Nhập công thức/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm khối" }));

  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  await user.type(config.getByLabelText("Hàm"), "VLOO");

  // Đổi sang khối khác rồi quay lại khối Nhập công thức: chữ "VLOO" vẫn còn
  await user.click(detail.getByRole("button", { name: /^1\. Lời nhắn cho học viên:/ }));
  await user.click(detail.getByRole("button", { name: /^6\. Nhập công thức:/ }));
  expect(
    within(screen.getByRole("region", { name: "Cấu hình khối bước 1" })).getByLabelText("Hàm"),
  ).toHaveValue("VLOO");

  // Đổi sang thẻ Gợi ý rồi quay lại Nội dung: chữ "VLOO" vẫn còn
  await user.click(screen.getByRole("tab", { name: /Gợi ý/ }));
  await user.click(screen.getByRole("tab", { name: /Nội dung/ }));
  expect(
    within(screen.getByRole("region", { name: "Cấu hình khối bước 1" })).getByLabelText("Hàm"),
  ).toHaveValue("VLOO");
});

test("trang chỉ xem hiện đủ 4 thẻ bước + Cả bài chỉ đọc, và đổi nút chính theo lần chạy thử", async () => {
  const { api } = setup();
  const view = renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  // Chưa chạy thử: Chạy thử trên Desktop là nút chính, Gửi duyệt là nút phụ cạnh bên
  expect(screen.getByRole("button", { name: "Chạy thử trên Desktop" })).toHaveClass("btn--primary");
  expect(screen.getByRole("button", { name: "Gửi duyệt" })).not.toHaveClass("btn--primary");
  expect(screen.getByText("Học viên chưa thấy bài này")).toBeInTheDocument();

  // Đủ 4 thẻ của bước ở chế độ chỉ đọc và không có nút thêm/xóa
  await user.click(screen.getByRole("tab", { name: /Gợi ý/ }));
  const level1Trigger = screen.getByRole("button", { name: /^Cấp 1 ·/ });
  if (level1Trigger.getAttribute("aria-expanded") !== "true") await user.click(level1Trigger);
  expect(screen.getByLabelText("Lời gợi ý cấp 1")).toBeDisabled();
  await user.click(screen.getByRole("tab", { name: /Phản hồi khi sai/ }));
  expect(
    screen.getByRole("region", { name: "Phản hồi khi học viên làm sai của bước 1" }),
  ).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "+ Viết phản hồi cho lỗi khác" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("tab", { name: /Khác/ }));
  expect(screen.getByRole("region", { name: "Kỹ năng của bước 1" })).toBeInTheDocument();

  // Mục Cả bài ở chế độ chỉ đọc: mọi nút thêm/xóa đều ẩn
  await user.click(diagram.getByRole("button", { name: /Cả bài/ }));
  expect(screen.getByLabelText("Tên bài")).toBeDisabled();
  await user.click(screen.getByRole("tab", { name: /Điều kiện toàn bài/ }));
  expect(screen.queryByRole("button", { name: /Xóa điều kiện toàn bài/ })).not.toBeInTheDocument();
  await user.click(screen.getByRole("tab", { name: /Nguồn trích dẫn/ }));
  expect(screen.queryByRole("button", { name: "+ Nguồn nhập tay" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("tab", { name: /Màn hình hoàn thành/ }));
  expect(screen.queryByRole("button", { name: "+ Thêm tiêu chí" })).not.toBeInTheDocument();
  view.unmount();

  // Đã có 1 lần chạy thử: Gửi duyệt chuyển thành nút chính, Chạy thử thành nút phụ
  api.on("GET", "/scripts/:id/preview-runs", [
    {
      id: "r1",
      version_id: VERSION_ID,
      user_id: null,
      started_at: "2026-12-02T01:00:00Z",
      finished_at: "2026-12-02T01:10:00Z",
      excel_build: "16.0.20326",
      ui_language: "en-US",
      results: { finished: true, steps: [], global_checks: [] },
    },
  ]);
  renderApp(`/scripts/${VERSION_ID}`);
  await canvas();
  await waitFor(() => expect(screen.getByRole("button", { name: "Gửi duyệt" })).toHaveClass("btn--primary"));
  expect(screen.getByRole("button", { name: "Chạy thử trên Desktop" })).not.toHaveClass("btn--primary");
});

test("Soạn bằng AI trong menu Thêm bước chỉ hiện khi /ai/status bật, lỗi gọi API thì ẩn và không báo lỗi", async () => {
  const { api } = setup();
  // Chưa khai báo /ai/status (trả 404): không có mục Soạn bằng AI và không hiện thông báo lỗi
  const view = renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();
  let menu = await openAddStepMenu(user);
  expect(menu.queryByRole("menuitem", { name: /Soạn bằng AI/ })).not.toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  view.unmount();

  // Khi máy chủ có cấu hình AI: hiện mục Soạn bằng AI trong menu Thêm bước
  api.on("GET", "/ai/status", { available: true, model: "mo-hinh-thu" });
  renderApp(COMPOSE);
  await canvas();
  menu = await openAddStepMenu(user);
  expect(await menu.findByRole("menuitem", { name: /Soạn bằng AI/ })).toBeInTheDocument();
});

// ------------------------------------------------ form khối 1 cột, nâng cao, Accordion (GĐ3)

test("Đến chỗ sửa mở Tùy chọn nâng cao đang đóng và focus đúng ô lỗi bên trong", async () => {
  const doc = draftDoc();
  const firstNotice = doc.groups[0]?.steps[0]?.blocks[0] as { id: string; anchor?: { range: string } };
  firstNotice.anchor = { range: "ZZ" };
  const issues: AuthoringIssue[] = [
    {
      level: "error",
      code: "range_invalid",
      path: "/groups/0/steps/0/blocks/0/anchor",
      message: "Vị trí thông báo không hợp lệ.",
      block_id: firstNotice.id,
    },
  ];
  setup({ draft: doc, issues });
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();

  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  const advancedToggle = config.getByRole("button", { name: /Tùy chọn nâng cao/ });
  // Có lỗi bên trong nên Tùy chọn nâng cao tự mở sẵn
  expect(advancedToggle).toHaveAttribute("aria-expanded", "true");
  // Giảng viên tự đóng Tùy chọn nâng cao lại (không mất dữ liệu đã nhập)
  await user.click(advancedToggle);
  expect(advancedToggle).toHaveAttribute("aria-expanded", "false");
  expect(config.getByLabelText("Vị trí thông báo")).toHaveValue("ZZ");

  // Bấm "Đến chỗ sửa" từ danh sách lỗi: tự mở lại Tùy chọn nâng cao và focus vào ô Vị trí thông báo
  await user.click(screen.getByRole("button", { name: /1 lỗi cần sửa/ }));
  const problems = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
  await user.click(problems.getByRole("button", { name: "Đến chỗ sửa" }));
  expect(advancedToggle).toHaveAttribute("aria-expanded", "true");
  await waitFor(() => expect(config.getByLabelText("Vị trí thông báo")).toHaveFocus());
});

test("Đến chỗ sửa mở dòng Accordion tiêu chí đang đóng của Kiểm chứng và focus ô lỗi bên trong", async () => {
  const doc = draftDoc();
  const verifyBlock = doc.groups[0]?.steps[0]?.blocks[4] as {
    id: string;
    criteria: Record<string, unknown>[];
  };
  verifyBlock.criteria.push({ type: "formula_uses_function", range: "F9", functions: [] });
  const issues: AuthoringIssue[] = [
    {
      level: "error",
      code: "field_missing",
      path: "/groups/0/steps/0/blocks/4/criteria/3/functions",
      message: "Chưa nhập hàm cần kiểm tra.",
      block_id: verifyBlock.id,
    },
  ];
  setup({ draft: doc, issues });
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();

  // Đang đứng ở khối 1; bấm Đến chỗ sửa sẽ nhảy sang khối Kiểm chứng, mở đúng dòng Accordion bị lỗi và focus ô nhập
  await user.click(screen.getByRole("button", { name: /1 lỗi cần sửa/ }));
  const problems = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
  await user.click(problems.getByRole("button", { name: "Đến chỗ sửa" }));

  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  const badAccordion = config.getByRole("button", { name: /^Ô F9 dùng hàm yêu cầu/ });
  expect(badAccordion).toHaveAttribute("aria-expanded", "true");
  // Khối có hai tiêu chí cùng loại: ô được focus phải thuộc đúng dòng bị lỗi
  const badPanel = document.getElementById(badAccordion.getAttribute("aria-controls") ?? "");
  if (!badPanel) throw new Error("không thấy phần nội dung của dòng tiêu chí bị lỗi");
  const fnInput = within(badPanel).getByLabelText("Các hàm (cách nhau dấu phẩy)");
  await waitFor(() => expect(fnInput).toHaveFocus());

  // Đóng dòng Accordion rồi bấm Đến chỗ sửa lại: phải tự mở lại và focus tiếp
  await user.click(badAccordion);
  expect(badAccordion).toHaveAttribute("aria-expanded", "false");
  await user.click(screen.getByRole("button", { name: /1 lỗi cần sửa/ }));
  const problemsAgain = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
  await user.click(problemsAgain.getByRole("button", { name: "Đến chỗ sửa" }));
  expect(badAccordion).toHaveAttribute("aria-expanded", "true");
  await waitFor(() => expect(fnInput).toHaveFocus());
});

test("đóng mở Tùy chọn nâng cao không làm mất dữ liệu và bấm Chọn trên bảng tự mở ngăn kéo rộng", async () => {
  const { api } = setup();
  api.on("GET", "/exercises/:id/sheet-preview", {
    sheet: "Bài 01",
    sheet_names: ["Bài 01", "Bài 02"],
    range: "A1:F10",
    rows: 10,
    cols: 6,
    truncated: false,
    cells: [{ address: "F9", text: "100", bold: false, italic: false, number: true, wrap: false }],
    merged: [],
    col_widths: {},
    row_heights: {},
    hidden_rows: [],
    hidden_cols: [],
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();

  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detail.getByRole("button", { name: /^2\. Chọn vùng/ }));
  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));

  // Mở Tùy chọn nâng cao, nhập tên gọi gợi nhớ, đóng lại rồi mở lại: dữ liệu vẫn nguyên
  const advanced = config.getByRole("button", { name: /Tùy chọn nâng cao/ });
  if (advanced.getAttribute("aria-expanded") !== "true") await user.click(advanced);
  const labelInput = config.getByLabelText("Tên gọi gợi nhớ");
  await user.clear(labelInput);
  await user.type(labelInput, "Ô kết quả ngày đầu");
  await user.click(advanced);
  expect(advanced).toHaveAttribute("aria-expanded", "false");
  await user.click(advanced);
  expect(config.getByLabelText("Tên gọi gợi nhớ")).toHaveValue("Ô kết quả ngày đầu");

  // Bấm "Chọn trên bảng": tự mở ngăn kéo rộng với lưới Excel hiện ngay
  await user.click(config.getByRole("button", { name: "Chọn trên bảng" }));
  const wideDrawer = within(screen.getByRole("dialog", { name: "Khối đang chọn" }));
  expect(await wideDrawer.findByRole("table", { name: /Lưới Bài 01 · đề/ })).toBeInTheDocument();
});

// ------------------------------------------------ Gợi ý, Phản hồi, Cả bài, Chấm thử, khối mới (GĐ4)

test("khối mới thêm chưa tô đỏ ngay: hiện Cần điền, chỉ tô đỏ ô vừa rời hoặc khi bấm Kiểm tra", async () => {
  const { api } = setup();
  api.on("POST", "/exercises/:id/script-draft/self-check", {
    compiled: true,
    issues: [],
    results: [],
    findings: [],
    diff_coverage: null,
    counts: { passed: 0, failed: 0, needs_excel: 0, no_data: 0 },
  });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();

  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detail.getByRole("button", { name: "Thêm khối" }));
  const addDialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(addDialog.getByRole("radio", { name: /Câu hỏi trả lời trên Desktop/ }));
  await user.click(addDialog.getByRole("button", { name: "Thêm khối" }));

  const config = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  const promptInput = config.getByLabelText("Câu hỏi");
  const answerInput = config.getByLabelText("Câu trả lời đúng");
  // Khối mới chưa đụng tới: không tô đỏ, có nhãn nhỏ "Cần điền"
  expect(promptInput).not.toHaveAttribute("aria-invalid", "true");
  expect(answerInput).not.toHaveAttribute("aria-invalid", "true");
  expect(config.getAllByText("Cần điền").length).toBeGreaterThanOrEqual(2);

  // Rời ô Câu hỏi khi còn trống: chỉ ô Câu hỏi hiện đỏ, ô Câu trả lời đúng chưa đỏ
  await user.click(promptInput);
  await user.tab();
  expect(promptInput).toHaveAttribute("aria-invalid", "true");
  expect(answerInput).not.toHaveAttribute("aria-invalid", "true");

  // Bấm Kiểm tra: bỏ trạng thái khối mới, quay lại khối Câu hỏi thì lộ toàn bộ lỗi còn trống
  await user.click(screen.getByRole("button", { name: "Kiểm tra" }));
  await screen.findByRole("region", { name: "Kết quả kiểm trên đề và đáp án" });
  const detailAfter = await openStep(diagram, /^1\. Tổng tiền/, 1);
  await user.click(detailAfter.getByRole("button", { name: /^6\. Câu hỏi trả lời trên Desktop/ }));
  const configAfter = within(screen.getByRole("region", { name: "Cấu hình khối bước 1" }));
  expect(configAfter.getByLabelText("Câu trả lời đúng")).toHaveAttribute("aria-invalid", "true");
});

test("danh sách khối cột giữa hiện đường dẫn tiếng Việt cho khối Chọn chức năng thay vì mã TabHome", async () => {
  const doc = draftDoc();
  doc.groups[0]?.steps[0]?.blocks.push({
    id: "brib001",
    kind: "ribbon",
    control: "Bold",
    tab: "TabHome",
    label: "In đậm",
  });
  setup({ draft: doc });
  renderApp(COMPOSE);
  const diagram = await canvas();
  const detail = await openStep(diagram, /^1\. Tổng tiền/, 1);
  expect(detail.getByText("Trang đầu › Phông chữ")).toBeInTheDocument();
  expect(detail.queryByText(/TabHome · Bold/)).not.toBeInTheDocument();
});

test("Đến chỗ sửa tự mở mục Accordion đang đóng ở Gợi ý, Phản hồi khi sai, Nguồn trích dẫn và Màn hình hoàn thành", async () => {
  const doc = draftDoc();
  const step0 = doc.groups[0]?.steps[0];
  if (step0) {
    step0.feedback = [
      { code: "hardcoded_value", message: "Hãy dùng công thức." },
      { code: "wrong_value", message: "" },
    ];
  }
  const issues: AuthoringIssue[] = [
    {
      level: "error",
      code: "field_missing",
      path: "/groups/0/steps/0/hints/4/actions",
      message: "Thiếu thao tác ở gợi ý cấp 4.",
    },
    {
      level: "error",
      code: "field_missing",
      path: "/groups/0/steps/0/feedback/1/message",
      message: "Chưa nhập lời phản hồi 2.",
    },
    {
      level: "error",
      code: "field_missing",
      path: "/references/0/title",
      message: "Chưa nhập tên nguồn trích dẫn.",
    },
    {
      level: "error",
      code: "field_missing",
      path: "/completion/criteria/1/text",
      message: "Chưa nhập nội dung tiêu chí 2.",
    },
  ];
  setup({ draft: doc, issues });
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();

  async function jumpTo(index: number) {
    await user.click(screen.getByRole("button", { name: /4 lỗi cần sửa/ }));
    const pop = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" }));
    await user.click(pop.getAllByRole("button", { name: "Đến chỗ sửa" })[index]!);
  }

  // 1. Gợi ý cấp 4 (đang đóng mặc định)
  await jumpTo(0);
  expect(screen.getByRole("button", { name: /^Cấp 4 ·/ })).toHaveAttribute("aria-expanded", "true");
  await waitFor(() => expect(screen.getByLabelText("Lời gợi ý cấp 4")).toHaveFocus());

  // 2. Phản hồi khi sai mục 2 (đang đóng mặc định)
  await jumpTo(1);
  expect(screen.getByRole("button", { name: /Giá trị chưa đúng/ })).toHaveAttribute("aria-expanded", "true");
  await waitFor(() => expect(screen.getByLabelText("Lời phản hồi 2")).toHaveFocus());

  // 3. Nguồn trích dẫn mục 1 (đang đóng mặc định)
  await jumpTo(2);
  const refPanel = within(screen.getByRole("region", { name: "Nguồn trích dẫn của bài" }));
  const refTrigger = refPanel.getByRole("button", { name: /^Yêu cầu của đề/ });
  expect(refTrigger).toHaveAttribute("aria-expanded", "true");
  await waitFor(() => expect(refPanel.getByLabelText("Tên nguồn")).toHaveFocus());

  // 4. Màn hình hoàn thành tiêu chí 2 (đang đóng mặc định)
  await jumpTo(3);
  const compPanel = within(screen.getByRole("region", { name: "Màn hình hoàn thành" }));
  const crit2Input = compPanel.getByLabelText("Tiêu chí 2");
  expect(crit2Input.closest("[hidden]")).toBeNull();
  await waitFor(() => expect(crit2Input).toHaveFocus());
});

test("chấm thử đưa bước chưa đạt lên trước bước đã đạt", async () => {
  const { api } = setup();
  api.on("POST", "/exercises/:id/script-draft/try-out", () => ({
    compiled: true,
    issues: [],
    report: {
      current_step_id: "s2_copy_down",
      global_checks: [],
      steps: [
        {
          step_id: "s1_first_total",
          title: "Tổng tiền ngày đầu tiên",
          path: "/groups/0/steps/0",
          status: "passed",
          checks: [],
          feedback: [],
        },
        {
          step_id: "s2_copy_down",
          title: "Sao chép công thức",
          path: "/groups/0/steps/1",
          status: "failed",
          checks: [
            {
              index: 0,
              type: "formula_consistent",
              status: "failed",
              code: "inconsistent_formula",
              cells: ["F12"],
              detail: "",
              path: "/groups/0/steps/1/blocks/2/criteria/0",
              block_id: "b000008",
            },
          ],
          feedback: [],
        },
      ],
    },
  }));
  renderApp(COMPOSE);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /Chấm thử/ }));
  await user.click(screen.getByRole("tab", { name: /Chấm thử file bài làm/ }));
  const panel = within(screen.getByRole("region", { name: "Chấm thử file bài làm" }));
  await user.upload(
    panel.getByLabelText("File bài làm (.xlsx)"),
    new File(["xlsx"], "bai-lam.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }),
  );
  await user.click(panel.getByRole("button", { name: "Chấm thử" }));
  const list = await panel.findByRole("list", { name: "Kết quả chấm từng bước" });
  const items = Array.from(list.children);
  expect(items[0]).toHaveTextContent("Bước 2: Sao chép công thức");
  expect(items[0]).toHaveTextContent("Công thức không đồng nhất giữa các ô trong vùng");
  expect(items[1]).toHaveTextContent("Bước 1: Tổng tiền ngày đầu tiên");
});
