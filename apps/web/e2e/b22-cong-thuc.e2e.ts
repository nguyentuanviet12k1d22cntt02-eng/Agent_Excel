/**
 * Bước 5.6: soạn b22 (hàm SUM) hoàn toàn bằng giao diện với khối Nhập công thức, Sao chép công thức và Điểm kiểm
 * tra sinh từ nút của khối; Backend thật lưu, chốt thành bản và tự kiểm tầng 3 trên file đề/đáp án b22 không lỗi.
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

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
} from "./helpers";

const FOLDER = resolve(import.meta.dirname, "../../../packages/excel_core/tests/fixtures/b22");

async function createB22(): Promise<string> {
  const file = (name: string) => ({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: readFileSync(resolve(FOLDER, name)),
  });
  const context = await apiContext();
  const created = await context.post(`${E2E_API}/exercises`, {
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

async function addFormula(page: Page, step: number, fn: string, range: string) {
  await addBlock(page, step, /Nhập công thức/);
  const panel = blockConfig(page, step);
  await panel.getByLabel("Hàm", { exact: true }).fill(fn);
  await panel
    .getByRole("list", { name: "Hàm tìm được" })
    .getByRole("button", { name: fn, exact: true })
    .click();
  await panel.getByLabel("Vùng của tham số 1").fill(range);
  await panel.getByRole("button", { name: "Thêm Điểm kiểm tra công thức" }).click();
}

async function addFill(page: Page, step: number, from: string, range: string) {
  await addBlock(page, step, /Sao chép công thức/);
  const panel = blockConfig(page, step);
  await panel.getByLabel("Ô nguồn").fill(from);
  await panel.getByLabel("Vùng đích").fill(range);
  await panel.getByRole("button", { name: "Thêm Điểm kiểm tra sao chép" }).click();
}

test("soạn b22 bằng khối Nhập/Sao chép công thức, lưu thành bản, tự kiểm trên file thật đạt", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const exerciseId = await createB22();
  await signInPage(page);
  await page.goto(`/exercises/${exerciseId}/compose`);

  await addStep(page, { title: "Tổng tiền ngày đầu tiên", range: "F9" });
  await addFormula(page, 1, "SUM", "C9:E9");
  await addStep(page, { title: "Sao chép cho các ngày còn lại", range: "F10:F19" });
  await addFill(page, 2, "F9", "F10:F19");
  await addStep(page, { title: "Dòng TỔNG CỘNG", range: "C20:F20" });
  await addFormula(page, 3, "SUM", "C9:C19");
  await addFill(page, 3, "C20", "D20:F20");

  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });
  await page.getByRole("button", { name: "Lưu thành bản kịch bản" }).click();
  await expect(page).toHaveURL(/\/scripts\/[0-9a-f-]+$/, { timeout: 15_000 });

  const versionId = page.url().split("/").at(-1) ?? "";
  const context = await apiContext();
  const version = (await (await context.get(`${E2E_API}/scripts/${versionId}`)).json()) as {
    content: { steps: { guide?: { action: string; formula?: string }[]; hints: { text: string }[] }[] };
  };
  const formulas = version.content.steps.flatMap((s) =>
    (s.guide ?? []).filter((g) => g.action === "enter_formula"),
  );
  expect(formulas.map((g) => g.formula)).toEqual(["=SUM(C9:E9)", "=SUM(C9:C19)"]);
  expect(version.content.steps[0]?.hints[1]?.text).toContain("Dùng hàm SUM");
  const report = (await (await context.post(`${E2E_API}/scripts/${versionId}/self-check`)).json()) as {
    errors: string[];
  };
  expect(report.errors).toEqual([]);
  await context.dispose();
});
