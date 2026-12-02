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

const REFERENCE_PATH = /\/reference_ids(\/|$)/;

/**
 * Gợi ý 4 cấp của bước (GĐ3 bước 3.2). Cấp 1–2 giảng viên viết; cấp 3–4 tự sinh từ khối của bước, tắt
 * “Tự sinh” để tự soạn. Lỗi và cảnh báo lấy từ Backend theo đường dẫn `/…/hints/<cấp>`. Nguồn trích dẫn của
 * bài gắn được vào cả bước và từng cấp gợi ý (GĐ7 bước 7.1).
 */
export function HintsEditor({
  step,
  stepIndex,
  readOnly,
  issues = [],
  references = [],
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
  onChange: (level: HintLevel, hint: AuthoringHint) => void;
  /** Đổi nguồn của bước (`level` null) hoặc của một cấp gợi ý. */
  onChangeReferences?: (level: HintLevel | null, ids: string[]) => void;
}) {
  const stepReferenceIssues = issues.filter((issue) => /\/steps\/\d+\/reference_ids(\/|$)/.test(issue.path));
  return (
    <section
      className="node-config-panel hints-editor"
      aria-label={`Gợi ý 4 cấp của bước ${String(stepIndex + 1)}`}
    >
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Gợi ý</span>
          <h3>Gợi ý 4 cấp khi học viên gặp khó</h3>
          <p className="muted small">
            Gia sư đưa lần lượt từ cấp 1 đến cấp 4. Cấp 1–2 do giảng viên viết; cấp 3–4 tự sinh từ các khối
            của bước, tắt “Tự sinh” để tự soạn.
          </p>
        </div>
      </header>
      {onChangeReferences && (
        <ReferencePicker
          label="Nguồn trích dẫn của bước"
          references={references}
          selected={step.reference_ids ?? []}
          readOnly={readOnly}
          issues={stepReferenceIssues}
          emptyText="Bài chưa có nguồn trích dẫn: thêm ở phần Nguồn trích dẫn của bài rồi gắn vào bước hoặc cấp gợi ý."
          onChange={(ids) => onChangeReferences(null, ids)}
        />
      )}
      <div className="hints-editor__levels">
        {HINT_LEVELS.map((level) => (
          <HintLevelCard
            key={level}
            level={level}
            step={step}
            readOnly={readOnly}
            issues={issues.filter((issue) => new RegExp(`/hints/${String(level)}(/|$)`).test(issue.path))}
            references={onChangeReferences ? references : undefined}
            onChange={(hint) => onChange(level, hint)}
            onChangeReferences={onChangeReferences && ((ids) => onChangeReferences(level, ids))}
          />
        ))}
      </div>
    </section>
  );
}

function HintLevelCard({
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

  function toggleAuto(on: boolean) {
    // Bật lại tự sinh: bỏ phần tự soạn (vị trí khoanh, thao tác), giữ lời gợi ý và cách làm khác
    const rest: AuthoringHint = { ...hint, auto: undefined, highlight: undefined, actions: undefined };
    if (on) onChange(rest);
    else if (level === 3) onChange({ ...rest, auto: false, highlight: autoHighlight(step) });
    else onChange({ ...rest, auto: false, actions: autoActions(step) });
  }

  return (
    <article className="hints-editor__card" data-level={level} data-empty={empty || undefined}>
      <header className="hints-editor__card-head">
        <h4>{meta.title}</h4>
        {level >= 3 && (
          <label className="hints-editor__auto">
            <input
              type="checkbox"
              checked={auto}
              disabled={readOnly}
              onChange={(event) => toggleAuto(event.target.checked)}
            />
            Tự sinh từ khối
          </label>
        )}
      </header>
      <p className="muted small">{meta.purpose}</p>

      <Field
        label={`Lời gợi ý cấp ${String(level)}`}
        hint={
          empty
            ? level <= 2 || !auto
              ? `Còn trống: gia sư dùng câu mặc định “${meta.fallback}”`
              : `Để trống: dùng câu dẫn “${meta.fallback}”`
            : undefined
        }
      >
        {(props) => (
          <textarea
            {...props}
            className="input textarea"
            rows={level <= 2 ? 3 : 2}
            disabled={readOnly}
            value={text}
            placeholder={meta.fallback}
            onChange={(event) => onChange({ ...hint, text: event.target.value })}
          />
        )}
      </Field>
      {textWarning && empty && (
        <p className="hints-editor__warning" role="status">
          ⚠ Nên viết lời gợi ý riêng cho bước này thay cho câu mặc định.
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
    </article>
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
      <div className="hints-editor__preview">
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
    <fieldset className="hints-editor__marks">
      <legend className="small">Chọn vị trí cần khoanh (theo thứ tự khối)</legend>
      {options.length === 0 && <p className="small muted">Thêm khối Chọn vùng hoặc Chọn chức năng trước.</p>}
      {options.map((mark) => (
        <label key={describeMark(mark)} className="hints-editor__mark">
          <input
            type="checkbox"
            disabled={readOnly}
            checked={chosen.some((m) => sameMark(m, mark))}
            onChange={(event) => toggle(mark, event.target.checked)}
          />
          {describeMark(mark)}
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
      hint="Ví dụ: dùng phím tắt hoặc hộp thoại thay cho nút trên Ribbon."
    >
      {(props) => (
        <input
          {...props}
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
        <div className="hints-editor__preview">
          <span className="small muted">Các thao tác lấy từ lời dẫn của khối:</span>
          <ol aria-label="Thao tác tự sinh">
            {autoActions(step).map((action, i) => (
              <li key={`${String(i)}:${action}`}>{action}</li>
            ))}
          </ol>
          {overflow > 0 && (
            <p className="hints-editor__warning" role="status">
              ⚠ Chỉ liệt kê {MAX_ACTIONS} thao tác đầu, bỏ {overflow} thao tác sau.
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
      <ol className="hints-editor__actions" aria-label="Thao tác tự soạn">
        {actions.map((action, i) => (
          <li key={i}>
            <input
              className="input"
              aria-label={`Thao tác ${String(i + 1)}`}
              disabled={readOnly}
              value={action}
              onChange={(event) => set(actions.map((a, j) => (j === i ? event.target.value : a)))}
            />
            <button
              type="button"
              className="btn btn--small"
              aria-label={`Xóa thao tác ${String(i + 1)}`}
              disabled={readOnly}
              onClick={() => set(actions.filter((_, j) => j !== i))}
            >
              ✕
            </button>
          </li>
        ))}
      </ol>
      <button
        type="button"
        className="btn btn--small"
        disabled={readOnly || actions.length >= MAX_ACTIONS}
        onClick={() => set([...actions, ""])}
      >
        + Thêm thao tác
      </button>
      {alternative}
    </>
  );
}
