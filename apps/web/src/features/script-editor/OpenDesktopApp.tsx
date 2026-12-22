import { useState } from "react";

/** Link tải bản cài mới nhất của ứng dụng Desktop (không đổi giữa các bản, T7.10). */
export const DESKTOP_DOWNLOAD_URL =
  "https://github.com/nguyentuanviet12k1d22cntt02-eng/Agent_Excel/releases/latest/download/GiaSuExcel-Setup.exe";

/**
 * Mở ứng dụng Gia sư Excel đã cài bằng link `giasuexcel://<việc>/<id>` (bộ cài 0.5.0 trở lên đăng ký giao thức
 * này). Lệnh chạy từ mã nguồn chỉ còn cho nhóm phát triển, gói trong phần mở rộng.
 */
export function OpenDesktopApp({
  action,
  targetId,
  label,
}: {
  action: "record" | "preview";
  targetId: string;
  label: string;
}) {
  const link = `giasuexcel://${action}/${targetId}`;
  const command = `.venv\\Scripts\\python -m tutor_desktop ${action === "record" ? "--record" : "--version"} ${targetId}`;
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  return (
    <div className="open-app">
      <a className="btn btn--primary open-app__button" href={link}>
        {label}
      </a>
      <p className="muted small">
        Trình duyệt hỏi “Mở Gia sư Excel?” thì bấm <strong>Mở</strong>. Chưa cài ứng dụng, hoặc bấm nút mà
        không thấy gì: <a href={DESKTOP_DOWNLOAD_URL}>tải bản cài mới nhất</a> (0.5.0 trở lên), cài rồi bấm
        lại.
      </p>
      <details className="open-app__dev">
        <summary className="muted small">Chạy từ mã nguồn (nhóm phát triển)</summary>
        <div className="run-command">
          <code>{command}</code>
          <button type="button" className="btn btn--small" onClick={() => void copy()}>
            {copied ? "Đã chép" : "Chép lệnh"}
          </button>
        </div>
      </details>
    </div>
  );
}
