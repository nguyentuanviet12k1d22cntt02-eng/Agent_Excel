import { useState } from "react";

import type { Check, Step } from "@/api/types";
import { Field } from "@/components/Field";
import { parseRange } from "@/lib/a1";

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
import { ArgumentsField } from "./ArgumentsField";
import type { NodeField } from "./saveReadiness";
import { useWorkbookSuggestions } from "./scriptApi";
import {
  type CheckpointNode,
  type VerifyNode,
  type FunctionNode,
  normalizeCheckpoint,
  type StepContentNode,
} from "./stepContentNodes";

/** Mô tả ngắn một điều kiện sẵn có để giảng viên chọn làm bằng chứng. */
function describeCheck(check: Check): string {
  const where = "range" in check && typeof check.range === "string" ? ` · ${check.range}` : "";
  return `${check.description ?? check.type}${where}`;
}

type AddMode = "solution" | "function" | "manual";

/** Bảng cấu hình khối Red Flag: danh sách tiêu chí (dựng từ danh mục), cách thêm tiêu chí, câu báo. */
export function CheckpointNodeConfig({
  node: rawNode,
  errors = {},
  step,
  nodes = [],
  exerciseId,
  sheets,
  readOnly,
  onChange,
}: {
  /** Red Flag (cổng giữa luồng) hoặc Kiểm chứng kết quả (bước đạt khi mọi điều kiện đạt): cùng biểu mẫu tiêu chí. */
  node: CheckpointNode | VerifyNode;
  /** Ô thiếu / sai (tô đỏ). */
  errors?: Partial<Record<NodeField, string>>;
  step?: Step;
  /** Các khối của bước theo thứ tự luồng (để gợi ý theo khối Chức năng đứng trước cờ). */
  nodes?: StepContentNode[];
  exerciseId?: string;
  sheets: string[];
  readOnly: boolean;
  onChange: (updated: CheckpointNode | VerifyNode) => void;
}) {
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
  const [open, setOpen] = useState<number | null>(null);
  const [mode, setMode] = useState<AddMode>("solution");
  const rangeBox = parseRange(node.range.trim());
  const allSheets = [...new Set([...sheets, node.sheet].filter(Boolean))];
  const scope = { sheet: node.sheet, range: node.range };
  // Điều kiện có mã của các khối khác trong bước (Red Flag khác, Kiểm chứng, Câu hỏi...) dùng thêm làm bằng chứng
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
    if (expand) setOpen(node.criteria.length);
  }

  function toggleExisting(id: string, on: boolean) {
    const next = on ? [...node.existing, id] : node.existing.filter((x) => x !== id);
    emit({ ...node, existing: [...new Set(next)] });
  }

  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge node-config__badge--checkpoint">
            {isVerify ? "✓ Kiểm chứng kết quả" : "🚩 Red Flag — Điểm kiểm tra"}
          </span>
          <h3>{isVerify ? "Điều kiện bước phải đạt" : "Cổng kiểm soát luồng của bước"}</h3>
        </div>
      </header>

      {isVerify ? (
        <p className="muted small">
          Bước đạt khi mọi điều kiện ở đây đạt; khác Red Flag, khối này không chặn hay dẫn lại thao tác giữa
          luồng.
        </p>
      ) : (
        <details className="node-config__gate-rules" aria-label="Cách điểm kiểm tra hoạt động">
          <summary>Cách cờ hoạt động (PASS · FAIL · CHƯA KIỂM CHỨNG)</summary>
          <p>
            <strong className="node-config__gate-pass">PASS</strong> Mọi tiêu chí chấm được và đạt → không dẫn
            lại các thao tác (Vùng, Chức năng) đứng trước cờ trên sơ đồ. Cờ ở cuối luồng đạt → hoàn thành bước
            ngay, dừng hướng dẫn và gợi ý.
          </p>
          <p>
            <strong className="node-config__gate-fail">FAIL</strong> Cờ cuối luồng chỉ được chấm khi học viên
            đã làm tới đoạn cuối (mọi cờ giữa đã đạt) và đã thao tác ở đoạn đó; chưa đạt → khoanh đỏ đúng ô
            sai và dẫn sửa chỗ đó, không làm lại cả quy trình. Cờ giữa chưa đạt thì gia sư dẫn tiếp như bình
            thường.
          </p>
          <p>
            <strong className="node-config__gate-wait">CHƯA KIỂM CHỨNG</strong> Chưa chấm được → không bao giờ
            tự tính là đạt.
          </p>
        </details>
      )}

      <div className="node-config__search-row">
        <Field label="Trang tính mặc định">
          {(props) => (
            <select
              {...props}
              className="input"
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
          hint={rangeBox ? "Dùng cho tiêu chí mới và “Lấy từ đáp án”." : "Ví dụ: E7:E10"}
          error={node.range.trim() && !rangeBox ? "Địa chỉ ô không hợp lệ (ví dụ E7:E10)." : undefined}
        >
          {(props) => (
            <input
              {...props}
              type="text"
              className="input"
              disabled={readOnly}
              value={node.range}
              onChange={(e) => emit({ ...node, range: e.target.value.toUpperCase() })}
              placeholder="E7:E10"
            />
          )}
        </Field>
      </div>

      <div className="flag-layout">
        <section className="flag-criteria" aria-label="Tiêu chí của cờ">
          <h4 className={errors.criteria ? "flag-criteria__title--error" : undefined}>
            Tiêu chí ({String(node.criteria.length)}){" "}
            <span className="muted small">· mọi tiêu chí phải đạt</span>
          </h4>
          {errors.criteria && (
            <p className="field__error" role="alert">
              {errors.criteria}
            </p>
          )}
          {node.criteria.length === 0 && (
            <p className="muted small flag-empty">Chưa có tiêu chí. Thêm ở khung bên cạnh.</p>
          )}
          <ul className="flag-criteria__list">
            {node.criteria.map((criterion, index) => {
              const entry = criterionType(criterion.type);
              const issues = criterionIssues(criterion);
              const expanded = open === index;
              return (
                <li
                  key={index}
                  className={`flag-criterion${issues.length > 0 ? " flag-criterion--invalid" : ""}${
                    expanded ? " flag-criterion--open" : ""
                  }`}
                >
                  <div className="flag-criterion__head">
                    <button
                      type="button"
                      className="flag-criterion__toggle"
                      aria-expanded={expanded}
                      onClick={() => setOpen(expanded ? null : index)}
                    >
                      <span className="flag-criterion__group">
                        {CRITERION_GROUPS.find(([g]) => g === entry?.group)?.[1] ?? "Khác"}
                      </span>
                      <span className="flag-criterion__summary">{summarizeCriterion(criterion)}</span>
                      {entry?.desktopOnly && <span className="flag-tag">Chỉ Desktop</span>}
                      {issues.length > 0 && <span className="flag-tag flag-tag--error">Cần sửa</span>}
                    </button>
                    {!readOnly && (
                      <button
                        type="button"
                        className="btn btn--small btn--ghost"
                        aria-label={`Xóa tiêu chí ${summarizeCriterion(criterion)}`}
                        onClick={() => {
                          setCriteria(node.criteria.filter((_, i) => i !== index));
                          setOpen(null);
                        }}
                      >
                        Xóa
                      </button>
                    )}
                  </div>
                  {expanded && (
                    <CriterionForm
                      criterion={criterion}
                      sheets={allSheets}
                      readOnly={readOnly}
                      issues={issues}
                      onChange={(updated) =>
                        setCriteria(node.criteria.map((c, i) => (i === index ? updated : c)))
                      }
                    />
                  )}
                </li>
              );
            })}
          </ul>

          {!isVerify && existing.length > 0 && (
            <fieldset className="node-config__criteria" disabled={readOnly}>
              <legend>Dùng thêm điều kiện sẵn có của bước</legend>
              {existing.map(({ check, id }) => (
                <label key={id}>
                  <input
                    type="checkbox"
                    checked={node.existing.includes(id)}
                    onChange={(e) => toggleExisting(id, e.target.checked)}
                  />
                  {describeCheck(check)}
                </label>
              ))}
            </fieldset>
          )}
        </section>

        {!readOnly && (
          <section className="flag-add" aria-label="Thêm tiêu chí">
            <div className="flag-add__tabs" role="tablist" aria-label="Cách thêm tiêu chí">
              {(
                [
                  ["solution", "Lấy từ đáp án"],
                  ["function", `Theo chức năng (${String(functions.length)})`],
                  ["manual", "Thêm thủ công"],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  role="tab"
                  aria-selected={mode === value}
                  className={`flag-add__tab${mode === value ? " flag-add__tab--active" : ""}`}
                  onClick={() => setMode(value)}
                >
                  {label}
                </button>
              ))}
            </div>
            <div role="tabpanel" className="flag-add__panel">
              {mode === "solution" && (
                <SolutionSuggestions
                  exerciseId={exerciseId}
                  sheet={node.sheet}
                  range={rangeBox ? node.range.trim() : ""}
                  criteria={node.criteria}
                  onAdd={(items) => add(items)}
                />
              )}
              {mode === "function" && (
                <FunctionSuggestions
                  functions={functions}
                  scope={scope}
                  criteria={node.criteria}
                  onAdd={(items) => add(items)}
                />
              )}
              {mode === "manual" && (
                <ManualPicker onPick={(type) => add([newCriterion(type, scope)], true)} />
              )}
            </div>
          </section>
        )}
      </div>

      {!isVerify && (
        <div className="flag-messages">
          <Field
            label="Câu báo khi PASS"
            hint="Hiện cho học viên khi kết quả đã đúng."
            error={errors.passMessage}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.passMessage}
                onChange={(e) => emit({ ...node, passMessage: e.target.value })}
                placeholder="Ví dụ: Định dạng số đã đúng, bước này hoàn thành."
              />
            )}
          </Field>
          <Field
            label="Câu dẫn sửa khi FAIL (tùy chọn)"
            hint="Để trống: dùng phản hồi theo mã lỗi hoặc câu mặc định chỉ ô sai."
            error={errors.failMessage}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.failMessage}
                onChange={(e) => emit({ ...node, failMessage: e.target.value })}
                placeholder="Ví dụ: Vùng E7:E10 chưa đúng định dạng Số, sửa các ô được khoanh đỏ."
              />
            )}
          </Field>
        </div>
      )}
      <p
        className={`small node-config__gate-status${ready || (isVerify && total > 0) ? "" : " node-config__gate-status--off"}`}
      >
        {isVerify
          ? `Bước cần đạt ${String(total)} điều kiện.`
          : ready
            ? `Đang bật: ${String(total)} tiêu chí làm bằng chứng.`
            : "Chưa bật: cần ít nhất một tiêu chí hợp lệ và câu báo khi PASS."}
        {invalid > 0 && ` ${String(invalid)} tiêu chí còn lỗi sẽ không được lưu.`}
      </p>
    </div>
  );
}

/** Form một tiêu chí, dựng từ mô tả trường trong danh mục. */
function CriterionForm({
  criterion,
  sheets,
  readOnly,
  issues,
  onChange,
}: {
  criterion: Criterion;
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
    <fieldset className="flag-form" disabled={readOnly}>
      <p className="muted small flag-form__desc">{entry?.desc}</p>
      <div className="flag-form__grid">
        {entry?.fields.length !== 0 && (
          <Field label="Trang tính">
            {(props) => (
              <select
                {...props}
                className="input"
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
            error={errorOf(
              field.kind === "axis" ? (typeof criterion.rows === "string" ? "rows" : "cols") : field.key,
            )}
            set={set}
            replace={onChange}
          />
        ))}
      </div>
      {general.length > 0 && (
        <ul className="flag-form__issues">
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
  error,
  set,
  replace,
}: {
  field: FieldSpec;
  criterion: Criterion;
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
              className="input"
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
              className="input"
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
              className="input"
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
        <label className="flag-form__check">
          <input
            type="checkbox"
            checked={value === true}
            onChange={(e) => set(field.key, e.target.checked ? true : undefined)}
          />
          {field.label}
          {error && <span className="field__error">{error}</span>}
        </label>
      );
    case "multi": {
      const selected = Array.isArray(value) ? (value as string[]) : [];
      return (
        <fieldset className="flag-form__multi field--full">
          <legend>{field.label}</legend>
          {field.options.map(([v, label]) => (
            <label key={v} className={selected.includes(v) ? "flag-chip flag-chip--on" : "flag-chip"}>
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
              className="input"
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
        <Field label={field.label} error={error} full={field.multiline}>
          {(props) =>
            field.multiline ? (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                value={typeof value === "string" ? value : ""}
                onChange={(e) => set(field.key, e.target.value)}
              />
            ) : (
              <input
                {...props}
                type="text"
                className="input"
                placeholder={field.placeholder}
                value={typeof value === "string" ? value : ""}
                onChange={(e) => set(field.key, field.upper ? e.target.value.toUpperCase() : e.target.value)}
              />
            )
          }
        </Field>
      );
    case "list":
      return <ListField field={field} value={value} error={error} set={set} />;
    case "color": {
      const any = value === "any";
      const color = typeof value === "string" && !any ? value : "";
      return (
        <Field label={field.label} error={error}>
          {(props) => (
            <span className="flag-form__color">
              {field.allowAny && (
                <label className="flag-form__check">
                  <input
                    type="checkbox"
                    checked={any}
                    onChange={(e) => set(field.key, e.target.checked ? "any" : "#FFFF00")}
                  />
                  Màu bất kỳ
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
                    className="input"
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
        <div className="flag-form__expected field--full">
          <Field label={field.label} error={error}>
            {(props) => (
              <select
                {...props}
                className="input"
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
                <option value="solution">Giá trị trong file đáp án</option>
                <option value="range">Giá trị một vùng khác trong bài</option>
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
                  className="input"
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
                  className="input"
                  value={text(expected.value)}
                  onChange={(e) => {
                    const text = e.target.value;
                    const number = Number(text);
                    set("expected", {
                      from: "literal",
                      value: text.trim() !== "" && Number.isFinite(number) ? number : text,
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
        <div className="flag-form__axis">
          <Field label={field.label}>
            {(props) => (
              <select
                {...props}
                className="input"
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
                className="input"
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
        <fieldset className="flag-form__multi field--full">
          <legend>{field.label}</legend>
          {sides.map(([side, label]) => (
            <label key={side} className="flag-form__margin">
              {label}
              <input
                type="number"
                className="input"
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
  const text = typeof check.description === "string" ? check.description : "";
  return /^Mức \d/.test(text) ? text.replace(/\.$/, "") : "";
}

/** Ô nhập danh sách cách nhau dấu phẩy: giữ chữ đang gõ, lưu thành mảng. */
function ListField({
  field,
  value,
  error,
  set,
}: {
  field: Extract<FieldSpec, { kind: "list" }>;
  value: unknown;
  error?: string;
  set: (key: string, value: unknown) => void;
}) {
  const [text, setText] = useState(Array.isArray(value) ? value.join(", ") : "");
  return (
    <Field label={field.label} error={error}>
      {(props) => (
        <input
          {...props}
          type="text"
          className="input"
          placeholder={field.placeholder}
          value={text}
          onChange={(e) => {
            const raw = field.upper ? e.target.value.toUpperCase() : e.target.value;
            setText(raw);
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

const CHANGE_LABELS: Record<string, string> = {
  value: "Giá trị",
  formula: "Công thức",
  number_format: "Định dạng số",
  font: "Phông chữ",
  fill: "Màu nền",
  border: "Viền",
  alignment: "Căn lề",
  merged: "Gộp ô",
  row_hidden: "Ẩn/hiện dòng",
  col_hidden: "Ẩn/hiện cột",
  row_height: "Chiều cao dòng",
  col_width: "Độ rộng cột",
  autofilter: "Bộ lọc",
  page_setup: "Trang in",
  chart: "Biểu đồ",
  sheet_added: "Thêm trang tính",
  sheet_removed: "Xóa trang tính",
  col_inserted: "Chèn cột",
  col_deleted: "Xóa cột",
  row_inserted: "Chèn dòng",
  row_deleted: "Xóa dòng",
};

/** "Lấy từ đáp án": so file đề với file đáp án trong vùng của cờ, đề xuất tiêu chí đã kiểm trên hai file. */
function SolutionSuggestions({
  exerciseId,
  sheet,
  range,
  criteria,
  onAdd,
}: {
  exerciseId?: string;
  sheet: string;
  range: string;
  criteria: Criterion[];
  onAdd: (items: Criterion[]) => void;
}) {
  const [requested, setRequested] = useState<string | null>(null);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const key = `${sheet}|${range}`;
  const query = useWorkbookSuggestions(requested === key ? exerciseId : undefined, sheet, 0, range);

  if (!exerciseId) {
    return <p className="muted small">Cần mở kịch bản của một bài tập có file đề và file đáp án.</p>;
  }
  if (requested !== key) {
    return (
      <div className="flag-add__intro">
        <p className="small">
          So file đề với file đáp án trong vùng <strong>{range || "(cả trang tính)"}</strong> của trang tính{" "}
          <strong>{sheet || "(của bài)"}</strong>, rồi đề xuất tiêu chí cho đúng những gì đã thay đổi (gộp ô,
          chữ đậm, định dạng %…).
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
      <div className="flag-add__intro">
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
    <div className="flag-suggest">
      <ul className="flag-suggest__list">
        {rows.map(({ change, items }) => (
          <li key={change.index}>
            <p className="flag-suggest__change">
              <strong>{CHANGE_LABELS[change.kind] ?? change.kind}</strong>
              {change.range && <code>{change.range}</code>}
              <span className="muted">
                {change.before || "(trống)"} → {change.after || "(trống)"}
              </span>
            </p>
            {items.map(({ check, id }) => {
              const added = criteria.some((c) => sameCriterion(c, check));
              return (
                <label key={id} className="flag-suggest__item">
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
                  {summarizeCriterion(check)}
                  {strictness(check) && <span className="flag-tag flag-tag--level">{strictness(check)}</span>}
                  {added && <span className="flag-tag">Đã thêm</span>}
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
      <div className="flag-suggest__actions">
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

/** Gợi ý theo các khối Chức năng đứng trước cờ: nút Ribbon → tiêu chí thường dùng để kiểm kết quả. */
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
        Chưa có khối <strong>Chọn chức năng</strong> nào đứng trước cờ này trên sơ đồ. Đặt cờ sau các khối
        chức năng để nhận gợi ý tiêu chí theo nút đã bấm.
      </p>
    );
  }
  return (
    <ul className="flag-suggest__list">
      {functions.map((fn) => {
        const items = criteriaForControl(fn.control.trim(), scope);
        const fresh = items.filter((item) => !criteria.some((c) => sameCriterion(c, item)));
        return (
          <li key={fn.id}>
            <p className="flag-suggest__change">
              <strong>{fn.label.trim() || fn.control}</strong>
              <code>{fn.control}</code>
            </p>
            {items.length === 0 ? (
              <p className="muted small">
                Chưa có gợi ý cho nút này: dùng “Lấy từ đáp án” hoặc thêm thủ công.
              </p>
            ) : (
              <div className="flag-suggest__chips">
                {items.map((item, i) => {
                  const added = !fresh.includes(item);
                  return (
                    <button
                      key={i}
                      type="button"
                      className="flag-chip"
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
    <div className="flag-manual">
      <div className="flag-manual__groups" role="listbox" aria-label="Nhóm tiêu chí">
        {CRITERION_GROUPS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            role="option"
            aria-selected={group === value}
            className={`flag-manual__group${group === value ? " flag-manual__group--active" : ""}`}
            onClick={() => setGroup(value)}
          >
            {label}
          </button>
        ))}
      </div>
      <ul className="flag-manual__types" aria-label="Loại tiêu chí">
        {CRITERION_TYPES.filter((entry) => entry.group === group).map((entry) => (
          <li key={entry.type}>
            <button type="button" className="flag-manual__type" onClick={() => onPick(entry.type)}>
              <strong>
                + {entry.label}
                {entry.desktopOnly && <span className="flag-tag">Chỉ Desktop</span>}
              </strong>
              <span className="muted small">{entry.desc}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
