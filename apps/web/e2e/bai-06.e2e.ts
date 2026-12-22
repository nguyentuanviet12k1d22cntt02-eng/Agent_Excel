/**
 * Bước 4.2: soạn hoàn toàn bằng giao diện một bài theo quy trình (kiểu bài 06, bộ mẫu b01): sáu thao tác cấu
 * trúc trên cột; Backend thật mô phỏng từng thao tác trên file đề, đề xuất Điểm kiểm tra; lưu thành bản, tự kiểm
 * tầng 3 không lỗi (làm hết các thao tác ra đúng đáp án, mọi điều kiện đạt đúng trạng thái).
 */
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, type Page, test } from "@playwright/test";

import {
  addBlock,
  addStep,
  apiContext,
  blockConfig,
  diagram,
  E2E_API,
  SAVED,
  saveStatus,
  signInPage,
  stepDetail,
} from "./helpers";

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

async function createBai06(): Promise<string> {
  const file = (name: string) => ({
    name,
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: readFileSync(resolve(FOLDER, name)),
  });
  const context = await apiContext();
  const created = await context.post(`${E2E_API}/exercises`, {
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

async function addOperation(page: Page, step: number, op: Operation) {
  await addBlock(page, step, /Thao tác cấu trúc/);
  const panel = blockConfig(page, step);
  await panel.getByLabel("Thao tác", { exact: true }).selectOption({ label: op.action });
  await panel.getByLabel(op.action === "Chèn" ? "Chèn vào trước cột" : "Các cột").fill(op.lines);
}

test("soạn bài theo quy trình (kiểu bài 06) bằng giao diện, Điểm kiểm tra đề xuất, tự kiểm trên file thật đạt", async ({
  page,
}) => {
  test.setTimeout(120_000);
  const exerciseId = await createBai06();
  await signInPage(page);
  await page.goto(`/exercises/${exerciseId}/compose`);

  // Ghi đủ sáu thao tác trước: thao tác đổi kích thước lấy số đo theo đáp án qua các thao tác sau nó
  for (const [i, op] of OPERATIONS.entries()) {
    await addStep(page, { title: op.title, range: op.range });
    await addOperation(page, i + 1, op);
  }
  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });

  for (const [i, op] of OPERATIONS.entries()) {
    const step = i + 1;
    await diagram(page)
      .getByRole("button", { name: `${String(step)}. ${op.title}`, exact: true })
      .click();
    await stepDetail(page, step)
      .getByRole("button", { name: /^\d+\. Thao tác cấu trúc:/ })
      .click();
    const panel = blockConfig(page, step);
    await panel.getByRole("button", { name: "Xem trạng thái sau thao tác" }).click();
    const result = panel.getByRole("region", { name: "Trạng thái sau thao tác" });
    await expect(result).toBeVisible({ timeout: 15_000 });
    if (op.action === "Đổi kích thước") {
      await result.getByRole("button", { name: "Dùng số đo theo đáp án" }).click();
    }
    await result
      .getByRole("button", { name: `Thêm Điểm kiểm tra với ${String(op.checks)} điều kiện` })
      .click();
    await expect(
      stepDetail(page, step).getByRole("button", { name: /^\d+\. Điểm kiểm tra: Điểm kiểm tra kết quả/ }),
    ).toBeVisible();
  }

  await expect(saveStatus(page)).toHaveText(SAVED, { timeout: 15_000 });
  await page.getByRole("button", { name: "Lưu thành bản kịch bản" }).click();
  await expect(page).toHaveURL(/\/scripts\/[0-9a-f-]+$/, { timeout: 15_000 });

  const versionId = page.url().split("/").at(-1) ?? "";
  const context = await apiContext();
  const version = (await (await context.get(`${E2E_API}/scripts/${versionId}`)).json()) as {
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
  const report = (await (await context.post(`${E2E_API}/scripts/${versionId}/self-check`)).json()) as {
    errors: string[];
  };
  expect(report.errors).toEqual([]);
  await context.dispose();
});
