import { Field } from "@/components/Field";
import { HelpTip } from "@/components/HelpTip";

import type { AuthoringIssue } from "./authoring";
import { type CodeOption, IDLE_LIMITS, SIGNAL_DEFAULTS, type StepSignals } from "./feedback";

import "./editorPanels.css";

const LEVEL_LABELS: Record<number, string> = {
  1: "Cấp 1 · Định hướng",
  2: "Cấp 2 · Công cụ",
  3: "Cấp 3 · Chỉ vị trí",
  4: "Cấp 4 · Hướng dẫn chi tiết",
};

/**
 * Tín hiệu của bước (GĐ4): dừng bao lâu thì gia sư tự gợi ý, tự đưa tới cấp nào,
 * tình huống nào cần báo ngay (hiển thị câu tiếng Việt trước, mã nhỏ xám phía sau).
 */
export function SignalsEditor({
  stepIndex,
  signals,
  codes,
  readOnly,
  issues = [],
  onChange,
}: {
  stepIndex: number;
  signals: StepSignals;
  codes: CodeOption[];
  readOnly: boolean;
  issues?: AuthoringIssue[];
  onChange: (signals: StepSignals) => void;
}) {
  const idle = signals.idle_seconds;
  const idleError =
    idle !== undefined && (!Number.isInteger(idle) || idle < IDLE_LIMITS.min || idle > IDLE_LIMITS.max)
      ? `Nhập số giây nguyên từ ${String(IDLE_LIMITS.min)} đến ${String(IDLE_LIMITS.max)}.`
      : undefined;
  const immediate = signals.immediate_codes ?? [];
  const offered = new Set(codes.map((option) => option.code));
  const stale = immediate.filter((code) => !offered.has(code));
  const errorsAt = (field: string) =>
    issues
      .filter((issue) => issue.level === "error" && issue.path.includes(`/signals/${field}`))
      .map((issue) => issue.message);

  function toggle(code: string, on: boolean) {
    const next = on ? [...immediate, code] : immediate.filter((c) => c !== code);
    onChange({ ...signals, immediate_codes: next });
  }

  return (
    <section
      className="editor-panel"
      data-readonly={readOnly ? "true" : undefined}
      aria-label={`Khi nào gia sư tự lên tiếng ở bước ${String(stepIndex + 1)}`}
    >
      <header className="editor-panel__head">
        <h3>Khi nào gia sư tự lên tiếng</h3>
        <p className="muted small">
          Học viên dừng quá lâu thì gia sư tự gợi ý tới cấp tối đa đã chọn; bỏ trống để dùng mặc định.
        </p>
      </header>

      <div className="editor-panel__stack">
        <Field
          label="Dừng bao lâu thì gợi ý (giây)"
          help={
            <HelpTip label="Giải thích thời gian tự gợi ý">
              Sau mỗi lần gợi ý, nếu học viên tiếp tục dừng thêm 45 giây thì gia sư tự chuyển lên cấp gợi ý
              tiếp theo (trong phạm vi cấp tối đa).
            </HelpTip>
          }
          hint={`Mặc định ${String(SIGNAL_DEFAULTS.idle_seconds)} giây (từ ${String(IDLE_LIMITS.min)} đến ${String(IDLE_LIMITS.max)} giây).`}
          error={idleError ?? errorsAt("idle_seconds")[0]}
        >
          {(props) => (
            <input
              {...props}
              className="input node-form__input--num"
              type="number"
              min={IDLE_LIMITS.min}
              max={IDLE_LIMITS.max}
              step={5}
              disabled={readOnly}
              placeholder={String(SIGNAL_DEFAULTS.idle_seconds)}
              value={idle ?? ""}
              onChange={(event) =>
                onChange({
                  ...signals,
                  idle_seconds: event.target.value === "" ? undefined : Number(event.target.value),
                })
              }
            />
          )}
        </Field>

        <Field label="Cấp gợi ý cao nhất gia sư tự đưa" error={errorsAt("max_auto_level")[0]}>
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              disabled={readOnly}
              value={signals.max_auto_level ?? ""}
              onChange={(event) =>
                onChange({
                  ...signals,
                  max_auto_level: event.target.value === "" ? undefined : Number(event.target.value),
                })
              }
            >
              <option value="">Mặc định ({LEVEL_LABELS[SIGNAL_DEFAULTS.max_auto_level]})</option>
              {[1, 2, 3, 4].map((level) => (
                <option key={level} value={level}>
                  {LEVEL_LABELS[level]}
                </option>
              ))}
            </select>
          )}
        </Field>

        <fieldset className="editor-check-list">
          <legend>Tình huống cần báo ngay, không chờ</legend>
          {[...codes.map((option) => option.code), ...stale].map((code) => {
            const option = codes.find((o) => o.code === code);
            return (
              <label key={code} className="editor-check-item" data-invalid={!option || undefined}>
                <input
                  type="checkbox"
                  disabled={readOnly}
                  checked={immediate.includes(code)}
                  onChange={(event) => toggle(code, event.target.checked)}
                />
                <span>
                  {option ? option.description : "Không điều kiện nào của bước trả tình huống này"}{" "}
                  <span className="editor-code-muted">
                    <code>{code}</code>
                  </span>
                </span>
              </label>
            );
          })}
        </fieldset>

        {errorsAt("immediate_codes").map((message) => (
          <p key={message} className="field__error" role="alert">
            {message}
          </p>
        ))}
      </div>
    </section>
  );
}
