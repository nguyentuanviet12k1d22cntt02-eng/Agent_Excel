import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";

import { summarizeAiSteps } from "./aiReview";
import type { GlobalCheck } from "./globalChecks";
import {
  type AiComposeJob,
  type AiComposeReview,
  isAiComposeActive,
  useAiComposeJob,
  useMarkAiComposeHandled,
  useStartAiCompose,
  useUpdateAiReview,
} from "./scriptApi";
import type { AiOptionalStep, StepSuggestion } from "./stepSuggestions";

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

export type AiApplyOutcome = { stepIds: string[] } | { error: string };

/**
 * Soạn bằng AI chạy nền (T5.5, GĐ3, GĐ5): hiện tiến độ từng khâu, đóng hoặc rời trang quay lại vẫn theo dõi
 * tiếp và nhận kết quả. Bản đang soạn còn trống thì tự thêm đúng một lần khi xong; đã có bước thì hỏi trước
 * khi thêm. Sau khi thêm sẽ lưu nhãn duyệt lên máy chủ và hiện báo cáo cả bài.
 *
 * Không dùng Alert (role="status") khi đang chạy/xong: trang soạn đã có dòng trạng thái lưu.
 */
export function AiComposePanel({
  exerciseId,
  existingSteps,
  autoStart,
  initialJob,
  latestPending,
  remainingReviewCount,
  addedOptionalIndices,
  onHandled,
  onApply,
  onAddOptional,
  onJumpFirstReview,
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
  /** Số bước còn trạng thái cần xem trong bản soạn hiện tại. */
  remainingReviewCount: number;
  /** Các mục tùy chọn đã thêm vào bản soạn theo vị trí trong danh sách `optional`. */
  addedOptionalIndices: ReadonlySet<number>;
  /** Kết quả vừa được thêm: trang giữ khung mở để giảng viên đọc báo cáo. */
  onHandled: (jobId: string) => void;
  /** Trả danh sách mã bước vừa thêm theo thứ tự, hoặc lỗi nếu không thêm được. */
  onApply: (
    steps: StepSuggestion[],
    globalChecks: GlobalCheck[],
    ordered: boolean,
    /** true: bỏ các bước đang có, chỉ giữ bước AI vừa soạn. */
    replace?: boolean,
  ) => AiApplyOutcome;
  /** Thêm một việc AI cho là đề không yêu cầu vào cuối bản soạn; trả lỗi nếu không thêm được. */
  onAddOptional: (item: AiOptionalStep, index: number, jobId: string) => string | null;
  /** Nhảy tới bước cần xem đầu tiên trong bản soạn. */
  onJumpFirstReview: () => void;
  onClose: () => void;
}) {
  const start = useStartAiCompose(exerciseId);
  const { mutate: markHandled } = useMarkAiComposeHandled(exerciseId);
  const updateReview = useUpdateAiReview(exerciseId);
  const started = useRef(false);
  const autoAppliedJobId = useRef<string | null>(null);
  const [startedJobId, setStartedJobId] = useState<string | null>(null);
  const [appliedJobId, setAppliedJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [optionalError, setOptionalError] = useState<string | null>(null);
  const [pendingReview, setPendingReview] = useState<{ jobId: string; review: AiComposeReview } | null>(null);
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

  // Hàm thêm bước, lưu nhãn duyệt và gọi tạo việc mới nhất (bản soạn có thể đổi trong lúc chờ AI)
  const latestApply = useRef(onApply);
  const latestHandled = useRef(onHandled);
  const startMutateRef = useRef<(() => void) | null>(null);
  const saveReviewRef = useRef<((jobId: string, review: AiComposeReview) => void) | null>(null);

  function saveReview(jobId: string, review: AiComposeReview) {
    setPendingReview(null);
    updateReview.mutate(
      { jobId, review, optimistic: false },
      {
        onSuccess: () => {
          markHandled(jobId);
        },
        onError: () => {
          setPendingReview({ jobId, review });
        },
      },
    );
  }

  function add(
    jobId: string,
    steps: StepSuggestion[],
    globalChecks: GlobalCheck[],
    ordered: boolean,
    replace: boolean,
  ) {
    const outcome = latestApply.current(steps, globalChecks, ordered, replace);
    if ("error" in outcome) {
      setError(outcome.error);
      return;
    }
    setError(null);
    setAppliedJobId(jobId);
    latestHandled.current(jobId);
    const review: AiComposeReview = {
      steps: Object.fromEntries(
        outcome.stepIds.map((stepId, index) => [stepId, { suggestion: index, seen: false }]),
      ),
    };
    saveReview(jobId, review);
  }

  function run() {
    setError(null);
    setOptionalError(null);
    setAppliedJobId(null);
    setPendingReview(null);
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
    saveReviewRef.current = (jobId: string, review: AiComposeReview) => {
      setPendingReview(null);
      updateReview.mutate(
        { jobId, review, optimistic: false },
        {
          onSuccess: () => {
            markHandled(jobId);
          },
          onError: () => {
            setPendingReview({ jobId, review });
          },
        },
      );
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
      const outcome = latestApply.current(result.steps, result.global_checks ?? [], result.ordered ?? true);
      if ("error" in outcome) {
        setError(outcome.error);
        return;
      }
      setError(null);
      setAppliedJobId(id);
      latestHandled.current(id);
      const review: AiComposeReview = {
        steps: Object.fromEntries(
          outcome.stepIds.map((stepId, index) => [stepId, { suggestion: index, seen: false }]),
        ),
      };
      saveReviewRef.current?.(id, review);
    });
    return () => {
      cancelled = true;
    };
  }, [job, startSteps]);

  function dismiss() {
    if (job && !isAiComposeActive(job) && !job.handled_at) {
      markHandled(job.id);
    }
    onClose();
  }

  function apply(replace: boolean) {
    if (job?.result) {
      add(job.id, job.result.steps, job.result.global_checks ?? [], job.result.ordered ?? true, replace);
    }
  }

  function handleAddOptional(item: AiOptionalStep, index: number) {
    if (!job) return;
    const problem = onAddOptional(item, index, job.id);
    setOptionalError(problem);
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

  const lessonDoubts = result.lesson_doubts ?? [];
  const uncovered = result.uncovered ?? [];
  const optionalSteps = result.optional ?? [];
  const summary = summarizeAiSteps(steps);
  const notes = ai.notes.length > 0 && (
    <details className="ai-compose__section ai-compose__notes">
      <summary>{ai.notes.length} chỗ giữ lời gợi ý gốc</summary>
      <ul className="ai-compose__list small">
        {ai.notes.map((note, index) => (
          <li key={index}>{note}</li>
        ))}
      </ul>
    </details>
  );

  const applied = appliedJobId === job.id || Boolean(job.handled_at && job.review);
  if (!applied) {
    return (
      <div className="alert alert--info ai-compose">
        <p>
          AI ({ai.model}) đã soạn {steps.length} bước trong {seconds} giây.
          {startSteps > 0 &&
            ` Bản đang soạn đã có ${String(startSteps)} bước: thêm các bước AI soạn vào cuối, hay thay các bước cũ?`}
        </p>
        {notes}
        {error && <p className="ai-compose__error">{error}</p>}
        <div className="ai-compose__actions">
          <button type="button" className="btn btn--primary btn--small" onClick={() => apply(false)}>
            Thêm {steps.length} bước AI soạn
          </button>
          {startSteps > 0 && (
            <button
              type="button"
              className="btn btn--small"
              title="Bỏ các bước đang có. Bấm Hoàn tác để lấy lại."
              onClick={() => apply(true)}
            >
              Thay {startSteps} bước cũ
            </button>
          )}
          <button type="button" className="btn btn--small" onClick={dismiss}>
            Bỏ qua
          </button>
        </div>
      </div>
    );
  }

  const showJumpFirst = remainingReviewCount > 0 || (summary.review > 0 && !job.review);

  return (
    <div className="alert alert--success ai-compose">
      <div className="ai-compose__head">
        <p className="ai-compose__summary">
          AI đã soạn {summary.total} bước: {summary.checked} bước đã kiểm, {summary.review} bước cần xem.
        </p>
        <div className="ai-compose__actions">
          {showJumpFirst && (
            <button type="button" className="btn btn--primary btn--small" onClick={onJumpFirstReview}>
              Xem bước cần xem đầu tiên
            </button>
          )}
          <button type="button" className="btn btn--small" onClick={dismiss}>
            Đóng
          </button>
        </div>
      </div>

      {pendingReview?.jobId === job.id && (
        <p className="ai-compose__review-warn small">
          Chưa lưu được nhãn duyệt
          <button
            type="button"
            className="btn btn--ghost btn--small"
            disabled={updateReview.isPending}
            onClick={() => saveReview(pendingReview.jobId, pendingReview.review)}
          >
            Thử lại
          </button>
        </p>
      )}

      {lessonDoubts.length > 0 && (
        <details className="ai-compose__section">
          <summary>Cần xem ở cả bài ({lessonDoubts.length})</summary>
          <ul className="ai-compose__list small">
            {lessonDoubts.map((doubt, index) => (
              <li key={index}>{doubt}</li>
            ))}
          </ul>
        </details>
      )}

      {uncovered.length > 0 && (
        <details className="ai-compose__section">
          <summary>Câu đề chưa thành bước ({uncovered.length})</summary>
          <ul className="ai-compose__list small">
            {uncovered.map((line) => (
              <li key={line.id}>
                <span className="ai-compose__quote">{line.text}</span>
                {line.reason && <span className="muted"> — {line.reason}</span>}
              </li>
            ))}
          </ul>
        </details>
      )}

      {optionalSteps.length > 0 && (
        <details className="ai-compose__section">
          <summary>Việc AI cho là đề không yêu cầu ({optionalSteps.length})</summary>
          <ul className="ai-compose__optional-list small">
            {optionalSteps.map((item, index) => {
              const isAdded = addedOptionalIndices.has(index);
              return (
                <li key={`${item.step.id}-${String(index)}`} className="ai-compose__optional-item">
                  <div className="ai-compose__optional-copy">
                    <strong>{item.title}</strong>
                    {item.reason && <span className="muted"> — {item.reason}</span>}
                  </div>
                  <button
                    type="button"
                    className="btn btn--small"
                    disabled={isAdded}
                    onClick={() => handleAddOptional(item, index)}
                  >
                    {isAdded ? "Đã thêm" : "Thêm bước này"}
                  </button>
                </li>
              );
            })}
          </ul>
          {optionalError && <p className="ai-compose__error small">{optionalError}</p>}
        </details>
      )}

      {notes}
    </div>
  );
}
