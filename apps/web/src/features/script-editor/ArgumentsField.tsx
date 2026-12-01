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
  error,
  onChange,
}: {
  label: string;
  value: unknown;
  error?: string;
  onChange: (next: ArgumentSpec[]) => void;
}) {
  const items = Array.isArray(value) ? (value as ArgumentSpec[]) : [];
  const set = (index: number, item: ArgumentSpec) =>
    onChange(items.map((old, i) => (i === index ? item : old)));
  const next = items.reduce((max, item) => Math.max(max, item.position), 0) + 1;
  return (
    <fieldset className="flag-form__multi field--full" aria-invalid={error ? true : undefined}>
      <legend>{label}</legend>
      {items.map((item, index) => {
        const mode = modeOf(item);
        const n = String(index + 1);
        return (
          <div key={index} className="flag-form__argument">
            <label>
              Tham số thứ
              <input
                type="number"
                className="input"
                min={1}
                max={255}
                aria-label={`Vị trí tham số ${n}`}
                value={item.position}
                onChange={(e) => set(index, { ...item, position: Math.max(1, Number(e.target.value) || 1) })}
              />
            </label>
            <select
              className="input"
              aria-label={`Loại tham số ${n}`}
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
                  className="input"
                  aria-label={`Vùng của tham số ${n}`}
                  placeholder="$H$4:$I$6 (tính ở ô đầu vùng)"
                  value={item.range ?? ""}
                  onChange={(e) => set(index, { ...item, range: e.target.value.trim().toUpperCase() })}
                />
                <label className="flag-form__check">
                  <input
                    type="checkbox"
                    checked={item.absolute ?? false}
                    onChange={(e) => {
                      const next: ArgumentSpec = { ...item };
                      if (e.target.checked) next.absolute = true;
                      else delete next.absolute;
                      set(index, next);
                    }}
                  />
                  Bắt buộc dấu $
                </label>
              </>
            )}
            {mode === "number" && (
              <input
                type="number"
                className="input"
                aria-label={`Giá trị của tham số ${n}`}
                value={typeof item.value === "number" ? item.value : 0}
                onChange={(e) => set(index, { position: item.position, value: Number(e.target.value) })}
              />
            )}
            {mode === "text" && (
              <input
                className="input"
                aria-label={`Giá trị của tham số ${n}`}
                value={typeof item.value === "string" ? item.value : ""}
                onChange={(e) => set(index, { position: item.position, value: e.target.value })}
              />
            )}
            {mode === "boolean" && (
              <select
                className="input"
                aria-label={`Giá trị của tham số ${n}`}
                value={item.value === true ? "true" : "false"}
                onChange={(e) => set(index, { position: item.position, value: e.target.value === "true" })}
              >
                <option value="false">FALSE (khớp chính xác)</option>
                <option value="true">TRUE</option>
              </select>
            )}
            <button
              type="button"
              className="btn btn--small"
              aria-label={`Xóa tham số ${n}`}
              onClick={() => onChange(items.filter((_, i) => i !== index))}
            >
              ✕
            </button>
          </div>
        );
      })}
      <button
        type="button"
        className="btn btn--small"
        onClick={() => onChange([...items, { position: next, range: "" }])}
      >
        + Thêm tham số
      </button>
      {error && <p className="field__error">{error}</p>}
    </fieldset>
  );
}
