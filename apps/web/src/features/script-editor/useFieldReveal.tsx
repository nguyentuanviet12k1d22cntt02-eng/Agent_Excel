/**
 * Quản lý hiển thị lỗi cho khối vừa thêm (GĐ4 mục 7):
 * - Khối vừa thêm chưa đụng tới (`pristine === true`): ô bắt buộc còn trống chỉ hiện chữ nhỏ "Cần điền",
 *   không tô đỏ viền.
 * - Sau khi rời ô (`onBlur`), sau khi bấm Kiểm tra / Lưu thành bản, hoặc đi từ "Đến chỗ sửa": hiện lỗi đỏ.
 */
import { useState, type ReactNode } from "react";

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
    setTouched((previous) => (previous.has(field) ? previous : new Set([...previous, field])));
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
