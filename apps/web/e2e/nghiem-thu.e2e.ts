/**
 * GĐ10 bước 10.1 (T8.6): soạn bằng giao diện một bài cho mỗi nhóm trong ma trận nghiệm thu (8 nhóm), không gọi LLM.
 * Mỗi nhóm: tạo bài qua biểu mẫu (file đề/đáp án của bộ dữ liệu thử `authoring_cases.json`), soạn bằng "Gợi ý từ
 * đề/đáp án" và các khối thêm tay, "Kiểm trên đề và đáp án" không có điều kiện chưa đạt, "Chấm thử file bài làm"
 * với bài làm đúng (không điều kiện nào trượt) và từng bài làm sai (trượt đúng mã lỗi mong đợi), rồi lưu thành bản.
 *
 * Đặt E2E_SUMMARY là đường dẫn file JSON để ghi lại kết quả từng nhóm (mã bài, mã bản, đếm tự kiểm, mã lỗi).
 */
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, type Locator, type Page, test } from "@playwright/test";

const EMAIL = process.env.E2E_EMAIL ?? "";
const PASSWORD = process.env.E2E_PASSWORD ?? "";
const SAVED = "Đã lưu trên máy chủ.";
const FIXTURES = resolve(import.meta.dirname, "../../../packages/excel_core/tests/fixtures");

interface Group {
  id: string;
  title: string;
  sheet: string;
  diff_kinds: string[];
  attempts: Record<string, { check: number; code: string }[]>;
}

const GROUPS = (
  JSON.parse(readFileSync(resolve(FIXTURES, "authoring_cases.json"), "utf8")) as { groups: Group[] }
).groups;

interface GroupResult {
  group: string;
  exercise_id: string;
  version_id: string;
  steps: number;
  self_check: Partial<Record<string, number>>;
  attempts: Record<string, { expected: string[]; failed: string[] }>;
}

const results: GroupResult[] = [];

test.afterAll(() => {
  if (process.env.E2E_SUMMARY)
    writeFileSync(process.env.E2E_SUMMARY, JSON.stringify(results, null, 2), "utf8");
});

const stepDetail = (page: Page, step: number) =>
  page.getByRole("region", { name: new RegExp(`^Sơ đồ nội dung bước ${String(step)}`) });
const config = (page: Page, step: number) =>
  page.getByRole("region", { name: `Cấu hình node bước ${String(step)}` });
const fixture = (group: Group, name: string) => resolve(FIXTURES, "authoring", group.id, `${name}.xlsx`);

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Mật khẩu").fill(PASSWORD);
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page).not.toHaveURL(/\/login/);
}

/** Tạo bài qua biểu mẫu "Tạo bài tập" như giảng viên, trả về mã bài. */
async function createExercise(page: Page, group: Group): Promise<string> {
  await page.goto("/exercises/new");
  await page.getByLabel("Tên bài").fill(`${group.title} (nghiệm thu)`);
  await page.getByLabel("Mã bài").fill(`nt-${group.id}-${Date.now().toString(36)}`);
  await page.getByLabel("File đề (.xlsx)").setInputFiles(fixture(group, "de"));
  await page.getByLabel("File đáp án (.xlsx)").setInputFiles(fixture(group, "dap-an"));
  await page.getByLabel("Trang tính mở đầu").selectOption(group.sheet);
  await page.getByRole("button", { name: "Tạo bài tập" }).click();
  await expect(page).toHaveURL(/\/exercises\/[0-9a-f-]+$/, { timeout: 30_000 });
  return page.url().split("/").at(-1) ?? "";
}

/** "Gợi ý từ đề/đáp án": thêm mọi bước gợi ý. */
async function addSuggestedSteps(page: Page): Promise<number> {
  await page.getByRole("button", { name: "Gợi ý từ đề/đáp án" }).click();
  const dialog = page.getByRole("dialog", { name: "Gợi ý bước từ đề và đáp án" });
  const add = dialog.getByRole("button", { name: /^Thêm \d+ bước$/ });
  await expect(add).toBeEnabled({ timeout: 30_000 });
  const count = await dialog.getByRole("list", { name: "Bước gợi ý" }).getByRole("listitem").count();
  await add.click();
  await expect(dialog).toBeHidden();
  return count;
}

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

/** Khối Kiểm chứng của bước: thêm tiêu chí "Mức 3" (đúng từng tham số) lấy từ đáp án cho vùng `range`. */
async function addArgumentsLevel(page: Page, step: number, title: string, range: string) {
  await page
    .getByRole("region", { name: "Sơ đồ kịch bản" })
    .getByRole("button", { name: `${String(step)}. ${title}`, exact: true })
    .click();
  await stepDetail(page, step)
    .getByRole("button", { name: /^\d+\. Kiểm chứng kết quả/ })
    .click();
  const panel = config(page, step);
  await panel.getByRole("tab", { name: "Lấy từ đáp án" }).click();
  await panel.getByRole("button", { name: "Tìm thay đổi trong vùng" }).click();
  const change = panel.locator("li", { has: page.locator("code", { hasText: new RegExp(`^${range}$`) }) });
  await change.getByRole("checkbox", { name: /Mức 3/ }).check();
  await panel.getByRole("button", { name: /^Thêm 1 tiêu chí đã chọn/ }).click();
}

/** Nhóm quan sát và tương tác: không có chênh lệch đề/đáp án, soạn tay bước quan sát và câu hỏi. */
async function composeObservation(page: Page) {
  await addStep(page, "Quan sát Hộp Tên", "B2", "Chọn ô B2 rồi nhìn Hộp Tên ở bên trái thanh công thức.");
  await addBlock(page, 1, /Học viên bấm Đã xong/);
  await config(page, 1).getByLabel("Câu nhắc cạnh nút Đã xong").fill("Thấy Hộp Tên hiện B2 thì bấm Đã xong.");

  await addStep(page, "Đọc địa chỉ trên Hộp Tên", "B6", "Chọn ô số lượng của Vở rồi đọc Hộp Tên.");
  await addBlock(page, 2, /Câu hỏi trả lời trên Desktop/);
  const question = config(page, 2);
  await question.getByLabel("Câu hỏi").fill("Hộp Tên hiện địa chỉ nào khi chọn ô số lượng của Vở?");
  await question.getByLabel("Câu trả lời đúng").fill("B6");
  await question.getByLabel("Lời khen khi đúng").fill("Đúng, cột B dòng 6.");
  await question.getByLabel("Lời giải thích khi sai").fill("Chọn ô số 25 rồi nhìn Hộp Tên bên trái.");

  const globals = page.getByRole("region", { name: "Điều kiện toàn bài" });
  await globals.getByRole("button", { name: "+ Dữ liệu gốc không bị sửa" }).click();
  await globals.getByLabel("Vùng của điều kiện 1").fill("A4:B7");
  return 2;
}

/** "Kiểm trên đề và đáp án": trả về số điều kiện theo kết quả. */
async function selfCheck(page: Page): Promise<Partial<Record<string, number>>> {
  await expect(page.getByRole("status").first()).toHaveText(SAVED, { timeout: 20_000 });
  await page.getByRole("button", { name: "Kiểm trên đề và đáp án" }).click();
  const panel = page.getByRole("region", { name: "Kết quả kiểm trên đề và đáp án" });
  const counts = panel.getByRole("list", { name: "Số điều kiện theo kết quả" });
  await expect(counts).toBeVisible({ timeout: 60_000 });
  const out: Partial<Record<string, number>> = {};
  for (const item of await counts.locator("li[data-state]").all()) {
    const state = (await item.getAttribute("data-state")) ?? "";
    if (state !== "coverage") out[state] = Number(await item.locator("strong").innerText());
  }
  return out;
}

/** "Chấm thử file bài làm": mã lỗi của các điều kiện trượt (bước và toàn bài). */
async function tryOut(page: Page, panel: Locator, file: string): Promise<string[]> {
  await panel.getByLabel("File bài làm (.xlsx)").setInputFiles(file);
  const graded = page.waitForResponse((r) => r.url().endsWith("/script-draft/try-out") && r.ok());
  await panel.getByRole("button", { name: "Chấm thử", exact: true }).click();
  await graded;
  await expect(panel.getByRole("button", { name: "Chấm thử", exact: true })).toBeEnabled();
  const codes = await panel.locator('li[data-status="failed"] code').allInnerTexts();
  return [...new Set(codes)].sort();
}

for (const group of GROUPS) {
  test(`nghiệm thu nhóm ${group.id}: soạn bằng giao diện, tự kiểm, chấm thử đúng/sai, lưu bản`, async ({
    page,
  }) => {
    test.setTimeout(240_000);
    await signIn(page);
    const exerciseId = await createExercise(page, group);
    await page.getByRole("link", { name: "Soạn thủ công" }).click();
    await expect(page).toHaveURL(/\/compose$/);

    let steps: number;
    if (group.diff_kinds.length > 0) {
      steps = await addSuggestedSteps(page);
    } else {
      steps = await composeObservation(page);
    }
    if (group.id === "cong-thuc") {
      // Đề yêu cầu phương pháp: kiểm từng tham số của VLOOKUP (bước 1) và SUM (bước 2)
      await addArgumentsLevel(page, 1, "Tính cột Phụ cấp bằng hàm VLOOKUP", "E4:E9");
      await addArgumentsLevel(page, 2, "Tính cột Tổng bằng hàm SUM", "F4:F9");
    }

    const counts = await selfCheck(page);
    expect(counts.failed ?? 0, "tự kiểm: không điều kiện nào chưa đạt").toBe(0);
    expect(counts.no_data ?? 0, "tự kiểm: không điều kiện nào thiếu dữ liệu").toBe(0);

    const panel = page.getByRole("region", { name: "Chấm thử file bài làm" });
    const attempts: GroupResult["attempts"] = {};
    for (const [name, expected] of Object.entries(group.attempts)) {
      const failed = await tryOut(page, panel, fixture(group, name));
      const want = [...new Set(expected.map((e) => e.code))].sort();
      attempts[name] = { expected: want, failed };
      if (want.length === 0) expect(failed, `${name}: bài làm đúng không trượt điều kiện nào`).toEqual([]);
      else expect(failed, `${name}: trượt đúng mã lỗi`).toEqual(expect.arrayContaining(want));
    }

    await page.getByRole("button", { name: /Lưu thành bản kịch bản/ }).click();
    await expect(page).toHaveURL(/\/scripts\/[0-9a-f-]+$/, { timeout: 30_000 });
    results.push({
      group: group.id,
      exercise_id: exerciseId,
      version_id: page.url().split("/").at(-1) ?? "",
      steps,
      self_check: counts,
      attempts,
    });
  });
}
