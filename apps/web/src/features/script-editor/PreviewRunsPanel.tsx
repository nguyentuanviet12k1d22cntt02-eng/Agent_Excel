import { EmptyState } from "@/components/EmptyState";
import { ErrorAlert } from "@/components/ErrorAlert";

import { describeExcel, excelResults, passedSteps, type PreviewRun } from "./previewRuns";

import "./editorPanels.css";

const TIME = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });

function minutes(run: PreviewRun): string {
  const ms = new Date(run.finished_at).getTime() - new Date(run.started_at).getTime();
  return `${String(Math.max(1, Math.round(ms / 60_000)))} phút`;
}

/**
 * Các lần chạy thử phiên bản này trên Excel (GĐ4): Desktop ghi lại khi giảng viên đóng cửa sổ gia sư.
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
    <section className="editor-panel" aria-label="Chạy thử trên Excel">
      <header className="editor-panel__head">
        <h3>Chạy thử trên Excel</h3>
        <p className="muted small">
          Mỗi lần chạy thử trên Desktop được ghi lại khi đóng cửa sổ gia sư; điều kiện đạt ở một lần bất kỳ
          được tính là đã kiểm trên Excel.
        </p>
      </header>
      {loading && <p className="small muted">Đang tải các lần chạy thử…</p>}
      <ErrorAlert error={error} />
      {runs && runs.length === 0 && (
        <EmptyState
          compact
          title="Chưa chạy thử bản này trên Excel"
          description="Bấm “Chạy thử trên Desktop” trên thanh trên để mở bài này trong Excel thật."
        />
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
