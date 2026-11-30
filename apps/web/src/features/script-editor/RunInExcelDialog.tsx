import { useState } from "react";

import type { ScriptVersion } from "@/api/types";
import { Alert } from "@/components/Alert";
import { Modal } from "@/components/Modal";
import { SCRIPT_STATUS_LABELS } from "@/lib/scriptLabels";

/**
 * Hướng dẫn chạy thử kịch bản ngay trên Excel bằng ứng dụng gia sư Desktop (chế độ giảng viên): app mở một bản
 * sao file đề trong Excel, hiện cửa sổ gia sư, dẫn theo các khối trên sơ đồ, khoanh vùng ô và nút Ribbon,
 * chấm các cờ Red Flag và tự chuyển bước.
 */
export function RunInExcelDialog({
  version,
  dirty,
  onClose,
}: {
  version: ScriptVersion;
  dirty: boolean;
  onClose: () => void;
}) {
  const command = `.venv\\Scripts\\python -m tutor_desktop --version ${version.id}`;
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
    <Modal
      title="Chạy thử trên Desktop"
      onClose={onClose}
      wide
      footer={
        <button type="button" className="btn btn--primary" onClick={onClose}>
          Đóng
        </button>
      }
    >
      {dirty && (
        <Alert kind="warning">
          Đang có thay đổi chưa lưu: ứng dụng chạy bản {version.revision} đã lưu. Bấm Lưu sơ đồ để tạo bản mới
          rồi mở lại hộp thoại này để chạy thử bản mới.
        </Alert>
      )}
      <p>
        Đang chạy thử: <strong>bản {version.revision}</strong> ({SCRIPT_STATUS_LABELS[version.status]}).
      </p>
      <ol className="run-steps">
        <li>
          Mở Excel. Mở PowerShell ở thư mục dự án và chạy lệnh dưới đây (Backend phải đang chạy):
          <div className="run-command">
            <code>{command}</code>
            <button type="button" className="btn btn--small" onClick={() => void copy()}>
              {copied ? "Đã chép" : "Chép lệnh"}
            </button>
          </div>
        </li>
        <li>
          Đăng nhập bằng tài khoản giảng viên. Ứng dụng tải một bản sao file đề và mở trong Excel của bạn.
        </li>
        <li>
          Làm bài trong Excel như một học viên. Cửa sổ gia sư hiện thẻ yêu cầu và thông báo của bước (khung
          tím ở vị trí thông báo), dẫn theo các khối Vùng / Chức năng trên sơ đồ, tự chuyển bước khi làm đúng.
        </li>
        <li>
          Thử các cờ <strong>Red Flag</strong>: làm đúng tới cờ thì gia sư không dẫn lại các thao tác trước
          cờ; cờ cuối đạt thì bước hoàn thành ngay; làm sai rồi sửa thì ô sai được khoanh đỏ.
        </li>
        <li>
          Bấm <strong>Xin gợi ý</strong> để xem từng cấp; đánh dấu “Khoanh vùng của bước” để luôn thấy vùng
          mục tiêu và chuỗi thao tác.
        </li>
      </ol>
      <p className="muted small">
        Ứng dụng chỉ đọc Excel, không sửa file nào khác và không đóng Excel của bạn. Mỗi lần chạy thử dùng một
        bản sao mới của file đề gốc.
      </p>
    </Modal>
  );
}
