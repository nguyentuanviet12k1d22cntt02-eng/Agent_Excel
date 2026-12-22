import { type AuthoringDoc, flatSteps, issueStepIndex } from "./authoring";
import { criterionType } from "./criteriaCatalog";
import { type CheckResult, type CheckState, type DraftSelfCheck, STATE_META, STATE_ORDER } from "./selfCheck";

import "./editorPanels.css";

/**
 * Kết quả "Kiểm trên đề và đáp án" của bản đang soạn (GĐ4): điều kiện chưa đạt đưa lên trước kèm nút
 * "Đến chỗ sửa". Không chặn lưu: chỉ để giảng viên kiểm sớm.
 */
export function SelfCheckPanel({
  report,
  doc,
  stale,
  onOpen,
}: {
  report: DraftSelfCheck;
  doc: AuthoringDoc;
  /** Bản đang soạn đã sửa sau lần kiểm này. */
  stale: boolean;
  /** Mở bước `stepIndex`, chọn khối `blockId` (không có: điều kiện toàn bài). */
  onOpen: (stepIndex: number | undefined, blockId: string | null | undefined) => void;
}) {
  const steps = flatSteps(doc);
  const where = (path: string) => {
    const index = issueStepIndex(doc, path);
    if (index === undefined) return path ? "Điều kiện toàn bài" : "Cả bài";
    const title = steps[index]?.step.title?.trim() || "Bước chưa có tên";
    return `Bước ${String(index + 1)} “${title}”`;
  };
  const attention = report.results.filter((result) => result.state !== "passed");
  attention.sort((a, b) => STATE_ORDER.indexOf(a.state) - STATE_ORDER.indexOf(b.state));

  return (
    <section
      className="editor-panel self-check"
      aria-label="Kết quả kiểm trên đề và đáp án"
      data-stale={stale || undefined}
    >
      <header className="editor-panel__head">
        <h3>Kết quả kiểm trên đề và đáp án</h3>
        <p className="muted small">
          Mỗi điều kiện phải đạt trên file đáp án và chưa đạt trên file đề; điều kiện “Cần kiểm trên Excel”
          chỉ chấm khi chạy thử trên Desktop.
        </p>
      </header>

      {stale && (
        <p className="editor-warning">
          Bản đang soạn đã sửa sau lần kiểm này: bấm “Kiểm tra” trên thanh trên để kiểm lại.
        </p>
      )}

      {!report.compiled ? (
        <p className="field__error" role="alert">
          Bản đang soạn còn {report.issues.length} lỗi nên chưa kiểm được trên file: sửa các chỗ trong danh
          sách lỗi rồi kiểm lại.
        </p>
      ) : (
        <ul className="self-check__counts" aria-label="Số điều kiện theo kết quả">
          {STATE_ORDER.map((state) => (
            <li key={state} data-state={state}>
              {STATE_META[state].icon} {STATE_META[state].label}: <strong>{report.counts[state] ?? 0}</strong>
            </li>
          ))}
          {report.diff_coverage != null && (
            <li data-state="coverage">
              Độ phủ thay đổi từ đề sang đáp án: <strong>{Math.round(report.diff_coverage * 100)}%</strong>
            </li>
          )}
        </ul>
      )}

      {report.findings.length > 0 && (
        <ul className="self-check__list" aria-label="Nhận xét khi tự kiểm">
          {report.findings.map((finding, i) => (
            <li
              key={`${String(i)}:${finding.message}`}
              className="self-check__row"
              data-level={finding.level}
            >
              <span className="self-check__row-copy">
                <strong>{where(finding.path)}</strong>: {finding.message}
              </span>
              {finding.path && (
                <button
                  type="button"
                  className="btn btn--small"
                  onClick={() => onOpen(issueStepIndex(doc, finding.path), null)}
                >
                  Đến chỗ sửa
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {attention.length > 0 && (
        <ol className="self-check__list" aria-label="Điều kiện cần xem lại">
          {attention.map((result) => (
            <ResultRow
              key={result.path}
              result={result}
              where={where(result.path)}
              onOpen={() => onOpen(issueStepIndex(doc, result.path), result.block_id)}
            />
          ))}
        </ol>
      )}

      {report.compiled && attention.length === 0 && report.results.length > 0 && (
        <p className="small text-success">✓ Mọi điều kiện đạt trên đáp án và chưa đạt trên đề.</p>
      )}
    </section>
  );
}

function ResultRow({ result, where, onOpen }: { result: CheckResult; where: string; onOpen: () => void }) {
  const label = criterionType(result.type)?.label ?? result.type;
  return (
    <li className="self-check__row" data-state={result.state}>
      <span className="self-check__row-copy">
        <StateTag state={result.state} /> <strong>{where}</strong> · {label}: {result.message}
      </span>
      <button type="button" className="btn btn--small" onClick={onOpen}>
        Đến chỗ sửa
      </button>
    </li>
  );
}

export function StateTag({ state }: { state: CheckState }) {
  return (
    <span className="self-check__tag" data-state={state}>
      {STATE_META[state].icon} {STATE_META[state].label}
    </span>
  );
}
