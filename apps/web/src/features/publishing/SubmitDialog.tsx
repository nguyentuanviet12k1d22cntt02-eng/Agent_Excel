import { useState } from "react";

import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Field } from "@/components/Field";
import { Modal } from "@/components/Modal";

import { NoAutoCheckNotice } from "@/features/script-editor/NoAutoCheckNotice";

import { useReviewAction, useSubmissionCheck } from "./publishingApi";
import {
  canSubmit,
  describeItem,
  evidence,
  initialNotes,
  missing,
  previewItems,
  waiverItems,
  waiversOf,
  type SubmissionItem,
} from "./submission";

const MAX_WAIVER = 1000;

export type StepRef = { id: string; title: string };

/**
 * Gửi duyệt một phiên bản (GĐ8 bước 8.4): Backend kiểm tầng 1–3 trên file đề và đáp án, đối chiếu kết quả chạy
 * thử trên Excel. Hộp thoại liệt kê chỗ còn chặn: điều kiện chỉ chấm được trên Excel mà chưa đạt khi chạy thử
 * (không miễn trừ được), chỗ tầng 3 chưa đạt (sửa hoặc ghi chú miễn trừ cho người duyệt).
 */
export function SubmitDialog({
  version,
  steps,
  withoutAutoCheck,
  onOpenStep,
  onClose,
}: {
  version: { id: string; exercise_id: string; revision: number };
  steps: readonly StepRef[];
  withoutAutoCheck: { index: number; title: string }[];
  /** Có thì mỗi mục gắn với bước có nút mở bước đó trên sơ đồ. */
  onOpenStep?: (stepId: string) => void;
  onClose: () => void;
}) {
  const check = useSubmissionCheck(version.id);
  const review = useReviewAction(version);
  const [edited, setEdited] = useState<Record<string, string> | null>(null);
  const data = check.data;
  const notes = edited ?? (data ? initialNotes(data) : {});
  const ready = !!data && canSubmit(data, notes);
  const left = data ? missing(data, notes) : null;

  function open(item: SubmissionItem) {
    if (!item.step_id || !onOpenStep) return;
    onOpenStep(item.step_id);
    onClose();
  }

  function openButton(item: SubmissionItem) {
    if (!item.step_id || !onOpenStep) return null;
    return (
      <button type="button" className="btn btn--small" onClick={() => open(item)}>
        Mở bước
      </button>
    );
  }

  return (
    <Modal
      title={`Gửi duyệt bản ${String(version.revision)}`}
      onClose={onClose}
      busy={review.isPending}
      wide
      footer={
        <>
          {left && !ready && (
            <span className="small muted submit-dialog__left">
              {[
                left.blocking > 0 && `${String(left.blocking)} lỗi phải sửa`,
                left.previews > 0 && `${String(left.previews)} điều kiện cần chạy thử trên Excel`,
                left.waivers > 0 && `${String(left.waivers)} chỗ cần ghi chú miễn trừ`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
          )}
          <button type="button" className="btn" onClick={onClose} disabled={review.isPending}>
            Hủy
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={!ready || review.isPending}
            onClick={() =>
              data &&
              review.mutate({ action: "submit", waivers: waiversOf(data, notes) }, { onSuccess: onClose })
            }
          >
            {review.isPending ? "Đang gửi…" : "Gửi duyệt"}
          </button>
        </>
      }
    >
      {check.isLoading && <p className="small muted">Đang kiểm trên file đề, đáp án và các lần chạy thử…</p>}
      <ErrorAlert error={check.error} />
      <ErrorAlert error={review.error} title="Chưa gửi duyệt được" />
      {data && (
        <>
          <Summary data={data} />
          {data.blocking.length > 0 && (
            <Alert kind="error" title="Kịch bản còn lỗi lược đồ hoặc tham chiếu, phải sửa trước">
              <ul>
                {data.blocking.map((message) => (
                  <li key={message}>{message}</li>
                ))}
              </ul>
            </Alert>
          )}
          {previewItems(data).length > 0 && (
            <section className="submit-dialog__section" aria-label="Cần chạy thử trên Excel">
              <h3>Cần chạy thử trên Excel</h3>
              <p className="small muted">
                Các điều kiện này chỉ chấm được khi chạy thử: bấm “▶ Chạy thử trên Desktop”, làm tới điều kiện
                rồi đóng cửa sổ gia sư. Không miễn trừ được.
              </p>
              <ul className="submit-dialog__items">
                {previewItems(data).map((item) => (
                  <li key={item.key}>
                    <span>
                      {describeItem(item, steps)} —{" "}
                      {item.excel === "failed" ? "chưa đạt ở các lần chạy thử" : "chưa chạy thử tới"}
                    </span>
                    {openButton(item)}
                  </li>
                ))}
              </ul>
            </section>
          )}
          {waiverItems(data).length > 0 && (
            <section className="submit-dialog__section" aria-label="Cần sửa hoặc ghi chú miễn trừ">
              <h3>Cần sửa hoặc ghi chú miễn trừ</h3>
              <p className="small muted">
                Chưa đạt khi kiểm trên file đề và đáp án. Sửa bản này, hoặc ghi lý do vẫn gửi duyệt: người
                duyệt đọc ghi chú cùng kết quả.
              </p>
              <ul className="submit-dialog__items">
                {waiverItems(data).map((item) => (
                  <li key={item.key} className="submit-dialog__waiver">
                    <div className="submit-dialog__item-head">
                      <strong>{describeItem(item, steps)}</strong>
                      {openButton(item)}
                    </div>
                    <p className="small">{item.message}</p>
                    <Field label={`Ghi chú miễn trừ: ${describeItem(item, steps)}`}>
                      {(p) => (
                        <textarea
                          {...p}
                          rows={2}
                          maxLength={MAX_WAIVER}
                          value={notes[item.key] ?? ""}
                          onChange={(e) => setEdited({ ...notes, [item.key]: e.target.value })}
                        />
                      )}
                    </Field>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <NoAutoCheckNotice steps={withoutAutoCheck} />
          {ready && <Alert kind="success">Đủ điều kiện gửi duyệt.</Alert>}
        </>
      )}
    </Modal>
  );
}

function Summary({ data }: { data: NonNullable<ReturnType<typeof useSubmissionCheck>["data"]> }) {
  const facts = evidence(data);
  if (!data.schema_ok) return null;
  return (
    <p>
      {facts.passedOnFiles}/{facts.total} điều kiện đạt trên file đề và đáp án
      {facts.excelOnly.length > 0 &&
        `; ${String(facts.excelOnly.filter((item) => item.excel === "passed").length)}/${String(facts.excelOnly.length)} điều kiện chỉ chấm được trên Excel đã đạt khi chạy thử`}{" "}
      ({data.preview_runs} lần chạy thử bản này).
    </p>
  );
}
