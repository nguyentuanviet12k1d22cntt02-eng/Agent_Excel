import { useId, useState } from "react";

import type { components } from "@/api/schema";
import { ErrorAlert } from "@/components/ErrorAlert";

import { type AuthoringDoc, issueStepIndex } from "./authoring";
import { criterionType } from "./criteriaCatalog";
import { describeCode } from "./errorCodes";

import "./editorPanels.css";

export type DraftTryOut = components["schemas"]["DraftTryOut"];
type TryOutReport = components["schemas"]["TryOutReport"];
type Graded = components["schemas"]["CheckGrade"];

const STATUS_TEXT: Record<Graded["status"], string> = {
  passed: "✓ Đạt",
  failed: "✕ Chưa đạt",
  not_evaluable: "◎ Không chấm được trên file",
};

const STATUS_PRIORITY: Record<Graded["status"], number> = {
  failed: 0,
  not_evaluable: 1,
  passed: 2,
};

/**
 * Chấm thử file bài làm theo bản đang soạn (GĐ4): kết quả xếp theo từng bước,
 * đưa bước và điều kiện chưa đạt lên trước kèm nút "Đến chỗ sửa".
 */
export function TryOutPanel({
  doc,
  busy,
  result,
  error,
  stale,
  file: controlledFile,
  onFileChange,
  onRun,
  onOpen,
}: {
  doc: AuthoringDoc;
  /** Đang lưu hoặc đang chấm. */
  busy: boolean;
  result: DraftTryOut | null;
  error: unknown;
  /** Bản đang soạn đã sửa sau lần chấm này. */
  stale: boolean;
  file?: File | null;
  onFileChange?: (file: File | null) => void;
  onRun: (file: File) => void;
  /** Mở bước `stepIndex`, chọn khối `blockId` (không có: điều kiện toàn bài). */
  onOpen: (stepIndex: number | undefined, blockId: string | null | undefined) => void;
}) {
  const inputId = useId();
  const [internalFile, setInternalFile] = useState<File | null>(null);
  const file = controlledFile !== undefined ? controlledFile : internalFile;
  const setFile = onFileChange ?? setInternalFile;
  const report = result?.report ?? null;

  return (
    <section className="editor-panel" aria-label="Chấm thử file bài làm" id="try-out-panel">
      <header className="editor-panel__head">
        <h3>Chấm thử file bài làm</h3>
        <p className="muted small">
          Chọn một file bài làm (.xlsx) để xem gia sư chấm từng bước, lỗi phát hiện được và phản hồi sẽ hiện.
        </p>
      </header>

      <form
        className="row"
        onSubmit={(event) => {
          event.preventDefault();
          if (file) onRun(file);
        }}
      >
        <label htmlFor={inputId} className="small">
          File bài làm (.xlsx)
        </label>
        <input
          id={inputId}
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <button type="submit" className="btn btn--primary btn--small" disabled={!file || busy}>
          {busy ? "Đang chấm…" : "Chấm thử"}
        </button>
      </form>

      <ErrorAlert error={error} />

      {stale && result && (
        <p className="editor-warning">
          Bản đang soạn đã sửa sau lần chấm này: bấm Chấm thử lại để xem kết quả mới.
        </p>
      )}

      {result && !result.compiled && (
        <p className="field__error" role="alert">
          Bản đang soạn còn {result.issues.length} lỗi nên chưa chấm được: sửa các chỗ trong danh sách lỗi rồi
          chấm lại.
        </p>
      )}

      {report && <TryOutResult report={report} doc={doc} onOpen={onOpen} />}
    </section>
  );
}

function TryOutResult({
  report,
  doc,
  onOpen,
}: {
  report: TryOutReport;
  doc: AuthoringDoc;
  onOpen: (stepIndex: number | undefined, blockId: string | null | undefined) => void;
}) {
  const current = report.steps.find((step) => step.step_id === report.current_step_id);
  const failedGlobals = report.global_checks.filter((check) => check.status === "failed");
  // Đưa các bước chưa đạt lên trước để giảng viên rà ngay chỗ sai
  const orderedSteps = report.steps
    .map((step, order) => ({ step, order }))
    .sort((a, b) => STATUS_PRIORITY[a.step.status] - STATUS_PRIORITY[b.step.status] || a.order - b.order);

  return (
    <div className="try-out__result">
      <p role="status">
        {current ? (
          <>
            Học viên đang ở bước <strong>{current.title}</strong>: gia sư chưa cho qua bước này.
          </>
        ) : failedGlobals.length > 0 ? (
          <>
            Bài làm đạt mọi bước nhưng <strong>dữ liệu gốc bị sửa</strong>: gia sư chưa báo hoàn thành.
          </>
        ) : (
          <>✓ Bài làm đạt mọi bước: gia sư báo hoàn thành.</>
        )}
      </p>

      {failedGlobals.length > 0 && (
        <div className="try-out__step" data-status="failed">
          <div className="try-out__step-head">
            <span className="try-out__status">✕ Chưa đạt</span>
            <strong>Điều kiện toàn bài</strong>
            <span className="muted small">Gia sư báo thay đổi làm hỏng dữ liệu gốc</span>
          </div>
          <GradedList checks={failedGlobals} onOpen={(check) => onOpen(undefined, check.block_id)} />
        </div>
      )}

      <ol className="try-out__steps" aria-label="Kết quả chấm từng bước">
        {orderedSteps.map(({ step, order }) => {
          const unresolved = step.checks
            .filter((check) => check.status !== "passed")
            .sort((a, b) => STATUS_PRIORITY[a.status] - STATUS_PRIORITY[b.status]);
          return (
            <li key={step.step_id} className="try-out__step" data-status={step.status}>
              <div className="try-out__step-head">
                <span className="try-out__status">{STATUS_TEXT[step.status]}</span>
                <strong>
                  Bước {order + 1}: {step.title}
                </strong>
              </div>
              {step.status !== "passed" && unresolved.length > 0 && (
                <GradedList
                  checks={unresolved}
                  onOpen={(check) => onOpen(issueStepIndex(doc, check.path ?? ""), check.block_id)}
                />
              )}
              {step.feedback.length > 0 && (
                <ul className="try-out__feedback" aria-label={`Phản hồi gia sư ở bước ${step.title}`}>
                  {step.feedback.map((item) => (
                    <li key={item.code}>
                      Gia sư nói: “{item.message}”{" "}
                      <span className="muted small">({describeCode(item.code)})</span>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function GradedList({ checks, onOpen }: { checks: Graded[]; onOpen: (check: Graded) => void }) {
  return (
    <ul className="try-out__checks">
      {checks.map((check) => (
        <li
          key={`${check.path ?? ""}:${String(check.index)}`}
          className="try-out__check-row"
          data-status={check.status}
        >
          <span className="try-out__check-copy">
            <strong>{criterionType(check.type)?.label ?? check.type}</strong>
            {check.code && (
              <>
                : <span title={`Mã lỗi: ${check.code}`}>{describeCode(check.code)}</span>
              </>
            )}
            {check.cells.length > 0 && <> · ô {check.cells.join(", ")}</>}
          </span>
          {check.path && (
            <button type="button" className="btn btn--small" onClick={() => onOpen(check)}>
              Đến chỗ sửa
            </button>
          )}
        </li>
      ))}
    </ul>
  );
}
