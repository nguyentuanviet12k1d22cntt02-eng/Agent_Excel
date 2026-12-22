/**
 * GĐ10 bước 10.2 (T8.6): tình huống khó của trình soạn thủ công, không được mất dữ liệu.
 *
 * - Mất mạng lúc lưu: trang báo lưu chưa được, rời trang thì được hỏi, nối mạng lại thì tự lưu đủ, trình duyệt
 *   khác mở thấy đủ.
 * - Nhập kịch bản của workbook khác (tệp xuất từ bài b22, nhập vào bài b09 có trang tính khác tên): báo lệch,
 *   chưa cho áp dụng; Hủy thì bản đang soạn giữ nguyên; đổi trang tính rồi áp dụng, hỏi trước khi thay và hoàn
 *   tác được.
 *
 * Các tình huống còn lại có ở `soan-thu-cong.e2e.ts` (mở lại ở trình duyệt khác, hai trình duyệt cùng sửa) và
 * pytest `test_role_matrix.py` (người không có quyền gọi mọi API).
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

import {
  addStep,
  apiContext,
  diagram,
  E2E_API,
  openMoreMenu,
  SAVE_ERROR,
  SAVED,
  saveStatus,
  signedInBrowser,
} from "./helpers";

const FIXTURES = resolve(import.meta.dirname, "../../../packages/excel_core/tests/fixtures");
const SHEET_B09 = "2. Bang_Ke_Ban_Hang";

/** Bài tập từ file đề/đáp án của bộ dữ liệu thử (`b22`: trang "Bài 01"; `b09`: hai trang tính khác tên). */
async function createExercise(folder: "b22" | "b09", sheet: string): Promise<string> {
  const file = (name: string) => ({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: readFileSync(resolve(FIXTURES, folder, name)),
  });
  const context = await apiContext();
  const created = await context.post(`${E2E_API}/exercises`, {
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

test("mất mạng lúc lưu: thử lại, hỏi khi rời trang, nối mạng thì lưu đủ, trình duyệt khác thấy đủ", async ({
  browser,
}) => {
  const exerciseId = await createExercise("b22", "Bài 01");
  const page = await signedInBrowser(browser);
  await page.goto(`/exercises/${exerciseId}/compose`);
  await addStep(page, { title: "Bước lưu trước khi mất mạng", range: "F9" });
  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });

  await page.context().setOffline(true);
  await addStep(page, { title: "Bước soạn lúc mất mạng", range: "F10:F19" });
  await addStep(page, { title: "Bước thứ hai lúc mất mạng", range: "C20:F20" });
  await expect(saveStatus(page)).toContainText(SAVE_ERROR, { timeout: 15_000 });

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
  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 20_000 });

  const other = await signedInBrowser(browser);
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
  // Bài A (b22): soạn một bước rồi Xuất tệp kịch bản như giảng viên
  const source = await createExercise("b22", "Bài 01");
  const page = await signedInBrowser(browser);
  await page.goto(`/exercises/${source}/compose`);
  await addStep(page, { title: "Tổng tiền ngày đầu tiên", range: "F9" });
  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });
  const download = page.waitForEvent("download");
  const more = await openMoreMenu(page);
  await more.getByRole("menuitem", { name: "Xuất tệp kịch bản" }).click();
  const exported = await (await download).path();

  // Bài B (b09): đã có một bước riêng
  const target = await createExercise("b09", SHEET_B09);
  await page.goto(`/exercises/${target}/compose`);
  await addStep(page, { title: "Bước riêng của bài b09", range: "D5" });
  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });
  const own = diagram(page).getByRole("button", { name: /^1\. Bước riêng của bài b09/ });

  // Nhập tệp kịch bản: trang tính "Bài 01" không có ở bài này → báo lỗi, chưa cho áp dụng; Hủy thì không đổi gì
  await page.getByLabel("Tệp kịch bản").setInputFiles(exported);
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
  await page.getByLabel("Tệp kịch bản").setInputFiles(exported);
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
  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });

  // Hoàn tác: bước riêng của bài quay lại (và được lưu); làm lại thì về bản đã nhập
  await page.getByRole("button", { name: "Hoàn tác" }).click();
  await expect(own).toBeVisible();
  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });
  await page.getByRole("button", { name: "Làm lại" }).click();
  await expect(imported).toBeVisible();
  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });

  // Trang tính của bước đã nhập là trang của bài này
  const context = await apiContext();
  const draft = (await (await context.get(`${E2E_API}/exercises/${target}/script-draft`)).json()) as {
    content: { exercise: { sheet: string }; groups: { sheet: string }[] };
  };
  expect(draft.content.exercise.sheet).toBe(SHEET_B09);
  expect(draft.content.groups.map((g) => g.sheet)).toEqual([SHEET_B09]);
  await context.dispose();
});
