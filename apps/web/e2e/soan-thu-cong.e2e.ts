/**
 * Trình soạn thủ công chạy thật đầu cuối (bước 1.8): mọi thứ trên sơ đồ nằm trên máy chủ nên đóng trình duyệt,
 * mở trình duyệt khác vẫn đủ, kể cả khối đang nhập dở; hai trình duyệt cùng sửa thì trình duyệt sau được hỏi;
 * lưu thành bản kịch bản được Backend biên dịch và tự kiểm trên file đề/đáp án thật.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, test } from "@playwright/test";

import {
  addBlock,
  addStep,
  apiContext,
  blockConfig,
  diagram,
  E2E_API,
  SAVED,
  saveStatus,
  signedInBrowser,
  stepDetail,
} from "./helpers";

const FIXTURES = resolve(import.meta.dirname, "../../../packages/excel_core/tests/fixtures/b22");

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
  const created = await context.post(`${E2E_API}/exercises`, {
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

test("soạn, đóng trình duyệt, mở trình duyệt khác vẫn đủ (kể cả khối dở), sửa rồi lưu thành bản kịch bản", async ({
  browser,
}) => {
  const exerciseId = await createExercise("e2e-soan-mo-lai");
  const compose = `/exercises/${exerciseId}/compose`;

  const first = await signedInBrowser(browser);
  await first.goto(compose);
  await addStep(first, {
    title: "Tổng tiền ngày đầu",
    range: "F9",
    task: "Tính Tổng tiền ngày đầu bằng hàm SUM.",
  });
  await addBlock(first, 1, /^\d+\. Điểm kiểm tra/);
  await addStep(first, {
    title: "Sao chép công thức",
    range: "F9:F19",
    task: "Sao chép công thức xuống các ngày còn lại.",
  });
  // Khối Chọn vùng còn dở (chưa nhập vùng): trước đây chỉ nằm trong trình duyệt, giờ phải lên máy chủ
  await addBlock(first, 2, /Chọn vùng/);
  await blockConfig(first, 2).getByLabel("Địa chỉ vùng ô (A1)").fill("");
  await expect(saveStatus(first)).toHaveText(SAVED, { timeout: 15_000 });
  await first.context().close();

  const second = await signedInBrowser(browser);
  await second.goto(compose);
  await expect(diagram(second).getByRole("button", { name: /^1\. Tổng tiền ngày đầu/ })).toBeVisible();
  await diagram(second)
    .getByRole("button", { name: /^2\. Sao chép công thức/ })
    .click();
  const detail = stepDetail(second, 2);
  await expect(detail.getByRole("button", { name: /^\d+\. / })).toHaveCount(3);
  await second.getByRole("button", { name: "Lưu thành bản kịch bản" }).click();
  await expect(second.getByRole("region", { name: "Chỗ cần sửa để lưu thành bản kịch bản" })).toBeVisible();

  // Xóa khối dở rồi lưu thành bản kịch bản
  await second.getByRole("button", { name: "Đóng danh sách lỗi" }).click();
  await detail.getByRole("button", { name: /^3\. Chọn vùng/ }).click();
  await detail.getByRole("button", { name: "Xóa khối 3: Chọn vùng" }).click();
  await second
    .getByRole("dialog", { name: "Xóa Chọn vùng" })
    .getByRole("button", { name: "Xóa khối" })
    .click();
  await expect(saveStatus(second)).toHaveText(SAVED, { timeout: 15_000 });
  await second.getByRole("button", { name: "Lưu thành bản kịch bản" }).click();
  await expect(second).toHaveURL(/\/scripts\/[0-9a-f-]+$/);
  await expect(second.getByText("Đã lưu thành bản 1.")).toBeVisible();
  const savedUrl = second.url();

  // Vào lại trang soạn: không mở trang trống mà hỏi, "Sửa tiếp" thì đủ các bước đã lưu (lỗi L03)
  await second.goto(compose);
  await expect(second.getByRole("heading", { name: "Bài này đã có kịch bản" })).toBeVisible();
  if (process.env.E2E_SHOT) await second.screenshot({ path: process.env.E2E_SHOT });
  await second.getByRole("button", { name: "Sửa tiếp bản 1" }).click();
  await expect(diagram(second).getByRole("button", { name: /^2\. Sao chép công thức/ })).toBeVisible();

  // Bản đã lưu có tài liệu soạn, Điểm kiểm tra sau thao tác chọn vùng, tự kiểm trên file thật không lỗi
  const versionId = savedUrl.split("/").at(-1) ?? "";
  const context = await apiContext();
  const version = (await (await context.get(`${E2E_API}/scripts/${versionId}`)).json()) as {
    authoring: { groups: unknown[] } | null;
    content: { steps: { checkpoints?: { after: number }[] }[] };
  };
  expect(version.authoring?.groups).toHaveLength(1);
  expect(version.content.steps[0]?.checkpoints?.[0]?.after).toBe(1);
  const report = (await (await context.post(`${E2E_API}/scripts/${versionId}/self-check`)).json()) as {
    errors: string[];
  };
  expect(report.errors).toEqual([]);
  await context.dispose();
  await second.context().close();
});

test("hai trình duyệt cùng sửa: trình duyệt sau được hỏi và tải bản mới nhất", async ({ browser }) => {
  const exerciseId = await createExercise("e2e-hai-cua-so");
  const compose = `/exercises/${exerciseId}/compose`;
  const a = await signedInBrowser(browser);
  await a.goto(compose);
  await addStep(a, { title: "Bước chung", range: "F9", task: "Làm bước chung." });
  await expect(saveStatus(a)).toHaveText(SAVED, { timeout: 15_000 });

  const b = await signedInBrowser(browser);
  await b.goto(compose);
  await expect(diagram(b).getByRole("button", { name: /^1\. Bước chung/ })).toBeVisible();

  await addStep(a, { title: "Bước của A", range: "F10", task: "A thêm bước." });
  await expect(saveStatus(a)).toHaveText(SAVED, { timeout: 15_000 });

  await addStep(b, { title: "Bước của B", range: "F11", task: "B thêm bước." });
  const conflict = b.getByRole("dialog", { name: "Bản đang soạn đã thay đổi ở cửa sổ khác" });
  await expect(conflict).toBeVisible({ timeout: 15_000 });
  await conflict.getByRole("button", { name: "Tải bản mới nhất" }).click();
  await expect(diagram(b).getByRole("button", { name: /^2\. Bước của A/ })).toBeVisible();
  await expect(diagram(b).getByRole("button", { name: /Bước của B/ })).toHaveCount(0);
  await expect(saveStatus(b)).toHaveText(SAVED);
  await a.context().close();
  await b.context().close();
});
