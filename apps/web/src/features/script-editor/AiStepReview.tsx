import { useId, useState } from "react";

import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";

import {
  MAX_REWRITE_REQUEST_LEN,
  rewriteDiffRows,
  type StepReviewInfo,
  type StepRewriteState,
} from "./aiReview";
import type { AuthoringStep } from "./authoring";
import { ChevronDownIcon } from "./components/EditorIcons";

const QUICK_PROMPTS = ["Ngắn hơn", "Dễ hiểu hơn", "Rõ từng việc phải làm"] as const;
const MAX_COLLAPSED_SOURCE_LINES = 3;
const MAX_COLLAPSED_SOURCE_CHARS = 240;

function CheckMarkIcon() {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

export interface AiStepReviewProps {
  step: AuthoringStep;
  review: StepReviewInfo;
  aiAvailable: boolean;
  readOnly: boolean;
  savingSeen: boolean;
  seenError: unknown;
  rewrite: StepRewriteState;
  onToggleSeen: (seen: boolean) => void;
  onOpenRewrite: () => void;
  onChangeRewriteText: (text: string) => void;
  onSubmitRewrite: () => void;
  onCancelRewrite: () => void;
  onApplyRewrite: () => void;
  onKeepOld: () => void;
  onRetryRewrite: () => void;
}

/**
 * Khung "AI soạn bước này" (GĐ5) đặt giữa tiêu đề bước và các thẻ chỉnh sửa:
 * hiện câu đề gốc, lý do cần xem, nút đánh dấu đã xem và khung nhờ AI viết lại ngay tại chỗ.
 */
export function AiStepReview({
  step,
  review,
  aiAvailable,
  readOnly,
  savingSeen,
  seenError,
  rewrite,
  onToggleSeen,
  onOpenRewrite,
  onChangeRewriteText,
  onSubmitRewrite,
  onCancelRewrite,
  onApplyRewrite,
  onKeepOld,
  onRetryRewrite,
}: AiStepReviewProps) {
  const inputId = useId();
  // Bước "checked" và "seen" mặc định thu còn một dòng cho gọn; bước "review" mở sẵn để đọc ngay
  const [expanded, setExpanded] = useState(review.state === "review");
  const [sourcesExpanded, setSourcesExpanded] = useState(false);

  const rewriteActive =
    rewrite.open ||
    rewrite.pending ||
    rewrite.result !== null ||
    Boolean(rewrite.error) ||
    rewrite.notice !== null;
  const isExpanded = expanded || rewriteActive || (review.state === "review" && Boolean(seenError));

  const sources = review.suggestion.sources ?? [];
  const doubts = review.suggestion.doubts ?? [];
  const totalSourceChars = sources.reduce((sum, item) => sum + item.text.length, 0);
  const longSources =
    sources.length > MAX_COLLAPSED_SOURCE_LINES || totalSourceChars > MAX_COLLAPSED_SOURCE_CHARS;
  const shownSources =
    longSources && !sourcesExpanded ? sources.slice(0, MAX_COLLAPSED_SOURCE_LINES) : sources;

  const diffRows = rewrite.result ? rewriteDiffRows(step, rewrite.result.step) : [];

  function appendQuickPrompt(phrase: string) {
    const trimmed = rewrite.requestText.trim();
    if (!trimmed) {
      onChangeRewriteText(phrase);
      return;
    }
    if (trimmed.toLowerCase().includes(phrase.toLowerCase())) return;
    onChangeRewriteText(`${trimmed}; ${phrase}`.slice(0, MAX_REWRITE_REQUEST_LEN));
  }

  function handleToggleSeen(seen: boolean) {
    if (seen) setExpanded(false);
    else setExpanded(true);
    onToggleSeen(seen);
  }

  const collapsedSummary =
    review.state === "checked"
      ? "Phần mềm đã kiểm: lời giải đạt, làm sai bị bắt."
      : review.state === "seen"
        ? "Bạn đã xem bước này."
        : "AI soạn bước này";

  return (
    <section className={`ai-review ai-review--${review.state}`} aria-label="AI soạn bước này">
      <div className="ai-review__bar">
        <button
          type="button"
          className="ai-review__toggle"
          aria-expanded={isExpanded}
          onClick={() => setExpanded((prev) => !prev)}
        >
          <span className="ai-review__chevron">
            <ChevronDownIcon size={14} />
          </span>
          {review.state === "review" ? (
            <span className="ai-review__state-badge ai-review__state-badge--review">
              <span className="studio-step__ai-dot" aria-hidden="true" />
              Cần xem
            </span>
          ) : (
            <span className="ai-review__state-badge ai-review__state-badge--ok">
              <CheckMarkIcon />
              {review.state === "checked" ? "Đã kiểm" : "Đã xem"}
            </span>
          )}
          <span>{isExpanded ? "AI soạn bước này" : collapsedSummary}</span>
        </button>

        {!isExpanded && (
          <div className="ai-review__bar-actions">
            {review.state === "seen" && (
              <button
                type="button"
                className="btn btn--ghost btn--small"
                disabled={readOnly || savingSeen}
                onClick={() => handleToggleSeen(false)}
              >
                Bỏ đánh dấu
              </button>
            )}
            {aiAvailable && (
              <button
                type="button"
                className="btn btn--ghost btn--small"
                disabled={readOnly}
                onClick={() => {
                  setExpanded(true);
                  onOpenRewrite();
                }}
              >
                Nhờ AI viết lại
              </button>
            )}
          </div>
        )}
      </div>

      {!isExpanded && Boolean(seenError) && (
        <div className="ai-review__body">
          <ErrorAlert error={seenError} />
        </div>
      )}

      {isExpanded && (
        <div className="ai-review__body">
          <div className="ai-review__row">
            <span className="ai-review__label">Câu đề</span>
            <div className="ai-review__value">
              {sources.length === 0 ? (
                <span className="muted">Không tìm thấy câu đề nào cho bước này.</span>
              ) : (
                <>
                  <ul
                    className={
                      longSources && !sourcesExpanded
                        ? "ai-review__sources ai-review__sources--clamped"
                        : "ai-review__sources"
                    }
                  >
                    {shownSources.map((line) => (
                      <li key={line.id}>{line.text}</li>
                    ))}
                  </ul>
                  {longSources && (
                    <button
                      type="button"
                      className="btn btn--ghost btn--small ai-review__sources-toggle"
                      onClick={() => setSourcesExpanded((prev) => !prev)}
                    >
                      {sourcesExpanded ? "Thu gọn" : "Xem hết"}
                    </button>
                  )}
                </>
              )}
            </div>
          </div>

          {review.state === "review" && doubts.length > 0 && (
            <div className="ai-review__row">
              <span className="ai-review__label">Cần xem</span>
              <div className="ai-review__value">
                <ul className="ai-review__doubts">
                  {doubts.map((doubt, index) => (
                    <li key={index}>{doubt}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {review.state === "checked" && (
            <p className="ai-review__status-line">Phần mềm đã kiểm: lời giải đạt, làm sai bị bắt.</p>
          )}

          {review.state === "seen" && <p className="ai-review__status-line">Bạn đã xem bước này.</p>}

          <ErrorAlert error={seenError} />

          <div className="ai-review__actions">
            {review.state === "review" && (
              <button
                type="button"
                // Đang nhờ AI viết lại thì nút chính là "Gửi" hoặc "Dùng lời mới", tránh hai nút nổi cạnh nhau
                className={rewriteActive ? "btn btn--small" : "btn btn--primary btn--small"}
                disabled={readOnly || savingSeen}
                onClick={() => handleToggleSeen(true)}
              >
                Đã xem, bước này ổn
              </button>
            )}
            {review.state === "seen" && (
              <button
                type="button"
                className="btn btn--small"
                disabled={readOnly || savingSeen}
                onClick={() => handleToggleSeen(false)}
              >
                Bỏ đánh dấu
              </button>
            )}
            {aiAvailable && !rewriteActive && (
              <button type="button" className="btn btn--small" disabled={readOnly} onClick={onOpenRewrite}>
                Nhờ AI viết lại
              </button>
            )}
          </div>

          {aiAvailable && rewriteActive && (
            <div className="ai-rewrite">
              {rewrite.notice && <Alert kind="info">{rewrite.notice}</Alert>}

              {rewrite.result === null ? (
                <>
                  <div>
                    <label htmlFor={inputId} className="ai-rewrite__label">
                      Bạn muốn sửa gì? (không bắt buộc)
                    </label>
                    <textarea
                      id={inputId}
                      className="ai-rewrite__input"
                      maxLength={MAX_REWRITE_REQUEST_LEN}
                      placeholder="Viết ngắn hơn, nói rõ lấy số từ bảng nào"
                      value={rewrite.requestText}
                      disabled={rewrite.pending || readOnly}
                      onChange={(event) => onChangeRewriteText(event.target.value)}
                    />
                  </div>

                  <div className="ai-rewrite__meta">
                    <div className="ai-rewrite__chips">
                      {QUICK_PROMPTS.map((phrase) => (
                        <button
                          key={phrase}
                          type="button"
                          className="ai-rewrite__chip"
                          disabled={rewrite.pending || readOnly}
                          onClick={() => appendQuickPrompt(phrase)}
                        >
                          {phrase}
                        </button>
                      ))}
                    </div>
                    <span className="muted small">
                      {rewrite.requestText.length}/{MAX_REWRITE_REQUEST_LEN}
                    </span>
                  </div>

                  <ErrorAlert error={rewrite.error} title="AI chưa viết lại được" />

                  <div className="ai-review__actions">
                    <button
                      type="button"
                      className="btn btn--primary btn--small"
                      disabled={rewrite.pending || readOnly}
                      aria-busy={rewrite.pending || undefined}
                      onClick={onSubmitRewrite}
                    >
                      {rewrite.pending ? "Đang nhờ AI viết lại…" : "Gửi AI viết lại"}
                    </button>
                    {rewrite.pending ? (
                      <button type="button" className="btn btn--small" onClick={onCancelRewrite}>
                        Hủy chờ
                      </button>
                    ) : (
                      <button type="button" className="btn btn--ghost btn--small" onClick={onKeepOld}>
                        Đóng
                      </button>
                    )}
                  </div>
                </>
              ) : (
                <>
                  {diffRows.length > 0 ? (
                    <table className="ai-rewrite__table" aria-label="So sánh lời cũ và lời mới">
                      <thead>
                        <tr>
                          <th scope="col">Phần</th>
                          <th scope="col">Cũ</th>
                          <th scope="col">Mới</th>
                        </tr>
                      </thead>
                      <tbody>
                        {diffRows.map((row) => (
                          <tr key={row.label}>
                            <td className="ai-rewrite__col-part">{row.label}</td>
                            <td data-label="Cũ">{row.before || "—"}</td>
                            <td className="ai-rewrite__col-new" data-label="Mới">
                              {row.after || "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <p className="muted small">Lời AI viết lại giống lời hiện tại.</p>
                  )}

                  {rewrite.result.issues.length > 0 && (
                    <div className="ai-rewrite__issues">
                      <strong>Còn chỗ cần xem</strong>
                      <ul>
                        {rewrite.result.issues.map((issue, index) => (
                          <li key={index}>{issue}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <div className="ai-review__actions">
                    <button
                      type="button"
                      className="btn btn--primary btn--small"
                      disabled={readOnly}
                      onClick={onApplyRewrite}
                    >
                      Dùng lời mới
                    </button>
                    <button type="button" className="btn btn--small" onClick={onKeepOld}>
                      Giữ lời cũ
                    </button>
                    <button
                      type="button"
                      className="btn btn--ghost btn--small"
                      disabled={readOnly}
                      onClick={onRetryRewrite}
                    >
                      Viết lại lần nữa
                    </button>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
