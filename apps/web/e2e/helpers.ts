/**
 * Các hàm dùng chung cho kiểm thử đầu cuối (Playwright) trên trình soạn kịch bản 3 cột.
 */
import {
  type APIRequestContext,
  type Browser,
  expect,
  type Locator,
  type Page,
  request,
} from "@playwright/test";

export const E2E_API = `${process.env.E2E_BACKEND_URL ?? ""}/api/v1`;
export const E2E_EMAIL = process.env.E2E_EMAIL ?? "";
export const E2E_PASSWORD = process.env.E2E_PASSWORD ?? "";
export const SAVED = "Đã lưu";
export const SAVE_ERROR = "Lưu chưa được";

export async function apiContext(): Promise<APIRequestContext> {
  const anonymous = await request.newContext();
  const login = await anonymous.post(`${E2E_API}/auth/login`, {
    data: { email: E2E_EMAIL, password: E2E_PASSWORD },
  });
  expect(login.ok()).toBe(true);
  const { access_token } = (await login.json()) as { access_token: string };
  await anonymous.dispose();
  return request.newContext({ extraHTTPHeaders: { Authorization: `Bearer ${access_token}` } });
}

export async function signInPage(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(E2E_EMAIL);
  await page.getByLabel("Mật khẩu").fill(E2E_PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).not.toHaveURL(/\/login/);
}

/** Một "trình duyệt" mới: ngữ cảnh riêng, không chung cookie hay bộ nhớ với ngữ cảnh khác. */
export async function signedInBrowser(browser: Browser): Promise<Page> {
  const context = await browser.newContext();
  const page = await context.newPage();
  await signInPage(page);
  return page;
}

export const saveStatus = (page: Page): Locator => page.getByRole("status").first();
export const diagram = (page: Page): Locator => page.getByRole("region", { name: "Sơ đồ kịch bản" });
export const stepDetail = (page: Page, step: number): Locator =>
  page.getByRole("region", { name: `Nội dung bước ${String(step)}` });
export const blockConfig = (page: Page, step: number): Locator =>
  page.getByRole("region", { name: `Cấu hình khối bước ${String(step)}` });

export async function openAddStepMenu(page: Page): Promise<Locator> {
  await page.getByRole("button", { name: /Thêm bước/ }).click();
  return page.getByRole("menu", { name: "Thêm bước" });
}

export async function openMoreMenu(page: Page): Promise<Locator> {
  await page.getByRole("button", { name: "Thao tác khác" }).click();
  return page.getByRole("menu", { name: "Thao tác khác" });
}

export async function addStep(
  page: Page,
  {
    title,
    range,
    task = `${title}.`,
    sheetOption,
  }: { title: string; range: string; task?: string; sheetOption?: RegExp },
): Promise<void> {
  const menu = await openAddStepMenu(page);
  await menu.getByRole("menuitem", { name: /Bước trống/ }).click();
  const dialog = page.getByRole("dialog", { name: "Thêm bước vào quy trình" });
  await dialog.getByLabel("Tên bước").fill(title);
  if (sheetOption) {
    const groups = dialog.getByRole("combobox");
    const option = (await groups.locator("option").allTextContents()).find((text) => sheetOption.test(text));
    if (option) await groups.selectOption({ label: option });
  }
  await dialog.getByLabel("Vùng ô").fill(range);
  await dialog.getByLabel("Yêu cầu dành cho học viên").fill(task);
  await dialog.getByRole("button", { name: "Tạo bước" }).click();
}

export async function addBlock(page: Page, step: number, kind: RegExp): Promise<void> {
  await stepDetail(page, step).getByRole("button", { name: "Thêm khối" }).click();
  const dialog = page.getByRole("dialog", { name: `Thêm khối mới vào Bước ${String(step)}` });
  await dialog.getByRole("radio", { name: kind }).check();
  await dialog.getByRole("button", { name: "Thêm khối" }).click();
}

export async function openWholeTab(page: Page, tabName: RegExp): Promise<void> {
  await diagram(page)
    .getByRole("button", { name: /Cả bài/ })
    .click();
  await page.getByRole("tab", { name: tabName }).click();
}

export async function openTryOutTab(page: Page, tabName: RegExp): Promise<void> {
  await diagram(page)
    .getByRole("button", { name: /Chấm thử/ })
    .click();
  await page.getByRole("tab", { name: tabName }).click();
}
