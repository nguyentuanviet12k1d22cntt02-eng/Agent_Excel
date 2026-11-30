/**
 * Trình soạn thủ công chạy thật đầu cuối (bước 1.8): mọi thứ trên sơ đồ nằm trên máy chủ nên đóng trình duyệt,
 * mở trình duyệt khác vẫn đủ, kể cả khối đang nhập dở; hai trình duyệt cùng sửa thì trình duyệt sau được hỏi;
 * lưu thành bản kịch bản được Backend biên dịch và tự kiểm trên file đề/đáp án thật.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { type Browser, expect, type Page, request, test } from "@playwright/test";

const FIXTURES = resolve(import.meta.dirname, "../../../packages/excel_core/tests/fixtures/b22");
const API = `${process.env.E2E_BACKEND_URL ?? ""}/api/v1`;
const EMAIL = process.env.E2E_EMAIL ?? "";
const PASSWORD = process.env.E2E_PASSWORD ?? "";
const SAVED = "Đã lưu trên máy chủ.";

async function apiToken(): Promise<string> {
  const context = await request.newContext();
  const login = await context.post(`${API}/auth/login`, { data: { email: EMAIL, password: PASSWORD } });
  expect(login.ok()).toBe(true);
  const { access_token } = (await login.json()) as { access_token: string };
  await context.dispose();
  return access_token;
}

async function apiContext() {
  return request.newContext({ extraHTTPHeaders: { Authorization: `Bearer ${await apiToken()}` } });
}

/** Tạo một bài tập mới bằng file đề/đáp án b22 (số liệu giả), trả về id. */
async function createExercise(prefix: string): Promise<string> {
  // Mã bài riêng mỗi lần chạy (chạy lặp --repeat-each không trùng mã)
  const code = `${prefix}-${Date.now().toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`;
  const context = await apiContext();
  const file = (name: string) => ({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: readFileSync(resolve(FIXTURES, name)),
  });
  const created = await context.post(`${API}/exercises`, {
    multipart: {
      code,
      title: "Hàm tính tổng (E2E)",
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

/** Một "trình duyệt" mới: ngữ cảnh riêng, không chung cookie hay localStorage với ngữ cảnh khác. */
async function signedIn(browser: Browser): Promise<Page> {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Mật khẩu").fill(PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  return page;
}

const status = (page: Page) => page.getByRole("status").first();
const diagram = (page: Page) => page.getByRole("region", { name: "Sơ đồ kịch bản" });
const stepDetail = (page: Page, step: number) =>
  page.getByRole("region", { name: new RegExp(`^Sơ đồ nội dung bước ${String(step)}`) });

async function addStep(page: Page, title: string, range: string, task: string) {
  await page.getByRole("button", { name: "Thêm bước", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Thêm bước vào quy trình" });
  await dialog.getByLabel("Tên bước").fill(title);
  await dialog.getByLabel("Vùng ô").fill(range);
  await dialog.getByLabel("Yêu cầu dành cho học viên").fill(task);
  await dialog.getByRole("button", { name: "Tạo bước" }).click();
}

async function addBlock(page: Page, step: number, kind: RegExp) {
  await stepDetail(page, step).getByRole("button", { name: "Thêm", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: `Thêm khối mới vào Bước ${String(step)}` });
  await dialog.getByRole("radio", { name: kind }).check();
  await dialog.getByRole("button", { name: "Thêm khối" }).click();
}

test("soạn, đóng trình duyệt, mở trình duyệt khác vẫn đủ (kể cả khối dở), sửa rồi lưu thành bản kịch bản", async ({
  browser,
}) => {
  const exerciseId = await createExercise("e2e-soan-mo-lai");
  const compose = `/exercises/${exerciseId}/compose`;

  const first = await signedIn(browser);
  await first.goto(compose);
  await addStep(first, "Tổng tiền ngày đầu", "F9", "Tính Tổng tiền ngày đầu bằng hàm SUM.");
  await addBlock(first, 1, /Red Flag · Điểm kiểm tra/);
  await addStep(first, "Sao chép công thức", "F9:F19", "Sao chép công thức xuống các ngày còn lại.");
  // Khối Chọn vùng còn dở (chưa nhập vùng): trước đây chỉ nằm trong trình duyệt, giờ phải lên máy chủ
  await addBlock(first, 2, /Chọn vùng/);
  await first
    .getByRole("region", { name: "Cấu hình node bước 2" })
    .getByLabel("Địa chỉ vùng ô (A1)")
    .fill("");
  await expect(status(first)).toHaveText(SAVED, { timeout: 15_000 });
  await first.context().close();

  const second = await signedIn(browser);
  await second.goto(compose);
  await expect(diagram(second).getByRole("button", { name: /^1\. Tổng tiền ngày đầu/ })).toBeVisible();
  await diagram(second)
    .getByRole("button", { name: /^2\. Sao chép công thức/ })
    .click();
  const detail = stepDetail(second, 2);
  await expect(detail.getByText("3 khối quy trình")).toBeVisible();
  await second.getByRole("button", { name: /Lưu thành bản kịch bản/ }).click();
  await expect(second.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" })).toBeVisible();

  // Xóa khối dở rồi lưu thành bản kịch bản
  await detail.getByRole("button", { name: /^3\. Chọn vùng/ }).click();
  await detail.getByRole("button", { name: "Xóa", exact: true }).click();
  await second
    .getByRole("dialog", { name: "Xóa Chọn vùng" })
    .getByRole("button", { name: "Xóa khối" })
    .click();
  await expect(status(second)).toHaveText(SAVED, { timeout: 15_000 });
  await second.getByRole("button", { name: /Lưu thành bản kịch bản/ }).click();
  await expect(second).toHaveURL(/\/scripts\/[0-9a-f-]+$/);
  await expect(second.getByText("Đã lưu thành bản 1.")).toBeVisible();

  // Bản đã lưu có tài liệu soạn, Red Flag sau thao tác chọn vùng, tự kiểm trên file thật không lỗi
  const versionId = second.url().split("/").at(-1) ?? "";
  const context = await apiContext();
  const version = (await (await context.get(`${API}/scripts/${versionId}`)).json()) as {
    authoring: { groups: unknown[] } | null;
    content: { steps: { checkpoints?: { after: number }[] }[] };
  };
  expect(version.authoring?.groups).toHaveLength(1);
  expect(version.content.steps[0]?.checkpoints?.[0]?.after).toBe(1);
  const report = (await (await context.post(`${API}/scripts/${versionId}/self-check`)).json()) as {
    errors: string[];
  };
  expect(report.errors).toEqual([]);
  await context.dispose();
  await second.context().close();
});

test("hai trình duyệt cùng sửa: trình duyệt sau được hỏi và tải bản mới nhất", async ({ browser }) => {
  const exerciseId = await createExercise("e2e-hai-cua-so");
  const compose = `/exercises/${exerciseId}/compose`;
  const a = await signedIn(browser);
  await a.goto(compose);
  await addStep(a, "Bước chung", "F9", "Làm bước chung.");
  await expect(status(a)).toHaveText(SAVED, { timeout: 15_000 });

  const b = await signedIn(browser);
  await b.goto(compose);
  await expect(diagram(b).getByRole("button", { name: /^1\. Bước chung/ })).toBeVisible();

  await addStep(a, "Bước của A", "F10", "A thêm bước.");
  await expect(status(a)).toHaveText(SAVED, { timeout: 15_000 });

  await addStep(b, "Bước của B", "F11", "B thêm bước.");
  const conflict = b.getByRole("dialog", { name: "Bản đang soạn đã thay đổi ở cửa sổ khác" });
  await expect(conflict).toBeVisible({ timeout: 15_000 });
  await conflict.getByRole("button", { name: "Tải bản mới nhất" }).click();
  await expect(diagram(b).getByRole("button", { name: /^2\. Bước của A/ })).toBeVisible();
  await expect(diagram(b).getByRole("button", { name: /Bước của B/ })).toHaveCount(0);
  await expect(status(b)).toHaveText(SAVED);
  await a.context().close();
  await b.context().close();
});
