/**
 * Tham số của khối Nhập công thức (GĐ5 bước 5.6–5.8): mỗi tham số là vùng ô (có thể cố định $, chọn trên bảng),
 * số, chữ, đúng/sai, biểu thức (như B2>=5), hàm con (lồng nhau, tham số của hàm con dùng lại chính danh sách
 * này) hoặc bỏ trống. Danh sách dòng theo danh mục hàm; tham số lặp lại (number2…) thêm được.
 */
import { useState } from "react";

import { requiredArguments, toggleAbsolute } from "./formulaArgs";
import type { FormulaArgument } from "./formulaText";
import { findFunction, FUNCTIONS, type FunctionParameter } from "./functionCatalog";
import { SheetPicker } from "./SheetPicker";
import type { EditorUiState } from "./useEditorUiState";

type Mode = "range" | "number" | "text" | "boolean" | "expression" | "call" | "empty";
const MAX_DEPTH = 3;

function modeOf(argument: FormulaArgument | undefined): Mode {
  if (!argument) return "empty";
  if (argument.range !== undefined) return "range";
  if (argument.expression !== undefined) return "expression";
  if (argument.call !== undefined) return "call";
  if (typeof argument.value === "boolean") return "boolean";
  if (typeof argument.value === "number") return "number";
  return argument.value === undefined ? "empty" : "text";
}

function blank(mode: Mode): FormulaArgument {
  if (mode === "range") return { range: "" };
  if (mode === "number") return { value: 0 };
  if (mode === "text") return { value: "" };
  if (mode === "boolean") return { value: false };
  if (mode === "expression") return { expression: "" };
  if (mode === "call") return { call: { function: "", arguments: [] } };
  return {};
}

/** Dòng tham số theo danh mục hàm; tham số lặp lại thêm được; hàm ngoài danh mục thì theo số đã nhập. */
function parameterRows(name: string, count: number): { label: string; parameter?: FunctionParameter }[] {
  const info = findFunction(name);
  if (!info)
    return Array.from({ length: Math.max(count, 1) }, (_, i) => ({ label: `Tham số ${String(i + 1)}` }));
  const rows: { label: string; parameter?: FunctionParameter }[] = [];
  const fixed = info.parameters.filter((p) => !p.repeat);
  const repeat = info.parameters.filter((p) => p.repeat);
  for (const parameter of fixed) rows.push({ label: parameter.name, parameter });
  let n = 2;
  while (rows.length < count && repeat.length > 0) {
    for (const parameter of repeat)
      rows.push({ label: parameter.name.replace(/\d+$/, String(n)), parameter });
    n += 1;
  }
  return rows;
}

export function ArgumentList({
  fn,
  args,
  prefix = "",
  depth = 0,
  sheet,
  blockId,
  readOnly,
  exerciseId,
  uiState,
  onRequestExpand,
  onChange,
}: {
  fn: string;
  args: FormulaArgument[];
  /** Tiền tố đánh số tham số của hàm con ("1." → "1.2"). */
  prefix?: string;
  depth?: number;
  sheet: string;
  blockId?: string;
  readOnly: boolean;
  exerciseId?: string;
  uiState?: EditorUiState;
  onRequestExpand?: () => void;
  onChange: (args: FormulaArgument[]) => void;
}) {
  const [localPicking, setLocalPicking] = useState<string | null>(null);
  const info = findFunction(fn);
  const rows = parameterRows(fn, args.length);

  function setArg(index: number, argument: FormulaArgument) {
    const next = [...args];
    while (next.length <= index) next.push({});
    next[index] = argument;
    onChange(next);
  }

  function isPicking(targetKey: string): boolean {
    if (uiState && blockId) {
      return (
        uiState.blockTool?.kind === "sheet" &&
        uiState.blockTool.blockId === blockId &&
        uiState.blockTool.target === targetKey
      );
    }
    return localPicking === targetKey;
  }

  function openPicker(targetKey: string) {
    if (uiState && blockId) uiState.setBlockTool({ kind: "sheet", blockId, target: targetKey });
    else setLocalPicking(targetKey);
    onRequestExpand?.();
  }

  function closePicker() {
    if (uiState && blockId) uiState.setBlockTool(null);
    else setLocalPicking(null);
  }

  return (
    <>
      {rows.map((row, index) => {
        const argument = args[index];
        const mode = modeOf(argument);
        const n = `${prefix}${String(index + 1)}`;
        const targetKey = `arg:${n}`;
        const pickingThis = isPicking(targetKey);
        return (
          <div key={index} className="formula-form__arg" data-depth={depth}>
            <span className="formula-form__arg-name" title={row.parameter?.description}>
              {row.label}
              {row.parameter?.optional ? " (tùy chọn)" : ""}
            </span>

            <div className="formula-form__arg-controls">
              <select
                className="input formula-form__arg-type"
                aria-label={`Loại tham số ${n}`}
                disabled={readOnly}
                value={mode}
                onChange={(e) => setArg(index, blank(e.target.value as Mode))}
              >
                <option value="range">Vùng ô</option>
                <option value="number">Số</option>
                <option value="text">Chữ</option>
                <option value="boolean">Đúng/Sai</option>
                <option value="expression">Biểu thức, tên vùng</option>
                {depth < MAX_DEPTH && <option value="call">Hàm con</option>}
                <option value="empty">Bỏ trống</option>
              </select>

              {mode === "range" && (
                <>
                  <input
                    type="text"
                    className="input node-form__input--a1"
                    aria-label={`Vùng của tham số ${n}`}
                    disabled={readOnly}
                    value={argument?.range ?? ""}
                    onChange={(e) => setArg(index, { range: e.target.value.trim() })}
                  />
                  <label className="node-form__check">
                    <input
                      type="checkbox"
                      disabled={readOnly}
                      checked={(argument?.range ?? "").includes("$")}
                      onChange={(e) =>
                        setArg(index, { range: toggleAbsolute(argument?.range ?? "", e.target.checked) })
                      }
                    />
                    <span>Cố định $</span>
                  </label>
                  {exerciseId && !readOnly && (
                    <button
                      type="button"
                      className="btn btn--small"
                      onClick={() => (pickingThis ? closePicker() : openPicker(targetKey))}
                    >
                      {pickingThis ? "Đóng bảng" : "Chọn trên bảng"}
                    </button>
                  )}
                </>
              )}

              {mode === "number" && (
                <input
                  type="number"
                  className="input node-form__input--num"
                  aria-label={`Giá trị của tham số ${n}`}
                  disabled={readOnly}
                  value={typeof argument?.value === "number" ? argument.value : 0}
                  onChange={(e) => setArg(index, { value: Number(e.target.value) })}
                />
              )}

              {mode === "text" && (
                <input
                  type="text"
                  className="input node-form__input--short"
                  aria-label={`Giá trị của tham số ${n}`}
                  disabled={readOnly}
                  value={typeof argument?.value === "string" ? argument.value : ""}
                  onChange={(e) => setArg(index, { value: e.target.value })}
                />
              )}

              {mode === "boolean" && (
                <select
                  className="input node-form__input--short"
                  aria-label={`Giá trị của tham số ${n}`}
                  disabled={readOnly}
                  value={argument?.value === true ? "true" : "false"}
                  onChange={(e) => setArg(index, { value: e.target.value === "true" })}
                >
                  <option value="false">FALSE</option>
                  <option value="true">TRUE</option>
                </select>
              )}

              {mode === "expression" && (
                <input
                  type="text"
                  className="input node-form__input--short"
                  aria-label={`Biểu thức của tham số ${n}`}
                  placeholder="B2>=5 (tính ở ô đầu)"
                  disabled={readOnly}
                  value={argument?.expression ?? ""}
                  onChange={(e) => setArg(index, { expression: e.target.value })}
                />
              )}
            </div>

            {mode === "call" && argument?.call && (
              <div className="formula-form__nested">
                <input
                  type="text"
                  className="input node-form__input--short"
                  aria-label={`Hàm con của tham số ${n}`}
                  list="formula-function-names"
                  placeholder="AND, OR, SUM…"
                  disabled={readOnly}
                  value={argument.call.function}
                  onChange={(e) => {
                    const name = e.target.value.trim().toUpperCase();
                    const call = argument.call ?? { function: "", arguments: [] };
                    setArg(index, {
                      call: { function: name, arguments: requiredArguments(name, call.arguments) },
                    });
                  }}
                />
                {argument.call.function && (
                  <ArgumentList
                    fn={argument.call.function}
                    args={argument.call.arguments}
                    prefix={`${n}.`}
                    depth={depth + 1}
                    sheet={sheet}
                    blockId={blockId}
                    readOnly={readOnly}
                    exerciseId={exerciseId}
                    uiState={uiState}
                    onRequestExpand={onRequestExpand}
                    onChange={(inner) =>
                      setArg(index, { call: { function: argument.call?.function ?? "", arguments: inner } })
                    }
                  />
                )}
              </div>
            )}

            {pickingThis && exerciseId && (
              <SheetPicker
                exerciseId={exerciseId}
                sheet={sheet}
                range={(argument?.range ?? "").replace(/\$/g, "")}
                readOnly={readOnly}
                onPick={(range) =>
                  setArg(index, { range: toggleAbsolute(range, (argument?.range ?? "").includes("$")) })
                }
                onClose={closePicker}
              />
            )}
          </div>
        );
      })}

      {!readOnly && info?.parameters.some((p) => p.repeat) && (
        <div>
          <button type="button" className="btn btn--small" onClick={() => onChange([...args, { range: "" }])}>
            + Thêm tham số{prefix ? ` cho hàm con ${fn}` : ""}
          </button>
        </div>
      )}

      {depth === 0 && (
        <datalist id="formula-function-names">
          {FUNCTIONS.map((f) => (
            <option key={f.name} value={f.name} />
          ))}
        </datalist>
      )}
    </>
  );
}
