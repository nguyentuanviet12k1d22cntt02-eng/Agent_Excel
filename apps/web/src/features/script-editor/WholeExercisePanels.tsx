import { useState } from "react";

import { Accordion, type AccordionItem } from "@/components/Accordion";
import { EmptyState } from "@/components/EmptyState";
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

import "./editorPanels.css";

type DocChange = (change: (doc: AuthoringDoc) => AuthoringDoc) => void;

const errorAt = (issues: AuthoringIssue[], path: string) =>
  issues.find(
    (issue) => issue.level === "error" && (issue.path === path || issue.path.startsWith(`${path}/`)),
  )?.message;

function revealedCriterion(path?: string): string[] {
  const match = path ? /\/completion\/criteria\/(\d+)(\/|$)/.exec(path) : null;
  return match?.[1] ? [match[1]] : [];
}

/** Chọn kỹ năng theo ma trận T1.3: mỗi nhóm một khối có tên nhóm ở trên, các mục xếp lưới thẳng hàng. */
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
      <legend>{label}</legend>
      {SKILL_GROUPS.map((group) => (
        <div key={group.label} className="skills-picker__group" role="group" aria-label={group.label}>
          <span className="skills-picker__group-title">{group.label}</span>
          <div className="skills-picker__grid">
            {group.skills.map(([skill, name]) => (
              <label key={skill} className="skills-picker__item">
                <input
                  type="checkbox"
                  disabled={readOnly}
                  checked={selected.includes(skill)}
                  onChange={(event) =>
                    onChange(
                      event.target.checked
                        ? [...selected, skill]
                        : selected.filter((other) => other !== skill),
                    )
                  }
                />
                <span>{name}</span>
              </label>
            ))}
          </div>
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
    <section
      id="overview-panel"
      className="editor-panel"
      data-readonly={readOnly ? "true" : undefined}
      aria-label="Tổng quan bài"
    >
      <header className="editor-panel__head">
        <h3>Tổng quan bài</h3>
        <p className="muted small">
          Học viên thấy tên và tóm tắt khi mở bài; kỹ năng giúp gia sư điều chỉnh mức trợ giúp.
        </p>
      </header>

      <div className="editor-panel__stack">
        <Field label="Tên bài" error={errorAt(issues, "/exercise/title")}>
          {(props) => (
            <input
              {...props}
              type="text"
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
            — vùng không ghi trang tính được hiểu ở trang này; từng bước thuộc nhóm trang tính ở cột bên trái.
          </span>
        </p>

        <Field
          label="Tóm tắt cho học viên"
          hint="1–3 câu: học viên cần làm gì trong bài."
          error={errorAt(issues, "/exercise/summary")}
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
      </div>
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
      className="editor-panel"
      data-readonly={readOnly ? "true" : undefined}
      aria-label={`Kỹ năng của bước ${String(stepIndex + 1)}`}
    >
      <header className="editor-panel__head">
        <h3>Kỹ năng của bước</h3>
        <p className="muted small">
          {own.length > 0
            ? "Bước dùng các kỹ năng chọn dưới đây thay cho kỹ năng của bài."
            : exerciseSkills.length > 0
              ? `Đang dùng kỹ năng của bài: ${exerciseSkills.map(skillLabel).join(", ")}. Chọn để ghi đè cho riêng bước này.`
              : "Bài chưa chọn kỹ năng. Chọn ở mục Cả bài hoặc chọn riêng cho bước này."}
        </p>
      </header>
      <SkillsPicker label="Kỹ năng riêng của bước" selected={own} readOnly={readOnly} onChange={onChange} />
    </section>
  );
}

/** Màn hình hoàn thành: lời chúc và danh sách tiêu chí dạng Accordion, mỗi tiêu chí chọn các bước theo tên. */
export function CompletionPanel({
  doc,
  readOnly,
  issues = [],
  revealTarget = null,
  onChange,
}: {
  doc: AuthoringDoc;
  readOnly: boolean;
  /** Lỗi tại `/completion/…`. */
  issues?: AuthoringIssue[];
  /** Từ nút "Đến chỗ sửa": tự mở tiêu chí hoàn thành chứa lỗi. */
  revealTarget?: { seq: number; path: string } | null;
  onChange: DocChange;
}) {
  const [openIds, setOpenIds] = useState<string[]>(() => revealedCriterion(revealTarget?.path));
  const [lastRevealSeq, setLastRevealSeq] = useState(revealTarget?.seq ?? 0);

  if (revealTarget && revealTarget.seq !== lastRevealSeq) {
    setLastRevealSeq(revealTarget.seq);
    const target = revealedCriterion(revealTarget.path);
    if (target.length > 0) setOpenIds(target);
  }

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

  function addCriterion() {
    const nextIndex = criteria.length;
    setCriteria((all) => [...all, { text: "", step_ids: [] }]);
    setOpenIds([String(nextIndex)]);
  }

  const accordionItems: AccordionItem[] = criteria.map((criterion, index) => {
    const n = String(index + 1);
    const base = `/completion/criteria/${String(index)}`;
    const textError = errorAt(issues, `${base}/text`);
    const stepsError = errorAt(issues, `${base}/step_ids`);
    const hasError = errorAt(issues, base) !== undefined;
    const missing = criterion.step_ids.filter((id) => !steps.some((step) => step.id === id));
    const set = (patch: Partial<CompletionCriterion>) =>
      setCriteria((all) => all.map((c, i) => (i === index ? { ...c, ...patch } : c)));

    return {
      id: String(index),
      title: criterion.text.trim() || `Tiêu chí ${n} (chưa nhập nội dung)`,
      summary:
        criterion.step_ids.length > 0
          ? `Gắn ${String(criterion.step_ids.length)} bước`
          : "Chưa chọn bước liên quan",
      hasError,
      badge: hasError ? <span className="editor-pill editor-pill--error">Cần sửa</span> : undefined,
      actions: !readOnly ? (
        <button
          type="button"
          className="btn btn--small btn--ghost"
          aria-label={`Xóa tiêu chí ${n}`}
          onClick={() => {
            setCriteria((all) => all.filter((_, i) => i !== index));
            setOpenIds([]);
          }}
        >
          Xóa
        </button>
      ) : undefined,
      content: (
        <div className="editor-panel__stack">
          <Field label={`Tiêu chí ${n}`} error={textError}>
            {(props) => (
              <input
                {...props}
                type="text"
                className="input"
                disabled={readOnly}
                maxLength={MAX_MESSAGE}
                value={criterion.text}
                placeholder="Ví dụ: Tổng tiền từng ngày dùng hàm SUM"
                onChange={(event) => set({ text: event.target.value })}
              />
            )}
          </Field>

          <fieldset className="completion-steps" aria-invalid={stepsError ? true : undefined}>
            <legend>Các bước của tiêu chí {n}</legend>
            <div className="skills-picker__grid">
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
                  <span>{step.name}</span>
                </label>
              ))}
              {missing.map((id) => (
                <label key={id} className="skills-picker__item editor-check-item--missing">
                  <input
                    type="checkbox"
                    disabled={readOnly}
                    checked
                    onChange={() => set({ step_ids: criterion.step_ids.filter((other) => other !== id) })}
                  />
                  <span>Bước “{id}” không còn trong bài: bỏ chọn</span>
                </label>
              ))}
            </div>
            {stepsError && (
              <p className="field__error" role="alert">
                {stepsError}
              </p>
            )}
          </fieldset>
        </div>
      ),
    };
  });

  return (
    <section
      id="completion-panel"
      className="editor-panel"
      data-readonly={readOnly ? "true" : undefined}
      aria-label="Màn hình hoàn thành"
    >
      <header className="editor-panel__head">
        <h3>Màn hình hoàn thành</h3>
        <p className="muted small">
          Hiện khi học viên xong mọi bước: lời chúc và các tiêu chí đánh dấu đạt theo từng bước.
        </p>
      </header>

      <div className="editor-panel__stack">
        <Field label="Lời chúc khi hoàn thành (tùy chọn)" error={errorAt(issues, "/completion/message")}>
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

        {criteria.length === 0 ? (
          <EmptyState
            compact
            title="Chưa có tiêu chí hoàn thành"
            description="Thêm tiêu chí để học viên thấy tổng kết những gì đã đạt sau khi hoàn thành bài."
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

        {!readOnly && (
          <div>
            <button type="button" className="btn btn--small" onClick={addCriterion}>
              + Thêm tiêu chí
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
