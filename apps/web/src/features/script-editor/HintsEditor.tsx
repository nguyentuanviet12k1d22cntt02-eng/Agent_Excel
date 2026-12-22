import { useState } from "react";

import { Accordion, type AccordionItem } from "@/components/Accordion";
import { Field } from "@/components/Field";

import type { AuthoringIssue, AuthoringStep } from "./authoring";
import {
  type AuthoringHint,
  autoActions,
  autoHighlight,
  describeMark,
  guideOverflow,
  HINT_LEVELS,
  HINT_META,
  type HintLevel,
  type HintMark,
  highlightCandidates,
  isAuto,
  MAX_ACTIONS,
  sameMark,
  stepHint,
} from "./hints";
import { ReferencePicker } from "./ReferencePicker";
import type { Reference } from "./references";

import "./editorPanels.css";

const REFERENCE_PATH = /\/reference_ids(\/|$)/;

function isLevelEmpty(step: AuthoringStep, level: HintLevel): boolean {
  const hint = stepHint(step, level);
  const hasText = Boolean(hint.text?.trim());
  if (level <= 2) return !hasText;
  if (isAuto(hint)) return false;
  if (level === 3) return !hasText && (hint.highlight?.length ?? 0) === 0;
  return !hasText && (hint.actions?.length ?? 0) === 0;
}

function defaultOpenLevel(step: AuthoringStep, revealPath?: string): string[] {
  const match = revealPath ? /\/hints\/([1-4])(\/|$)/.exec(revealPath) : null;
  if (match?.[1]) return [match[1]];
  const firstEmpty = HINT_LEVELS.find((level) => isLevelEmpty(step, level));
  return [String(firstEmpty ?? 1)];
}

/**
 * Gợi ý 4 cấp của bước (GĐ4): 4 cấp dạng Accordion, tiêu đề nêu rõ vai trò từng cấp kèm trạng thái
 * (Đã có / Tự sinh / Còn trống / Cần sửa), mặc định mở cấp đầu tiên còn trống.
 */
export function HintsEditor({
  step,
  stepIndex,
  readOnly,
  issues = [],
  references = [],
  revealTarget = null,
  onChange,
  onChangeReferences,
}: {
  step: AuthoringStep;
  stepIndex: number;
  readOnly: boolean;
  /** Lỗi và cảnh báo của bước này. */
  issues?: AuthoringIssue[];
  /** Nguồn trích dẫn của bài. */
  references?: Reference[];
  /** Từ nút "Đến chỗ sửa": tự mở cấp gợi ý chứa lỗi. */
  revealTarget?: { seq: number; path: string } | null;
  onChange: (level: HintLevel, hint: AuthoringHint) => void;
  /** Đổi nguồn của bước (`level` null) hoặc của một cấp gợi ý. */
  onChangeReferences?: (level: HintLevel | null, ids: string[]) => void;
}) {
  const [openIds, setOpenIds] = useState<string[]>(() => defaultOpenLevel(step, revealTarget?.path));
  const [lastStepId, setLastStepId] = useState(step.id);
  const [lastRevealSeq, setLastRevealSeq] = useState(revealTarget?.seq ?? 0);

  if (step.id !== lastStepId) {
    setLastStepId(step.id);
    setOpenIds(defaultOpenLevel(step, revealTarget?.path));
  }
  if (revealTarget && revealTarget.seq !== lastRevealSeq) {
    setLastRevealSeq(revealTarget.seq);
    const match = /\/hints\/([1-4])(\/|$)/.exec(revealTarget.path);
    if (match?.[1]) setOpenIds([match[1]]);
  }

  const stepReferenceIssues = issues.filter((issue) => /\/steps\/\d+\/reference_ids(\/|$)/.test(issue.path));

  const items: AccordionItem[] = HINT_LEVELS.map((level) => {
    const meta = HINT_META[level];
    const hint = stepHint(step, level);
    const auto = isAuto(hint);
    const text = hint.text ?? "";
    const levelIssues = issues.filter((issue) => new RegExp(`/hints/${String(level)}(/|$)`).test(issue.path));
    const hasError = levelIssues.some((issue) => issue.level === "error");
    const empty = isLevelEmpty(step, level);

    const badge = hasError ? (
      <span className="editor-pill editor-pill--error">Cần sửa</span>
    ) : empty ? (
      <span className="editor-pill editor-pill--warn">Còn trống</span>
    ) : level >= 3 && auto ? (
      <span className="editor-pill">Tự sinh</span>
    ) : (
      <span className="editor-pill editor-pill--ok">Đã có</span>
    );

    const summary = text.trim()
      ? text.trim()
      : level >= 3 && auto
        ? meta.purpose
        : `Còn trống · ${meta.purpose}`;

    return {
      id: String(level),
      title: meta.title,
      summary,
      badge,
      hasError,
      content: (
        <HintLevelBody
          level={level}
          step={step}
          readOnly={readOnly}
          issues={levelIssues}
          references={onChangeReferences ? references : undefined}
          onChange={(next) => onChange(level, next)}
          onChangeReferences={onChangeReferences && ((ids) => onChangeReferences(level, ids))}
        />
      ),
    };
  });

  return (
    <section
      className="editor-panel"
      data-readonly={readOnly ? "true" : undefined}
      aria-label={`Gợi ý 4 cấp của bước ${String(stepIndex + 1)}`}
    >
      <header className="editor-panel__head">
        <h3>Gợi ý 4 cấp khi học viên gặp khó</h3>
        <p className="muted small">
          Gia sư đưa lần lượt từ cấp 1 đến cấp 4; cấp 3 và 4 tự sinh từ các khối của bước.
        </p>
      </header>

      {onChangeReferences && (
        <ReferencePicker
          label="Nguồn trích dẫn của bước"
          references={references}
          selected={step.reference_ids ?? []}
          readOnly={readOnly}
          issues={stepReferenceIssues}
          emptyText="Bài chưa có nguồn trích dẫn: thêm ở thẻ Nguồn trích dẫn trong mục Cả bài."
          onChange={(ids) => onChangeReferences(null, ids)}
        />
      )}

      <Accordion
        items={items}
        openIds={openIds}
        onOpenChange={setOpenIds}
        multiple={false}
        keepMounted
        headingLevel={4}
      />
    </section>
  );
}

function HintLevelBody({
  level,
  step,
  readOnly,
  issues,
  references,
  onChange,
  onChangeReferences,
}: {
  level: HintLevel;
  step: AuthoringStep;
  readOnly: boolean;
  issues: AuthoringIssue[];
  references?: Reference[];
  onChange: (hint: AuthoringHint) => void;
  onChangeReferences?: (ids: string[]) => void;
}) {
  const meta = HINT_META[level];
  const hint = stepHint(step, level);
  const auto = isAuto(hint);
  const text = hint.text ?? "";
  const errors = issues.filter((issue) => issue.level === "error" && !REFERENCE_PATH.test(issue.path));
  const textWarning = issues.some((issue) => issue.code === "hint_default_text");
  const empty = !text.trim();
  // Bước không có gì để khoanh (ví dụ in): câu mặc định như excel_core.authoring.compile
  const fallback =
    level === 3 && highlightCandidates(step).length === 0
      ? "Làm theo thao tác gia sư đang hướng dẫn."
      : meta.fallback;

  function toggleAuto(on: boolean) {
    // Bật lại tự sinh: bỏ phần tự soạn (vị trí khoanh, thao tác), giữ lời gợi ý và cách làm khác
    const rest: AuthoringHint = { ...hint, auto: undefined, highlight: undefined, actions: undefined };
    if (on) onChange(rest);
    else if (level === 3) onChange({ ...rest, auto: false, highlight: autoHighlight(step) });
    else onChange({ ...rest, auto: false, actions: autoActions(step) });
  }

  return (
    <div className="editor-panel__stack" data-level={level}>
      <div className="hints-panel__level-bar">
        <p className="muted small">{meta.purpose}</p>
        {level >= 3 && (
          <label className="editor-check-item">
            <input
              type="checkbox"
              checked={auto}
              disabled={readOnly}
              onChange={(event) => toggleAuto(event.target.checked)}
            />
            <span>Tự sinh từ khối</span>
          </label>
        )}
      </div>

      <Field
        label={`Lời gợi ý cấp ${String(level)}`}
        hint={
          empty
            ? level <= 2 || !auto
              ? `Còn trống: gia sư dùng câu mặc định “${fallback}”`
              : `Để trống: dùng câu dẫn “${fallback}”`
            : undefined
        }
      >
        {(props) => (
          <textarea
            {...props}
            className="input textarea"
            rows={level <= 2 ? 3 : 2}
            disabled={readOnly}
            aria-invalid={errors.length > 0 ? true : undefined}
            value={text}
            placeholder={fallback}
            onChange={(event) => onChange({ ...hint, text: event.target.value })}
          />
        )}
      </Field>

      {textWarning && empty && (
        <p className="editor-warning" role="status">
          Nên viết lời gợi ý riêng cho bước này thay cho câu mặc định.
        </p>
      )}

      {level === 3 && <HighlightPart step={step} hint={hint} readOnly={readOnly} onChange={onChange} />}
      {level === 4 && <ActionsPart step={step} hint={hint} readOnly={readOnly} onChange={onChange} />}

      {references && onChangeReferences && (
        <ReferencePicker
          label={`Nguồn trích dẫn của gợi ý cấp ${String(level)}`}
          references={references}
          selected={hint.reference_ids ?? []}
          readOnly={readOnly}
          issues={issues.filter((issue) => REFERENCE_PATH.test(issue.path))}
          onChange={onChangeReferences}
        />
      )}

      {errors.map((issue) => (
        <p key={`${issue.path}:${issue.code}`} className="field__error" role="alert">
          {issue.message}
        </p>
      ))}
    </div>
  );
}

function HighlightPart({
  step,
  hint,
  readOnly,
  onChange,
}: {
  step: AuthoringStep;
  hint: AuthoringHint;
  readOnly: boolean;
  onChange: (hint: AuthoringHint) => void;
}) {
  if (isAuto(hint)) {
    const marks = autoHighlight(step);
    return (
      <div className="hints-panel__preview">
        <span className="small muted">Gia sư sẽ khoanh:</span>
        {marks.length > 0 ? (
          <ul aria-label="Vị trí khoanh tự sinh">
            {marks.map((mark) => (
              <li key={describeMark(mark)}>{describeMark(mark)}</li>
            ))}
          </ul>
        ) : (
          <p className="small muted">Bước chưa có vùng hoặc nút nào để khoanh.</p>
        )}
      </div>
    );
  }
  const chosen = hint.highlight ?? [];
  const candidates = highlightCandidates(step);
  // Vị trí đã chọn nhưng không còn là khối của bước (ví dụ mở từ phiên bản cũ): vẫn hiện để bỏ chọn
  const extra = chosen.filter((mark) => !candidates.some((c) => sameMark(c, mark)));
  const options = [...candidates, ...extra];

  function toggle(mark: HintMark, on: boolean) {
    const next = on
      ? options.filter((m) => sameMark(m, mark) || chosen.some((c) => sameMark(c, m)))
      : chosen.filter((m) => !sameMark(m, mark));
    onChange({ ...hint, highlight: next });
  }

  return (
    <fieldset className="hints-panel__marks">
      <legend className="small">Chọn vị trí cần khoanh (theo thứ tự khối)</legend>
      {options.length === 0 && <p className="small muted">Thêm khối Chọn vùng hoặc Chọn chức năng trước.</p>}
      {options.map((mark) => (
        <label key={describeMark(mark)} className="editor-check-item">
          <input
            type="checkbox"
            disabled={readOnly}
            checked={chosen.some((m) => sameMark(m, mark))}
            onChange={(event) => toggle(mark, event.target.checked)}
          />
          <span>{describeMark(mark)}</span>
        </label>
      ))}
    </fieldset>
  );
}

function ActionsPart({
  step,
  hint,
  readOnly,
  onChange,
}: {
  step: AuthoringStep;
  hint: AuthoringHint;
  readOnly: boolean;
  onChange: (hint: AuthoringHint) => void;
}) {
  const alternative = (
    <Field
      label="Cách làm khác (tùy chọn)"
      hint="Ví dụ: dùng phím tắt hoặc hộp thoại thay cho nút trên thanh công cụ."
    >
      {(props) => (
        <input
          {...props}
          type="text"
          className="input"
          disabled={readOnly}
          value={hint.alternative ?? ""}
          onChange={(event) => onChange({ ...hint, alternative: event.target.value })}
        />
      )}
    </Field>
  );

  if (isAuto(hint)) {
    const overflow = guideOverflow(step);
    return (
      <>
        <div className="hints-panel__preview">
          <span className="small muted">Các thao tác lấy từ lời dẫn của khối:</span>
          <ol aria-label="Thao tác tự sinh">
            {autoActions(step).map((action, i) => (
              <li key={`${String(i)}:${action}`}>{action}</li>
            ))}
          </ol>
          {overflow > 0 && (
            <p className="editor-warning" role="status">
              Chỉ liệt kê {MAX_ACTIONS} thao tác đầu, bỏ {overflow} thao tác sau.
            </p>
          )}
        </div>
        {alternative}
      </>
    );
  }

  const actions = hint.actions ?? [];
  const set = (next: string[]) => onChange({ ...hint, actions: next });
  return (
    <>
      <ol className="hints-panel__actions" aria-label="Thao tác tự soạn">
        {actions.map((action, i) => (
          <li key={i}>
            <div className="hints-panel__action-row">
              <input
                type="text"
                className="input"
                aria-label={`Thao tác ${String(i + 1)}`}
                disabled={readOnly}
                value={action}
                onChange={(event) => set(actions.map((a, j) => (j === i ? event.target.value : a)))}
              />
              {!readOnly && (
                <button
                  type="button"
                  className="btn btn--small btn--ghost"
                  aria-label={`Xóa thao tác ${String(i + 1)}`}
                  onClick={() => set(actions.filter((_, j) => j !== i))}
                >
                  ✕
                </button>
              )}
            </div>
          </li>
        ))}
      </ol>
      {!readOnly && (
        <div>
          <button
            type="button"
            className="btn btn--small"
            disabled={actions.length >= MAX_ACTIONS}
            onClick={() => set([...actions, ""])}
          >
            + Thêm thao tác
          </button>
        </div>
      )}
      {alternative}
    </>
  );
}
