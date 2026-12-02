import { useId, useState } from "react";

import type { components } from "@/api/schema";
import { ErrorAlert } from "@/components/ErrorAlert";

import { type AuthoringDoc, issueStepIndex } from "./authoring";
import { criterionType } from "./criteriaCatalog";
import { describeCode } from "./errorCodes";

export type DraftTryOut = components["schemas"]["DraftTryOut"];
type TryOutReport = components["schemas"]["TryOutReport"];
type Graded = components["schemas"]["CheckGrade"];

const STATUS_TEXT: Record<Graded["status"], string> = {
  passed: "✓ Đạt",
  failed: "✕ Chưa đạt",
  not_evaluable: "◎ Không chấm được trên file",
};

/**
 * Chấm thử file bài làm theo bản đang soạn (GĐ8 bước 8.2), như Desktop sẽ chấm: giảng viên mở file đề bằng
 * Excel, làm vài bước như học viên, lưu rồi chọn file ở đây. Thấy bước học viên đang làm, điều kiện chưa đạt
 * với mã lỗi và các ô sai, phản hồi gia sư sẽ nói. Không lưu file, không chặn lưu.
 */
export function TryOutPanel({
  doc,
  busy,
  result,
  error,
  stale,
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
  onRun: (file: File) => void;
  /** Mở bước `stepIndex`, chọn khối `blockId` (không có: điều kiện toàn bài ở cuối trang). */
  onOpen: (stepIndex: number | undefined, blockId: string | null | undefined) => void;
}) {
  const inputId = useId();
  const [file, setFile] = useState<File | null>(null);
  const report = result?.report ?? null;

  return (
    <section className="node-config-panel try-out" aria-label="Chấm thử file bài làm" id="try-out-panel">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Chấm thử</span>
          <h3>Chấm thử file bài làm</h3>
          <p className="muted small">
            Mở file đề bằng Excel, làm vài bước như học viên (cả làm sai), lưu lại rồi chọn file ở đây để xem
            gia sư chấm thế nào: bước đang làm, mã lỗi, ô sai và phản hồi sẽ hiện. File không được lưu.
          </p>
        </div>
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
        <button type="submit" className="btn btn--small" disabled={!file || busy}>
          {busy ? "Đang chấm…" : "Chấm thử"}
        </button>
      </form>
      <ErrorAlert error={error} />
      {stale && result && (
        <p className="hints-editor__warning">
          ⚠ Bản đang soạn đã sửa sau lần chấm này: chấm lại để xem kết quả mới.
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
  return (
    <div className="try-out__result">
      <p role="status">
        {current ? (
          <>
            Học viên đang ở bước <strong>{current.title}</strong>: gia sư chưa cho qua bước này.
          </>
        ) : (
          <>✓ Bài làm đạt mọi bước: gia sư báo hoàn thành.</>
        )}
      </p>
      {failedGlobals.length > 0 && (
        <div className="try-out__step" data-status="failed">
          <strong>Điều kiện toàn bài</strong> (gia sư báo thay đổi phá dữ liệu)
          <GradedList checks={failedGlobals} onOpen={(check) => onOpen(undefined, check.block_id)} />
        </div>
      )}
      <ol className="try-out__steps" aria-label="Kết quả chấm từng bước">
        {report.steps.map((step) => (
          <li key={step.step_id} className="try-out__step" data-status={step.status}>
            <span className="try-out__status">{STATUS_TEXT[step.status]}</span> <strong>{step.title}</strong>
            {step.status !== "passed" && (
              <GradedList
                checks={step.checks.filter((check) => check.status !== "passed")}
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
        ))}
      </ol>
    </div>
  );
}

function GradedList({ checks, onOpen }: { checks: Graded[]; onOpen: (check: Graded) => void }) {
  return (
    <ul className="try-out__checks">
      {checks.map((check) => (
        <li key={`${check.path ?? ""}:${String(check.index)}`} data-status={check.status}>
          {STATUS_TEXT[check.status]} · {criterionType(check.type)?.label ?? check.type}
          {check.code && (
            <>
              : <code>{check.code}</code> — {describeCode(check.code)}
            </>
          )}
          {check.cells.length > 0 && <> · ô {check.cells.join(", ")}</>}
          {check.path && (
            <>
              {" "}
              <button type="button" className="btn btn--small" onClick={() => onOpen(check)}>
                {check.block_id ? "Mở khối" : "Mở phần"}
              </button>
            </>
          )}
        </li>
      ))}
    </ul>
  );
}
