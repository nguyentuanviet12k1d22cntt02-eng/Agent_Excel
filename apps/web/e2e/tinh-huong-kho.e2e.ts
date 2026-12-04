/**
 * GĐ10 bước 10.2 (T8.6): tình huống khó của trình soạn thủ công, không được mất dữ liệu.
 *
 * - Mất mạng lúc lưu: trang báo đang thử lại, rời trang thì được hỏi, nối mạng lại thì tự lưu đủ, trình duyệt
 *   khác mở thấy đủ.
 * - Nhập kịch bản của workbook khác (file JSON xuất từ bài b22, nhập vào bài b09 có trang tính khác tên): báo lệch,
 *   chưa cho áp dụng; Hủy thì bản đang soạn giữ nguyên; đổi trang tính rồi áp dụng, hỏi trước khi thay và hoàn
 *   tác được.
 *
 * Các tình huống còn lại có ở `soan-thu-cong.e2e.ts` (mở lại ở trình duyệt khác, hai trình duyệt cùng sửa) và
 * pytest `test_role_matrix.py` (người không có quyền gọi mọi API).
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { type Browser, expect, type Page, request, test } from "@playwright/test";

const API = `${process.env.E2E_BACKEND_URL ?? ""}/api/v1`;
const EMAIL = process.env.E2E_EMAIL ?? "";
const PASSWORD = process.env.E2E_PASSWORD ?? "";
const SAVED = "Đã lưu trên máy chủ.";
const RETRYING = "Lưu chưa được (mất kết nối?), đang thử lại…";
const FIXTURES = resolve(import.meta.dirname, "../../../packages/excel_core/tests/fixtures");
const SHEET_B09 = "2. Bang_Ke_Ban_Hang";

async function apiContext() {
  const anonymous = await request.newContext();
  const login = await anonymous.post(`${API}/auth/login`, { data: { email: EMAIL, password: PASSWORD } });
  const { access_token } = (await login.json()) as { access_token: string };
  await anonymous.dispose();
  return request.newContext({ extraHTTPHeaders: { Authorization: `Bearer ${access_token}` } });
}

/** Bài tập từ file đề/đáp án của bộ dữ liệu thử (`b22`: trang "Bài 01"; `b09`: hai trang tính khác tên). */
async function createExercise(folder: "b22" | "b09", sheet: string): Promise<string> {
  const file = (name: string) => ({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: readFileSync(resolve(FIXTURES, folder, name)),
  });
  const context = await apiContext();
  const created = await context.post(`${API}/exercises`, {
    multipart: {
      code: `${folder}-kho-${Date.now().toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`,
      title: `Tình huống khó ${folder} (E2E)`,
      sheet_name: sheet,
      starter_file: file("de.xlsx"),
      solution_file: file("dap-an.xlsx"),
    },
  });
  expect(created.status()).toBe(201);
  const { id } = (await created.json()) as { id: string };
  await context.dispose();
  return id;
}

/** Một "trình duyệt" mới: ngữ cảnh riêng, không chung cookie hay bộ nhớ với ngữ cảnh khác. */
async function signedIn(browser: Browser): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Mật khẩu").fill(PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  return page;
}

const status = (page: Page) => page.getByRole("status").first();
const diagram = (page: Page) => page.getByRole("region", { name: "Sơ đồ kịch bản" });

async function addStep(page: Page, title: string, range: string) {
  await page.getByRole("button", { name: "Thêm bước", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Thêm bước vào quy trình" });
  await dialog.getByLabel("Tên bước").fill(title);
  await dialog.getByLabel("Vùng ô").fill(range);
  await dialog.getByLabel("Yêu cầu dành cho học viên").fill(`${title}.`);
  await dialog.getByRole("button", { name: "Tạo bước" }).click();
}

test("mất mạng lúc lưu: thử lại, hỏi khi rời trang, nối mạng thì lưu đủ, trình duyệt khác thấy đủ", async ({
  browser,
}) => {
  const exerciseId = await createExercise("b22", "Bài 01");
  const page = await signedIn(browser);
  await page.goto(`/exercises/${exerciseId}/compose`);
  await addStep(page, "Bước lưu trước khi mất mạng", "F9");
  await expect(status(page)).toHaveText(SAVED, { timeout: 15_000 });

  await page.context().setOffline(true);
  await addStep(page, "Bước soạn lúc mất mạng", "F10:F19");
  await addStep(page, "Bước thứ hai lúc mất mạng", "C20:F20");
  await expect(status(page)).toContainText(RETRYING, { timeout: 15_000 });

  // Rời trang khi còn phần chưa lưu: trình duyệt hỏi lại; chọn ở lại thì trang và nội dung còn nguyên
  const asked = page.waitForEvent("dialog");
  await page.close({ runBeforeUnload: true });
  const dialog = await asked;
  expect(dialog.type()).toBe("beforeunload");
  await dialog.dismiss();
  expect(page.isClosed()).toBe(false);
  await expect(diagram(page).getByRole("button", { name: /^3\. Bước thứ hai lúc mất mạng/ })).toBeVisible();

  // Nối mạng lại: lần thử kế tiếp tự lưu đủ, không cần thao tác gì
  await page.context().setOffline(false);
  await expect(status(page)).toHaveText(SAVED, { timeout: 20_000 });

  const other = await signedIn(browser);
  await other.goto(`/exercises/${exerciseId}/compose`);
  for (const [n, title] of [
    [1, "Bước lưu trước khi mất mạng"],
    [2, "Bước soạn lúc mất mạng"],
    [3, "Bước thứ hai lúc mất mạng"],
  ] as const) {
    await expect(
      diagram(other).getByRole("button", { name: new RegExp(`^${String(n)}\\. ${title}`) }),
    ).toBeVisible();
  }
});

test("nhập kịch bản của workbook khác: báo lệch, Hủy giữ nguyên, đổi trang tính rồi áp dụng, hoàn tác được", async ({
  browser,
}) => {
  test.setTimeout(120_000);
  // Bài A (b22): soạn một bước rồi Xuất JSON như giảng viên
  const source = await createExercise("b22", "Bài 01");
  const page = await signedIn(browser);
  await page.goto(`/exercises/${source}/compose`);
  await addStep(page, "Tổng tiền ngày đầu tiên", "F9");
  await expect(status(page)).toHaveText(SAVED, { timeout: 15_000 });
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Xuất JSON" }).click();
  const exported = await (await download).path();

  // Bài B (b09): đã có một bước riêng
  const target = await createExercise("b09", SHEET_B09);
  await page.goto(`/exercises/${target}/compose`);
  await addStep(page, "Bước riêng của bài b09", "D5");
  await expect(status(page)).toHaveText(SAVED, { timeout: 15_000 });
  const own = diagram(page).getByRole("button", { name: /^1\. Bước riêng của bài b09/ });

  // Nhập JSON: trang tính "Bài 01" không có ở bài này → báo lỗi, chưa cho áp dụng; Hủy thì không đổi gì
  await page.getByLabel("File JSON tài liệu soạn").setInputFiles(exported);
  let review = page.getByRole("dialog", { name: "Rà trước khi đưa vào bài này" });
  await expect(review.getByText(/^\d+ lỗi, \d+ cảnh báo về trang tính và địa chỉ\./)).toBeVisible({
    timeout: 20_000,
  });
  await expect(review.getByRole("list", { name: "Chỗ lệch" })).toBeVisible();
  await expect(review.getByRole("button", { name: "Áp dụng vào bản đang soạn" })).toBeDisabled();
  await review.getByRole("button", { name: "Hủy" }).click();
  await expect(review).toBeHidden();
  await expect(own).toBeVisible();

  // Nhập lại, đổi trang tính nguồn sang trang của bài này: hết lệch, áp dụng sau khi xác nhận thay
  await page.getByLabel("File JSON tài liệu soạn").setInputFiles(exported);
  review = page.getByRole("dialog", { name: "Rà trước khi đưa vào bài này" });
  await review.getByLabel("“Bài 01” của nguồn thành").selectOption(SHEET_B09);
  await expect(review.getByText("Không còn chỗ lệch với file đề, đáp án của bài này.")).toBeVisible({
    timeout: 20_000,
  });
  await review.getByRole("button", { name: "Áp dụng vào bản đang soạn" }).click();
  await page
    .getByRole("dialog", { name: "Thay bản đang soạn?" })
    .getByRole("button", { name: "Thay bản đang soạn" })
    .click();
  const imported = diagram(page).getByRole("button", { name: /^1\. Tổng tiền ngày đầu tiên/ });
  await expect(imported).toBeVisible();
  await expect(status(page)).toHaveText(SAVED, { timeout: 15_000 });

  // Hoàn tác: bước riêng của bài quay lại (và được lưu); làm lại thì về bản đã nhập
  await page.getByRole("button", { name: "↶ Hoàn tác" }).click();
  await expect(own).toBeVisible();
  await expect(status(page)).toHaveText(SAVED, { timeout: 15_000 });
  await page.getByRole("button", { name: "↷ Làm lại" }).click();
  await expect(imported).toBeVisible();
  await expect(status(page)).toHaveText(SAVED, { timeout: 15_000 });

  // Trang tính của bước đã nhập là trang của bài này
  const context = await apiContext();
  const draft = (await (await context.get(`${API}/exercises/${target}/script-draft`)).json()) as {
    content: { exercise: { sheet: string }; groups: { sheet: string }[] };
  };
  expect(draft.content.exercise.sheet).toBe(SHEET_B09);
  expect(draft.content.groups.map((g) => g.sheet)).toEqual([SHEET_B09]);
  await context.dispose();
});
