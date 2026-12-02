import type { AuthoringIssue } from "./authoring";
import { type Reference, referenceLabel } from "./references";

/**
 * Chọn nguồn trích dẫn cho bước hoặc một cấp gợi ý (GĐ7 bước 7.1). Mã nguồn không còn trong bài (đã xóa, hoặc
 * mở từ phiên bản cũ) vẫn hiện, đánh dấu lỗi để bỏ chọn; lỗi của Backend lấy theo đường dẫn `…/reference_ids/<i>`.
 */
export function ReferencePicker({
  label,
  references,
  selected,
  readOnly,
  issues = [],
  emptyText,
  onChange,
}: {
  label: string;
  references: Reference[];
  selected: string[];
  readOnly: boolean;
  /** Lỗi tại `…/reference_ids` của chỗ dùng này. */
  issues?: AuthoringIssue[];
  /** Câu hiện khi bài chưa có nguồn nào; không có thì ẩn cả bộ chọn. */
  emptyText?: string;
  onChange: (ids: string[]) => void;
}) {
  const known = new Set(references.map(({ id }) => id));
  const missing = selected.filter((id) => !known.has(id));
  const errors = issues.filter((issue) => issue.level === "error");
  if (references.length === 0 && missing.length === 0) {
    return emptyText ? <p className="small muted reference-picker__empty">{emptyText}</p> : null;
  }

  function toggle(id: string, on: boolean) {
    // Giữ thứ tự nguồn của bài; mã đã mất nằm cuối cho tới khi bỏ chọn
    const next = new Set(selected);
    if (on) next.add(id);
    else next.delete(id);
    onChange([...references.map((ref) => ref.id), ...missing].filter((other) => next.has(other)));
  }

  return (
    <fieldset
      className="reference-picker"
      data-invalid={errors.length > 0 || missing.length > 0 || undefined}
    >
      <legend className="small">{label}</legend>
      {references.map((ref) => (
        <label key={ref.id} className="reference-picker__item" title={ref.quote}>
          <input
            type="checkbox"
            disabled={readOnly}
            checked={selected.includes(ref.id)}
            onChange={(event) => toggle(ref.id, event.target.checked)}
          />
          {referenceLabel(ref)}
        </label>
      ))}
      {missing.map((id) => (
        <label key={id} className="reference-picker__item reference-picker__item--missing">
          <input type="checkbox" disabled={readOnly} checked onChange={() => toggle(id, false)} />
          Nguồn “{id}” không còn trong bài: bỏ chọn
        </label>
      ))}
      {errors.map((issue) => (
        <p key={`${issue.path}:${issue.code}`} className="field__error" role="alert">
          {issue.message}
        </p>
      ))}
    </fieldset>
  );
}
