/**
 * Quản lý hiển thị lỗi cho khối vừa thêm (GĐ4 mục 7):
 * - Khối vừa thêm chưa đụng tới (`pristine === true`): ô bắt buộc còn trống chỉ hiện chữ nhỏ "Cần điền",
 *   không tô đỏ viền.
 * - Sau khi rời ô (`onBlur`), sau khi bấm Kiểm tra / Lưu thành bản, hoặc đi từ "Đến chỗ sửa": hiện lỗi đỏ.
 */
import { useState, type ReactNode } from "react";

/** Chuột đang được nhấn giữ: theo dõi ở mức trang vì `blur` không cho biết lý do rời ô. */
let pointerDown = false;
if (typeof document !== "undefined") {
  document.addEventListener("pointerdown", () => (pointerDown = true), true);
  for (const type of ["pointerup", "pointercancel"]) {
    document.addEventListener(type, () => (pointerDown = false), true);
  }
}

/**
 * Chạy `action` ngay, hoặc sau khi thả chuột nếu chuột đang nhấn. Dòng lỗi hiện giữa lúc nhấn và thả sẽ đẩy
 * nút khỏi con trỏ, làm mất cú bấm (ví dụ bấm tên hàm ngay dưới ô "Hàm").
 */
function afterPointerRelease(action: () => void) {
  if (!pointerDown) {
    action();
    return;
  }
  const done = () => {
    document.removeEventListener("pointerup", done, true);
    document.removeEventListener("pointercancel", done, true);
    // `click` phát ngay sau `pointerup`: để cú bấm xử lý xong rồi mới đổi bố cục
    setTimeout(action, 0);
  };
  document.addEventListener("pointerup", done, true);
  document.addEventListener("pointercancel", done, true);
}

export interface FieldRevealState {
  error?: string;
  needsFill: boolean;
  onBlur: () => void;
}

export function useFieldReveal(pristine: boolean, revealSignal: number) {
  const [touched, setTouched] = useState<ReadonlySet<string>>(() => new Set());
  const [forceAll, setForceAll] = useState(false);
  const [lastSignal, setLastSignal] = useState(revealSignal);

  if (revealSignal !== lastSignal) {
    setLastSignal(revealSignal);
    if (!forceAll) setForceAll(true);
  }

  const showAll = !pristine || forceAll;

  function markTouched(field: string) {
    afterPointerRelease(() => {
      setTouched((previous) => (previous.has(field) ? previous : new Set([...previous, field])));
    });
  }

  function fieldState(field: string, error: string | undefined, isEmpty: boolean): FieldRevealState {
    const onBlur = () => markTouched(field);
    if (!error) return { needsFill: false, onBlur };
    const revealed = showAll || touched.has(field);
    if (!revealed && isEmpty) {
      return { error: undefined, needsFill: true, onBlur };
    }
    return { error, needsFill: false, onBlur };
  }

  return { fieldState, showAll };
}

/** Hiển thị chữ nhắc nhỏ "Cần điền" thay cho viền đỏ khi ô bắt buộc của khối mới chưa được chạm tới. */
export function hintWithRequired(needsFill: boolean, hint?: ReactNode): ReactNode {
  if (!needsFill) return hint;
  if (!hint) return <span className="field__required">Cần điền</span>;
  return (
    <>
      <span className="field__required">Cần điền</span> · {hint}
    </>
  );
}
