/**
 * Kiểm thử đầu cuối trình soạn thủ công (bước 1.8): Backend thật (SQLite mới mỗi lần chạy) + Web dev thật,
 * trình duyệt Chromium. Chạy: `npm run e2e` (cần .venv của repo, hoặc đặt E2E_PYTHON trỏ tới python có
 * tutor_backend). Tài khoản thử sinh ngẫu nhiên mỗi lần chạy, không lưu ở đâu.
 */
import { randomBytes } from "node:crypto";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { defineConfig, devices } from "@playwright/test";

const BACKEND_PORT = 8031;
const WEB_PORT = 5181;

// Đặt một lần ở tiến trình chính; tiến trình chạy test kế thừa nên cùng tài khoản, cùng thư mục
process.env.E2E_EMAIL ??= "gv-e2e@kiem-thu.test";
process.env.E2E_PASSWORD ??= `E2e-${randomBytes(12).toString("base64url")}`;
process.env.E2E_DIR ??= join(tmpdir(), `tutor-e2e-${String(process.pid)}`);
process.env.E2E_BACKEND_URL ??= `http://127.0.0.1:${String(BACKEND_PORT)}`;

// Ca kiểm thử cần chạy python (dựng workbook thử) đọc lại qua biến này
const python = (process.env.E2E_PYTHON_EXE ??=
  process.env.E2E_PYTHON ??
  resolve(
    import.meta.dirname,
    process.platform === "win32" ? "../../.venv/Scripts/python.exe" : "../../.venv/bin/python",
  ));

export default defineConfig({
  testDir: "e2e",
  testMatch: "**/*.e2e.ts",
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: `http://127.0.0.1:${String(WEB_PORT)}`,
    actionTimeout: 10_000,
    trace: "retain-on-failure",
    // Khối có lỗi nhấp nhô liên tục; người dùng chọn giảm chuyển động thì CSS tắt hiệu ứng (editor.css)
    reducedMotion: "reduce",
  },
  webServer: [
    {
      command: `"${python}" e2e/serve_backend.py`,
      url: `http://127.0.0.1:${String(BACKEND_PORT)}/health`,
      env: { E2E_BACKEND_PORT: String(BACKEND_PORT), PYTHONIOENCODING: "utf-8" },
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${String(WEB_PORT)} --strictPort`,
      url: `http://127.0.0.1:${String(WEB_PORT)}`,
      env: { TUTOR_BACKEND_URL: `http://127.0.0.1:${String(BACKEND_PORT)}` },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
