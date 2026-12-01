/**
 * Bước 4.2: soạn hoàn toàn bằng giao diện một bài theo quy trình (kiểu bài 06, bộ mẫu b01): sáu thao tác cấu
 * trúc trên cột; Backend thật mô phỏng từng thao tác trên file đề, đề xuất Red Flag; lưu thành bản, tự kiểm
 * tầng 3 không lỗi (làm hết các thao tác ra đúng đáp án, mọi điều kiện đạt đúng trạng thái).
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, type Page, request, test } from "@playwright/test";

const API = `${process.env.E2E_BACKEND_URL ?? ""}/api/v1`;
const EMAIL = process.env.E2E_EMAIL ?? "";
const PASSWORD = process.env.E2E_PASSWORD ?? "";
const SAVED = "Đã lưu trên máy chủ.";
const FOLDER = resolve(import.meta.dirname, "../../../packages/excel_core/tests/fixtures/quy-trinh/b01");
const SHEET = "Bài tập";

interface Operation {
  title: string;
  range: string;
  action: "Hiện" | "Chèn" | "Ẩn" | "Đổi kích thước" | "Xóa";
  lines: string;
  checks: number;
}

const OPERATIONS: Operation[] = [
  { title: "Hiện cột E", range: "D2:F10", action: "Hiện", lines: "E", checks: 1 },
  { title: "Chèn cột sau G", range: "H2:H10", action: "Chèn", lines: "H", checks: 3 },
  { title: "Ẩn cột H", range: "H2:H10", action: "Ẩn", lines: "H", checks: 1 },
  { title: "Độ rộng cột I, J", range: "I2:J10", action: "Đổi kích thước", lines: "I:J", checks: 2 },
  { title: "Hiện cột H", range: "G2:I10", action: "Hiện", lines: "H", checks: 1 },
  { title: "Xóa cột D, E, H", range: "D2:H10", action: "Xóa", lines: "D, E, H", checks: 4 },
];

async function apiContext() {
  const anonymous = await request.newContext();
  const login = await anonymous.post(`${API}/auth/login`, { data: { email: EMAIL, password: PASSWORD } });
  const { access_token } = (await login.json()) as { access_token: string };
  await anonymous.dispose();
  return request.newContext({ extraHTTPHeaders: { Authorization: `Bearer ${access_token}` } });
}

async function createBai06(): Promise<string> {
  const file = (name: string) => ({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: readFileSync(resolve(FOLDER, name)),
  });
  const context = await apiContext();
  const created = await context.post(`${API}/exercises`, {
    multipart: {
      code: `bai-06-${Date.now().toString(36)}`,
      title: "Bảng kê hàng hóa: thao tác với cột (E2E)",
      sheet_name: SHEET,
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

async function addStep(page: Page, op: Operation) {
  await page.getByRole("button", { name: "Thêm bước", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Thêm bước vào quy trình" });
  await dialog.getByLabel("Tên bước").fill(op.title);
  await dialog.getByLabel("Vùng ô").fill(op.range);
  await dialog.getByLabel("Yêu cầu dành cho học viên").fill(`${op.title}.`);
  await dialog.getByRole("button", { name: "Tạo bước" }).click();
}

async function addOperation(page: Page, step: number, op: Operation) {
  await detail(page, step).getByRole("button", { name: "Thêm", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: `Thêm khối mới vào Bước ${String(step)}` });
  await dialog.getByRole("radio", { name: /Thao tác cấu trúc/ }).check();
  await dialog.getByRole("button", { name: "Thêm khối" }).click();
  const panel = config(page, step);
  await panel.getByLabel("Thao tác", { exact: true }).selectOption({ label: op.action });
  await panel.getByLabel(op.action === "Chèn" ? "Chèn vào trước cột" : "Các cột").fill(op.lines);
}

test("soạn bài theo quy trình (kiểu bài 06) bằng giao diện, Red Flag đề xuất, tự kiểm trên file thật đạt", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const exerciseId = await createBai06();
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Mật khẩu").fill(PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto(`/exercises/${exerciseId}/compose`);

  // Ghi đủ sáu thao tác trước: thao tác đổi kích thước lấy số đo theo đáp án qua các thao tác sau nó
  for (const [i, op] of OPERATIONS.entries()) {
    await addStep(page, op);
    await addOperation(page, i + 1, op);
  }
  await expect(page.getByRole("status").first()).toHaveText(SAVED, { timeout: 15_000 });

  for (const [i, op] of OPERATIONS.entries()) {
    const step = i + 1;
    await page.getByRole("button", { name: `${String(step)}. ${op.title}`, exact: true }).click();
    await detail(page, step)
      .getByRole("button", { name: /Thao tác cấu trúc/ })
      .first()
      .click();
    const panel = config(page, step);
    await panel.getByRole("button", { name: "Xem trạng thái sau thao tác" }).click();
    const result = panel.getByRole("region", { name: "Trạng thái sau thao tác" });
    await expect(result).toBeVisible({ timeout: 15_000 });
    if (op.action === "Đổi kích thước") {
      await result.getByRole("button", { name: "Dùng số đo theo đáp án" }).click();
    }
    await result.getByRole("button", { name: `Thêm Red Flag với ${String(op.checks)} điều kiện` }).click();
    await expect(
      detail(page, step).getByRole("button", { name: /Red Flag: Điểm kiểm tra kết quả/ }),
    ).toBeVisible();
  }

  await expect(page.getByRole("status").first()).toHaveText(SAVED, { timeout: 15_000 });
  await page.getByRole("button", { name: /Lưu thành bản kịch bản/ }).click();
  await expect(page).toHaveURL(/\/scripts\/[0-9a-f-]+$/, { timeout: 15_000 });

  const versionId = page.url().split("/").at(-1) ?? "";
  const context = await apiContext();
  const version = (await (await context.get(`${API}/scripts/${versionId}`)).json()) as {
    content: { steps: { operation?: { action: string; sizes?: Record<string, number> } }[] };
  };
  expect(version.content.steps.map((s) => s.operation?.action)).toEqual([
    "unhide",
    "insert",
    "hide",
    "resize",
    "unhide",
    "delete",
  ]);
  expect(version.content.steps[3]?.operation?.sizes).toEqual({ I: 14.92, J: 14.92 });
  const report = (await (await context.post(`${API}/scripts/${versionId}/self-check`)).json()) as {
    errors: string[];
  };
  expect(report.errors).toEqual([]);
  await context.dispose();
});
