import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import b22 from "@schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json";
import type { Script, ScriptVersion } from "@/api/types";
import { installFakeApi, json, problem } from "@/test/fakeApi";
import { exercise, EXERCISE_ID, VERSION_ID } from "@/test/fixtures";
import { renderApp, signIn } from "@/test/renderApp";

import type { WorkingScriptDraft } from "./scriptApi";
import { validateScript } from "./scriptSchema";

const SCRIPT = b22 as unknown as Script;
const NEW_VERSION_ID = "88888888-8888-4888-8888-888888888888";
const COMPOSE = `/exercises/${EXERCISE_ID}/compose`;

function version(content = SCRIPT): ScriptVersion {
  return {
    id: VERSION_ID,
    exercise_id: EXERCISE_ID,
    revision: 1,
    status: "draft",
    origin: "teacher",
    created_at: "2026-11-21T03:00:00Z",
    content,
    self_check_report: {
      schema_ok: true,
      cross_reference_errors: [],
      errors: [],
      warnings: [],
      hint_text_issues: [],
    },
  };
}

function setup(content = SCRIPT) {
  const api = installFakeApi();
  api.on("GET", "/scripts/:id", version(content));
  api.on("GET", "/exercises/:id", exercise());
  api.on("GET", "/exercises/:id/sheet-preview", { sheet_names: ["Bài 01", "Bài 02"] });
  api.on("GET", "/exercises/:id/script-draft", json(null));
  api.on("POST", "/exercises/:id/scripts", (_req, _params, body) => {
    const { content: saved } = body as { content: Script };
    return { ...version(saved), id: NEW_VERSION_ID, revision: 2 };
  });
  signIn();
  return api;
}

async function canvas() {
  return within(await screen.findByRole("region", { name: "Sơ đồ kịch bản" }, { timeout: 5000 }));
}

async function addStep(user: ReturnType<typeof userEvent.setup>, title = "Quan sát dữ liệu") {
  await user.click(screen.getByRole("button", { name: "Thêm bước" }));
  const modal = within(screen.getByRole("dialog", { name: "Thêm bước vào quy trình" }));
  await user.type(modal.getByLabelText("Tên bước"), title);
  await user.type(modal.getByLabelText("Vùng ô"), "F16");
  await user.type(modal.getByLabelText("Yêu cầu dành cho học viên"), "Quan sát dữ liệu trong vùng làm bài.");
  await user.click(modal.getByRole("button", { name: "Tạo bước" }));
}

test("chỉ còn sơ đồ; chọn khối không mở các khu vực cấu hình cũ hoặc sửa dữ liệu", async () => {
  const api = setup();
  const { container } = renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  expect(diagram.getByRole("button", { name: /^1\. Tổng tiền/ })).toHaveAttribute("aria-current", "true");
  expect(container.querySelectorAll(".script-studio > section")).toHaveLength(1);
  for (const name of [
    "Cấu hình khối",
    "Chuỗi thao tác trên Excel",
    "Điều kiện qua bước",
    "Quy tắc chuyển bước",
  ]) {
    expect(screen.queryByRole("region", { name })).not.toBeInTheDocument();
  }
  for (const name of [
    "Tổng quan và kiểm tra",
    "Xem trước trang tính",
    "Chạy thử trên Excel",
    "Dùng mẫu",
    "Thiết lập bài",
  ]) {
    expect(screen.queryByRole("button", { name })).not.toBeInTheDocument();
  }
  expect(diagram.getByRole("button", { name: "Lưu sơ đồ" })).toBeDisabled();
  expect(
    api.calls.filter(({ method, path }) => method !== "GET" && !path.startsWith("/api/v1/auth/")),
  ).toEqual([]);
  // Chọn bước thì chỉ đọc danh sách trang tính của file đề (để node con chọn trang tính làm việc)
  const previews = api.callsTo("GET", `/exercises/${EXERCISE_ID}/sheet-preview`);
  expect(previews.every(({ search }) => search.includes("file=starter"))).toBe(true);
});

test("kéo đổi thứ tự và lưu thành bản mới, giữ nguyên dữ liệu và điều kiện của từng bước", async () => {
  const api = setup();
  const { router } = renderApp(`/scripts/${VERSION_ID}`);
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
  await userEvent.click(diagram.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(router.state.location.pathname).toBe(`/scripts/${NEW_VERSION_ID}`));
  const saved = api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)[0]?.body as {
    content: Script;
    parent_version_id: string;
  };
  expect(saved.parent_version_id).toBe(VERSION_ID);
  expect(saved.content).toEqual({ ...SCRIPT, steps: [SCRIPT.steps[2], SCRIPT.steps[0], SCRIPT.steps[1]] });
  expect(await screen.findByText("Đã lưu thành bản 2.")).toBeVisible();
});

test("thêm bước từ sơ đồ rồi lưu được mà không cần mở biểu mẫu cấu hình đã gỡ", async () => {
  const api = setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();
  await addStep(user);
  expect(diagram.getByRole("button", { name: "4. Quan sát dữ liệu" })).toHaveAttribute(
    "aria-current",
    "true",
  );
  await user.click(diagram.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toHaveLength(1));
  const saved = api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)[0]?.body as { content: Script };
  expect(validateScript(saved.content)).toEqual([]);
  expect(saved.content.steps.slice(0, 3)).toEqual(SCRIPT.steps);
  expect(saved.content.steps.at(-1)?.title).toBe("Quan sát dữ liệu");
});

test("đổi thứ tự bằng nút và bỏ thay đổi trở lại nguyên sơ đồ đã lưu", async () => {
  setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  await user.click(diagram.getByRole("button", { name: "Sau →" }));
  expect(diagram.getByRole("button", { name: /^2\. Tổng tiền/ })).toHaveAttribute("aria-current", "true");
  await user.click(diagram.getByRole("button", { name: "Bỏ thay đổi" }));
  expect(diagram.getByRole("button", { name: /^1\. Tổng tiền/ })).toHaveAttribute("aria-current", "true");
  expect(diagram.getByRole("button", { name: "Lưu sơ đồ" })).toBeDisabled();
});

test("xóa bước từ nút trên thẻ có hộp thoại xác nhận và cập nhật lại sơ đồ", async () => {
  const api = setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  // Bấm nút xóa trên thẻ bước 2
  await user.click(diagram.getByRole("button", { name: /^Xóa bước 2/ }));
  const modal = within(screen.getByRole("dialog", { name: "Xóa bước khỏi kịch bản?" }));
  expect(modal.getByText(/Sao chép công thức/)).toBeInTheDocument();

  // Bấm Hủy thì không xóa
  await user.click(modal.getByRole("button", { name: "Hủy" }));
  expect(screen.queryByRole("dialog", { name: "Xóa bước khỏi kịch bản?" })).not.toBeInTheDocument();
  expect(diagram.getByRole("button", { name: /^2\. Sao chép công thức/ })).toBeInTheDocument();

  // Bấm xóa lại và xác nhận
  await user.click(diagram.getByRole("button", { name: /^Xóa bước 2/ }));
  const confirmModal = within(screen.getByRole("dialog", { name: "Xóa bước khỏi kịch bản?" }));
  await user.click(confirmModal.getByRole("button", { name: "Xóa bước" }));

  // Bước 3 cũ đôn lên thành bước 2
  expect(diagram.getByRole("button", { name: /^2\. Dòng TỔNG CỘNG/ })).toBeInTheDocument();
  expect(diagram.queryByRole("button", { name: /Sao chép công thức/ })).not.toBeInTheDocument();

  // Lưu sơ đồ sau khi xóa
  await user.click(diagram.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toHaveLength(1));
  const saved = api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)[0]?.body as { content: Script };
  expect(saved.content.steps).toHaveLength(2);
  expect(saved.content.steps.map((s) => s.id)).toEqual([SCRIPT.steps[0]?.id, SCRIPT.steps[2]?.id]);
});

test("khối Chọn vùng chọn được mọi trang tính của file đề; đổi trang tính thì bước sang nhóm trang đó", async () => {
  const api = setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /^2\. Sao chép công thức/ }));
  const detail = within(screen.getByRole("region", { name: /^Sơ đồ nội dung bước 2/ }));
  await user.click(detail.getAllByRole("button", { name: /Chọn vùng/ })[0]!);
  const config = within(screen.getByRole("region", { name: "Cấu hình node bước 2" }));
  const select = config.getByLabelText("Trang tính làm việc");
  // Danh sách lấy từ file đề (hai trang), không chỉ các trang đã có trong kịch bản
  expect(await within(select).findByRole("option", { name: "Bài 02" })).toBeInTheDocument();
  await user.selectOptions(select, "Bài 02");

  const lane = within(diagram.getByRole("region", { name: "Bài 02" }));
  expect(lane.getByRole("button", { name: /^1\. Sao chép công thức/ })).toHaveAttribute(
    "aria-current",
    "true",
  );
  expect(diagram.getByRole("button", { name: /^2\. Dòng TỔNG CỘNG/ })).toBeInTheDocument();

  await user.click(diagram.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toHaveLength(1));
  const saved = api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)[0]?.body as { content: Script };
  expect(validateScript(saved.content)).toEqual([]);
  expect(saved.content.sheet_groups).toEqual([
    { sheet: "Bài 01", step_ids: [SCRIPT.steps[0]?.id, SCRIPT.steps[2]?.id] },
    { sheet: "Bài 02", step_ids: [SCRIPT.steps[1]?.id] },
  ]);
});

test("đưa cả nhóm trang tính lên trước bằng nút hoặc kéo tên nhóm", async () => {
  const api = setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();
  // Một nhóm thì không có nút đổi thứ tự nhóm
  expect(diagram.queryByRole("button", { name: /^Đưa nhóm/ })).not.toBeInTheDocument();
  // Tạo nhóm Bài 02 bằng cách đổi trang tính ở khối Chọn vùng của bước 2
  await user.click(diagram.getByRole("button", { name: /^2\. Sao chép công thức/ }));
  const detail = within(screen.getByRole("region", { name: /^Sơ đồ nội dung bước 2/ }));
  await user.click(detail.getAllByRole("button", { name: /Chọn vùng/ })[0]!);
  const select = within(screen.getByRole("region", { name: "Cấu hình node bước 2" })).getByLabelText(
    "Trang tính làm việc",
  );
  await within(select).findByRole("option", { name: "Bài 02" });
  await user.selectOptions(select, "Bài 02");

  const lanes = () =>
    diagram
      .getAllByRole("region")
      .filter(
        (el) =>
          el.classList.contains("block-canvas__lane") &&
          el.getAttribute("aria-label") !== "Quy trình nội dung bước",
      );
  expect(lanes().map((el) => el.getAttribute("aria-label"))).toEqual(["Bài 01", "Bài 02"]);
  expect(diagram.getByRole("button", { name: "Đưa nhóm Bài 01 lên trước" })).toBeDisabled();
  await user.click(diagram.getByRole("button", { name: "Đưa nhóm Bài 02 lên trước" }));
  expect(lanes().map((el) => el.getAttribute("aria-label"))).toEqual(["Bài 02", "Bài 01"]);

  // Kéo tên nhóm Bài 01 thả vào nhóm Bài 02: Bài 01 về lại đầu
  const transfer = { setData: vi.fn(), effectAllowed: "none", dropEffect: "none" };
  const [first, second] = lanes();
  fireEvent.dragStart(within(second!).getByRole("heading", { name: /Bài 01/ }), { dataTransfer: transfer });
  fireEvent.dragOver(first!, { dataTransfer: transfer });
  fireEvent.drop(first!, { dataTransfer: transfer });
  expect(lanes().map((el) => el.getAttribute("aria-label"))).toEqual(["Bài 01", "Bài 02"]);
  await user.click(diagram.getByRole("button", { name: "Đưa nhóm Bài 02 lên trước" }));

  await user.click(diagram.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toHaveLength(1));
  const saved = api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)[0]?.body as { content: Script };
  expect(validateScript(saved.content)).toEqual([]);
  expect(saved.content.steps.map((s) => s.id)).toEqual([
    SCRIPT.steps[1]?.id,
    SCRIPT.steps[0]?.id,
    SCRIPT.steps[2]?.id,
  ]);
  expect(saved.content.sheet_groups?.map((g) => g.sheet)).toEqual(["Bài 02", "Bài 01"]);
});

test("sửa tên bước từ nút bút chì hoặc bấm đúp trên khối bước", async () => {
  const api = setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  await user.click(diagram.getByRole("button", { name: /^Sửa bước 2/ }));
  const modal = within(screen.getByRole("dialog", { name: "Sửa bước 2" }));
  const input = modal.getByLabelText("Tên bước");
  expect(input).toHaveValue(SCRIPT.steps[1]?.title);

  // Tên trống không lưu được
  await user.clear(input);
  await user.click(modal.getByRole("button", { name: "Lưu" }));
  expect(modal.getByText("Nhập tên bước.")).toBeInTheDocument();

  await user.type(input, "Chép công thức xuống");
  await user.click(modal.getByRole("button", { name: "Lưu" }));
  expect(screen.queryByRole("dialog", { name: "Sửa bước 2" })).not.toBeInTheDocument();
  expect(diagram.getByRole("button", { name: /^2\. Chép công thức xuống/ })).toBeInTheDocument();

  // Bấm đúp vào khối cũng mở hộp sửa; Hủy thì giữ nguyên
  await user.dblClick(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  await user.click(
    within(screen.getByRole("dialog", { name: "Sửa bước 1" })).getByRole("button", { name: "Hủy" }),
  );

  await user.click(diagram.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toHaveLength(1));
  const saved = api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)[0]?.body as { content: Script };
  expect(saved.content.steps.map((s) => s.title)).toEqual([
    SCRIPT.steps[0]?.title,
    "Chép công thức xuống",
    SCRIPT.steps[2]?.title,
  ]);
});

test("xóa bước đang chọn từ nút xóa trên thanh công cụ", async () => {
  setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  // Chọn bước 1
  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  expect(diagram.getByRole("button", { name: "Xóa bước" })).toBeInTheDocument();

  // Bấm nút Xóa bước trên thanh công cụ
  await user.click(diagram.getByRole("button", { name: "Xóa bước" }));
  const modal = within(screen.getByRole("dialog", { name: "Xóa bước khỏi kịch bản?" }));
  expect(modal.getByText(/Tổng tiền/)).toBeInTheDocument();
  await user.click(modal.getByRole("button", { name: "Xóa bước" }));

  // Bước 1 đã bị xóa, bước 2 cũ thành bước 1
  expect(diagram.getByRole("button", { name: /^1\. Sao chép công thức/ })).toBeInTheDocument();
  expect(diagram.queryByRole("button", { name: "Xóa bước" })).not.toBeInTheDocument();
});

test("xóa được bước có thẻ yêu cầu và vùng làm bài còn trống từ sơ đồ nội dung", async () => {
  const content = structuredClone(SCRIPT);
  const first = content.steps[0];
  if (!first) throw new Error("Thiếu bước mẫu");
  first.task = "";
  first.targets.cells = [];
  first.targets.ui = [];
  setup(content);
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  // Thẻ yêu cầu trống được tự điền bằng tên bước, nên xóa bằng nút Xóa bước của Sơ đồ kịch bản
  const deleteButton = diagram.getByRole("button", { name: "Xóa bước" });
  expect(deleteButton).toBeEnabled();
  await user.click(deleteButton);

  const confirmDialog = within(screen.getByRole("dialog", { name: "Xóa bước khỏi kịch bản?" }));
  await user.click(confirmDialog.getByRole("button", { name: "Xóa bước" }));
  expect(diagram.getByRole("button", { name: /^1\. Sao chép công thức/ })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: /^Sơ đồ nội dung bước 1/ })).not.toBeInTheDocument();
});

test("chọn bước mở sơ đồ nội dung quy trình và cấu hình dưới trang đồng bộ lên kịch bản", async () => {
  const api = setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  // Chọn bước 1 trên sơ đồ
  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));

  // Sơ đồ nội dung quy trình của bước 1 xuất hiện với các khối
  const detailRegion = screen.getByRole("region", { name: /^Sơ đồ nội dung bước 1/ });
  expect(detailRegion).toBeInTheDocument();
  // Sơ đồ nội dung lồng trong khung của bước đang chọn; bảng cấu hình thì nằm ngoài sơ đồ kịch bản
  const stepFrame = diagram.getByRole("button", { name: /^1\. Tổng tiền/ }).closest("li");
  expect(stepFrame).toHaveAttribute("data-expanded", "true");
  expect(stepFrame).toContainElement(detailRegion);
  const scriptRegion = screen.getByRole("region", { name: "Sơ đồ kịch bản" });
  expect(scriptRegion).not.toContainElement(screen.getByRole("region", { name: "Cấu hình node bước 1" }));
  const detail = within(detailRegion);
  expect(detail.getByRole("button", { name: /^1\. Thông báo thường:/ })).toBeInTheDocument();
  expect(detail.getAllByRole("button", { name: /Chọn vùng/ }).length).toBeGreaterThan(0);

  // Nút Thêm, Cấu hình, Xóa và icon đóng mở xuất hiện trên thanh công cụ
  expect(detail.getByRole("button", { name: "Thêm" })).toBeInTheDocument();
  expect(detail.getByRole("button", { name: "Cấu hình" })).toBeInTheDocument();
  const toggleBtn = detail.getByRole("button", { name: "Thu gọn sơ đồ nội dung" });
  expect(toggleBtn).toBeInTheDocument();

  // Bấm vào icon thu gọn có chuyển trạng thái mượt mà
  await user.click(toggleBtn);
  expect(detail.getByRole("button", { name: "Mở rộng sơ đồ nội dung" })).toBeInTheDocument();
  await user.click(detail.getByRole("button", { name: "Mở rộng sơ đồ nội dung" }));

  // Giao diện cấu hình riêng dưới trang cho node Thông báo thường đang chọn
  const configRegion = within(screen.getByRole("region", { name: "Cấu hình node bước 1" }));
  const messageInput = configRegion.getByLabelText("Nội dung thông báo");
  expect(messageInput).toHaveValue(SCRIPT.steps[0]?.task);

  await user.clear(messageInput);
  await user.type(messageInput, "Tính Tổng tiền bằng hàm SUM cho ngày đầu tiên.");

  // Node trên sơ đồ cập nhật tức thì
  expect(
    detail.getByRole("button", { name: /^1\. Thông báo thường: Tính Tổng tiền bằng hàm SUM/ }),
  ).toBeInTheDocument();

  // Lưu sơ đồ
  await user.click(diagram.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toHaveLength(1));
  const saved = api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)[0]?.body as { content: Script };
  expect(saved.content.steps[0]?.task).toBe("Tính Tổng tiền bằng hàm SUM cho ngày đầu tiên.");
});

test("thêm 3 loại node và cấu hình riêng dưới trang rồi xóa khối", async () => {
  setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  const detail = within(screen.getByRole("region", { name: /^Sơ đồ nội dung bước 1/ }));
  await user.click(detail.getByRole("button", { name: "Thêm" }));
  const addDialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));

  // Đúng 3 lựa chọn
  expect(addDialog.getByRole("radio", { name: /Hiển thị thông báo thường/ })).toBeInTheDocument();
  expect(addDialog.getByRole("radio", { name: /Chọn chức năng/ })).toBeInTheDocument();
  expect(addDialog.getByRole("radio", { name: /Chọn vùng/ })).toBeInTheDocument();

  // Thêm node Chọn chức năng
  await user.click(addDialog.getByRole("radio", { name: /Chọn chức năng/ }));
  await user.click(addDialog.getByRole("button", { name: "Thêm khối" }));

  // Dưới trang hiện giao diện cấu hình Chọn chức năng, hỗ trợ lọc Tiếng Việt / Tiếng Anh
  const configRegion = within(screen.getByRole("region", { name: "Cấu hình node bước 1" }));
  // Duyệt theo cột: Thẻ › Nhóm › Chức năng › Chức năng con
  await user.click(configRegion.getByRole("button", { name: "Tiếng Anh" }));
  const tabs = configRegion.getByRole("listbox", { name: "Tab" });
  expect(within(tabs).getByRole("option", { name: "Home" })).toBeInTheDocument();
  await user.click(configRegion.getByRole("button", { name: "Tiếng Việt" }));
  await user.click(
    within(configRegion.getByRole("listbox", { name: "Thẻ" })).getByRole("option", { name: "Trang đầu" }),
  );
  await user.click(
    within(configRegion.getByRole("listbox", { name: "Nhóm · Trang đầu" })).getByRole("option", {
      name: /^Ô/,
    }),
  );
  const commands = configRegion.getByRole("listbox", { name: "Chức năng · Ô" });
  await user.click(within(commands).getByRole("option", { name: /^Menu định dạng ô/ }));
  const inside = configRegion.getByRole("listbox", { name: /^Bên trong · Menu định dạng ô/ });
  await user.click(within(inside).getByRole("option", { name: /^Ẩn và hiện/ }));
  await user.click(
    within(configRegion.getByRole("listbox", { name: /^Bên trong · Ẩn và hiện/ })).getByRole("option", {
      name: /^Ẩn cột/,
    }),
  );
  expect(detail.getByRole("button", { name: /Chọn chức năng: Ẩn cột/ })).toBeInTheDocument();

  const searchInput = configRegion.getByLabelText("Tìm chức năng Excel");
  await user.clear(searchInput);
  await user.type(searchInput, "In đậm");
  await user.click(configRegion.getByRole("button", { name: /Bold/ }));
  expect(detail.getByRole("button", { name: /Chọn chức năng: In đậm/ })).toBeInTheDocument();

  // Xóa node vừa thêm
  await user.click(detail.getByRole("button", { name: "Xóa" }));
  const confirmDialog = within(screen.getByRole("dialog", { name: "Xóa Chọn chức năng" }));
  await user.click(confirmDialog.getByRole("button", { name: "Xóa khối" }));

  expect(detail.queryByRole("button", { name: /Chọn chức năng: In đậm/ })).not.toBeInTheDocument();
  expect(detail.getByText("4 khối quy trình")).toBeInTheDocument();
});

test("mở hướng dẫn chạy thử bản kịch bản trên Desktop", async () => {
  setup();
  renderApp(`/scripts/${VERSION_ID}`);
  await canvas();
  const user = userEvent.setup();

  await user.click(screen.getByRole("button", { name: /Chạy thử trên Desktop/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Chạy thử trên Desktop" }));
  expect(
    dialog.getByText(String.raw`.venv\Scripts\python -m tutor_desktop --version ` + VERSION_ID),
  ).toBeInTheDocument();
  const [closeButton] = dialog.getAllByRole("button", { name: "Đóng" }).slice(-1);
  if (!closeButton) throw new Error("thiếu nút Đóng");
  await user.click(closeButton);
  expect(screen.queryByRole("dialog", { name: "Chạy thử trên Desktop" })).not.toBeInTheDocument();
});

test("thêm nhiều khối Red Flag vào một quy trình và cấu hình tiêu chí", async () => {
  const api = setup();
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
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  const detail = within(screen.getByRole("region", { name: /^Sơ đồ nội dung bước 1/ }));
  const addGate = async () => {
    await user.click(detail.getByRole("button", { name: "Thêm" }));
    return within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  };
  let dialog = await addGate();
  await user.click(dialog.getByRole("radio", { name: /Red Flag/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm khối" }));

  const config = within(screen.getByRole("region", { name: "Cấu hình node bước 1" }));
  expect(config.getByText(/Cổng kiểm soát luồng/)).toBeInTheDocument();
  expect(config.getByText(/Đang bật: 1 tiêu chí/)).toBeInTheDocument();
  // Thêm thủ công: chọn nhóm rồi loại, form mở ngay
  await user.click(config.getByRole("tab", { name: "Thêm thủ công" }));
  await user.click(config.getByRole("option", { name: "Công thức" }));
  await user.click(config.getByRole("button", { name: /\+ Là công thức/ }));
  expect(config.getByText(/Đang bật: 2 tiêu chí/)).toBeInTheDocument();
  // Gộp ô thiếu vùng: báo cần sửa và không tính vào cờ
  await user.click(config.getByRole("option", { name: "Định dạng ô" }));
  await user.click(config.getByRole("button", { name: /\+ Gộp ô/ }));
  await user.clear(config.getByLabelText("Vùng ô"));
  expect(config.getByText("Cần sửa")).toBeInTheDocument();
  expect(config.getByText(/1 tiêu chí còn lỗi sẽ không được lưu/)).toBeInTheDocument();
  await user.type(config.getByLabelText("Vùng ô"), "a1:e1");
  expect(config.getByText(/Đang bật: 3 tiêu chí/)).toBeInTheDocument();
  await user.click(config.getByRole("button", { name: /Xóa tiêu chí Gộp ô · A1:E1/ }));
  expect(config.getByText(/Đang bật: 2 tiêu chí/)).toBeInTheDocument();

  // Lấy từ đáp án: hỏi Backend thay đổi trong vùng của cờ
  await user.click(config.getByRole("tab", { name: "Lấy từ đáp án" }));
  await user.click(config.getByRole("button", { name: "Tìm thay đổi trong vùng" }));
  await user.click(await config.findByRole("checkbox", { name: /Gộp ô · A1:E1/ }));
  await user.click(config.getByRole("button", { name: "Thêm 1 tiêu chí đã chọn" }));
  expect(config.getByText(/Đang bật: 3 tiêu chí/)).toBeInTheDocument();
  const asked = api.callsTo("GET", `/exercises/${EXERCISE_ID}/script-suggestions`)[0];
  expect(asked?.search).toMatch(/range=[A-Z]+\d+/);
  expect(detail.getByRole("button", { name: /Red Flag: Điểm kiểm tra/ })).toBeInTheDocument();

  // Thêm cờ thứ hai trong cùng quy trình
  dialog = await addGate();
  await user.click(dialog.getByRole("radio", { name: /Red Flag/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm khối" }));
  expect(detail.getAllByRole("button", { name: /Red Flag: Điểm kiểm tra/ })).toHaveLength(2);
});

test("nút + trên mũi tên chèn khối mới vào giữa hai khối", async () => {
  setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  const detail = within(screen.getByRole("region", { name: /^Sơ đồ nội dung bước 1/ }));
  const total = detail.getAllByRole("button", { name: /^\d+\. / }).length;
  await user.click(detail.getByRole("button", { name: "Chèn khối giữa khối 1 và 2" }));
  const dialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(dialog.getByRole("radio", { name: /Red Flag/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm khối" }));

  const cards = detail.getAllByRole("button", { name: /^\d+\. / });
  expect(cards).toHaveLength(total + 1);
  expect(cards[1]).toHaveAccessibleName(/^2\. Red Flag/);
});

test("khối thông báo có ô nhập vị trí hiển thị", async () => {
  setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  const detail = within(screen.getByRole("region", { name: /^Sơ đồ nội dung bước 1/ }));
  await user.click(detail.getByRole("button", { name: "Thêm" }));
  const addDialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(addDialog.getByRole("radio", { name: /Hiển thị thông báo thường/ }));
  await user.click(addDialog.getByRole("button", { name: "Thêm khối" }));

  const config = within(screen.getByRole("region", { name: "Cấu hình node bước 1" }));
  const position = config.getByLabelText("Vị trí thông báo");
  await user.type(position, "zz");
  expect(config.getByText(/Địa chỉ ô không hợp lệ/)).toBeInTheDocument();
  await user.clear(position);
  await user.type(position, "f9");
  expect(position).toHaveValue("F9");
  expect(config.getByText(/Thông báo hiện cạnh F9/)).toBeInTheDocument();
  expect(detail.getAllByText(/Tại .*F9/).length).toBeGreaterThan(0);
});

test("đổi thứ tự khối trên sơ đồ nội dung bằng nút và kéo thả", async () => {
  setup();
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();

  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  const detail = within(screen.getByRole("region", { name: /^Sơ đồ nội dung bước 1/ }));
  const cardNames = () =>
    detail
      .getAllByRole("button", { name: /^\d+\. / })
      .map((card) => card.getAttribute("aria-label")?.replace(/^\d+\. /, ""));
  const before = cardNames();
  expect(before.length).toBeGreaterThan(1);
  expect(detail.getByRole("button", { name: "Đưa khối 1 lên trước" })).toBeDisabled();

  await user.click(detail.getByRole("button", { name: "Đưa khối 1 ra sau" }));
  expect(cardNames()).toEqual([before[1], before[0], ...before.slice(2)]);

  // Kéo khối cuối thả vào trước khối đầu tiên
  const swapped = cardNames();
  const cards = detail.getAllByRole("button", { name: /^\d+\. / });
  const last = cards[cards.length - 1];
  const firstNode = cards[0]?.closest("li");
  if (!last || !firstNode) throw new Error("Thiếu khối");
  fireEvent.dragStart(last, { dataTransfer: { setData: () => undefined, effectAllowed: "" } });
  fireEvent.dragOver(firstNode, { clientX: 0, dataTransfer: { dropEffect: "" } });
  fireEvent.drop(firstNode, { clientX: 0 });
  const afterDrag = cardNames();
  expect(afterDrag).toEqual([swapped[swapped.length - 1], ...swapped.slice(0, -1)]);
});

test("bước mới tạo trên sơ đồ kịch bản bắt đầu không có node nào ở sơ đồ nội dung và chỉ có khi tự tạo", async () => {
  setup();
  renderApp(COMPOSE);
  await canvas();
  const user = userEvent.setup();

  // Tạo bước mới trên sơ đồ kịch bản
  await addStep(user, "Bước thực hành mới");

  // Sơ đồ nội dung ở dưới chưa có node nào
  const detailRegion = screen.getByRole("region", { name: /^Sơ đồ nội dung bước 1/ });
  const detail = within(detailRegion);
  expect(detail.getByText("0 khối quy trình")).toBeInTheDocument();
  expect(detail.queryByRole("list")).not.toBeInTheDocument();
  expect(detail.getByRole("button", { name: "Cấu hình" })).toBeDisabled();

  // Tự bấm + Thêm ở sơ đồ nội dung và chọn "Chọn vùng"
  await user.click(detail.getByRole("button", { name: "Thêm" }));
  const addDialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 1" }));
  await user.click(addDialog.getByRole("radio", { name: /Chọn vùng/ }));
  await user.click(addDialog.getByRole("button", { name: "Thêm khối" }));

  // Node mới xuất hiện và dưới trang mở giao diện cấu hình Chọn vùng
  expect(detail.getByText("1 khối quy trình")).toBeInTheDocument();
  expect(detail.getByRole("button", { name: /^1\. Chọn vùng:/ })).toBeInTheDocument();
  expect(detail.getByRole("button", { name: "Cấu hình" })).toBeEnabled();

  const configRegion = within(screen.getByRole("region", { name: "Cấu hình node bước 1" }));
  expect(configRegion.getByLabelText("Địa chỉ vùng ô (A1)")).toHaveValue("F16");
  expect(configRegion.getByRole("button", { name: "Tải bảng để chọn ô" })).toBeInTheDocument();
});

test("sơ đồ mới tự lưu dở và mở lại được với bước vừa thêm", async () => {
  const api = setup();
  let saved: WorkingScriptDraft | null = null;
  api.on("GET", "/exercises/:id/script-draft", () => json(saved));
  api.on("PUT", "/exercises/:id/script-draft", (_req, _params, body) => {
    const { content } = body as { content: Script };
    saved = {
      content,
      edit_token: "token-1",
      updated_at: "2026-11-21T03:00:00Z",
      format: "tutor-script/1",
      base_version_id: null,
      saved_count: 1,
      compiled_ok: false,
      issues: [],
    };
    return saved;
  });
  const view = renderApp(COMPOSE);
  await canvas();
  await addStep(userEvent.setup());
  await waitFor(() => expect(api.callsTo("PUT", `/exercises/${EXERCISE_ID}/script-draft`)).toHaveLength(1));
  // Bản nháp đã tự lưu nhưng vẫn lưu được thành bản kịch bản (trước đây nút bị mờ, không có đường lưu)
  await waitFor(() => expect(screen.getByRole("button", { name: /Lưu thành bản kịch bản/ })).toBeEnabled());
  view.unmount();
  renderApp(COMPOSE);
  const diagram = await canvas();
  expect(diagram.getByRole("button", { name: "1. Quan sát dữ liệu" })).toBeVisible();

  api.on("POST", "/exercises/:id/script-draft/finalize", (_req, _params, body) => {
    expect(body).toEqual({ edit_token: "token-1" });
    return { ...version(saved?.content ?? SCRIPT), id: NEW_VERSION_ID, revision: 1 };
  });
  await userEvent.setup().click(screen.getByRole("button", { name: /Lưu thành bản kịch bản/ }));
  await waitFor(() =>
    expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/script-draft/finalize`)).toHaveLength(1),
  );
  expect(await screen.findByText("Đã lưu thành bản 1.")).toBeVisible();
});

test("bước mất yêu cầu được tự điền, không chặn lưu", async () => {
  const content = structuredClone(SCRIPT);
  const first = content.steps[0];
  if (!first) throw new Error("Thiếu bước mẫu");
  first.task = "";
  const api = setup(content);
  renderApp(`/scripts/${VERSION_ID}`);
  await canvas();
  expect(screen.queryByRole("region", { name: "Chỗ cần sửa để lưu sơ đồ" })).not.toBeInTheDocument();
  await userEvent.setup().click(screen.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toHaveLength(1));
  const saved = api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)[0]?.body as { content: Script };
  expect(saved.content.steps[0]?.task).toBe(first.title);
});

test("bấm Lưu khi còn lỗi: chỉ ra bước lỗi, khối lỗi nhấp nhô, sửa xong thì lưu được", async () => {
  const content = structuredClone(SCRIPT);
  const first = content.steps[0];
  if (!first) throw new Error("Thiếu bước mẫu");
  // Chọn vùng lần hai ở giữa chuỗi mà không có Red Flag trước nó: Desktop không dẫn được
  first.guide = [
    { action: "select_cells", range: "F9", text: "Chọn ô F9." },
    { action: "click", control: "AutoSum", tab: "TabHome", text: "Bấm AutoSum." },
    { action: "select_cells", range: "F9", text: "Chọn lại ô F9." },
    { action: "click", control: "AutoSum", tab: "TabHome", text: "Bấm AutoSum lần nữa." },
  ];
  const api = setup(content);
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  await user.click(diagram.getByRole("button", { name: "Sau →" }));

  const save = screen.getByRole("button", { name: /Lưu sơ đồ/ });
  expect(save).toBeEnabled();
  expect(screen.getByRole("status")).toHaveTextContent(/Chưa lưu được: còn \d+ lỗi/);
  await user.click(save);
  expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toEqual([]);
  const problems = within(screen.getByRole("region", { name: "Chỗ cần sửa để lưu sơ đồ" }));
  expect(problems.getByText(/cần một khối Red Flag ngay trước nó/)).toBeInTheDocument();
  await user.click(problems.getByRole("button", { name: "Mở chỗ cần sửa" }));

  // Khối Chọn vùng thứ hai bị đánh dấu (nhấp nhô), ô địa chỉ vùng báo đỏ
  const detail = within(screen.getByRole("region", { name: /^Sơ đồ nội dung bước 2/ }));
  const third = detail.getByRole("button", { name: /^4\. Chọn vùng/ });
  expect(third.closest("li")).toHaveAttribute("data-invalid");
  await user.click(third);
  const config = within(screen.getByRole("region", { name: "Cấu hình node bước 2" }));
  expect(config.getByLabelText("Địa chỉ vùng ô (A1)")).toHaveAttribute("aria-invalid", "true");

  // Chèn Red Flag ngay trước khối đó: hết lỗi, lưu được
  await user.click(detail.getByRole("button", { name: "Chèn khối giữa khối 3 và 4" }));
  const dialog = within(screen.getByRole("dialog", { name: "Thêm khối mới vào Bước 2" }));
  await user.click(dialog.getByRole("radio", { name: /Red Flag/ }));
  await user.click(dialog.getByRole("button", { name: "Thêm khối" }));
  expect(screen.queryByRole("region", { name: "Chỗ cần sửa để lưu sơ đồ" })).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Lưu sơ đồ" }));
  await waitFor(() => expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toHaveLength(1));
});

test("lỗi lưu giữ nguyên sơ đồ và cho thử lại", async () => {
  const api = setup();
  api.on("POST", "/exercises/:id/scripts", problem(500, "server_error", "Không lưu được sơ đồ."));
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const user = userEvent.setup();
  await user.click(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }));
  await user.click(diagram.getByRole("button", { name: "Sau →" }));
  await user.click(diagram.getByRole("button", { name: "Lưu sơ đồ" }));
  expect(await screen.findByText("Không lưu được sơ đồ.")).toBeVisible();
  expect(diagram.getByRole("button", { name: /^2\. Tổng tiền/ })).toBeVisible();
  expect(diagram.getByRole("button", { name: "Lưu sơ đồ" })).toBeEnabled();
});

test("không kéo khối sang nhóm trang tính khác", async () => {
  const content = structuredClone(SCRIPT);
  const last = content.steps[2];
  if (!last) throw new Error("Thiếu bước mẫu");
  last.targets.cells = last.targets.cells.map((cell) => ({ ...cell, sheet: "Bài 02" }));
  last.hints[2].highlight = last.hints[2].highlight.map((mark) =>
    mark.cells ? { cells: { ...mark.cells, sheet: "Bài 02" } } : mark,
  );
  const api = setup(content);
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  const first = diagram.getByRole("button", { name: /^1\. Tổng tiền/ });
  const other = diagram.getByRole("button", { name: /^1\. Dòng TỔNG CỘNG/ });
  const transfer = { setData: vi.fn(), effectAllowed: "none", dropEffect: "none" };
  fireEvent.dragStart(first, { dataTransfer: transfer });
  fireEvent.dragOver(other, { dataTransfer: transfer, clientX: 0 });
  fireEvent.drop(other, { dataTransfer: transfer, clientX: 0 });
  expect(diagram.getByRole("button", { name: "Lưu sơ đồ" })).toBeDisabled();
  expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/scripts`)).toEqual([]);
});

test("không hiện kết quả tự kiểm trên file của bản cũ: Web chỉ soạn quy trình", async () => {
  const api = setup();
  api.on("GET", "/scripts/:id", {
    ...version(),
    self_check_report: {
      schema_ok: true,
      cross_reference_errors: [],
      errors: [
        "bước s1_first_total, điều kiện 2 (value_equals): không đạt trên đáp án (wrong_value: F9 = 5)",
      ],
      warnings: [],
      hint_text_issues: [],
    },
  });
  renderApp(`/scripts/${VERSION_ID}`);
  const diagram = await canvas();
  expect(screen.queryByText(/Tự kiểm/)).not.toBeInTheDocument();
  expect(diagram.getByRole("button", { name: /^1\. Tổng tiền/ }).closest("li")).not.toHaveAttribute(
    "data-invalid",
  );
});
