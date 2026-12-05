import { useState } from "react";

import { Field } from "@/components/Field";
import { colLetter, parseRange } from "@/lib/a1";

import type { Criterion } from "./criteriaCatalog";
import { findFunction, searchFunctions } from "./functionCatalog";
import { argumentText, formulaText, localFormula } from "./formulaText";
import type { NodeField } from "./saveReadiness";
import { ArgumentList } from "./FormulaArguments";
import { expectedArguments, requiredArguments } from "./formulaArgs";
import { SheetPicker } from "./SheetPicker";
import {
  type CheckpointNode,
  type FillNode,
  type FormulaNode,
  newBlockId,
  type StepContentNode,
} from "./stepContentNodes";

type Errors = Partial<Record<NodeField, string>>;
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
  const matches = query.trim() ? searchFunctions(query).slice(0, 8) : [];

  function chooseFunction(name: string) {
    onChange({ ...node, fn: name, raw: "", args: requiredArguments(name, node.args) });
    setQuery("");
  }

  function addFlag() {
    const scope = { sheet: node.sheet || sheets[0] || "", range: node.range.trim().toUpperCase() };
    const criteria: Criterion[] = [];
    if (node.fn) {
      const args = expectedArguments(node.args);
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
              <ArgumentList
                fn={node.fn}
                args={node.args}
                sheet={node.sheet}
                readOnly={readOnly}
                exerciseId={exerciseId}
                onChange={(args) => onChange({ ...node, args })}
              />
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
          <label className="small">
            <input
              type="checkbox"
              disabled={readOnly}
              checked={node.stepwise !== false}
              onChange={(e) => onChange(withStepwise(node, e.target.checked))}
            />{" "}
            Dẫn từng bước khi gõ trên Excel (gõ ={node.fn ? node.fn.toUpperCase() : "…"}(, bôi vùng, dấu phân
            cách, đóng ngoặc, Enter)
          </label>
          {node.stepwise !== false && noteKeys(node).length > 0 && (
            <fieldset className="formula-notes">
              <legend className="small">
                Ý nghĩa tham số: hiện cạnh bước nhỏ, ví dụ “Bấm vào ô B2 — mã hàng cần tra”
              </legend>
              {noteKeys(node).map((key) => (
                <label key={key} className="formula-notes__row small">
                  <code>{key}</code>
                  <input
                    className="input"
                    maxLength={120}
                    disabled={readOnly}
                    aria-label={`Ý nghĩa tham số ${key}`}
                    value={node.argumentNotes?.[key] ?? ""}
                    onChange={(e) =>
                      onChange({ ...node, argumentNotes: { ...node.argumentNotes, [key]: e.target.value } })
                    }
                  />
                </label>
              ))}
            </fieldset>
          )}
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

/** Tham số giải thích được: các tham số đã có lời (AI, phần gợi ý) và vùng, giá trị ở mức ngoài cùng. */
function noteKeys(node: FormulaNode): string[] {
  const keys = Object.keys(node.argumentNotes ?? {});
  if (node.fn) {
    for (const argument of node.args) {
      if (argument.call !== undefined || argument.expression !== undefined) continue;
      const text = argumentText(argument);
      if (text) keys.push(text);
    }
  }
  return [...new Set(keys)];
}

/** Bật lại dẫn từng bước thì bỏ trường (mặc định), tắt thì ghi `stepwise: false`. */
function withStepwise(node: FormulaNode, on: boolean): FormulaNode {
  const copy = { ...node };
  delete copy.stepwise;
  return on ? copy : { ...copy, stepwise: false };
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
