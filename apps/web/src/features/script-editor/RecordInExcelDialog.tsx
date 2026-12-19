import { useState } from "react";

import { Modal } from "@/components/Modal";

/**
 * Soạn bước bằng cách làm mẫu trên Excel (T6.13): ứng dụng Desktop mở bản sao file đề, ghi từng thao tác của
 * giảng viên (bôi vùng, bấm nút Ribbon, thao tác trong hộp thoại, gõ công thức, sao chép); mỗi lần “Ghi nhận
 * bước” thì bước được thêm vào cuối nhóm trang tính của nó trong bản đang soạn này. Desktop lưu thẳng lên máy
 * chủ, nên trang soạn tải lại bản mới nhất khi giảng viên ghi xong.
 */
export function RecordInExcelDialog({
  exerciseId,
  onReload,
  onClose,
}: {
  exerciseId: string;
  onReload: () => Promise<void>;
  onClose: () => void;
}) {
  const command = `.venv\\Scripts\\python -m tutor_desktop --record ${exerciseId}`;
  const [copied, setCopied] = useState(false);
  const [reloading, setReloading] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  async function reload() {
    setReloading(true);
    try {
      await onReload();
      onClose();
    } finally {
      setReloading(false);
    }
  }

  return (
    <Modal
      title="Ghi thao tác trên Excel"
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Đóng
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={reloading}
            onClick={() => void reload()}
          >
            {reloading ? "Đang tải…" : "Ghi xong: tải bản mới nhất"}
          </button>
        </>
      }
    >
      <p>
        Thay vì khai báo từng khối, làm mẫu ngay trên file đề: ứng dụng Desktop nhận ra từng thao tác, bạn xem
        lại rồi bấm <strong>Ghi nhận bước</strong>, bước được thêm vào bản đang soạn này.
      </p>
      <ol className="run-steps">
        <li>
          Mở PowerShell ở thư mục dự án và chạy lệnh dưới đây (Backend phải đang chạy):
          <div className="run-command">
            <code>{command}</code>
            <button type="button" className="btn btn--small" onClick={() => void copy()}>
              {copied ? "Đã chép" : "Chép lệnh"}
            </button>
          </div>
        </li>
        <li>Đăng nhập bằng tài khoản giảng viên. Ứng dụng mở một bản sao file đề trong Excel.</li>
        <li>
          Làm bước đầu tiên bằng chuột: bôi vùng, bấm nút trên Ribbon, chọn trong hộp thoại, gõ công thức rồi
          kéo sao chép. Danh sách thao tác hiện trên cửa sổ ghi; xóa thao tác thừa nếu bấm nhầm.
        </li>
        <li>
          Bấm <strong>Ghi nhận bước</strong>: học viên qua bước khi làm đủ chuỗi thao tác vừa ghi (chọn đúng
          vùng, bấm đúng công cụ, đúng thứ tự); chữ và công thức gõ vào thì kiểm theo đúng nội dung bạn gõ.
          Sửa tên bước và lời yêu cầu rồi lưu, làm tiếp bước sau.
        </li>
        <li>
          Ghi xong thì bấm nút dưới đây để thấy các bước mới trên sơ đồ; sau đó có thể bấm “Soạn bằng AI” để
          viết lời gợi ý.
        </li>
      </ol>
      <p className="muted small">
        Phím tắt (Ctrl+B, Ctrl+1…) không được ghi thành thao tác dẫn, nhưng kết quả của nó vẫn có trong điều
        kiện chấm. Đừng sửa sơ đồ ở trang này trong lúc ghi: hai nơi cùng lưu thì trang này sẽ hỏi tải bản mới
        nhất.
      </p>
    </Modal>
  );
}
