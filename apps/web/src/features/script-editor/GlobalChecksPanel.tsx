import { EmptyState } from "@/components/EmptyState";
import { Field } from "@/components/Field";

import type { AuthoringDoc, AuthoringIssue } from "./authoring";
import {
  docGlobalChecks,
  GLOBAL_CHECK_TYPES,
  type GlobalCheck,
  type GlobalCheckType,
  MAX_DESCRIPTION,
  MAX_GLOBAL_CHECKS,
  suggestedRanges,
  withGlobalChecks,
} from "./globalChecks";
import { type CheckResult, type DraftSelfCheck, globalResult } from "./selfCheck";
import { StateTag } from "./SelfCheckPanel";

import "./editorPanels.css";

/**
 * Điều kiện toàn bài (GĐ4): gia sư kiểm ở mọi bước, không đạt thì báo học viên đã làm hỏng dữ liệu.
 * Tự kiểm tầng 3 đòi điều kiện đạt trên cả file đề và file đáp án.
 */
export function GlobalChecksPanel({
  doc,
  sheets,
  readOnly,
  issues = [],
  selfCheck = null,
  onChange,
}: {
  doc: AuthoringDoc;
  /** Kết quả "Kiểm trên đề và đáp án" gần nhất. */
  selfCheck?: DraftSelfCheck | null;
  /** Trang tính của file đề (để chọn trang tính khác trang tính của bài). */
  sheets: string[];
  readOnly: boolean;
  issues?: AuthoringIssue[];
  onChange: (change: (doc: AuthoringDoc) => AuthoringDoc) => void;
}) {
  const checks = docGlobalChecks(doc);
  const full = checks.length >= MAX_GLOBAL_CHECKS;
  const suggestions = suggestedRanges(doc);
  const exerciseSheet = doc.exercise.sheet ?? "";

  function set(change: (checks: GlobalCheck[]) => GlobalCheck[]) {
    onChange((current) => withGlobalChecks(current, change(docGlobalChecks(current))));
  }

  return (
    <section
      id="global-checks-panel"
      className="editor-panel"
      data-readonly={readOnly ? "true" : undefined}
      aria-label="Điều kiện toàn bài"
    >
      <header className="editor-panel__head">
        <h3>Điều kiện toàn bài</h3>
        <p className="muted small">
          Gia sư kiểm ở mọi bước để nhắc ngay khi học viên sửa dữ liệu gốc hoặc gõ đè công thức có sẵn.
        </p>
      </header>

      {checks.length === 0 ? (
        <EmptyState
          compact
          title="Chưa có điều kiện toàn bài"
          description="Thêm điều kiện để bảo vệ vùng dữ liệu gốc hoặc công thức sẵn có trong bài."
        />
      ) : (
        <ol className="global-checks__list" aria-label="Các điều kiện toàn bài">
          {checks.map((check, index) => (
            <GlobalCheckCard
              key={index}
              index={index}
              check={check}
              sheets={sheets}
              exerciseSheet={exerciseSheet}
              readOnly={readOnly}
              issues={issues.filter((issue) =>
                new RegExp(`^/global_checks/${String(index)}(/|$)`).test(issue.path),
              )}
              result={globalResult(selfCheck, index)}
              onChange={(next) => set((all) => all.map((c, i) => (i === index ? next : c)))}
              onRemove={() => set((all) => all.filter((_, i) => i !== index))}
            />
          ))}
        </ol>
      )}

      {!readOnly && suggestions.length > 0 && (
        <div className="global-checks__suggestions">
          <span className="small muted">Đề xuất từ các vùng tham chiếu của bài:</span>
          <ul>
            {suggestions.map(({ sheet, range, step }) => (
              <li key={`${sheet ?? ""}!${range}`}>
                <span className="small">
                  Giữ dữ liệu vùng {range}
                  {sheet ? ` (${sheet})` : ""} · Bước {step + 1}
                </span>{" "}
                <button
                  type="button"
                  className="btn btn--small"
                  disabled={full}
                  aria-label={`Thêm điều kiện giữ dữ liệu vùng ${range}`}
                  onClick={() =>
                    set((all) => [...all, { type: "data_unchanged", ...(sheet ? { sheet } : {}), range }])
                  }
                >
                  Thêm
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!readOnly && (
        <div className="row">
          {(Object.keys(GLOBAL_CHECK_TYPES) as GlobalCheckType[]).map((type) => (
            <button
              key={type}
              type="button"
              className="btn btn--small"
              disabled={full}
              title={full ? `Mỗi bài tối đa ${String(MAX_GLOBAL_CHECKS)} điều kiện toàn bài.` : undefined}
              onClick={() => set((all) => [...all, { type, range: "" }])}
            >
              + {GLOBAL_CHECK_TYPES[type].label}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

function GlobalCheckCard({
  index,
  check,
  sheets,
  exerciseSheet,
  readOnly,
  issues,
  result,
  onChange,
  onRemove,
}: {
  index: number;
  result?: CheckResult;
  check: GlobalCheck;
  sheets: string[];
  exerciseSheet: string;
  readOnly: boolean;
  issues: AuthoringIssue[];
  onChange: (check: GlobalCheck) => void;
  onRemove: () => void;
}) {
  const n = String(index + 1);
  const errors = issues.filter((issue) => issue.level === "error");
  const fieldError = (field: string) => errors.find((issue) => issue.path.endsWith(`/${field}`))?.message;
  const other = errors.filter((issue) => !/\/(type|sheet|range|description)$/.test(issue.path));
  const known = check.type in GLOBAL_CHECK_TYPES;
  const sheetOptions = [...new Set([...sheets, ...(check.sheet ? [check.sheet] : [])])].filter(
    (sheet) => sheet !== exerciseSheet,
  );
  return (
    <li className="global-checks__item" data-invalid={errors.length > 0 || undefined}>
      <div className="global-checks__head">
        <strong>Điều kiện {n}</strong>
        {!readOnly && (
          <button
            type="button"
            className="btn btn--small btn--ghost"
            aria-label={`Xóa điều kiện toàn bài ${n}`}
            onClick={onRemove}
          >
            Xóa
          </button>
        )}
      </div>

      <div className="global-checks__fields">
        <Field label={`Loại điều kiện ${n}`} error={fieldError("type")}>
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              disabled={readOnly}
              value={check.type}
              onChange={(event) => onChange({ ...check, type: event.target.value })}
            >
              {!known && <option value={check.type}>{check.type} (không dùng được cho toàn bài)</option>}
              {Object.entries(GLOBAL_CHECK_TYPES).map(([type, { label }]) => (
                <option key={type} value={type}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>

        <Field label={`Trang tính của điều kiện ${n}`} error={fieldError("sheet")}>
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              disabled={readOnly}
              value={check.sheet ?? ""}
              onChange={(event) => onChange({ ...check, sheet: event.target.value })}
            >
              <option value="">
                {exerciseSheet ? `${exerciseSheet} (trang tính của bài)` : "Trang tính của bài"}
              </option>
              {sheetOptions.map((sheet) => (
                <option key={sheet} value={sheet}>
                  {sheet}
                </option>
              ))}
            </select>
          )}
        </Field>

        <Field
          label={`Vùng của điều kiện ${n}`}
          hint={known ? GLOBAL_CHECK_TYPES[check.type as GlobalCheckType].desc : undefined}
          error={fieldError("range")}
        >
          {(props) => (
            <input
              {...props}
              type="text"
              className="input node-form__input--a1"
              disabled={readOnly}
              value={check.range ?? ""}
              placeholder="B17:I22"
              onChange={(event) => onChange({ ...check, range: event.target.value })}
            />
          )}
        </Field>

        <Field label={`Ghi chú cho người duyệt (điều kiện ${n})`} error={fieldError("description")}>
          {(props) => (
            <input
              {...props}
              type="text"
              className="input"
              disabled={readOnly}
              maxLength={MAX_DESCRIPTION}
              value={check.description ?? ""}
              placeholder="Ví dụ: Không sửa bảng số liệu thô."
              onChange={(event) => onChange({ ...check, description: event.target.value })}
            />
          )}
        </Field>
      </div>

      {result && (
        <p className="small self-check__line" data-state={result.state}>
          <StateTag state={result.state} /> {result.message}
        </p>
      )}
      {other.map((issue) => (
        <p key={`${issue.path}:${issue.code}`} className="field__error" role="alert">
          {issue.message}
        </p>
      ))}
    </li>
  );
}
