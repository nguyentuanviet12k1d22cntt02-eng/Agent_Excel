/**
 * Ô nhập các số liệu ở khu vực Values của PivotTable (`pivot_table.values`): mỗi dòng là một cột dữ liệu,
 * cách tính và tên hiển thị (hai ô sau bỏ trống thì không kiểm).
 */
import { PIVOT_FUNCTIONS, type PivotValueSpec } from "./pivotValues";

export function PivotValuesField({
  label,
  value,
  readOnly = false,
  error,
  onChange,
}: {
  label: string;
  value: unknown;
  readOnly?: boolean;
  error?: string;
  onChange: (next: PivotValueSpec[] | undefined) => void;
}) {
  const items = Array.isArray(value) ? (value as PivotValueSpec[]) : [];
  const emit = (next: PivotValueSpec[]) => onChange(next.length > 0 ? next : undefined);
  const set = (index: number, patch: Partial<PivotValueSpec>) =>
    emit(
      items.map((old, i) => {
        if (i !== index) return old;
        const merged = { ...old, ...patch };
        return {
          field: merged.field,
          ...(merged.function ? { function: merged.function } : {}),
          ...(merged.label ? { label: merged.label } : {}),
        };
      }),
    );
  return (
    <fieldset className="arguments-field" aria-invalid={error ? true : undefined}>
      <legend>{label}</legend>
      {items.map((item, index) => {
        const n = String(index + 1);
        return (
          <div key={index} className="arguments-field__row">
            <input
              type="text"
              className="input node-form__input--short"
              aria-label={`Cột dữ liệu của số liệu ${n}`}
              disabled={readOnly}
              placeholder="Doanh thu"
              value={item.field}
              onChange={(e) => set(index, { field: e.target.value })}
            />
            <select
              className="input formula-form__arg-type"
              aria-label={`Cách tính của số liệu ${n}`}
              disabled={readOnly}
              value={item.function ?? ""}
              onChange={(e) => set(index, { function: e.target.value })}
            >
              <option value="">Không kiểm cách tính</option>
              {PIVOT_FUNCTIONS.map(([id, name]) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
            <input
              type="text"
              className="input node-form__input--short"
              aria-label={`Tên hiển thị của số liệu ${n}`}
              disabled={readOnly}
              placeholder="Tên hiển thị (tùy chọn)"
              value={item.label ?? ""}
              onChange={(e) => set(index, { label: e.target.value })}
            />
            {!readOnly && (
              <button
                type="button"
                className="btn btn--small btn--ghost"
                aria-label={`Xóa số liệu ${n}`}
                onClick={() => emit(items.filter((_, i) => i !== index))}
              >
                ✕
              </button>
            )}
          </div>
        );
      })}
      {!readOnly && (
        <button
          type="button"
          className="btn btn--small"
          onClick={() => emit([...items, { field: "", function: "sum" }])}
        >
          Thêm số liệu
        </button>
      )}
      {error && <span className="field__error">{error}</span>}
    </fieldset>
  );
}
