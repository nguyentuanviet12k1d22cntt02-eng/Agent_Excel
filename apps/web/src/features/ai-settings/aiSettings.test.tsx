import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ADMIN, installFakeApi, problem, TEACHER } from "@/test/fakeApi";
import { renderApp, signIn } from "@/test/renderApp";

import type { AiSettings, AiSettingsUpdate } from "./aiSettingsApi";

const EMPTY: AiSettings = {
  source: "none",
  enabled: false,
  available: false,
  base_url: "",
  model: "",
  key_state: "missing",
  monthly_token_limit: 1_000_000,
  updated_at: null,
  updated_by_name: null,
  usage: {
    month: "2026-12",
    calls: 0,
    failed_calls: 0,
    prompt_tokens: 0,
    completion_tokens: 0,
    total_tokens: 0,
  },
};
const SAVED: AiSettings = {
  ...EMPTY,
  source: "database",
  enabled: true,
  available: true,
  base_url: "https://ai.test/v1",
  model: "mo-hinh-thu",
  key_state: "saved",
  updated_at: "2026-12-24T03:00:00Z",
  updated_by_name: "Quản Trị A",
};
const KEY = "khoa-bi-mat-123456";

function setup(initial: AiSettings) {
  const api = installFakeApi(ADMIN);
  let current = initial;
  api.on("GET", "/ai/settings", () => current);
  api.on("PUT", "/ai/settings", (_req, _params, body) => {
    const { api_key, ...rest } = body as AiSettingsUpdate;
    current = {
      ...current,
      ...rest,
      source: "database",
      key_state: api_key ? "saved" : current.key_state,
      available: rest.enabled,
    };
    return current;
  });
  api.on("DELETE", "/ai/settings/key", () => {
    current = { ...current, enabled: false, available: false, key_state: "missing" };
    return current;
  });
  signIn();
  renderApp("/ai-settings");
  return { api, user: userEvent.setup() };
}

test("lần đầu: phải nhập đủ khóa, địa chỉ, mô hình mới lưu được; lưu xong ô khóa trống lại", async () => {
  const { api, user } = setup(EMPTY);
  expect(await screen.findByText("Chưa có khóa")).toBeInTheDocument();
  const save = screen.getByRole("button", { name: "Lưu" });
  expect(save).toBeDisabled();
  expect(screen.getByRole("button", { name: "Thử kết nối" })).toBeDisabled();

  const key = screen.getByLabelText<HTMLInputElement>("Khóa API");
  expect(key).toHaveAttribute("type", "password");
  await user.type(key, KEY);
  await user.type(screen.getByLabelText("Địa chỉ dịch vụ"), "https://ai.test/v1");
  await user.type(screen.getByLabelText("Mô hình"), "mo-hinh-thu");
  await user.click(save);

  expect(await screen.findByText("Đang bật")).toBeInTheDocument();
  expect(api.callsTo("PUT", "/ai/settings")[0]?.body).toEqual({
    enabled: true,
    base_url: "https://ai.test/v1",
    model: "mo-hinh-thu",
    api_key: KEY,
    monthly_token_limit: 1_000_000,
  });
  expect(key.value).toBe("");
  expect(screen.getByRole("button", { name: "Thử kết nối" })).toBeEnabled();
});

test("đã có khóa: đổi giới hạn mà không gửi khóa; giới hạn sai thì báo ngay", async () => {
  const { api, user } = setup(SAVED);
  const limit = await screen.findByLabelText("Giới hạn token mỗi tháng");
  await user.clear(limit);
  await user.type(limit, "500");
  expect(screen.getByText("Nhập số từ 10.000 đến 1.000.000.000.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Lưu" })).toBeDisabled();
  await user.clear(limit);
  await user.type(limit, "2.000.000");
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  await screen.findByText(/Đã lưu/);
  const body = api.callsTo("PUT", "/ai/settings")[0]?.body as AiSettingsUpdate;
  expect(body.monthly_token_limit).toBe(2_000_000);
  expect(body).not.toHaveProperty("api_key");
});

test("thử kết nối: báo kết quả tốt, báo lý do khi khóa sai", async () => {
  const { api, user } = setup(SAVED);
  const result = {
    ok: true,
    model: "mo-hinh-thu",
    message: "Kết nối được",
    duration_ms: 1500,
    total_tokens: 25,
  };
  api.on("POST", "/ai/settings/test", () => result);
  await user.click(await screen.findByRole("button", { name: "Thử kết nối" }));
  expect(await screen.findByText(/Kết nối được \(mo-hinh-thu, 1,5 giây\)/)).toBeInTheDocument();

  api.on("POST", "/ai/settings/test", () => ({ ...result, ok: false, message: "Khóa API không hợp lệ" }));
  await user.click(screen.getByRole("button", { name: "Thử kết nối" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Khóa API không hợp lệ");
});

test("xóa khóa phải xác nhận, xong thì AI tắt; máy chủ từ chối lưu thì hiện lý do", async () => {
  const { api, user } = setup(SAVED);
  await user.click(await screen.findByRole("button", { name: "Xóa khóa" }));
  const dialog = screen.getByRole("dialog", { name: "Xóa khóa API?" });
  expect(api.callsTo("DELETE", "/ai/settings/key")).toHaveLength(0);
  await user.click(within(dialog).getByRole("button", { name: "Xóa khóa" }));
  expect(await screen.findByText("Chưa có khóa")).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.getByRole("checkbox", { name: /Bật Soạn bằng AI/ })).not.toBeChecked();

  api.on("PUT", "/ai/settings", () => problem(422, "ai_key_required", "Phải nhập lại khóa API"));
  await user.click(screen.getByRole("button", { name: "Lưu" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Phải nhập lại khóa API");
});

test("giảng viên không thấy và không vào được trang Cài đặt AI", async () => {
  installFakeApi(TEACHER);
  signIn();
  renderApp("/ai-settings");
  expect(await screen.findByText("Trang này chỉ dành cho quản trị viên.")).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Cài đặt AI" })).toBeNull();
});
