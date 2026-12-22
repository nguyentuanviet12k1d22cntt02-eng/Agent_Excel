/**
 * Ô nhập danh sách tham số của tiêu chí "Đúng hàm và tham số" (`formula_arguments`, GĐ5 bước 5.3): mỗi dòng là
 * vị trí tham số và vùng mong đợi (có thể bắt buộc dấu $) hoặc giá trị hằng (số, chữ, đúng/sai).
 */
import type { ArgumentSpec } from "./argumentsText";

type Mode = "range" | "number" | "text" | "boolean";

function modeOf(item: ArgumentSpec): Mode {
  if (item.range !== undefined) return "range";
  if (typeof item.value === "boolean") return "boolean";
  if (typeof item.value === "number") return "number";
  return item.value === undefined ? "range" : "text";
}

function withMode(item: ArgumentSpec, mode: Mode): ArgumentSpec {
  const base = { position: item.position };
  if (mode === "range") return { ...base, range: "" };
  if (mode === "boolean") return { ...base, value: false };
  if (mode === "number") return { ...base, value: 0 };
  return { ...base, value: "" };
}

export function ArgumentsField({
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
  onChange: (next: ArgumentSpec[]) => void;
}) {
  const items = Array.isArray(value) ? (value as ArgumentSpec[]) : [];
  const set = (index: number, item: ArgumentSpec) =>
    onChange(items.map((old, i) => (i === index ? item : old)));
  const next = items.reduce((max, item) => Math.max(max, item.position), 0) + 1;
  return (
    <fieldset className="arguments-field" aria-invalid={error ? true : undefined}>
      <legend>{label}</legend>
      {items.map((item, index) => {
        const mode = modeOf(item);
        const n = String(index + 1);
        return (
          <div key={index} className="arguments-field__row">
            <label className="arguments-field__pos">
              <span>Tham số thứ</span>
              <input
                type="number"
                className="input node-form__input--num"
                min={1}
                max={255}
                aria-label={`Vị trí tham số ${n}`}
                disabled={readOnly}
                value={item.position}
                onChange={(e) => set(index, { ...item, position: Math.max(1, Number(e.target.value) || 1) })}
              />
            </label>
            <select
              className="input formula-form__arg-type"
              aria-label={`Loại tham số ${n}`}
              disabled={readOnly}
              value={mode}
              onChange={(e) => set(index, withMode(item, e.target.value as Mode))}
            >
              <option value="range">Vùng ô</option>
              <option value="number">Số</option>
              <option value="text">Chữ</option>
              <option value="boolean">Đúng/Sai</option>
            </select>
            {mode === "range" && (
              <>
                <input
                  type="text"
                  className="input node-form__input--a1"
                  aria-label={`Vùng của tham số ${n}`}
                  disabled={readOnly}
                  placeholder="$H$4:$I$6"
                  value={item.range ?? ""}
                  onChange={(e) => set(index, { ...item, range: e.target.value.trim().toUpperCase() })}
                />
                <label className="node-form__check">
                  <input
                    type="checkbox"
                    disabled={readOnly}
                    checked={item.absolute ?? false}
                    onChange={(e) => {
                      const updated: ArgumentSpec = { ...item };
                      if (e.target.checked) updated.absolute = true;
                      else delete updated.absolute;
                      set(index, updated);
                    }}
                  />
                  <span>Bắt buộc dấu $</span>
                </label>
              </>
            )}
            {mode === "number" && (
              <input
                type="number"
                className="input node-form__input--num"
                aria-label={`Giá trị của tham số ${n}`}
                disabled={readOnly}
                value={typeof item.value === "number" ? item.value : 0}
                onChange={(e) => set(index, { position: item.position, value: Number(e.target.value) })}
              />
            )}
            {mode === "text" && (
              <input
                type="text"
                className="input node-form__input--short"
                aria-label={`Giá trị của tham số ${n}`}
                disabled={readOnly}
                value={typeof item.value === "string" ? item.value : ""}
                onChange={(e) => set(index, { position: item.position, value: e.target.value })}
              />
            )}
            {mode === "boolean" && (
              <select
                className="input node-form__input--short"
                aria-label={`Giá trị của tham số ${n}`}
                disabled={readOnly}
                value={item.value === true ? "true" : "false"}
                onChange={(e) => set(index, { position: item.position, value: e.target.value === "true" })}
              >
                <option value="false">FALSE (khớp chính xác)</option>
                <option value="true">TRUE</option>
              </select>
            )}
            {!readOnly && (
              <button
                type="button"
                className="btn btn--small btn--ghost"
                aria-label={`Xóa tham số ${n}`}
                onClick={() => onChange(items.filter((_, i) => i !== index))}
              >
                ✕
              </button>
            )}
          </div>
        );
      })}
      {!readOnly && (
        <div>
          <button
            type="button"
            className="btn btn--small"
            onClick={() => onChange([...items, { position: next, range: "" }])}
          >
            + Thêm tham số
          </button>
        </div>
      )}
      {error && <p className="field__error">{error}</p>}
    </fieldset>
  );
}
