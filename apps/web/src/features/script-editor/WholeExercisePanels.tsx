import { Field } from "@/components/Field";

import { type AuthoringDoc, type AuthoringIssue, type AuthoringStep, flatSteps } from "./authoring";
import {
  type CompletionCriterion,
  docCompletion,
  MAX_MESSAGE,
  MAX_NOTES,
  MAX_SUMMARY,
  MAX_TITLE,
  metaNotes,
  SKILL_GROUPS,
  skillLabel,
  withCompletion,
  withExercise,
  withMetaNotes,
} from "./wholeExercise";

type DocChange = (change: (doc: AuthoringDoc) => AuthoringDoc) => void;

const errorAt = (issues: AuthoringIssue[], path: string) =>
  issues.find(
    (issue) => issue.level === "error" && (issue.path === path || issue.path.startsWith(`${path}/`)),
  )?.message;

/** Chọn kỹ năng theo ma trận T1.3, chia nhóm (GĐ7 bước 7.3). */
export function SkillsPicker({
  label,
  selected,
  readOnly,
  onChange,
}: {
  label: string;
  selected: string[];
  readOnly: boolean;
  onChange: (skills: string[]) => void;
}) {
  return (
    <fieldset className="skills-picker">
      <legend className="small">{label}</legend>
      {SKILL_GROUPS.map((group) => (
        <div key={group.label} className="skills-picker__group" role="group" aria-label={group.label}>
          <span className="small muted">{group.label}</span>
          {group.skills.map(([skill, name]) => (
            <label key={skill} className="skills-picker__item">
              <input
                type="checkbox"
                disabled={readOnly}
                checked={selected.includes(skill)}
                onChange={(event) =>
                  onChange(
                    event.target.checked ? [...selected, skill] : selected.filter((other) => other !== skill),
                  )
                }
              />
              {name}
            </label>
          ))}
        </div>
      ))}
    </fieldset>
  );
}

/** Tổng quan bài: tên, tóm tắt cho học viên, kỹ năng, ghi chú cho người duyệt (`meta.notes`). */
export function ExerciseOverviewPanel({
  doc,
  readOnly,
  issues = [],
  onChange,
}: {
  doc: AuthoringDoc;
  readOnly: boolean;
  /** Lỗi tại `/exercise/…` và `/meta/…`. */
  issues?: AuthoringIssue[];
  onChange: DocChange;
}) {
  const { exercise } = doc;
  return (
    <section id="overview-panel" className="node-config-panel whole-exercise" aria-label="Tổng quan bài">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Toàn bài</span>
          <h3>Tổng quan bài</h3>
          <p className="muted small">
            Học viên thấy tên và tóm tắt khi mở bài. Kỹ năng dùng cho luật giảm dần trợ giúp: học viên đã thạo
            kỹ năng thì gia sư gợi ý ít hơn.
          </p>
        </div>
      </header>
      <Field label="Tên bài" error={errorAt(issues, "/exercise/title")}>
        {(props) => (
          <input
            {...props}
            className="input"
            disabled={readOnly}
            maxLength={MAX_TITLE}
            value={exercise.title ?? ""}
            onChange={(event) => {
              const title = event.target.value;
              onChange((current) => withExercise(current, { title }));
            }}
          />
        )}
      </Field>
      <p className="small" data-testid="exercise-sheet">
        Trang tính mặc định của bài: <strong>{exercise.sheet || "chưa có"}</strong>
        <span className="muted">
          {" "}
          — vùng không ghi trang tính được hiểu ở trang này. Trang tính của từng bước theo nhóm trang tính
          trên sơ đồ.
        </span>
      </p>
      <Field
        label="Tóm tắt cho học viên"
        hint="1–3 câu: học viên cần làm gì trong bài."
        error={errorAt(issues, "/exercise/summary")}
        full
      >
        {(props) => (
          <textarea
            {...props}
            className="input textarea"
            rows={2}
            disabled={readOnly}
            maxLength={MAX_SUMMARY}
            value={exercise.summary ?? ""}
            placeholder="Ví dụ: Tính Tổng tiền từng ngày và dòng TỔNG CỘNG bằng hàm SUM."
            onChange={(event) => {
              const summary = event.target.value;
              onChange((current) => withExercise(current, { summary }));
            }}
          />
        )}
      </Field>
      <SkillsPicker
        label="Kỹ năng của bài"
        selected={exercise.skills ?? []}
        readOnly={readOnly}
        onChange={(skills) => onChange((current) => withExercise(current, { skills }))}
      />
      <Field
        label="Ghi chú cho người duyệt (tùy chọn)"
        hint="Không hiện cho học viên."
        error={errorAt(issues, "/meta")}
        full
      >
        {(props) => (
          <textarea
            {...props}
            className="input textarea"
            rows={2}
            disabled={readOnly}
            maxLength={MAX_NOTES}
            value={metaNotes(doc)}
            onChange={(event) => {
              const notes = event.target.value;
              onChange((current) => withMetaNotes(current, notes));
            }}
          />
        )}
      </Field>
    </section>
  );
}

/** Kỹ năng riêng của bước (ghi đè kỹ năng của bài); để trống là dùng kỹ năng của bài. */
export function StepSkillsEditor({
  step,
  stepIndex,
  exerciseSkills,
  readOnly,
  onChange,
}: {
  step: AuthoringStep;
  stepIndex: number;
  exerciseSkills: string[];
  readOnly: boolean;
  onChange: (skills: string[]) => void;
}) {
  const own = step.skills ?? [];
  return (
    <section
      className="node-config-panel whole-exercise"
      aria-label={`Kỹ năng của bước ${String(stepIndex + 1)}`}
    >
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Kỹ năng</span>
          <h3>Kỹ năng của bước</h3>
          <p className="muted small">
            {own.length > 0
              ? "Bước dùng các kỹ năng chọn dưới đây thay cho kỹ năng của bài."
              : exerciseSkills.length > 0
                ? `Đang dùng kỹ năng của bài: ${exerciseSkills.map(skillLabel).join(", ")}. Chọn để ghi đè cho riêng bước này.`
                : "Bài chưa chọn kỹ năng. Chọn ở phần Tổng quan bài hoặc chọn riêng cho bước này."}
          </p>
        </div>
      </header>
      <SkillsPicker label="Kỹ năng riêng của bước" selected={own} readOnly={readOnly} onChange={onChange} />
    </section>
  );
}

/** Màn hình hoàn thành: lời chúc và tiêu chí của giảng viên, mỗi tiêu chí chọn các bước theo tên. */
export function CompletionPanel({
  doc,
  readOnly,
  issues = [],
  onChange,
}: {
  doc: AuthoringDoc;
  readOnly: boolean;
  /** Lỗi tại `/completion/…`. */
  issues?: AuthoringIssue[];
  onChange: DocChange;
}) {
  const completion = docCompletion(doc);
  const criteria = completion.criteria ?? [];
  const steps = flatSteps(doc).map(({ step }, index) => ({
    id: step.id,
    name: `${String(index + 1)}. ${step.title?.trim() || "Bước chưa có tên"}`,
  }));

  function setCriteria(change: (criteria: CompletionCriterion[]) => CompletionCriterion[]) {
    onChange((current) => {
      const now = docCompletion(current);
      return withCompletion(current, { ...now, criteria: change(now.criteria ?? []) });
    });
  }

  return (
    <section
      id="completion-panel"
      className="node-config-panel whole-exercise"
      aria-label="Màn hình hoàn thành"
    >
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Toàn bài</span>
          <h3>Màn hình hoàn thành</h3>
          <p className="muted small">
            Hiện khi học viên xong mọi bước: lời chúc và các tiêu chí của bạn, mỗi tiêu chí đánh dấu đạt khi
            các bước được chọn đã đạt.
          </p>
        </div>
      </header>
      <Field label="Lời chúc khi hoàn thành (tùy chọn)" error={errorAt(issues, "/completion/message")} full>
        {(props) => (
          <textarea
            {...props}
            className="input textarea"
            rows={2}
            disabled={readOnly}
            maxLength={MAX_MESSAGE}
            value={completion.message ?? ""}
            placeholder="Ví dụ: Chúc mừng bạn đã tính xong bảng chi tiêu bằng hàm SUM!"
            onChange={(event) => {
              const message = event.target.value;
              onChange((current) => withCompletion(current, { ...docCompletion(current), message }));
            }}
          />
        )}
      </Field>
      {criteria.length === 0 && <p className="small muted">Chưa có tiêu chí hoàn thành.</p>}
      <ol className="whole-exercise__criteria" aria-label="Tiêu chí hoàn thành">
        {criteria.map((criterion, index) => {
          const n = String(index + 1);
          const base = `/completion/criteria/${String(index)}`;
          const stepsError = errorAt(issues, `${base}/step_ids`);
          const missing = criterion.step_ids.filter((id) => !steps.some((step) => step.id === id));
          const set = (patch: Partial<CompletionCriterion>) =>
            setCriteria((all) => all.map((c, i) => (i === index ? { ...c, ...patch } : c)));
          return (
            <li
              key={index}
              className="whole-exercise__criterion"
              data-invalid={errorAt(issues, base) !== undefined || undefined}
            >
              <div className="whole-exercise__row">
                <Field label={`Tiêu chí ${n}`} error={errorAt(issues, `${base}/text`)}>
                  {(props) => (
                    <input
                      {...props}
                      className="input"
                      disabled={readOnly}
                      maxLength={MAX_MESSAGE}
                      value={criterion.text}
                      placeholder="Ví dụ: Tổng tiền từng ngày dùng hàm SUM"
                      onChange={(event) => set({ text: event.target.value })}
                    />
                  )}
                </Field>
                <button
                  type="button"
                  className="btn btn--small btn--danger"
                  aria-label={`Xóa tiêu chí ${n}`}
                  disabled={readOnly}
                  onClick={() => setCriteria((all) => all.filter((_, i) => i !== index))}
                >
                  Xóa
                </button>
              </div>
              <fieldset className="whole-exercise__steps" aria-invalid={stepsError ? true : undefined}>
                <legend className="small">Các bước của tiêu chí {n}</legend>
                {steps.map((step) => (
                  <label key={step.id} className="skills-picker__item">
                    <input
                      type="checkbox"
                      disabled={readOnly}
                      checked={criterion.step_ids.includes(step.id)}
                      onChange={(event) => {
                        const chosen = new Set(criterion.step_ids);
                        if (event.target.checked) chosen.add(step.id);
                        else chosen.delete(step.id);
                        // Giữ thứ tự bước của bài; mã bước không còn trong bài nằm cuối tới khi bỏ chọn
                        set({
                          step_ids: [...steps.map(({ id }) => id), ...missing].filter((id) => chosen.has(id)),
                        });
                      }}
                    />
                    {step.name}
                  </label>
                ))}
                {missing.map((id) => (
                  <label key={id} className="skills-picker__item reference-picker__item--missing">
                    <input
                      type="checkbox"
                      disabled={readOnly}
                      checked
                      onChange={() => set({ step_ids: criterion.step_ids.filter((other) => other !== id) })}
                    />
                    Bước “{id}” không còn trong bài: bỏ chọn
                  </label>
                ))}
                {stepsError && (
                  <p className="field__error" role="alert">
                    {stepsError}
                  </p>
                )}
              </fieldset>
            </li>
          );
        })}
      </ol>
      <div>
        <button
          type="button"
          className="btn btn--small"
          disabled={readOnly}
          onClick={() => setCriteria((all) => [...all, { text: "", step_ids: [] }])}
        >
          + Thêm tiêu chí
        </button>
      </div>
    </section>
  );
}
