import { useState } from "react";

import { Field } from "@/components/Field";
import { HelpTip } from "@/components/HelpTip";
import { colLetter, parseRange } from "@/lib/a1";

import type { Criterion } from "./criteriaCatalog";
import { expectedArguments, requiredArguments } from "./formulaArgs";
import { ArgumentList } from "./FormulaArguments";
import { argumentText, formulaText, localFormula } from "./formulaText";
import { findFunction, searchFunctions } from "./functionCatalog";
import { AdvancedSection, NodeFormHeader } from "./NodeFormParts";
import type { NodeField } from "./saveReadiness";
import { SheetPicker } from "./SheetPicker";
import {
  type CheckpointNode,
  type FillNode,
  type FormulaNode,
  newBlockId,
  type StepContentNode,
} from "./stepContentNodes";
import type { EditorUiState } from "./useEditorUiState";
import { hintWithRequired, useFieldReveal } from "./useFieldReveal";

type Errors = Partial<Record<NodeField, string>>;

/** Khối Nhập công thức (GĐ5 bước 5.6): ô, hàm trong danh mục, từng tham số; sinh lời dẫn và Điểm kiểm tra. */
export function FormulaNodeConfig({
  node,
  nodes,
  errors,
  sheets,
  readOnly,
  pristine = false,
  exerciseId,
  uiState,
  onRequestExpand,
  revealSignal = 0,
  onChange,
  onInsertAfter,
}: {
  node: FormulaNode;
  nodes: StepContentNode[];
  errors: Errors;
  sheets: string[];
  readOnly: boolean;
  pristine?: boolean;
  exerciseId?: string;
  uiState?: EditorUiState;
  onRequestExpand?: () => void;
  revealSignal?: number;
  onChange: (updated: FormulaNode) => void;
  onInsertAfter?: (node: StepContentNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const rangeField = fieldState("range", errors.range, !node.range.trim());
  const fnField = fieldState("control", errors.control, !node.fn.trim() && !node.raw.trim());
  const queryKey = `formula:${node.id}`;
  const [localQuery, setLocalQuery] = useState(() => uiState?.getTextDraft(queryKey) ?? "");
  const query = uiState?.getTextDraft(queryKey) ?? localQuery;
  const setQuery = (next: string) => {
    setLocalQuery(next);
    uiState?.setTextDraft(queryKey, next || undefined);
  };
  const [localPicking, setLocalPicking] = useState(false);
  const pickingCell = uiState
    ? uiState.blockTool?.kind === "sheet" &&
      uiState.blockTool.blockId === node.id &&
      uiState.blockTool.target === "cell"
    : localPicking;

  function openCellPicker() {
    if (uiState) uiState.setBlockTool({ kind: "sheet", blockId: node.id, target: "cell" });
    else setLocalPicking(true);
    onRequestExpand?.();
  }
  function closeCellPicker() {
    if (uiState) uiState.setBlockTool(null);
    else setLocalPicking(false);
  }

  const info = findFunction(node.fn);
  const formula = formulaText(node.fn, node.args, node.raw);
  const matches = query.trim() ? searchFunctions(query).slice(0, 8) : [];
  const hasAdvancedValues =
    Boolean(node.label.trim()) ||
    Boolean(node.instruction.trim()) ||
    node.stepwise === false ||
    Object.values(node.argumentNotes ?? {}).some((v) => v.trim().length > 0);

  function chooseFunction(name: string) {
    onChange({ ...node, fn: name, raw: "", args: requiredArguments(name, node.args) });
    setQuery("");
  }

  function addCheckpoint() {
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
    const checkpoint: CheckpointNode = {
      id: newBlockId(nodes.map((n) => n.id)),
      kind: "checkpoint",
      ...scope,
      criteria,
      existing: [],
      passMessage: "Công thức đúng rồi.",
      failMessage: "",
    };
    onInsertAfter?.(checkpoint);
  }

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel="Nhập công thức"
        title={formula ?? "Chọn ô và hàm cần nhập"}
        summary="Gia sư khoanh ô và hiện mẫu công thức cho học viên."
        help={{
          label: "Cách hiển thị dấu ngăn cách công thức",
          content: `Trên máy học viên dùng dấu phẩy thập phân, gia sư tự đổi dấu ngăn cách tham số sang dấu chấm phẩy${
            formula ? ` (${localFormula(formula, ";")})` : ""
          }.`,
        }}
      />

      <div className="node-form__body">
        <Field
          label="Ô nhận công thức"
          error={rangeField.error}
          hint={hintWithRequired(
            rangeField.needsFill,
            "Ví dụ F9; nếu là vùng thì học viên nhập bằng Ctrl+Enter.",
          )}
        >
          {(props) => (
            <div className="node-form__inline">
              <input
                {...props}
                type="text"
                className="input node-form__input--a1"
                disabled={readOnly}
                value={node.range}
                onBlur={rangeField.onBlur}
                onChange={(e) => onChange({ ...node, range: e.target.value.trim().toUpperCase() })}
              />
              {exerciseId && !readOnly && (
                <button
                  type="button"
                  className="btn btn--small"
                  onClick={() => (pickingCell ? closeCellPicker() : openCellPicker())}
                >
                  {pickingCell ? "Đóng bảng" : "Chọn trên bảng"}
                </button>
              )}
            </div>
          )}
        </Field>

        {pickingCell && exerciseId && (
          <SheetPicker
            exerciseId={exerciseId}
            sheet={node.sheet}
            range={node.range}
            readOnly={readOnly}
            onPick={(range) => onChange({ ...node, range })}
            onClose={closeCellPicker}
          />
        )}

        <Field
          label="Hàm"
          error={fnField.error}
          hint={hintWithRequired(
            fnField.needsFill,
            info
              ? `${info.syntax} — ${info.description}`
              : "Gõ tên hàm hoặc việc cần làm (ví dụ: tổng, tra cứu, làm tròn).",
          )}
        >
          {(props) => (
            <input
              {...props}
              type="text"
              className="input node-form__input--short"
              disabled={readOnly}
              value={query || node.fn}
              placeholder="SUM, VLOOKUP, IF…"
              onBlur={fnField.onBlur}
              onChange={(e) => setQuery(e.target.value)}
            />
          )}
        </Field>

        {matches.length > 0 && (
          <ul className="formula-form__matches" aria-label="Hàm tìm được">
            {matches.map((match) => (
              <li key={match.name} className="formula-form__match">
                <button
                  type="button"
                  className="btn btn--small"
                  disabled={readOnly}
                  onClick={() => chooseFunction(match.name)}
                >
                  {match.name}
                </button>
                <span className="small muted">{match.description}</span>
              </li>
            ))}
          </ul>
        )}

        {node.fn ? (
          <fieldset className="formula-form__args" aria-invalid={errors.criteria ? true : undefined}>
            <legend>Tham số của {node.fn.toUpperCase()}</legend>
            <ArgumentList
              fn={node.fn}
              args={node.args}
              sheet={node.sheet}
              blockId={node.id}
              readOnly={readOnly}
              exerciseId={exerciseId}
              uiState={uiState}
              onRequestExpand={onRequestExpand}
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

        {onInsertAfter && !readOnly && (
          <div className="node-form__actions">
            <button
              type="button"
              className="btn btn--primary btn--small"
              disabled={!formula || !parseRange(node.range)}
              onClick={addCheckpoint}
            >
              Thêm Điểm kiểm tra công thức
            </button>
          </div>
        )}

        <AdvancedSection hasNonDefault={hasAdvancedValues} revealSignal={revealSignal}>
          <Field label="Tên gọi gợi nhớ" hint="Ví dụ: ô Tổng tiền.">
            {(props) => (
              <input
                {...props}
                type="text"
                className="input node-form__input--select"
                disabled={readOnly}
                value={node.label}
                onChange={(e) => onChange({ ...node, label: e.target.value })}
              />
            )}
          </Field>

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
                className="input textarea node-form__input--text"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
              />
            )}
          </Field>

          <div className="node-form__kind-row">
            <label className="node-form__check">
              <input
                type="checkbox"
                disabled={readOnly}
                checked={node.stepwise !== false}
                onChange={(e) => onChange(withStepwise(node, e.target.checked))}
              />
              <span>Dẫn từng bước khi gõ trên Excel</span>
            </label>
            <HelpTip label="Giải thích về dẫn từng bước khi gõ">
              Khi bật, gia sư dẫn từng thao tác nhỏ: gõ ={node.fn ? node.fn.toUpperCase() : "…"}(, bôi vùng,
              dấu ngăn cách, đóng ngoặc và Enter.
            </HelpTip>
          </div>

          {node.stepwise !== false && noteKeys(node).length > 0 && (
            <fieldset className="formula-form__notes">
              <legend>Ý nghĩa từng tham số</legend>
              {noteKeys(node).map((key) => (
                <label key={key} className="formula-form__note-row">
                  <code>{key}</code>
                  <input
                    type="text"
                    className="input node-form__input--text"
                    maxLength={120}
                    disabled={readOnly}
                    aria-label={`Ý nghĩa tham số ${key}`}
                    placeholder="Ví dụ: mã hàng cần tra"
                    value={node.argumentNotes?.[key] ?? ""}
                    onChange={(e) =>
                      onChange({ ...node, argumentNotes: { ...node.argumentNotes, [key]: e.target.value } })
                    }
                  />
                </label>
              ))}
            </fieldset>
          )}
        </AdvancedSection>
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
  pristine = false,
  exerciseId,
  uiState,
  onRequestExpand,
  revealSignal = 0,
  onChange,
  onInsertAfter,
}: {
  node: FillNode;
  nodes: StepContentNode[];
  errors: Errors;
  sheets: string[];
  readOnly: boolean;
  pristine?: boolean;
  exerciseId?: string;
  uiState?: EditorUiState;
  onRequestExpand?: () => void;
  revealSignal?: number;
  onChange: (updated: FillNode) => void;
  onInsertAfter?: (node: StepContentNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const fromField = fieldState("anchor", errors.anchor, !node.from.trim());
  const rangeField = fieldState("range", errors.range, !node.range.trim());
  const [localPicking, setLocalPicking] = useState(false);
  const picking = uiState
    ? uiState.blockTool?.kind === "sheet" &&
      uiState.blockTool.blockId === node.id &&
      uiState.blockTool.target === "fill"
    : localPicking;

  function openPicker() {
    if (uiState) uiState.setBlockTool({ kind: "sheet", blockId: node.id, target: "fill" });
    else setLocalPicking(true);
    onRequestExpand?.();
  }
  function closePicker() {
    if (uiState) uiState.setBlockTool(null);
    else setLocalPicking(false);
  }

  const source = parseRange(node.from.trim().toUpperCase());
  const target = parseRange(node.range.trim().toUpperCase());
  const whole =
    source && target
      ? `${colLetter(Math.min(source.c1, target.c1))}${String(Math.min(source.r1, target.r1))}:` +
        `${colLetter(Math.max(source.c2, target.c2))}${String(Math.max(source.r2, target.r2))}`
      : "";
  const hasAdvancedValues = Boolean(node.label.trim()) || Boolean(node.instruction.trim());

  function addCheckpoint() {
    const scope = { sheet: node.sheet || sheets[0] || "", range: whole };
    const checkpoint: CheckpointNode = {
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
    onInsertAfter?.(checkpoint);
  }

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel="Sao chép công thức"
        title={`${node.from || "…"} → ${node.range || "…"}`}
        summary="Gia sư khoanh góc nút điền của ô nguồn và vùng đích."
      />

      <div className="node-form__body">
        <Field
          label="Ô nguồn"
          error={fromField.error}
          hint={hintWithRequired(fromField.needsFill, "Ô đã có công thức, ví dụ F9.")}
        >
          {(props) => (
            <input
              {...props}
              type="text"
              className="input node-form__input--a1"
              disabled={readOnly}
              value={node.from}
              onBlur={fromField.onBlur}
              onChange={(e) => onChange({ ...node, from: e.target.value.trim().toUpperCase() })}
            />
          )}
        </Field>

        <Field
          label="Vùng đích"
          error={rangeField.error}
          hint={hintWithRequired(rangeField.needsFill, "Ví dụ F10:F19.")}
        >
          {(props) => (
            <div className="node-form__inline">
              <input
                {...props}
                type="text"
                className="input node-form__input--a1"
                disabled={readOnly}
                value={node.range}
                onBlur={rangeField.onBlur}
                onChange={(e) => onChange({ ...node, range: e.target.value.trim().toUpperCase() })}
              />
              {exerciseId && !readOnly && (
                <button
                  type="button"
                  className="btn btn--small"
                  onClick={() => (picking ? closePicker() : openPicker())}
                >
                  {picking ? "Đóng bảng" : "Chọn trên bảng"}
                </button>
              )}
            </div>
          )}
        </Field>

        {picking && exerciseId && (
          <SheetPicker
            exerciseId={exerciseId}
            sheet={node.sheet}
            range={node.range}
            readOnly={readOnly}
            onPick={(range) => onChange({ ...node, range })}
            onClose={closePicker}
          />
        )}

        <Field label="Cách sao chép">
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              disabled={readOnly}
              value={node.method}
              onChange={(e) => onChange({ ...node, method: e.target.value as FillNode["method"] })}
            >
              <option value="fill_handle">Kéo nút điền (Fill Handle)</option>
              <option value="copy_paste">Sao chép và dán (Ctrl+C, Ctrl+V)</option>
            </select>
          )}
        </Field>

        {onInsertAfter && !readOnly && (
          <div className="node-form__actions">
            <button
              type="button"
              className="btn btn--primary btn--small"
              disabled={!whole}
              onClick={addCheckpoint}
            >
              Thêm Điểm kiểm tra sao chép
            </button>
          </div>
        )}

        <AdvancedSection hasNonDefault={hasAdvancedValues} revealSignal={revealSignal}>
          <Field label="Tên gọi gợi nhớ" hint="Ví dụ: cột Tổng tiền.">
            {(props) => (
              <input
                {...props}
                type="text"
                className="input node-form__input--select"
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
                className="input textarea node-form__input--text"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
              />
            )}
          </Field>
        </AdvancedSection>
      </div>
    </div>
  );
}
