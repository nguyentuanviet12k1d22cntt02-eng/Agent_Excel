import { Field } from "@/components/Field";

import type { AuthoringIssue } from "./authoring";
import { type CodeOption, IDLE_LIMITS, SIGNAL_DEFAULTS, type StepSignals } from "./feedback";

const LEVEL_LABELS: Record<number, string> = {
  1: "Cấp 1 · Định hướng",
  2: "Cấp 2 · Công cụ",
  3: "Cấp 3 · Chỉ vị trí",
  4: "Cấp 4 · Hướng dẫn chi tiết",
};

/**
 * Tín hiệu của bước (GĐ3 bước 3.4, luat-goi-y.md): dừng bao lâu thì gia sư tự gợi ý, tự đưa tới cấp nào, mã
 * lỗi nào phải báo ngay. Bỏ trống là dùng mặc định của luật gợi ý.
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
      className="node-config-panel feedback-editor"
      aria-label={`Tín hiệu của bước ${String(stepIndex + 1)}`}
    >
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Tín hiệu</span>
          <h3>Khi nào gia sư tự lên tiếng</h3>
          <p className="muted small">
            Học viên dừng quá lâu thì gia sư tự đưa gợi ý cấp kế tiếp, tối đa tới cấp đã chọn; cấp cao hơn chỉ
            hiện khi học viên bấm trợ giúp. Bỏ trống để dùng mặc định.
          </p>
        </div>
      </header>
      <div className="node-config__grid">
        <Field
          label="Dừng bao lâu thì gợi ý (giây)"
          hint={`Mặc định ${String(SIGNAL_DEFAULTS.idle_seconds)} giây; sau mỗi gợi ý, dừng thêm 45 giây thì lên cấp tiếp.`}
          error={idleError ?? errorsAt("idle_seconds")[0]}
        >
          {(props) => (
            <input
              {...props}
              className="input"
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
              className="input"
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
      </div>
      <fieldset className="hints-editor__marks">
        <legend className="small">Mã lỗi cần báo ngay, không chờ (ví dụ gõ đè lên công thức)</legend>
        {[...codes.map((option) => option.code), ...stale].map((code) => {
          const option = codes.find((o) => o.code === code);
          return (
            <label key={code} className="hints-editor__mark" data-invalid={!option || undefined}>
              <input
                type="checkbox"
                disabled={readOnly}
                checked={immediate.includes(code)}
                onChange={(event) => toggle(code, event.target.checked)}
              />
              {code} — {option ? option.description : "không điều kiện nào của bước trả mã này"}
            </label>
          );
        })}
      </fieldset>
      {errorsAt("immediate_codes").map((message) => (
        <p key={message} className="field__error" role="alert">
          {message}
        </p>
      ))}
    </section>
  );
}
