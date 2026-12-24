import { useEffect, useRef, useState } from "react";

import { ErrorAlert } from "@/components/ErrorAlert";

import type { GlobalCheck } from "./globalChecks";
import { useAiStepSuggestions } from "./scriptApi";

import type { StepSuggestion } from "./stepSuggestions";

/**
 * Soạn bằng AI (T5.5), mở từ nút “Soạn bằng AI” ở trang bài: chạy ngay khi vào trình soạn. Khung (bước, vùng,
 * khối thao tác, điều kiện kiểm chứng) lấy từ chỗ khác nhau giữa đề và đáp án như “Gợi ý từ đề/đáp án”; AI viết
 * tên bước, yêu cầu bước, gợi ý cấp 1–2. Bản đang soạn còn trống thì thêm thẳng vào sơ đồ; đã có bước thì hỏi
 * trước khi thêm vào cuối nhóm trang tính.
 *
 * Không dùng Alert (role="status"): trang soạn đã có dòng trạng thái lưu.
 */
export function AiComposePanel({
  exerciseId,
  existingSteps,
  onApply,
  onClose,
}: {
  exerciseId: string;
  /** Số bước đang có trong bản soạn lúc AI soạn xong. */
  existingSteps: number;
  /** Trả lỗi (chuỗi) nếu không thêm được. */
  onApply: (steps: StepSuggestion[], globalChecks: GlobalCheck[]) => string | null;
  onClose: () => void;
}) {
  const writing = useAiStepSuggestions(exerciseId);
  const started = useRef(false);
  const [applied, setApplied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Số bước lúc bắt đầu: bước AI vừa thêm không làm đổi lựa chọn “thêm thẳng” hay “hỏi trước”
  const [startSteps] = useState(existingSteps);
  const result = writing.data;
  // Hàm thêm bước mới nhất (bản soạn có thể đổi trong lúc chờ AI)
  const latestApply = useRef(onApply);
  useEffect(() => {
    latestApply.current = onApply;
  });

  function add(steps: StepSuggestion[], globalChecks: GlobalCheck[]) {
    const problem = latestApply.current(steps, globalChecks);
    setError(problem);
    if (!problem) setApplied(true);
  }

  function run() {
    writing.mutate(undefined, {
      // Bản soạn còn trống: thêm luôn, giảng viên sửa tiếp trên sơ đồ; lỗi thì hiện nút thêm
      onSuccess: (data) => {
        if (data.steps.length > 0 && startSteps === 0) add(data.steps, data.global_checks ?? []);
      },
    });
  }

  const runRef = useRef(run);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    runRef.current();
  }, []);

  function apply() {
    if (result) add(result.steps, result.global_checks ?? []);
  }

  if (writing.isPending || writing.isIdle) {
    return (
      <div className="alert alert--info ai-compose" aria-busy="true">
        <strong>AI đang soạn quy trình từ file đề và file đáp án…</strong> Bài dài mất vài chục giây, đừng
        đóng trang. Nội dung thay đổi giữa hai file được gửi tới dịch vụ AI.
      </div>
    );
  }
  if (writing.error) {
    return (
      <div className="ai-compose">
        <ErrorAlert error={writing.error} title="AI chưa soạn được" />
        <div className="ai-compose__actions">
          <button type="button" className="btn btn--small" onClick={run}>
            Thử lại
          </button>
          <button type="button" className="btn btn--small" onClick={onClose}>
            Đóng
          </button>
        </div>
      </div>
    );
  }
  if (!result) return null;
  const { ai, steps } = result;
  const seconds = Math.max(1, Math.round(ai.duration_ms / 1000));
  if (steps.length === 0) {
    return (
      <div className="alert alert--info ai-compose">
        File đề và file đáp án không khác nhau nên AI không có bước nào để soạn (bài quan sát, tương tác):
        soạn bước bằng “Thêm bước”.{" "}
        <button type="button" className="btn btn--small" onClick={onClose}>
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
  if (!applied) {
    return (
      <div className="alert alert--info ai-compose">
        <p>
          AI ({ai.model}) đã soạn {steps.length} bước trong {seconds} giây.
          {startSteps > 0 &&
            ` Bản đang soạn đã có ${String(startSteps)} bước: thêm các bước AI soạn vào cuối nhóm trang tính của từng bước?`}
        </p>
        {notes}
        {error && <p className="ai-compose__error">{error}</p>}
        <div className="ai-compose__actions">
          <button type="button" className="btn btn--primary btn--small" onClick={apply}>
            Thêm {steps.length} bước AI soạn
          </button>
          <button type="button" className="btn btn--small" onClick={onClose}>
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
        <button type="button" className="btn btn--small" onClick={onClose}>
          Đóng
        </button>
      </div>
    </div>
  );
}
