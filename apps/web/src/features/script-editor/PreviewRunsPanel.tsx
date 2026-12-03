import { ErrorAlert } from "@/components/ErrorAlert";

import { describeExcel, excelResults, passedSteps, type PreviewRun } from "./previewRuns";

const TIME = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });

function minutes(run: PreviewRun): string {
  const ms = new Date(run.finished_at).getTime() - new Date(run.started_at).getTime();
  return `${String(Math.max(1, Math.round(ms / 60_000)))} phút`;
}

/**
 * Các lần chạy thử phiên bản này trên Excel (GĐ8 bước 8.3): Desktop ghi khi giảng viên đóng cửa sổ gia sư. Tổng
 * hợp số điều kiện đã đạt trên Excel; thẻ khối trên sơ đồ ghi khối nào đã được kiểm.
 */
export function PreviewRunsPanel({
  runs,
  totalChecks,
  loading,
  error,
}: {
  runs: PreviewRun[] | undefined;
  /** Số điều kiện của kịch bản (cả điều kiện toàn bài). */
  totalChecks: number;
  loading: boolean;
  error: unknown;
}) {
  const results = excelResults(runs ?? []);
  const passed = results.filter((result) => result.state === "passed").length;
  return (
    <section className="node-config-panel preview-runs" aria-label="Chạy thử trên Excel">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Chạy thử</span>
          <h3>Chạy thử trên Excel</h3>
          <p className="muted small">
            Mỗi lần chạy thử trên Desktop được ghi lại khi đóng cửa sổ gia sư. Điều kiện đạt ở một lần chạy
            thử bất kỳ tính là đã kiểm trên Excel; thẻ khối trên sơ đồ ghi “Trên Excel: …”.
          </p>
        </div>
      </header>
      {loading && <p className="small muted">Đang tải các lần chạy thử…</p>}
      <ErrorAlert error={error} />
      {runs && runs.length === 0 && (
        <p className="small muted">Chưa chạy thử bản này trên Excel. Bấm “▶ Chạy thử trên Desktop”.</p>
      )}
      {runs && runs.length > 0 && (
        <>
          <p>
            Đã đạt trên Excel: <strong>{passed}</strong>/{totalChecks} điều kiện qua {runs.length} lần chạy
            thử.
          </p>
          <ol className="preview-runs__list" aria-label="Các lần chạy thử">
            {runs.map((run) => (
              <li key={run.id}>
                {TIME.format(new Date(run.finished_at))} · {minutes(run)} · {describeExcel(run)} · qua{" "}
                {passedSteps(run)}/{run.results.steps.length} bước
                {run.results.finished && <strong> · làm hết bài</strong>}
              </li>
            ))}
          </ol>
        </>
      )}
    </section>
  );
}
