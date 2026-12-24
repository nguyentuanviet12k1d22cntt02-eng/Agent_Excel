import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";

import type { GlobalCheck } from "./globalChecks";
import {
  type AiComposeJob,
  isAiComposeActive,
  useAiComposeJob,
  useMarkAiComposeHandled,
  useStartAiCompose,
} from "./scriptApi";
import type { StepSuggestion } from "./stepSuggestions";

function composePhaseText(job: AiComposeJob): string {
  if (job.status === "queued") return "Đang xếp hàng";
  if (job.phase === "read") return "Đang đọc file đề và lời giải";
  if (job.phase === "outline") return "AI đang chia bước theo câu đề";
  if (job.phase === "write") {
    return job.total_calls > 0
      ? `AI đang viết lời (${String(job.done_calls)}/${String(job.total_calls)} bước)`
      : "AI đang viết lời";
  }
  if (job.phase === "check") return "Đang tự kiểm và sửa lời";
  return "Đang xếp hàng";
}

/**
 * Soạn bằng AI chạy nền (T5.5, GĐ3): hiện tiến độ từng khâu, đóng hoặc rời trang quay lại vẫn theo dõi tiếp
 * và nhận kết quả. Bản đang soạn còn trống thì tự thêm đúng một lần khi xong; đã có bước thì hỏi trước khi thêm.
 *
 * Không dùng Alert (role="status") khi đang chạy/xong: trang soạn đã có dòng trạng thái lưu.
 */
export function AiComposePanel({
  exerciseId,
  existingSteps,
  autoStart,
  initialJob,
  latestPending,
  onHandled,
  onApply,
  onClose,
}: {
  exerciseId: string;
  /** Số bước đang có trong bản soạn lúc mở khung soạn AI. */
  existingSteps: number;
  /** true khi giảng viên vừa bấm “Soạn bằng AI”; false khi tự theo dõi lại việc gần nhất lúc vào trang. */
  autoStart: boolean;
  /** Công việc mới nhất lấy lúc vào trang (null nếu bài chưa chạy lần nào). */
  initialJob: AiComposeJob | null;
  /** Đang tải công việc mới nhất nên chưa quyết định tạo việc mới hay theo dõi tiếp. */
  latestPending: boolean;
  /** Kết quả vừa được thêm: trang giữ khung mở để giảng viên đọc báo cáo. */
  onHandled: (jobId: string) => void;
  /** Trả lỗi (chuỗi) nếu không thêm được. */
  onApply: (steps: StepSuggestion[], globalChecks: GlobalCheck[], ordered: boolean) => string | null;
  onClose: () => void;
}) {
  const start = useStartAiCompose(exerciseId);
  const { mutate: markHandled } = useMarkAiComposeHandled(exerciseId);
  const started = useRef(false);
  const autoAppliedJobId = useRef<string | null>(null);
  const [startedJobId, setStartedJobId] = useState<string | null>(null);
  const [appliedJobId, setAppliedJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Số bước lúc bắt đầu: bước AI vừa thêm không làm đổi lựa chọn “thêm thẳng” hay “hỏi trước”
  const [startSteps] = useState(existingSteps);

  const seedJob = startedJobId
    ? start.data?.id === startedJobId
      ? start.data
      : null
    : autoStart
      ? isAiComposeActive(initialJob)
        ? initialJob
        : null
      : initialJob;
  const activeJobId = startedJobId ?? seedJob?.id ?? null;
  const jobQuery = useAiComposeJob(activeJobId);
  const job = jobQuery.data ?? seedJob;

  // Hàm thêm bước và gọi tạo việc mới nhất (bản soạn có thể đổi trong lúc chờ AI)
  const latestApply = useRef(onApply);
  const latestHandled = useRef(onHandled);
  const startMutateRef = useRef<(() => void) | null>(null);

  function add(jobId: string, steps: StepSuggestion[], globalChecks: GlobalCheck[], ordered: boolean) {
    const problem = latestApply.current(steps, globalChecks, ordered);
    setError(problem);
    if (!problem) {
      latestHandled.current(jobId);
      markHandled(jobId);
      setAppliedJobId(jobId);
    }
  }

  function run() {
    setError(null);
    setAppliedJobId(null);
    start.mutate(undefined, {
      onSuccess: (created) => {
        setStartedJobId(created.id);
      },
    });
  }

  useEffect(() => {
    latestApply.current = onApply;
    latestHandled.current = onHandled;
    startMutateRef.current = () => {
      start.mutate(undefined, {
        onSuccess: (created) => {
          setStartedJobId(created.id);
        },
      });
    };
  });

  useEffect(() => {
    if (!autoStart || started.current || latestPending) return;
    started.current = true;
    if (!isAiComposeActive(initialJob)) {
      startMutateRef.current?.();
    }
  }, [autoStart, initialJob, latestPending]);

  // Bản soạn còn trống: tự thêm kết quả đúng một lần khi việc hoàn tất (tải lại trang không tự thêm lần nữa)
  useEffect(() => {
    if (
      !job ||
      job.status !== "done" ||
      !job.result ||
      job.result.steps.length === 0 ||
      startSteps > 0 ||
      autoAppliedJobId.current === job.id ||
      job.handled_at
    ) {
      return;
    }
    const { id, result } = job;
    let cancelled = false;
    void Promise.resolve().then(() => {
      if (cancelled || autoAppliedJobId.current === id) return;
      autoAppliedJobId.current = id;
      const problem = latestApply.current(result.steps, result.global_checks ?? [], result.ordered ?? true);
      setError(problem);
      if (!problem) {
        latestHandled.current(id);
        markHandled(id);
        setAppliedJobId(id);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [job, markHandled, startSteps]);

  function dismiss() {
    if (job && !isAiComposeActive(job)) {
      markHandled(job.id);
    }
    onClose();
  }

  function apply() {
    if (job?.result) {
      add(job.id, job.result.steps, job.result.global_checks ?? [], job.result.ordered ?? true);
    }
  }

  if (start.isPending || (autoStart && !start.error && !job) || (job && isAiComposeActive(job))) {
    const stage = job ? composePhaseText(job) : "Đang xếp hàng";
    return (
      <div className="alert alert--info ai-compose" aria-busy="true">
        <strong>{stage}…</strong> Bạn có thể rời trang, quay lại vẫn còn tiến độ và kết quả. Nội dung thay đổi
        giữa hai file được gửi tới dịch vụ AI.
      </div>
    );
  }
  if (start.error) {
    return (
      <div className="ai-compose">
        <ErrorAlert error={start.error} title="AI chưa soạn được" />
        <div className="ai-compose__actions">
          <button type="button" className="btn btn--small" onClick={run}>
            Thử lại
          </button>
          <button type="button" className="btn btn--small" onClick={dismiss}>
            Đóng
          </button>
        </div>
      </div>
    );
  }
  if (jobQuery.error) {
    return (
      <div className="ai-compose">
        <ErrorAlert error={jobQuery.error} title="Không kiểm tra được tiến độ soạn AI" />
        <div className="ai-compose__actions">
          <button type="button" className="btn btn--small" onClick={() => void jobQuery.refetch()}>
            Thử lại
          </button>
          <button type="button" className="btn btn--small" onClick={dismiss}>
            Đóng
          </button>
        </div>
      </div>
    );
  }
  if (job?.status === "failed") {
    const interrupted = job.error_code === "interrupted";
    return (
      <div className="ai-compose">
        <Alert kind="error" title="AI chưa soạn được">
          {job.error_message ?? "Có lỗi khi soạn bằng AI, thử lại sau."}
        </Alert>
        <div className="ai-compose__actions">
          <button type="button" className="btn btn--small" onClick={run}>
            {interrupted ? "Soạn lại" : "Thử lại"}
          </button>
          <button type="button" className="btn btn--small" onClick={dismiss}>
            Đóng
          </button>
        </div>
      </div>
    );
  }
  const result = job?.result;
  if (!job || !result) return null;
  const { ai, steps } = result;
  const seconds = Math.max(1, Math.round(ai.duration_ms / 1000));
  if (steps.length === 0) {
    return (
      <div className="alert alert--info ai-compose">
        File đề và file đáp án không khác nhau nên AI không có bước nào để soạn (bài quan sát, tương tác):
        soạn bước bằng “Thêm bước”.{" "}
        <button type="button" className="btn btn--small" onClick={dismiss}>
          Đóng
        </button>
      </div>
    );
  }
  const notes = ai.notes.length > 0 && (
    <details className="ai-compose__notes">
      <summary>{ai.notes.length} chỗ giữ lời gợi ý gốc</summary>
      <ul className="small">
        {ai.notes.map((note, index) => (
          <li key={index}>{note}</li>
        ))}
      </ul>
    </details>
  );
  const applied = appliedJobId === job.id;
  if (!applied) {
    return (
      <div className="alert alert--info ai-compose">
        <p>
          AI ({ai.model}) đã soạn {steps.length} bước trong {seconds} giây.
          {startSteps > 0 &&
            ` Bản đang soạn đã có ${String(startSteps)} bước: thêm các bước AI soạn vào cuối bản đang soạn?`}
        </p>
        {notes}
        {error && <p className="ai-compose__error">{error}</p>}
        <div className="ai-compose__actions">
          <button type="button" className="btn btn--primary btn--small" onClick={apply}>
            Thêm {steps.length} bước AI soạn
          </button>
          <button type="button" className="btn btn--small" onClick={dismiss}>
            Bỏ qua
          </button>
        </div>
      </div>
    );
  }
  return (
    <div className="alert alert--success ai-compose">
      <p>
        AI ({ai.model}) đã soạn {steps.length} bước trong {seconds} giây ({ai.written} bước có lời AI viết).
        Khối thao tác và điều kiện kiểm chứng lấy từ đề và đáp án; tên bước, yêu cầu, gợi ý cấp 1–2 do AI
        viết. Đọc lại từng bước trước khi lưu thành bản kịch bản.
      </p>
      {notes}
      <div className="ai-compose__actions">
        <button type="button" className="btn btn--small" onClick={dismiss}>
          Đóng
        </button>
      </div>
    </div>
  );
}
