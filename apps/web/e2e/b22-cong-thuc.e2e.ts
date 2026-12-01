/**
 * Bước 5.6: soạn b22 (hàm SUM) hoàn toàn bằng giao diện với khối Nhập công thức, Sao chép công thức và Red Flag
 * sinh từ nút của khối; Backend thật lưu, chốt thành bản và tự kiểm tầng 3 trên file đề/đáp án b22 không lỗi.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, type Page, request, test } from "@playwright/test";

const API = `${process.env.E2E_BACKEND_URL ?? ""}/api/v1`;
const EMAIL = process.env.E2E_EMAIL ?? "";
const PASSWORD = process.env.E2E_PASSWORD ?? "";
const SAVED = "Đã lưu trên máy chủ.";
const FOLDER = resolve(import.meta.dirname, "../../../packages/excel_core/tests/fixtures/b22");

async function apiContext() {
  const anonymous = await request.newContext();
  const login = await anonymous.post(`${API}/auth/login`, { data: { email: EMAIL, password: PASSWORD } });
  const { access_token } = (await login.json()) as { access_token: string };
  await anonymous.dispose();
  return request.newContext({ extraHTTPHeaders: { Authorization: `Bearer ${access_token}` } });
}

async function createB22(): Promise<string> {
  const file = (name: string) => ({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: readFileSync(resolve(FOLDER, name)),
  });
  const context = await apiContext();
  const created = await context.post(`${API}/exercises`, {
    multipart: {
      code: `b22-${Date.now().toString(36)}`,
      title: "Hàm SUM (E2E)",
      sheet_name: "Bài 01",
      starter_file: file("de.xlsx"),
      solution_file: file("dap-an.xlsx"),
    },
  });
  expect(created.status()).toBe(201);
  const { id } = (await created.json()) as { id: string };
  await context.dispose();
  return id;
}

const detail = (page: Page, step: number) =>
  page.getByRole("region", { name: new RegExp(`^Sơ đồ nội dung bước ${String(step)}`) });
const config = (page: Page, step: number) =>
  page.getByRole("region", { name: `Cấu hình node bước ${String(step)}` });

async function addStep(page: Page, title: string, range: string) {
  await page.getByRole("button", { name: "Thêm bước", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Thêm bước vào quy trình" });
  await dialog.getByLabel("Tên bước").fill(title);
  await dialog.getByLabel("Vùng ô").fill(range);
  await dialog.getByLabel("Yêu cầu dành cho học viên").fill(`${title}.`);
  await dialog.getByRole("button", { name: "Tạo bước" }).click();
}

async function addBlock(page: Page, step: number, kind: RegExp) {
  await detail(page, step).getByRole("button", { name: "Thêm", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: `Thêm khối mới vào Bước ${String(step)}` });
  await dialog.getByRole("radio", { name: kind }).check();
  await dialog.getByRole("button", { name: "Thêm khối" }).click();
}

async function addFormula(page: Page, step: number, fn: string, range: string) {
  await addBlock(page, step, /Nhập công thức/);
  const panel = config(page, step);
  await panel.getByLabel("Hàm", { exact: true }).fill(fn);
  await panel
    .getByRole("list", { name: "Hàm tìm được" })
    .getByRole("button", { name: fn, exact: true })
    .click();
  await panel.getByLabel("Vùng của tham số 1").fill(range);
  await panel.getByRole("button", { name: "Thêm Red Flag kiểm công thức" }).click();
}

async function addFill(page: Page, step: number, from: string, range: string) {
  await addBlock(page, step, /Sao chép công thức/);
  const panel = config(page, step);
  await panel.getByLabel("Ô nguồn").fill(from);
  await panel.getByLabel("Vùng đích").fill(range);
  await panel.getByRole("button", { name: "Thêm Red Flag kiểm sao chép" }).click();
}

test("soạn b22 bằng khối Nhập/Sao chép công thức, lưu thành bản, tự kiểm trên file thật đạt", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const exerciseId = await createB22();
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Mật khẩu").fill(PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto(`/exercises/${exerciseId}/compose`);

  await addStep(page, "Tổng tiền ngày đầu tiên", "F9");
  await addFormula(page, 1, "SUM", "C9:E9");
  await addStep(page, "Sao chép cho các ngày còn lại", "F10:F19");
  await addFill(page, 2, "F9", "F10:F19");
  await addStep(page, "Dòng TỔNG CỘNG", "C20:F20");
  await addFormula(page, 3, "SUM", "C9:C19");
  await addFill(page, 3, "C20", "D20:F20");

  await expect(page.getByRole("status").first()).toHaveText(SAVED, { timeout: 15_000 });
  await page.getByRole("button", { name: /Lưu thành bản kịch bản/ }).click();
  await expect(page).toHaveURL(/\/scripts\/[0-9a-f-]+$/, { timeout: 15_000 });

  const versionId = page.url().split("/").at(-1) ?? "";
  const context = await apiContext();
  const version = (await (await context.get(`${API}/scripts/${versionId}`)).json()) as {
    content: { steps: { guide?: { action: string; formula?: string }[]; hints: { text: string }[] }[] };
  };
  const formulas = version.content.steps.flatMap((s) =>
    (s.guide ?? []).filter((g) => g.action === "enter_formula"),
  );
  expect(formulas.map((g) => g.formula)).toEqual(["=SUM(C9:E9)", "=SUM(C9:C19)"]);
  expect(version.content.steps[0]?.hints[1]?.text).toContain("Dùng hàm SUM");
  const report = (await (await context.post(`${API}/scripts/${versionId}/self-check`)).json()) as {
    errors: string[];
  };
  expect(report.errors).toEqual([]);
  await context.dispose();
});
