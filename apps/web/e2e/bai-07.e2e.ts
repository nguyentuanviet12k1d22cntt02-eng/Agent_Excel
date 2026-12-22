/**
 * Bước 2.3: soạn hoàn toàn bằng giao diện một bài kiểu bài 07 (hai trang tính, gộp và bỏ gộp ô, câu hỏi Hộp
 * Tên), tiêu chí lấy từ chênh lệch đề/đáp án thật của Backend, lưu thành bản và tự kiểm tầng 3 không lỗi.
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import {
  addBlock,
  addStep,
  apiContext,
  blockConfig,
  E2E_API,
  SAVED,
  saveStatus,
  signInPage,
  stepDetail,
} from "./helpers";

async function createBai07(): Promise<string> {
  const folder = join(process.env.E2E_DIR ?? "", `bai07-${Date.now().toString(36)}`);
  execFileSync(process.env.E2E_PYTHON_EXE ?? "python", [
    resolve(import.meta.dirname, "make_bai07.py"),
    folder,
  ]);
  const file = (name: string) => ({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: readFileSync(join(folder, name)),
  });
  const context = await apiContext();
  const created = await context.post(`${E2E_API}/exercises`, {
    multipart: {
      code: `bai-07-${Date.now().toString(36)}`,
      title: "Gộp, bỏ gộp và Hộp Tên (E2E)",
      sheet_name: "Bai_1",
      starter_file: file("de.xlsx"),
      solution_file: file("dap-an.xlsx"),
    },
  });
  expect(created.status()).toBe(201);
  const { id } = (await created.json()) as { id: string };
  await context.dispose();
  return id;
}

async function addRibbon(page: Page, step: number, control: string) {
  await addBlock(page, step, /Chọn chức năng Chỉ định/);
  const panel = blockConfig(page, step);
  await panel.getByLabel("Tìm chức năng Excel").fill(control);
  await panel.getByRole("listbox", { name: "Kết quả tìm chức năng" }).getByRole("button").first().click();
}

/** Điểm kiểm tra với tiêu chí "Lấy từ đáp án": Backend so đề/đáp án trong vùng của điểm kiểm tra. */
async function addFlagFromSolution(page: Page, step: number, suggestion: RegExp) {
  await addBlock(page, step, /^\d+\. Điểm kiểm tra/);
  const panel = blockConfig(page, step);
  // Sau lệnh định dạng không có sẵn tiêu chí "Giá trị khớp đáp án" (L07)
  await expect(panel.getByRole("button", { name: /^Xóa tiêu chí / })).toHaveCount(0);
  // Bấm "Lấy từ đáp án" tự mở ngăn kéo rộng và so sánh đề/đáp án ngay
  await panel.getByRole("button", { name: "Lấy từ đáp án" }).click();
  const expanded = blockConfig(page, step);
  await expanded.getByRole("checkbox", { name: suggestion }).check();
  await expanded.getByRole("button", { name: /^Thêm 1 tiêu chí đã chọn/ }).click();
  await page.getByRole("dialog", { name: "Khối đang chọn" }).getByRole("button", { name: "Đóng" }).click();
}

test("soạn bài kiểu bài 07 hoàn toàn bằng giao diện, lưu thành bản, tự kiểm trên file thật đạt", async ({
  page,
}) => {
  const exerciseId = await createBai07();
  await signInPage(page);
  await page.goto(`/exercises/${exerciseId}/compose`);

  await addStep(page, {
    sheetOption: /^Bai_1/,
    title: "Gộp ô tiêu đề",
    range: "B2:F2",
    task: "Gộp vùng B2:F2 thành một ô tiêu đề.",
  });
  await addRibbon(page, 1, "MergeCenter");
  await addFlagFromSolution(page, 1, /Gộp ô · B2:F2/);

  await addStep(page, {
    sheetOption: /^Bai_2/,
    title: "Bỏ gộp tiêu đề",
    range: "A1:D1",
    task: "Bỏ gộp vùng A1:D1 ở trang Bai_2.",
  });
  await addRibbon(page, 2, "UnmergeCells");
  await addFlagFromSolution(page, 2, /Gộp ô · A1:D1/);

  await addStep(page, {
    sheetOption: /^Bai_2/,
    title: "Đọc Hộp Tên",
    range: "C5",
    task: "Chọn ô Tổng cộng rồi đọc địa chỉ trên Hộp Tên.",
  });
  await addBlock(page, 3, /Câu hỏi trả lời trên Desktop/);
  const question = blockConfig(page, 3);
  await question.getByLabel("Câu hỏi").fill("Hộp Tên hiện địa chỉ nào khi chọn ô Tổng cộng?");
  await question.getByLabel("Câu trả lời đúng").fill("C5");
  await question.getByLabel("Lời khen khi đúng").fill("Đúng, cột C dòng 5.");
  await question.getByLabel("Lời giải thích khi sai").fill("Nhìn Hộp Tên bên trái thanh công thức.");

  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });
  await page.getByRole("button", { name: "Lưu thành bản kịch bản" }).click();
  await expect(page).toHaveURL(/\/scripts\/[0-9a-f-]+$/);

  const versionId = page.url().split("/").at(-1) ?? "";
  const context = await apiContext();
  const version = (await (await context.get(`${E2E_API}/scripts/${versionId}`)).json()) as {
    content: {
      sheet_groups: { sheet: string; step_ids: string[] }[];
      steps: { checks: { type: string; merged?: boolean }[]; guide?: { action: string }[] }[];
    };
  };
  expect(version.content.sheet_groups.map((g) => [g.sheet, g.step_ids.length])).toEqual([
    ["Bai_1", 1],
    ["Bai_2", 2],
  ]);
  const [merge, unmerge, nameBox] = version.content.steps;
  expect(merge.checks.map((c) => [c.type, c.merged])).toEqual([["merged", true]]);
  expect(unmerge.checks.map((c) => [c.type, c.merged])).toEqual([["merged", false]]);
  expect(nameBox.checks.map((c) => c.type)).toEqual(["learner_answer"]);
  const report = (await (await context.post(`${E2E_API}/scripts/${versionId}/self-check`)).json()) as {
    errors: string[];
  };
  expect(report.errors).toEqual([]);
  await context.dispose();
});

test("kéo chuột trên lưới xem trước chọn vùng của khối Chọn vùng (trình duyệt thật)", async ({ page }) => {
  const exerciseId = await createBai07();
  await signInPage(page);
  await page.goto(`/exercises/${exerciseId}/compose`);
  await addStep(page, { sheetOption: /^Bai_1/, title: "Chọn vùng thử", range: "A1", task: "Chọn vùng." });
  await stepDetail(page, 1)
    .getByRole("button", { name: /^2\. Chọn vùng/ })
    .click();
  // Bấm "Chọn trên bảng" tự mở ngăn kéo rộng với lưới Excel hiện ngay, không cần bấm Mở rộng trước
  await blockConfig(page, 1).getByRole("button", { name: "Chọn trên bảng" }).click();
  await expect(page.getByRole("dialog", { name: "Khối đang chọn" })).toBeVisible();
  const panel = blockConfig(page, 1);
  await expect(panel.getByRole("button", { name: /^Ô D4(:|$)/ })).toBeInViewport();
  const from = await panel.getByRole("button", { name: /^Ô B2(:|$)/ }).boundingBox();
  const to = await panel.getByRole("button", { name: /^Ô D4(:|$)/ }).boundingBox();
  if (!from || !to) throw new Error("không thấy ô trên lưới");
  await page.mouse.move(from.x + from.width / 2, from.y + from.height / 2);
  await page.mouse.down();
  await page.mouse.move(to.x + to.width / 2, to.y + to.height / 2, { steps: 8 });
  await page.mouse.up();
  await expect(panel.getByLabel("Địa chỉ vùng ô (A1)")).toHaveValue("B2:D4");
  await panel.getByRole("button", { name: "File đáp án" }).click();
  await expect(panel.getByRole("table", { name: /Lưới Bai_1 · đáp án/ })).toBeVisible();
});
