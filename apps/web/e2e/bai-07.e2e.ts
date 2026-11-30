/**
 * Bước 2.3: soạn hoàn toàn bằng giao diện một bài kiểu bài 07 (hai trang tính, gộp và bỏ gộp ô, câu hỏi Hộp
 * Tên), tiêu chí lấy từ chênh lệch đề/đáp án thật của Backend, lưu thành bản và tự kiểm tầng 3 không lỗi.
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";

import { expect, type Page, request, test } from "@playwright/test";

const API = `${process.env.E2E_BACKEND_URL ?? ""}/api/v1`;
const EMAIL = process.env.E2E_EMAIL ?? "";
const PASSWORD = process.env.E2E_PASSWORD ?? "";
const SAVED = "Đã lưu trên máy chủ.";

async function apiContext() {
  const anonymous = await request.newContext();
  const login = await anonymous.post(`${API}/auth/login`, { data: { email: EMAIL, password: PASSWORD } });
  const { access_token } = (await login.json()) as { access_token: string };
  await anonymous.dispose();
  return request.newContext({ extraHTTPHeaders: { Authorization: `Bearer ${access_token}` } });
}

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
  const created = await context.post(`${API}/exercises`, {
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

const detail = (page: Page, step: number) =>
  page.getByRole("region", { name: new RegExp(`^Sơ đồ nội dung bước ${String(step)}`) });
const config = (page: Page, step: number) =>
  page.getByRole("region", { name: `Cấu hình node bước ${String(step)}` });

async function addStep(page: Page, sheetOption: RegExp, title: string, range: string, task: string) {
  await page.getByRole("button", { name: "Thêm bước", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Thêm bước vào quy trình" });
  await dialog.getByLabel("Tên bước").fill(title);
  const groups = dialog.getByRole("combobox");
  const option = (await groups.locator("option").allTextContents()).find((text) => sheetOption.test(text));
  if (option) await groups.selectOption({ label: option });
  await dialog.getByLabel("Vùng ô").fill(range);
  await dialog.getByLabel("Yêu cầu dành cho học viên").fill(task);
  await dialog.getByRole("button", { name: "Tạo bước" }).click();
}

async function addBlock(page: Page, step: number, kind: RegExp) {
  await detail(page, step).getByRole("button", { name: "Thêm", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: `Thêm khối mới vào Bước ${String(step)}` });
  await dialog.getByRole("radio", { name: kind }).check();
  await dialog.getByRole("button", { name: "Thêm khối" }).click();
}

async function addRibbon(page: Page, step: number, control: string) {
  await addBlock(page, step, /Chọn chức năng Chỉ định/);
  const panel = config(page, step);
  await panel.getByLabel("Tìm chức năng Excel").fill(control);
  await panel
    .getByRole("button", { name: new RegExp(control) })
    .first()
    .click();
}

/** Red Flag với tiêu chí "Lấy từ đáp án": Backend so đề/đáp án trong vùng của cờ. */
async function addFlagFromSolution(page: Page, step: number, suggestion: RegExp) {
  await addBlock(page, step, /Red Flag · Điểm kiểm tra/);
  const panel = config(page, step);
  // Bỏ tiêu chí mặc định (Giá trị đúng), chỉ giữ tiêu chí lấy từ đáp án
  await panel.getByRole("button", { name: /^Xóa tiêu chí Giá trị đúng/ }).click();
  await panel.getByRole("tab", { name: "Lấy từ đáp án" }).click();
  await panel.getByRole("button", { name: "Tìm thay đổi trong vùng" }).click();
  await panel.getByRole("checkbox", { name: suggestion }).check();
  await panel.getByRole("button", { name: /^Thêm 1 tiêu chí đã chọn/ }).click();
}

test("soạn bài kiểu bài 07 hoàn toàn bằng giao diện, lưu thành bản, tự kiểm trên file thật đạt", async ({
  page,
}) => {
  const exerciseId = await createBai07();
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Mật khẩu").fill(PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto(`/exercises/${exerciseId}/compose`);

  await addStep(page, /^Bai_1/, "Gộp ô tiêu đề", "B2:F2", "Gộp vùng B2:F2 thành một ô tiêu đề.");
  await addRibbon(page, 1, "MergeCenter");
  await addFlagFromSolution(page, 1, /Gộp ô · B2:F2/);

  await addStep(page, /^Bai_2/, "Bỏ gộp tiêu đề", "A1:D1", "Bỏ gộp vùng A1:D1 ở trang Bai_2.");
  await addRibbon(page, 2, "UnmergeCells");
  await addFlagFromSolution(page, 2, /Gộp ô · A1:D1/);

  await addStep(page, /^Bai_2/, "Đọc Hộp Tên", "C5", "Chọn ô Tổng cộng rồi đọc địa chỉ trên Hộp Tên.");
  await addBlock(page, 3, /Câu hỏi trả lời trên Desktop/);
  const question = config(page, 3);
  await question.getByLabel("Câu hỏi").fill("Hộp Tên hiện địa chỉ nào khi chọn ô Tổng cộng?");
  await question.getByLabel("Câu trả lời đúng").fill("C5");
  await question.getByLabel("Lời khen khi đúng").fill("Đúng, cột C dòng 5.");
  await question.getByLabel("Lời giải thích khi sai").fill("Nhìn Hộp Tên bên trái thanh công thức.");

  await expect(page.getByRole("status").first()).toHaveText(SAVED, { timeout: 15_000 });
  await page.getByRole("button", { name: /Lưu thành bản kịch bản/ }).click();
  await expect(page).toHaveURL(/\/scripts\/[0-9a-f-]+$/);

  const versionId = page.url().split("/").at(-1) ?? "";
  const context = await apiContext();
  const version = (await (await context.get(`${API}/scripts/${versionId}`)).json()) as {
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
  const report = (await (await context.post(`${API}/scripts/${versionId}/self-check`)).json()) as {
    errors: string[];
  };
  expect(report.errors).toEqual([]);
  await context.dispose();
});

test("kéo chuột trên lưới xem trước chọn vùng của khối Chọn vùng (trình duyệt thật)", async ({ page }) => {
  const exerciseId = await createBai07();
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Mật khẩu").fill(PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).not.toHaveURL(/\/login/);
  await page.goto(`/exercises/${exerciseId}/compose`);
  await addStep(page, /^Bai_1/, "Chọn vùng thử", "A1", "Chọn vùng.");
  await detail(page, 1)
    .getByRole("button", { name: /^2\. Chọn vùng/ })
    .click();
  const panel = config(page, 1);
  await panel.getByRole("button", { name: "Tải bảng để chọn ô" }).click();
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
