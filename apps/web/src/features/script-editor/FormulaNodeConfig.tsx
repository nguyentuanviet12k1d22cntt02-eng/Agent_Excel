import { useState } from "react";

import { Field } from "@/components/Field";
import { colLetter, parseRange } from "@/lib/a1";

import type { Criterion } from "./criteriaCatalog";
import { findFunction, type FunctionParameter, searchFunctions } from "./functionCatalog";
import { type FormulaArgument, formulaText, localFormula } from "./formulaText";
import type { NodeField } from "./saveReadiness";
import { SheetPicker } from "./SheetPicker";
import {
  type CheckpointNode,
  type FillNode,
  type FormulaNode,
  newBlockId,
  type StepContentNode,
} from "./stepContentNodes";

type Errors = Partial<Record<NodeField, string>>;
type Mode = "range" | "number" | "text" | "boolean" | "empty";

function modeOf(argument: FormulaArgument | undefined): Mode {
  if (!argument) return "empty";
  if (argument.range !== undefined) return "range";
  if (typeof argument.value === "boolean") return "boolean";
  if (typeof argument.value === "number") return "number";
  return argument.value === undefined ? "empty" : "text";
}

function blank(mode: Mode): FormulaArgument {
  if (mode === "range") return { range: "" };
  if (mode === "number") return { value: 0 };
  if (mode === "text") return { value: "" };
  if (mode === "boolean") return { value: false };
  return {};
}

/** "$H$4:$I$6" ↔ "H4:I6" (giữ tên trang tính). */
function toggleAbsolute(range: string, absolute: boolean): string {
  const bang = range.lastIndexOf("!");
  const sheet = range.slice(0, bang + 1);
  const address = range.slice(bang + 1).replace(/\$/g, "");
  return sheet + (absolute ? address.replace(/([A-Za-z]+)(\d+)/g, "$$$1$$$2") : address);
}

/** Tham số hiện trên biểu mẫu: theo danh mục hàm, tham số lặp lại thêm được; hàm ngoài danh mục thì theo số đã nhập. */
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

/** Khối Nhập công thức (GĐ5 bước 5.6): ô, hàm trong danh mục, từng tham số; sinh lời dẫn và Red Flag. */
export function FormulaNodeConfig({
  node,
  nodes,
  errors,
  sheets,
  readOnly,
  exerciseId,
  onChange,
  onInsertAfter,
}: {
  node: FormulaNode;
  nodes: StepContentNode[];
  errors: Errors;
  sheets: string[];
  readOnly: boolean;
  exerciseId?: string;
  onChange: (updated: FormulaNode) => void;
  onInsertAfter?: (node: StepContentNode) => void;
}) {
  const [query, setQuery] = useState("");
  const [picking, setPicking] = useState<number | "cell" | null>(null);
  const info = findFunction(node.fn);
  const formula = formulaText(node.fn, node.args, node.raw);
  const rows = parameterRows(node.fn, node.args.length);
  const matches = query.trim() ? searchFunctions(query).slice(0, 8) : [];

  function setArg(index: number, argument: FormulaArgument) {
    const args = [...node.args];
    while (args.length <= index) args.push({});
    args[index] = argument;
    onChange({ ...node, args });
  }

  function chooseFunction(name: string) {
    const chosen = findFunction(name);
    const required = chosen ? chosen.parameters.filter((p) => !p.optional).length : 1;
    const args = node.args.slice(0, Math.max(required, node.args.length));
    while (args.length < required) args.push({ range: "" });
    onChange({ ...node, fn: name, raw: "", args });
    setQuery("");
  }

  function addFlag() {
    const scope = { sheet: node.sheet || sheets[0] || "", range: node.range.trim().toUpperCase() };
    const criteria: Criterion[] = [];
    if (node.fn) {
      const args = node.args.flatMap((argument, i): Record<string, unknown>[] => {
        if (argument.range !== undefined) {
          const range = argument.range.trim();
          return [{ position: i + 1, range, ...(range.includes("$") ? { absolute: true } : {}) }];
        }
        return argument.value === undefined ? [] : [{ position: i + 1, value: argument.value }];
      });
      if (args.length > 0) {
        criteria.push({
          type: "formula_arguments",
          ...scope,
          function: node.fn.toUpperCase(),
          arguments: args,
        });
      } else {
        criteria.push({ type: "formula_uses_function", ...scope, functions: [node.fn.toUpperCase()] });
      }
    } else {
      criteria.push({ type: "is_formula", ...scope });
    }
    criteria.push({ type: "value_equals", ...scope, expected: { from: "solution" } });
    const flag: CheckpointNode = {
      id: newBlockId(nodes.map((n) => n.id)),
      kind: "checkpoint",
      ...scope,
      criteria,
      existing: [],
      passMessage: "Công thức đúng rồi.",
      failMessage: "",
    };
    onInsertAfter?.(flag);
  }

  const cellPicker = picking === "cell" && exerciseId && (
    <SheetPicker
      exerciseId={exerciseId}
      sheet={node.sheet}
      range={node.range}
      readOnly={readOnly}
      onPick={(range) => onChange({ ...node, range })}
    />
  );

  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Nhập công thức</span>
          <h3>{formula ?? "Chọn ô và hàm cần nhập"}</h3>
          <p className="muted small">
            Gia sư khoanh ô và hiện mẫu công thức; trên máy dùng dấu thập phân “,” mẫu hiện với dấu “;”
            {formula ? ` (${localFormula(formula, ";")})` : ""}.
          </p>
        </div>
      </header>
      <div className="node-config__grid">
        <div className="node-config__col">
          <Field
            label="Ô nhận công thức"
            error={errors.range}
            hint="Ví dụ F9; vùng thì nhập bằng Ctrl+Enter."
          >
            {(props) => (
              <span className="flag-form__argument">
                <input
                  {...props}
                  className="input"
                  disabled={readOnly}
                  value={node.range}
                  onChange={(e) => onChange({ ...node, range: e.target.value.trim().toUpperCase() })}
                />
                {exerciseId && (
                  <button
                    type="button"
                    className="btn btn--small"
                    onClick={() => setPicking(picking === "cell" ? null : "cell")}
                  >
                    {picking === "cell" ? "Xong" : "Chọn trên lưới"}
                  </button>
                )}
              </span>
            )}
          </Field>
          {cellPicker}
          <Field label="Tên gọi gợi nhớ (tùy chọn)" hint="Ví dụ: ô Tổng tiền.">
            {(props) => (
              <input
                {...props}
                className="input"
                disabled={readOnly}
                value={node.label}
                onChange={(e) => onChange({ ...node, label: e.target.value })}
              />
            )}
          </Field>
          <Field
            label="Hàm"
            error={errors.control}
            hint={
              info
                ? `${info.syntax} — ${info.description}`
                : "Gõ tên hoặc việc cần làm (ví dụ: tra cứu, làm tròn)."
            }
          >
            {(props) => (
              <input
                {...props}
                className="input"
                disabled={readOnly}
                value={query || node.fn}
                placeholder="SUM, VLOOKUP, IF…"
                onChange={(e) => setQuery(e.target.value)}
              />
            )}
          </Field>
          {matches.length > 0 && (
            <ul className="formula-config__matches" aria-label="Hàm tìm được">
              {matches.map((match) => (
                <li key={match.name}>
                  <button
                    type="button"
                    className="btn btn--small"
                    disabled={readOnly}
                    onClick={() => chooseFunction(match.name)}
                  >
                    {match.name}
                  </button>{" "}
                  <span className="small muted">{match.description}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="node-config__col">
          {node.fn ? (
            <fieldset className="flag-form__multi" aria-invalid={errors.criteria ? true : undefined}>
              <legend>Tham số của {node.fn.toUpperCase()}</legend>
              {rows.map((row, index) => {
                const argument = node.args[index];
                const mode = modeOf(argument);
                const n = String(index + 1);
                return (
                  <div key={index} className="formula-config__argument">
                    <span className="small" title={row.parameter?.description}>
                      {row.label}
                      {row.parameter?.optional ? " (tùy chọn)" : ""}
                    </span>
                    <select
                      className="input"
                      aria-label={`Loại tham số ${n}`}
                      disabled={readOnly}
                      value={mode}
                      onChange={(e) => setArg(index, blank(e.target.value as Mode))}
                    >
                      <option value="range">Vùng ô</option>
                      <option value="number">Số</option>
                      <option value="text">Chữ</option>
                      <option value="boolean">Đúng/Sai</option>
                      <option value="empty">Bỏ trống</option>
                    </select>
                    {mode === "range" && (
                      <>
                        <input
                          className="input"
                          aria-label={`Vùng của tham số ${n}`}
                          disabled={readOnly}
                          value={argument?.range ?? ""}
                          onChange={(e) => setArg(index, { range: e.target.value.trim() })}
                        />
                        <label className="flag-form__check">
                          <input
                            type="checkbox"
                            disabled={readOnly}
                            checked={(argument?.range ?? "").includes("$")}
                            onChange={(e) =>
                              setArg(index, {
                                range: toggleAbsolute(argument?.range ?? "", e.target.checked),
                              })
                            }
                          />
                          Cố định $
                        </label>
                        {exerciseId && (
                          <button
                            type="button"
                            className="btn btn--small"
                            onClick={() => setPicking(picking === index ? null : index)}
                          >
                            {picking === index ? "Xong" : "Chọn trên lưới"}
                          </button>
                        )}
                      </>
                    )}
                    {mode === "number" && (
                      <input
                        type="number"
                        className="input"
                        aria-label={`Giá trị của tham số ${n}`}
                        disabled={readOnly}
                        value={typeof argument?.value === "number" ? argument.value : 0}
                        onChange={(e) => setArg(index, { value: Number(e.target.value) })}
                      />
                    )}
                    {mode === "text" && (
                      <input
                        className="input"
                        aria-label={`Giá trị của tham số ${n}`}
                        disabled={readOnly}
                        value={typeof argument?.value === "string" ? argument.value : ""}
                        onChange={(e) => setArg(index, { value: e.target.value })}
                      />
                    )}
                    {mode === "boolean" && (
                      <select
                        className="input"
                        aria-label={`Giá trị của tham số ${n}`}
                        disabled={readOnly}
                        value={argument?.value === true ? "true" : "false"}
                        onChange={(e) => setArg(index, { value: e.target.value === "true" })}
                      >
                        <option value="false">FALSE</option>
                        <option value="true">TRUE</option>
                      </select>
                    )}
                    {picking === index && exerciseId && (
                      <SheetPicker
                        exerciseId={exerciseId}
                        sheet={node.sheet}
                        range={(argument?.range ?? "").replace(/\$/g, "")}
                        readOnly={readOnly}
                        onPick={(range) =>
                          setArg(index, {
                            range: toggleAbsolute(range, (argument?.range ?? "").includes("$")),
                          })
                        }
                      />
                    )}
                  </div>
                );
              })}
              {info?.parameters.some((p) => p.repeat) && (
                <button
                  type="button"
                  className="btn btn--small"
                  disabled={readOnly}
                  onClick={() => onChange({ ...node, args: [...node.args, { range: "" }] })}
                >
                  + Thêm tham số
                </button>
              )}
              {errors.criteria && <p className="field__error">{errors.criteria}</p>}
            </fieldset>
          ) : (
            node.raw && (
              <p className="small">
                Công thức giữ nguyên văn: <code>{node.raw}</code>
              </p>
            )
          )}
          <Field
            label="Lời dẫn"
            hint={
              formula
                ? `Để trống: “Chọn ${node.label || `ô ${node.range}`}, gõ ${formula} rồi Enter.”`
                : undefined
            }
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
              />
            )}
          </Field>
          {onInsertAfter && (
            <button
              type="button"
              className="btn btn--primary btn--small"
              disabled={readOnly || !formula || !parseRange(node.range)}
              onClick={addFlag}
            >
              Thêm Red Flag kiểm công thức
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

/** Khối Sao chép công thức (GĐ5 bước 5.6): ô nguồn → vùng đích, bằng nút điền hoặc Copy/Paste. */
export function FillNodeConfig({
  node,
  nodes,
  errors,
  sheets,
  readOnly,
  exerciseId,
  onChange,
  onInsertAfter,
}: {
  node: FillNode;
  nodes: StepContentNode[];
  errors: Errors;
  sheets: string[];
  readOnly: boolean;
  exerciseId?: string;
  onChange: (updated: FillNode) => void;
  onInsertAfter?: (node: StepContentNode) => void;
}) {
  const [picking, setPicking] = useState(false);
  const source = parseRange(node.from.trim().toUpperCase());
  const target = parseRange(node.range.trim().toUpperCase());
  const whole =
    source && target
      ? `${colLetter(Math.min(source.c1, target.c1))}${String(Math.min(source.r1, target.r1))}:` +
        `${colLetter(Math.max(source.c2, target.c2))}${String(Math.max(source.r2, target.r2))}`
      : "";

  function addFlag() {
    const scope = { sheet: node.sheet || sheets[0] || "", range: whole };
    const flag: CheckpointNode = {
      id: newBlockId(nodes.map((n) => n.id)),
      kind: "checkpoint",
      ...scope,
      criteria: [
        { type: "formula_consistent", ...scope },
        { type: "value_equals", ...scope, expected: { from: "solution" } },
      ],
      existing: [],
      passMessage: "Đã sao chép công thức đúng.",
      failMessage: "",
    };
    onInsertAfter?.(flag);
  }

  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Sao chép công thức</span>
          <h3>
            {node.from || "…"} → {node.range || "…"}
          </h3>
          <p className="muted small">Gia sư khoanh góc nút điền của ô nguồn và vùng đích.</p>
        </div>
      </header>
      <div className="node-config__grid">
        <div className="node-config__col">
          <Field label="Ô nguồn" error={errors.anchor} hint="Ô đã có công thức, ví dụ F9.">
            {(props) => (
              <input
                {...props}
                className="input"
                disabled={readOnly}
                value={node.from}
                onChange={(e) => onChange({ ...node, from: e.target.value.trim().toUpperCase() })}
              />
            )}
          </Field>
          <Field label="Vùng đích" error={errors.range} hint="Ví dụ F10:F19.">
            {(props) => (
              <span className="flag-form__argument">
                <input
                  {...props}
                  className="input"
                  disabled={readOnly}
                  value={node.range}
                  onChange={(e) => onChange({ ...node, range: e.target.value.trim().toUpperCase() })}
                />
                {exerciseId && (
                  <button type="button" className="btn btn--small" onClick={() => setPicking(!picking)}>
                    {picking ? "Xong" : "Chọn trên lưới"}
                  </button>
                )}
              </span>
            )}
          </Field>
          {picking && exerciseId && (
            <SheetPicker
              exerciseId={exerciseId}
              sheet={node.sheet}
              range={node.range}
              readOnly={readOnly}
              onPick={(range) => onChange({ ...node, range })}
            />
          )}
          <Field label="Cách sao chép">
            {(props) => (
              <select
                {...props}
                className="input"
                disabled={readOnly}
                value={node.method}
                onChange={(e) => onChange({ ...node, method: e.target.value as FillNode["method"] })}
              >
                <option value="fill_handle">Kéo nút điền (Fill Handle)</option>
                <option value="copy_paste">Sao chép rồi dán (Ctrl+C, Ctrl+V)</option>
              </select>
            )}
          </Field>
        </div>
        <div className="node-config__col">
          <Field label="Tên gọi gợi nhớ (tùy chọn)" hint="Ví dụ: cột Tổng tiền.">
            {(props) => (
              <input
                {...props}
                className="input"
                disabled={readOnly}
                value={node.label}
                onChange={(e) => onChange({ ...node, label: e.target.value })}
              />
            )}
          </Field>
          <Field label="Lời dẫn">
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
              />
            )}
          </Field>
          {onInsertAfter && (
            <button
              type="button"
              className="btn btn--primary btn--small"
              disabled={readOnly || !whole}
              onClick={addFlag}
            >
              Thêm Red Flag kiểm sao chép
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
