import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";

import { useSubmissionCheck } from "./publishingApi";
import type { StepRef } from "./SubmitDialog";
import { describeItem, evidence, type SubmissionItem } from "./submission";

const TIME = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });

/**
 * Bằng chứng gửi duyệt cho người duyệt (GĐ8 bước 8.4), cùng màn hình với sơ đồ (nhãn “Trên Excel” trên thẻ
 * khối), các lần chạy thử và nút Duyệt/Từ chối: tầng 1–2, số điều kiện đạt trên file đề và đáp án, điều kiện
 * chỉ chấm được trên Excel đã đạt khi chạy thử, các ghi chú miễn trừ kèm vị trí, nhận xét tầng 3.
 */
export function SubmissionEvidence({
  versionId,
  steps,
  onOpenStep,
}: {
  versionId: string;
  steps: readonly StepRef[];
  onOpenStep?: (stepId: string) => void;
}) {
  const check = useSubmissionCheck(versionId);
  const data = check.data;
  const facts = data ? evidence(data) : null;
  const submittedAt = data?.submission?.submitted_at;

  function openButton(item: SubmissionItem) {
    const stepId = item.step_id;
    if (!stepId || !onOpenStep) return null;
    return (
      <button type="button" className="btn btn--small" onClick={() => onOpenStep(stepId)}>
        Mở bước
      </button>
    );
  }

  return (
    <section className="node-config-panel submission-evidence" aria-label="Bằng chứng gửi duyệt">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Duyệt</span>
          <h3>Bằng chứng gửi duyệt</h3>
          {submittedAt && <p className="muted small">Gửi duyệt lúc {TIME.format(new Date(submittedAt))}.</p>}
        </div>
      </header>
      {check.isLoading && <p className="small muted">Đang kiểm lại trên file đề, đáp án…</p>}
      <ErrorAlert error={check.error} />
      {data && facts && (
        <>
          {!data.ready && (
            <Alert kind="warning">
              Kiểm lại lúc này thấy bản chưa đủ điều kiện gửi duyệt (file đề hoặc đáp án đã đổi?). Xem các mục
              bên dưới.
            </Alert>
          )}
          <ul className="submission-evidence__facts">
            <li>
              {data.schema_ok && data.blocking.length === 0
                ? "✓ Qua kiểm lược đồ và tham chiếu chéo."
                : `✕ Còn ${String(data.blocking.length)} lỗi lược đồ hoặc tham chiếu.`}
            </li>
            <li>
              {facts.passedOnFiles}/{facts.total} điều kiện đạt trên file đề và đáp án.
            </li>
            <li>
              {facts.excelOnly.length === 0
                ? "Không có điều kiện chỉ chấm được trên Excel."
                : `${String(facts.excelOnly.filter((item) => item.excel === "passed").length)}/${String(facts.excelOnly.length)} điều kiện chỉ chấm được trên Excel đã đạt khi chạy thử.`}{" "}
              {data.preview_runs} lần chạy thử bản này.
            </li>
          </ul>
          {data.items.some(
            (item) => item.requirement === "needs_waiver" || item.requirement === "needs_preview",
          ) && (
            <ul className="submission-evidence__items" aria-label="Chỗ còn chặn">
              {data.items
                .filter((item) => item.requirement === "needs_waiver" || item.requirement === "needs_preview")
                .map((item) => (
                  <li key={item.key}>
                    <span>
                      ✕ {describeItem(item, steps)}:{" "}
                      {item.requirement === "needs_preview"
                        ? "chưa đạt khi chạy thử trên Excel"
                        : item.message}
                    </span>
                    {openButton(item)}
                  </li>
                ))}
            </ul>
          )}
          <h4>Ghi chú miễn trừ ({facts.waived.length})</h4>
          {facts.waived.length === 0 ? (
            <p className="small muted">Không có: mọi điều kiện kiểm được đều đạt.</p>
          ) : (
            <ul className="submission-evidence__items" aria-label="Ghi chú miễn trừ">
              {facts.waived.map((item) => (
                <li key={item.key}>
                  <div>
                    <strong>{describeItem(item, steps)}</strong>
                    <p className="small muted">{item.message}</p>
                    <blockquote>{item.waiver}</blockquote>
                  </div>
                  {openButton(item)}
                </li>
              ))}
            </ul>
          )}
          {data.warnings.length > 0 && (
            <>
              <h4>Nhận xét khi kiểm trên file ({data.warnings.length})</h4>
              <ul className="small">
                {data.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </>
          )}
        </>
      )}
    </section>
  );
}
