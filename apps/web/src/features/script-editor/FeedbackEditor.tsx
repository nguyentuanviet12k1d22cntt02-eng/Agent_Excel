import type { AuthoringIssue } from "./authoring";
import { describeCode } from "./errorCodes";
import { type CodeOption, type FeedbackItem, type Severity } from "./feedback";

/**
 * Phản hồi theo mã lỗi (GĐ3 bước 3.3): khi điều kiện của bước trượt với mã này, gia sư nói câu của giảng
 * viên thay cho câu chung. Danh sách mã chỉ gồm mã mà điều kiện của bước trả được (`feedbackCodes`).
 */
export function FeedbackEditor({
  stepIndex,
  items,
  codes,
  readOnly,
  issues = [],
  onChange,
}: {
  stepIndex: number;
  items: FeedbackItem[];
  codes: CodeOption[];
  readOnly: boolean;
  /** Lỗi của bước này; lỗi thuộc phản hồi nào lấy theo đường dẫn `/feedback/<i>`. */
  issues?: AuthoringIssue[];
  onChange: (items: FeedbackItem[]) => void;
}) {
  const used = new Set(items.map((item) => item.code));
  const free = codes.filter((option) => !used.has(option.code));
  const listIssues = issues.filter((issue) => /\/feedback$/.test(issue.path) && issue.level === "error");

  function set(index: number, patch: Partial<FeedbackItem>) {
    onChange(items.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  }

  return (
    <section
      className="node-config-panel feedback-editor"
      aria-label={`Phản hồi theo mã lỗi của bước ${String(stepIndex + 1)}`}
    >
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Phản hồi</span>
          <h3>Phản hồi theo mã lỗi</h3>
          <p className="muted small">
            Khi điều kiện kiểm chứng trượt với một mã lỗi, gia sư nói câu bạn viết thay cho câu chung. Chỉ
            chọn được mã mà điều kiện của bước này trả về.
          </p>
        </div>
      </header>

      {items.length === 0 && <p className="small muted">Chưa có phản hồi riêng: gia sư dùng câu chung.</p>}
      <ol className="feedback-editor__list">
        {items.map((item, index) => {
          const known = codes.some((option) => option.code === item.code);
          const errors = issues.filter(
            (issue) =>
              issue.level === "error" && new RegExp(`/feedback/${String(index)}(/|$)`).test(issue.path),
          );
          const options = codes.filter((option) => option.code === item.code || !used.has(option.code));
          const n = String(index + 1);
          return (
            <li
              key={index}
              className="feedback-editor__item"
              data-invalid={errors.length > 0 || !known || undefined}
            >
              <div className="feedback-editor__row">
                <select
                  className="input"
                  aria-label={`Mã lỗi của phản hồi ${n}`}
                  disabled={readOnly}
                  value={item.code}
                  onChange={(event) => set(index, { code: event.target.value })}
                >
                  {!known && (
                    <option value={item.code}>{item.code} — không điều kiện nào của bước trả mã này</option>
                  )}
                  {options.map((option) => (
                    <option key={option.code} value={option.code}>
                      {option.code} — {option.description}
                      {option.global ? " (điều kiện chung)" : ""}
                    </option>
                  ))}
                </select>
                <select
                  className="input"
                  aria-label={`Mức độ của phản hồi ${n}`}
                  disabled={readOnly}
                  value={item.severity ?? "error"}
                  onChange={(event) => set(index, { severity: event.target.value as Severity })}
                >
                  <option value="error">Lỗi: chưa đạt</option>
                  <option value="info">Nhắc nhẹ: vẫn chấp nhận</option>
                </select>
                <button
                  type="button"
                  className="btn btn--small"
                  aria-label={`Xóa phản hồi ${n}`}
                  disabled={readOnly}
                  onClick={() => onChange(items.filter((_, i) => i !== index))}
                >
                  ✕
                </button>
              </div>
              <textarea
                className="input textarea"
                rows={2}
                aria-label={`Lời phản hồi ${n}`}
                disabled={readOnly}
                value={item.message}
                placeholder={`Ví dụ cho “${describeCode(item.code)}”: nhắc học viên chỗ sai, không nêu đáp án.`}
                onChange={(event) => set(index, { message: event.target.value })}
              />
              {!known && (
                <p className="field__error" role="alert">
                  Không điều kiện nào của bước trả mã {item.code}: chọn mã khác hoặc xóa phản hồi này.
                </p>
              )}
              {errors.map((issue) => (
                <p key={`${issue.path}:${issue.message}`} className="field__error" role="alert">
                  {issue.message}
                </p>
              ))}
            </li>
          );
        })}
      </ol>
      {listIssues.map((issue) => (
        <p key={issue.message} className="field__error" role="alert">
          {issue.message}
        </p>
      ))}
      <div>
        <button
          type="button"
          className="btn btn--small"
          disabled={readOnly || free.length === 0}
          title={free.length === 0 ? "Mọi mã lỗi của bước đã có phản hồi." : undefined}
          onClick={() => {
            const first = free[0];
            if (first) onChange([...items, { code: first.code, message: "" }]);
          }}
        >
          + Thêm phản hồi
        </button>
      </div>
    </section>
  );
}
