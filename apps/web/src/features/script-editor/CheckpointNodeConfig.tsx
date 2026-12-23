import { useState } from "react";

import type { Check, Step } from "@/api/types";
import { Accordion, type AccordionItem } from "@/components/Accordion";
import { EmptyState } from "@/components/EmptyState";
import { Field } from "@/components/Field";
import { Tabs, type TabItem } from "@/components/Tabs";
import { parseRange } from "@/lib/a1";

import { ArgumentsField } from "./ArgumentsField";
import {
  CRITERION_GROUPS,
  CRITERION_TYPES,
  type Criterion,
  type CriterionGroup,
  criteriaForControl,
  criterionIssues,
  criterionType,
  type FieldSpec,
  newCriterion,
  sameCriterion,
  summarizeCriterion,
  text,
} from "./criteriaCatalog";
import { describeCriterionSentence } from "./criterionSummary";
import { AdvancedSection, NodeFormHeader } from "./NodeFormParts";
import { PivotValuesField } from "./PivotValuesField";
import type { NodeField } from "./saveReadiness";
import { useWorkbookSuggestions } from "./scriptApi";
import {
  type CheckpointNode,
  type FunctionNode,
  normalizeCheckpoint,
  type StepContentNode,
  type VerifyNode,
} from "./stepContentNodes";
import { CHANGE_LABELS } from "./stepSuggestions";
import type { CriteriaAddMode, EditorUiState } from "./useEditorUiState";
import { hintWithRequired, useFieldReveal } from "./useFieldReveal";

import "./checkpointForm.css";

/** Mô tả ngắn một điều kiện sẵn có để giảng viên chọn làm bằng chứng. */
function describeCheck(check: Check): string {
  const where = "range" in check && typeof check.range === "string" ? ` · ${check.range}` : "";
  return `${check.description ?? check.type}${where}`;
}

/** Bảng cấu hình khối Điểm kiểm tra / Kiểm chứng kết quả: danh sách tiêu chí dạng Accordion, thêm tiêu chí, thông điệp. */
export function CheckpointNodeConfig({
  node: rawNode,
  errors = {},
  step,
  nodes = [],
  exerciseId,
  sheets,
  readOnly,
  pristine = false,
  uiState,
  onRequestExpand,
  revealSignal = 0,
  onChange,
}: {
  /** Điểm kiểm tra (giữa/cuối bước) hoặc Kiểm chứng kết quả (bước đạt khi mọi điều kiện đạt). */
  node: CheckpointNode | VerifyNode;
  /** Ô thiếu / sai (tô đỏ). */
  errors?: Partial<Record<NodeField, string>>;
  step?: Step;
  /** Các khối của bước theo thứ tự luồng (để gợi ý theo khối Chức năng đứng trước). */
  nodes?: StepContentNode[];
  exerciseId?: string;
  sheets: string[];
  readOnly: boolean;
  pristine?: boolean;
  uiState?: EditorUiState;
  onRequestExpand?: () => void;
  revealSignal?: number;
  onChange: (updated: CheckpointNode | VerifyNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const isVerify = rawNode.kind === "verify";
  const node = normalizeCheckpoint(
    rawNode.kind === "verify"
      ? { ...rawNode, kind: "checkpoint", existing: [], passMessage: "", failMessage: "" }
      : rawNode,
  );
  // Khối Kiểm chứng chỉ giữ vùng mặc định và điều kiện (không có thông điệp, không dùng điều kiện khối khác)
  const emit = (updated: CheckpointNode) =>
    onChange(
      isVerify
        ? {
            id: updated.id,
            kind: "verify",
            sheet: updated.sheet,
            range: updated.range,
            criteria: updated.criteria,
          }
        : updated,
    );

  const firstInvalidIndex = node.criteria.findIndex((c) => criterionIssues(c).length > 0);
  const [openIds, setOpenIds] = useState<string[]>(() =>
    revealSignal > 0 && firstInvalidIndex >= 0 ? [String(firstInvalidIndex)] : [],
  );
  const [localAdd, setLocalAdd] = useState<{ mode: CriteriaAddMode; autoFetch: boolean } | null>(null);
  const [lastSignal, setLastSignal] = useState(revealSignal);

  const activeTool =
    uiState && uiState.blockTool?.kind === "criteria" && uiState.blockTool.blockId === node.id
      ? uiState.blockTool
      : null;
  const addOpen = uiState ? activeTool !== null : localAdd !== null;
  const addMode: CriteriaAddMode = activeTool?.mode ?? localAdd?.mode ?? "solution";
  const autoFetchSolution = activeTool?.autoFetch ?? localAdd?.autoFetch ?? false;

  if (revealSignal !== lastSignal) {
    setLastSignal(revealSignal);
    if (firstInvalidIndex >= 0) {
      const targetId = String(firstInvalidIndex);
      if (!openIds.includes(targetId)) setOpenIds([targetId]);
    }
  }

  function openAddPanel(mode: CriteriaAddMode, autoFetch: boolean) {
    if (uiState) uiState.setBlockTool({ kind: "criteria", blockId: node.id, mode, autoFetch });
    else setLocalAdd({ mode, autoFetch });
    onRequestExpand?.();
  }

  function changeAddMode(mode: CriteriaAddMode) {
    const autoFetch = mode === "solution";
    if (uiState) uiState.setBlockTool({ kind: "criteria", blockId: node.id, mode, autoFetch });
    else setLocalAdd({ mode, autoFetch });
  }

  function closeAddPanel() {
    if (uiState) uiState.setBlockTool(null);
    else setLocalAdd(null);
  }

  const rangeBox = parseRange(node.range.trim());
  const allSheets = [...new Set([...sheets, node.sheet].filter(Boolean))];
  const scope = { sheet: node.sheet, range: node.range };
  const own = `${node.id}_`;
  const existing = (step?.checks ?? [])
    .filter((check): check is typeof check & { id: string } => typeof check.id === "string")
    .filter((check) => !check.id.startsWith(own) && check.type !== "observation_only")
    .map((check) => ({ check, id: check.id }));
  const invalid = node.criteria.filter((c) => criterionIssues(c).length > 0).length;
  const total = node.criteria.length - invalid + node.existing.length;
  const ready = total > 0 && Boolean(node.passMessage.trim());
  const at = nodes.findIndex((n) => n.id === node.id);
  const functions = (at >= 0 ? nodes.slice(0, at) : []).filter(
    (n): n is FunctionNode => n.kind === "function" && Boolean(n.control.trim()),
  );

  function setCriteria(criteria: Criterion[]) {
    emit({ ...node, criteria });
  }

  function add(items: Criterion[], expand = false) {
    const fresh = items.filter((item) => !node.criteria.some((c) => sameCriterion(c, item)));
    if (fresh.length === 0) return;
    setCriteria([...node.criteria, ...fresh]);
    if (expand) setOpenIds([String(node.criteria.length)]);
  }

  function toggleExisting(id: string, on: boolean) {
    const next = on ? [...node.existing, id] : node.existing.filter((x) => x !== id);
    emit({ ...node, existing: [...new Set(next)] });
  }

  const accordionItems: AccordionItem[] = node.criteria.map((criterion, index) => {
    const entry = criterionType(criterion.type);
    const issues = criterionIssues(criterion);
    const title = describeCriterionSentence(criterion);
    return {
      id: String(index),
      title,
      hasError: issues.length > 0,
      badge:
        entry?.desktopOnly || issues.length > 0 ? (
          <span className="checkpoint-badges">
            {entry?.desktopOnly && <span className="checkpoint-tag">Chỉ Desktop</span>}
            {issues.length > 0 && <span className="checkpoint-tag checkpoint-tag--error">Cần sửa</span>}
          </span>
        ) : undefined,
      actions: !readOnly ? (
        <button
          type="button"
          className="btn btn--small btn--ghost"
          aria-label={`Xóa tiêu chí ${title}`}
          onClick={() => {
            setCriteria(node.criteria.filter((_, i) => i !== index));
            setOpenIds([]);
          }}
        >
          Xóa
        </button>
      ) : undefined,
      content: (
        <CriterionForm
          criterion={criterion}
          draftPrefix={`list:${node.id}:${String(index)}`}
          uiState={uiState}
          sheets={allSheets}
          readOnly={readOnly}
          issues={issues}
          onChange={(updated) => setCriteria(node.criteria.map((c, i) => (i === index ? updated : c)))}
        />
      ),
    };
  });

  const addTabs: TabItem<CriteriaAddMode>[] = [
    {
      id: "solution",
      label: "Lấy từ đáp án",
      content: (
        <SolutionSuggestions
          blockId={node.id}
          exerciseId={exerciseId}
          sheet={node.sheet}
          range={rangeBox ? node.range.trim() : ""}
          criteria={node.criteria}
          autoFetch={autoFetchSolution}
          uiState={uiState}
          onAdd={(items) => add(items)}
        />
      ),
    },
    {
      id: "function",
      label: `Theo chức năng (${String(functions.length)})`,
      content: (
        <FunctionSuggestions
          functions={functions}
          scope={scope}
          criteria={node.criteria}
          onAdd={(items) => add(items)}
        />
      ),
    },
    {
      id: "manual",
      label: "Thêm thủ công",
      content: <ManualPicker onPick={(type) => add([newCriterion(type, scope)], true)} />,
    },
  ];

  const passField = fieldState("passMessage", errors.passMessage, !node.passMessage.trim());
  const hasAdvancedValues = Boolean(node.failMessage.trim()) || node.existing.length > 0;

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel={isVerify ? "Kiểm chứng kết quả" : "Điểm kiểm tra"}
        title={isVerify ? "Điều kiện bước phải đạt" : "Điểm kiểm tra kết quả"}
        summary={
          isVerify
            ? "Bước hoàn thành khi mọi điều kiện dưới đây đều đạt."
            : "Kiểm tra kết quả tại thời điểm này để biết học viên đã làm đúng hay cần sửa."
        }
        help={
          isVerify
            ? undefined
            : {
                label: "Cách điểm kiểm tra hoạt động",
                content: (
                  <div className="checkpoint-help">
                    <p>
                      <strong>Khi đạt:</strong> Mọi tiêu chí đều đúng → gia sư bỏ qua các thao tác trước đó;
                      nếu đặt ở cuối bước thì hoàn thành bước ngay.
                    </p>
                    <p>
                      <strong>Khi chưa đạt:</strong> Điểm kiểm tra cuối bước khoanh đỏ đúng ô sai để học viên
                      sửa; điểm giữa bước vẫn tiếp tục dẫn từng thao tác.
                    </p>
                    <p>
                      <strong>Chưa kiểm chứng được:</strong> Hệ thống không bao giờ tự tính là đạt.
                    </p>
                  </div>
                ),
              }
        }
      />

      <div className="node-form__body">
        <Field label="Trang tính mặc định">
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              disabled={readOnly}
              value={node.sheet}
              onChange={(e) => emit({ ...node, sheet: e.target.value })}
            >
              {allSheets.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          )}
        </Field>

        <Field
          label="Vùng kiểm mặc định"
          hint={rangeBox ? "Dùng sẵn khi thêm tiêu chí mới hoặc lấy từ đáp án." : "Ví dụ: E7:E10"}
          error={node.range.trim() && !rangeBox ? "Địa chỉ ô không hợp lệ (ví dụ E7:E10)." : undefined}
        >
          {(props) => (
            <input
              {...props}
              type="text"
              className="input node-form__input--a1"
              disabled={readOnly}
              value={node.range}
              onChange={(e) => emit({ ...node, range: e.target.value.toUpperCase() })}
              placeholder="E7:E10"
            />
          )}
        </Field>

        <section className="checkpoint-section" aria-label="Tiêu chí kiểm tra">
          <div
            className={`checkpoint-section__head${errors.criteria ? " checkpoint-section__head--error" : ""}`}
          >
            <h4>Tiêu chí ({String(node.criteria.length)})</h4>
            <span className="muted small">Mọi tiêu chí phải đạt</span>
          </div>

          {errors.criteria && (
            <p className="field__error" role="alert">
              {errors.criteria}
            </p>
          )}

          {node.criteria.length === 0 ? (
            <EmptyState
              compact
              title="Chưa có tiêu chí nào"
              description="Lấy tiêu chí từ file đáp án hoặc thêm thủ công để hệ thống chấm bước này."
            />
          ) : (
            <Accordion
              items={accordionItems}
              openIds={openIds}
              onOpenChange={setOpenIds}
              multiple={false}
              keepMounted
              headingLevel={4}
            />
          )}

          {!readOnly && !addOpen && (
            <div className="checkpoint-add-bar">
              <button
                type="button"
                className="btn btn--primary btn--small"
                onClick={() => openAddPanel("solution", true)}
              >
                Lấy từ đáp án
              </button>
              <button
                type="button"
                className="btn btn--small"
                onClick={() => openAddPanel("function", false)}
              >
                Theo chức năng ({String(functions.length)})
              </button>
              <button type="button" className="btn btn--small" onClick={() => openAddPanel("manual", false)}>
                Thêm thủ công
              </button>
            </div>
          )}

          {!readOnly && addOpen && (
            <section className="checkpoint-add" aria-label="Thêm tiêu chí">
              <div className="checkpoint-add__head">
                <strong>Thêm tiêu chí</strong>
                <button type="button" className="btn btn--small btn--ghost" onClick={closeAddPanel}>
                  Thu gọn
                </button>
              </div>
              {/* Dựng lại thẻ mỗi lần chuyển để "Lấy từ đáp án" tự tìm ngay; mục đã tick nằm ở uiState */}
              <Tabs
                label="Cách thêm tiêu chí"
                items={addTabs}
                value={addMode}
                onChange={changeAddMode}
                keepMounted={false}
              />
            </section>
          )}
        </section>

        {!isVerify && (
          <Field
            label="Câu báo khi đạt"
            hint={hintWithRequired(passField.needsFill, "Hiện cho học viên khi kết quả đã đúng.")}
            error={passField.error}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea node-form__input--text"
                rows={2}
                disabled={readOnly}
                value={node.passMessage}
                onBlur={passField.onBlur}
                onChange={(e) => emit({ ...node, passMessage: e.target.value })}
                placeholder="Ví dụ: Định dạng số đã đúng, bước này hoàn thành."
              />
            )}
          </Field>
        )}

        {!isVerify && (
          <AdvancedSection
            hasNonDefault={hasAdvancedValues}
            hasError={Boolean(errors.failMessage)}
            revealSignal={revealSignal}
          >
            <Field
              label="Câu dẫn sửa khi chưa đạt"
              hint="Để trống để dùng lời phản hồi theo tình huống sai hoặc câu mặc định."
              error={errors.failMessage}
            >
              {(props) => (
                <textarea
                  {...props}
                  className="input textarea node-form__input--text"
                  rows={2}
                  disabled={readOnly}
                  value={node.failMessage}
                  onChange={(e) => emit({ ...node, failMessage: e.target.value })}
                  placeholder="Ví dụ: Vùng E7:E10 chưa đúng định dạng Số, sửa các ô được khoanh đỏ."
                />
              )}
            </Field>

            {existing.length > 0 && (
              <fieldset className="checkpoint-existing" disabled={readOnly}>
                <legend>Dùng thêm điều kiện sẵn có của bước</legend>
                {existing.map(({ check, id }) => (
                  <label key={id}>
                    <input
                      type="checkbox"
                      checked={node.existing.includes(id)}
                      onChange={(e) => toggleExisting(id, e.target.checked)}
                    />
                    <span>{describeCheck(check)}</span>
                  </label>
                ))}
              </fieldset>
            )}
          </AdvancedSection>
        )}

        <p
          className={`checkpoint-status${ready || (isVerify && total > 0) ? "" : " checkpoint-status--off"}`}
        >
          {isVerify
            ? `Bước cần đạt ${String(total)} điều kiện.`
            : ready
              ? `Đang bật: ${String(total)} tiêu chí kiểm tra.`
              : "Chưa đủ thông tin: cần ít nhất một tiêu chí hợp lệ và câu báo khi đạt."}
          {invalid > 0 && ` ${String(invalid)} tiêu chí còn lỗi sẽ không được lưu.`}
        </p>
      </div>
    </div>
  );
}

/** Form một tiêu chí, dựng từ mô tả trường trong danh mục (1 cột, nhãn trên ô nhập). */
function CriterionForm({
  criterion,
  draftPrefix,
  uiState,
  sheets,
  readOnly,
  issues,
  onChange,
}: {
  criterion: Criterion;
  draftPrefix: string;
  uiState?: EditorUiState;
  sheets: string[];
  readOnly: boolean;
  issues: { path: string; message: string }[];
  onChange: (updated: Criterion) => void;
}) {
  const entry = criterionType(criterion.type);
  const fields = entry?.fields ?? [];

  function set(key: string, value: unknown) {
    const empty =
      value === undefined ||
      value === "" ||
      (Array.isArray(value) && value.length === 0) ||
      Number.isNaN(value);
    const rest = Object.fromEntries(Object.entries(criterion).filter(([k]) => k !== key));
    onChange({ ...rest, type: criterion.type, ...(empty ? {} : { [key]: value }) });
  }

  const errorOf = (key: string) =>
    issues
      .filter((issue) => issue.path === `/${key}` || issue.path.startsWith(`/${key}/`))
      .map((issue) => issue.message)
      .join(" ") || undefined;
  const known = new Set([
    "type",
    "sheet",
    ...fields.flatMap((f) => (f.kind === "axis" ? ["rows", "cols"] : [f.key])),
  ]);
  const general = issues.filter((issue) => !known.has(issue.path.split("/")[1] ?? "") || issue.path === "");

  return (
    <fieldset className="criterion-form" disabled={readOnly}>
      {entry?.desc && <p className="muted small criterion-form__desc">{entry.desc}</p>}
      <div className="criterion-form__fields">
        {entry?.fields.length !== 0 && (
          <Field label="Trang tính">
            {(props) => (
              <select
                {...props}
                className="input node-form__input--select"
                value={typeof criterion.sheet === "string" ? criterion.sheet : ""}
                onChange={(e) => set("sheet", e.target.value)}
              >
                <option value="">(Trang tính của bài)</option>
                {sheets.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}
        {fields.map((field) => (
          <CriterionField
            key={field.key}
            field={field}
            criterion={criterion}
            draftKey={`${draftPrefix}:${field.key}`}
            uiState={uiState}
            readOnly={readOnly}
            error={errorOf(
              field.kind === "axis" ? (typeof criterion.rows === "string" ? "rows" : "cols") : field.key,
            )}
            set={set}
            replace={onChange}
          />
        ))}
      </div>
      {general.length > 0 && (
        <ul className="criterion-form__issues">
          {general.map((issue, i) => (
            <li key={i}>{issue.message}</li>
          ))}
        </ul>
      )}
    </fieldset>
  );
}

function CriterionField({
  field,
  criterion,
  draftKey,
  uiState,
  readOnly,
  error,
  set,
  replace,
}: {
  field: FieldSpec;
  criterion: Criterion;
  draftKey: string;
  uiState?: EditorUiState;
  readOnly: boolean;
  error?: string;
  set: (key: string, value: unknown) => void;
  replace: (updated: Criterion) => void;
}) {
  const value = criterion[field.key];
  switch (field.kind) {
    case "range":
      return (
        <Field label={field.label} error={error}>
          {(props) => (
            <input
              {...props}
              type="text"
              className="input node-form__input--a1"
              value={typeof value === "string" ? value : ""}
              placeholder="A1:E1"
              onChange={(e) => set(field.key, e.target.value.toUpperCase().trim())}
            />
          )}
        </Field>
      );
    case "choice": {
      const boolean = field.options.every(([v]) => v === "true" || v === "false");
      return (
        <Field label={field.label} error={error}>
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              value={text(value)}
              onChange={(e) =>
                set(field.key, boolean && e.target.value ? e.target.value === "true" : e.target.value)
              }
            >
              {(field.optional || value === undefined) && <option value="">Không kiểm</option>}
              {field.options.map(([v, label]) => (
                <option key={v} value={v}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
      );
    }
    case "tri":
      return (
        <Field label={field.label} error={error}>
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              value={value === true ? "yes" : value === false ? "no" : ""}
              onChange={(e) => set(field.key, e.target.value ? e.target.value === "yes" : undefined)}
            >
              <option value="">Không kiểm</option>
              <option value="yes">Có</option>
              <option value="no">Không</option>
            </select>
          )}
        </Field>
      );
    case "flag":
      return (
        <label className="node-form__check">
          <input
            type="checkbox"
            checked={value === true}
            onChange={(e) => set(field.key, e.target.checked ? true : undefined)}
          />
          <span>{field.label}</span>
          {error && <span className="field__error">{error}</span>}
        </label>
      );
    case "multi": {
      const selected = Array.isArray(value) ? (value as string[]) : [];
      return (
        <fieldset className="criterion-form__multi">
          <legend>{field.label}</legend>
          {field.options.map(([v, label]) => (
            <label
              key={v}
              className={selected.includes(v) ? "criterion-chip criterion-chip--on" : "criterion-chip"}
            >
              <input
                type="checkbox"
                checked={selected.includes(v)}
                onChange={(e) =>
                  set(field.key, e.target.checked ? [...selected, v] : selected.filter((x) => x !== v))
                }
              />
              {label}
            </label>
          ))}
          {error && <span className="field__error">{error}</span>}
        </fieldset>
      );
    }
    case "number":
      return (
        <Field label={field.label} error={error}>
          {(props) => (
            <input
              {...props}
              type="number"
              className="input node-form__input--num"
              min={field.min}
              max={field.max}
              step={field.step ?? "any"}
              value={typeof value === "number" ? value : ""}
              onChange={(e) => set(field.key, e.target.value === "" ? undefined : Number(e.target.value))}
            />
          )}
        </Field>
      );
    case "text":
      return (
        <Field label={field.label} error={error}>
          {(props) =>
            field.multiline ? (
              <textarea
                {...props}
                className="input textarea node-form__input--text"
                rows={2}
                value={typeof value === "string" ? value : ""}
                onChange={(e) => set(field.key, e.target.value)}
              />
            ) : (
              <input
                {...props}
                type="text"
                className="input node-form__input--select"
                placeholder={field.placeholder}
                value={typeof value === "string" ? value : ""}
                onChange={(e) => set(field.key, field.upper ? e.target.value.toUpperCase() : e.target.value)}
              />
            )
          }
        </Field>
      );
    case "list":
      return (
        <ListField
          field={field}
          value={value}
          draftKey={draftKey}
          uiState={uiState}
          error={error}
          set={set}
        />
      );
    case "color": {
      const any = value === "any";
      const color = typeof value === "string" && !any ? value : "";
      return (
        <Field label={field.label} error={error}>
          {(props) => (
            <span className="criterion-form__color">
              {field.allowAny && (
                <label className="node-form__check">
                  <input
                    type="checkbox"
                    checked={any}
                    onChange={(e) => set(field.key, e.target.checked ? "any" : "#FFFF00")}
                  />
                  <span>Màu bất kỳ</span>
                </label>
              )}
              {!any && (
                <>
                  <input
                    type="color"
                    aria-label={`${field.label} (bảng màu)`}
                    value={/^#[0-9A-Fa-f]{6}$/.test(color) ? color : "#000000"}
                    onChange={(e) => set(field.key, e.target.value.toUpperCase())}
                  />
                  <input
                    {...props}
                    type="text"
                    className="input node-form__input--a1"
                    placeholder="#RRGGBB"
                    value={color}
                    onChange={(e) => set(field.key, e.target.value.trim())}
                  />
                </>
              )}
            </span>
          )}
        </Field>
      );
    }
    case "expected": {
      const expected = (value ?? { from: "solution" }) as { from: string; range?: string; value?: unknown };
      return (
        <div className="criterion-form__group">
          <Field label={field.label} error={error}>
            {(props) => (
              <select
                {...props}
                className="input node-form__input--select"
                value={expected.from}
                onChange={(e) => {
                  const from = e.target.value;
                  set(
                    "expected",
                    from === "range"
                      ? { from, range: "" }
                      : from === "literal"
                        ? { from, value: "" }
                        : { from },
                  );
                }}
              >
                <option value="solution">Theo file đáp án</option>
                <option value="range">Theo một vùng khác trong bài</option>
                <option value="literal">Một giá trị cố định</option>
              </select>
            )}
          </Field>
          {expected.from === "range" && (
            <Field label="Vùng so sánh">
              {(props) => (
                <input
                  {...props}
                  type="text"
                  className="input node-form__input--a1"
                  value={expected.range ?? ""}
                  onChange={(e) =>
                    set("expected", { ...expected, range: e.target.value.toUpperCase().trim() })
                  }
                />
              )}
            </Field>
          )}
          {expected.from === "literal" && (
            <Field label="Giá trị">
              {(props) => (
                <input
                  {...props}
                  type="text"
                  className="input node-form__input--short"
                  value={text(expected.value)}
                  onChange={(e) => {
                    const raw = e.target.value;
                    const number = Number(raw);
                    set("expected", {
                      from: "literal",
                      value: raw.trim() !== "" && Number.isFinite(number) ? number : raw,
                    });
                  }}
                />
              )}
            </Field>
          )}
        </div>
      );
    }
    case "axis": {
      const axis = typeof criterion.rows === "string" ? "rows" : "cols";
      const span = text(criterion[axis]);
      const update = (nextAxis: "rows" | "cols", nextText: string) => {
        const next: Criterion = { ...criterion };
        delete next.rows;
        delete next.cols;
        next[nextAxis] = nextText;
        replace(next);
      };
      return (
        <div className="criterion-form__group">
          <Field label={field.label}>
            {(props) => (
              <select
                {...props}
                className="input node-form__input--select"
                value={axis}
                onChange={(e) => update(e.target.value as "rows" | "cols", "")}
              >
                <option value="cols">Cột</option>
                <option value="rows">Dòng</option>
              </select>
            )}
          </Field>
          <Field label={axis === "cols" ? "Dải cột" : "Dải dòng"} error={error}>
            {(props) => (
              <input
                {...props}
                type="text"
                className="input node-form__input--a1"
                placeholder={axis === "cols" ? "C:D" : "5:7"}
                value={span}
                onChange={(e) => update(axis, e.target.value.toUpperCase().trim())}
              />
            )}
          </Field>
        </div>
      );
    }
    case "arguments":
      return (
        <ArgumentsField
          label={field.label}
          value={value}
          readOnly={readOnly}
          error={error}
          onChange={(next) => set(field.key, next)}
        />
      );
    case "pivot_values":
      return (
        <PivotValuesField
          label={field.label}
          value={value}
          readOnly={readOnly}
          error={error}
          onChange={(next) => set(field.key, next)}
        />
      );
    case "margins": {
      const margins = (value ?? {}) as Record<string, number | undefined>;
      const sides = [
        ["top", "Trên"],
        ["bottom", "Dưới"],
        ["left", "Trái"],
        ["right", "Phải"],
      ] as const;
      return (
        <fieldset className="criterion-form__multi">
          <legend>{field.label}</legend>
          {sides.map(([side, label]) => (
            <label key={side} className="criterion-form__margin">
              {label}
              <input
                type="number"
                className="input node-form__input--num"
                min={0}
                step={0.1}
                value={margins[side] ?? ""}
                onChange={(e) => {
                  const next = Object.fromEntries(
                    Object.entries({
                      ...margins,
                      [side]: e.target.value === "" ? undefined : Number(e.target.value),
                    }).filter(([, v]) => v !== undefined),
                  );
                  set(field.key, Object.keys(next).length > 0 ? next : undefined);
                }}
              />
            </label>
          ))}
        </fieldset>
      );
    }
  }
}

/** Mức chặt của đề xuất cho ô công thức ("Mức 1: dùng hàm SUM."), do Backend ghi trong `description`. */
function strictness(check: Record<string, unknown>): string {
  const description = typeof check.description === "string" ? check.description : "";
  return /^Mức \d/.test(description) ? description.replace(/\.$/, "") : "";
}

/** Ô nhập danh sách cách nhau dấu phẩy: giữ chữ đang gõ, lưu thành mảng. */
function ListField({
  field,
  value,
  draftKey,
  uiState,
  error,
  set,
}: {
  field: Extract<FieldSpec, { kind: "list" }>;
  value: unknown;
  draftKey: string;
  uiState?: EditorUiState;
  error?: string;
  set: (key: string, value: unknown) => void;
}) {
  const initial = Array.isArray(value) ? value.join(", ") : "";
  const savedDraft = uiState?.getTextDraft(draftKey);
  const [localText, setLocalText] = useState(() => savedDraft ?? initial);
  const currentText = savedDraft ?? localText;
  return (
    <Field label={field.label} error={error}>
      {(props) => (
        <input
          {...props}
          type="text"
          className="input node-form__input--select"
          placeholder={field.placeholder}
          value={currentText}
          onChange={(e) => {
            const raw = field.upper ? e.target.value.toUpperCase() : e.target.value;
            setLocalText(raw);
            uiState?.setTextDraft(draftKey, raw);
            set(field.key, [
              ...new Set(
                raw
                  .split(",")
                  .map((item) => item.trim())
                  .filter(Boolean),
              ),
            ]);
          }}
        />
      )}
    </Field>
  );
}

/** "Lấy từ đáp án": so file đề với file đáp án trong vùng mặc định, đề xuất tiêu chí chấm được. */
function SolutionSuggestions({
  blockId,
  exerciseId,
  sheet,
  range,
  criteria,
  autoFetch,
  uiState,
  onAdd,
}: {
  blockId: string;
  exerciseId?: string;
  sheet: string;
  range: string;
  criteria: Criterion[];
  autoFetch: boolean;
  uiState?: EditorUiState;
  onAdd: (items: Criterion[]) => void;
}) {
  const key = `${sheet}|${range}`;
  const [requested, setRequested] = useState<string | null>(() => (autoFetch ? key : null));
  const [localPicked, setLocalPicked] = useState<readonly string[]>([]);
  const pickedList = uiState ? uiState.getSolutionPicked(blockId) : localPicked;
  const picked = new Set(pickedList);

  function setPicked(next: Set<string>) {
    const arr = [...next];
    if (uiState) uiState.setSolutionPicked(blockId, arr);
    else setLocalPicked(arr);
  }

  const query = useWorkbookSuggestions(requested === key ? exerciseId : undefined, sheet, 0, range);

  if (!exerciseId) {
    return <p className="muted small">Cần mở kịch bản của một bài tập có file đề và file đáp án.</p>;
  }
  if (requested !== key) {
    return (
      <div className="checkpoint-add__intro">
        <p className="small">
          So file đề với file đáp án trong vùng <strong>{range || "(cả trang tính)"}</strong> của trang tính{" "}
          <strong>{sheet || "(của bài)"}</strong> để đề xuất tiêu chí cho các ô đã thay đổi.
        </p>
        <button
          type="button"
          className="btn btn--primary btn--small"
          onClick={() => {
            setRequested(key);
            setPicked(new Set());
          }}
        >
          Tìm thay đổi trong vùng
        </button>
      </div>
    );
  }
  if (query.isPending) return <p className="muted small">Đang so sánh file đề và đáp án…</p>;
  if (query.isError) return <p className="field__error">Không so sánh được: {query.error.message}</p>;

  const rows = query.data.changes
    .map((change) => ({
      change,
      items: change.checks
        .map((check) => check as Criterion)
        .filter((check) => criterionType(check.type))
        .map((check) => ({ check, id: `${String(change.index)}:${JSON.stringify(check)}` })),
    }))
    .filter((row) => row.items.length > 0);
  const choose = rows.flatMap((row) => row.items).filter((item) => picked.has(item.id));

  if (rows.length === 0) {
    return (
      <div className="checkpoint-add__intro">
        <p className="muted small">
          Không thấy thay đổi nào chấm được trong vùng này giữa file đề và đáp án. Kiểm lại vùng mặc định hoặc
          thêm thủ công.
        </p>
        <button type="button" className="btn btn--small" onClick={() => setRequested(null)}>
          Tìm lại
        </button>
      </div>
    );
  }

  return (
    <div className="checkpoint-suggest">
      <ul className="checkpoint-suggest__list">
        {rows.map(({ change, items }) => (
          <li key={change.index}>
            <p className="checkpoint-suggest__change">
              <strong>{CHANGE_LABELS[change.kind] ?? change.kind}</strong>
              {change.range && <code>{change.range}</code>}
              <span className="muted">
                {change.before || "(trống)"} → {change.after || "(trống)"}
              </span>
            </p>
            {items.map(({ check, id }) => {
              const added = criteria.some((c) => sameCriterion(c, check));
              return (
                <label key={id} className="checkpoint-suggest__item">
                  <input
                    type="checkbox"
                    disabled={added}
                    checked={added || picked.has(id)}
                    onChange={(e) => {
                      const next = new Set(picked);
                      if (e.target.checked) next.add(id);
                      else next.delete(id);
                      setPicked(next);
                    }}
                  />
                  <span>{summarizeCriterion(check)}</span>
                  {strictness(check) && (
                    <span className="checkpoint-tag checkpoint-tag--level">{strictness(check)}</span>
                  )}
                  {added && <span className="checkpoint-tag">Đã thêm</span>}
                </label>
              );
            })}
          </li>
        ))}
      </ul>
      {query.data.next_offset !== null && (
        <p className="muted small">
          Còn {String(query.data.total - query.data.changes.length)} thay đổi nữa: thu hẹp vùng để xem.
        </p>
      )}
      <div className="checkpoint-suggest__actions">
        <button
          type="button"
          className="btn btn--primary btn--small"
          disabled={choose.length === 0}
          onClick={() => {
            onAdd(choose.map((item) => item.check));
            setPicked(new Set());
          }}
        >
          Thêm {String(choose.length)} tiêu chí đã chọn
        </button>
        <button
          type="button"
          className="btn btn--small btn--ghost"
          onClick={() => setPicked(new Set(rows.flatMap((row) => row.items.map((item) => item.id))))}
        >
          Chọn tất cả
        </button>
      </div>
    </div>
  );
}

/** Gợi ý theo các khối Chọn chức năng đứng trước điểm kiểm tra trong bước. */
function FunctionSuggestions({
  functions,
  scope,
  criteria,
  onAdd,
}: {
  functions: FunctionNode[];
  scope: { sheet: string; range: string };
  criteria: Criterion[];
  onAdd: (items: Criterion[]) => void;
}) {
  if (functions.length === 0) {
    return (
      <p className="muted small">
        Chưa có khối <strong>Chọn chức năng</strong> nào đứng trước điểm kiểm tra này trong bước.
      </p>
    );
  }
  return (
    <ul className="checkpoint-suggest__list">
      {functions.map((fn) => {
        const items = criteriaForControl(fn.control.trim(), scope);
        const fresh = items.filter((item) => !criteria.some((c) => sameCriterion(c, item)));
        return (
          <li key={fn.id}>
            <p className="checkpoint-suggest__change">
              <strong>{fn.label.trim() || fn.control}</strong>
            </p>
            {items.length === 0 ? (
              <p className="muted small">
                Chưa có gợi ý cho nút này: dùng “Lấy từ đáp án” hoặc thêm thủ công.
              </p>
            ) : (
              <div className="checkpoint-suggest__chips">
                {items.map((item, i) => {
                  const added = !fresh.includes(item);
                  return (
                    <button
                      key={i}
                      type="button"
                      className="criterion-chip"
                      disabled={added}
                      onClick={() => onAdd([item])}
                    >
                      {added ? "✓ " : "+ "}
                      {summarizeCriterion(item)}
                    </button>
                  );
                })}
                {fresh.length > 1 && (
                  <button type="button" className="btn btn--small btn--primary" onClick={() => onAdd(fresh)}>
                    Thêm cả {String(fresh.length)}
                  </button>
                )}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** Thêm thủ công: chọn nhóm rồi chọn loại tiêu chí (form mở ngay để điền thông số). */
function ManualPicker({ onPick }: { onPick: (type: string) => void }) {
  const [group, setGroup] = useState<CriterionGroup>("data");
  return (
    <div className="checkpoint-manual">
      <div className="checkpoint-manual__groups" role="listbox" aria-label="Nhóm tiêu chí">
        {CRITERION_GROUPS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            role="option"
            aria-selected={group === value}
            className={`checkpoint-manual__group${group === value ? " checkpoint-manual__group--active" : ""}`}
            onClick={() => setGroup(value)}
          >
            {label}
          </button>
        ))}
      </div>
      <ul className="checkpoint-manual__types" aria-label="Loại tiêu chí">
        {CRITERION_TYPES.filter((entry) => entry.group === group).map((entry) => (
          <li key={entry.type}>
            <button type="button" className="checkpoint-manual__type" onClick={() => onPick(entry.type)}>
              <strong>
                <span>+ {entry.label}</span>
                {entry.desktopOnly && <span className="checkpoint-tag">Chỉ Desktop</span>}
              </strong>
              <span className="muted small">{entry.desc}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
