import { useState } from "react";

import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Modal } from "@/components/Modal";

import { useAiStatus, useAiStepSuggestions, useStepSuggestions } from "./scriptApi";
import { changeText, TASK_LABELS, type StepSuggestion } from "./stepSuggestions";

/**
 * Gợi ý bước từ chỗ khác nhau giữa file đề và file đáp án (GĐ9 bước 9.3), không gọi LLM: mỗi bước gợi ý đã
 * có Yêu cầu bước, vùng, khối công thức khi có, và Kiểm chứng gồm điều kiện đạt trên đáp án, chưa đạt trên đề.
 * Giảng viên bỏ chọn bước không cần rồi thêm vào cuối nhóm trang tính của từng bước.
 *
 * Máy chủ có cấu hình AI thì có nút "Viết lời bằng AI" (T5.5): AI viết lại tên bước, yêu cầu bước, gợi ý cấp
 * 1–2 trên đúng khung đó (không đổi khối, điều kiện, thứ tự). Trường AI viết không đạt kiểm tra giữ lời gợi ý.
 */
export function SuggestStepsDialog({
  exerciseId,
  defaultSheet,
  onApply,
  onClose,
}: {
  exerciseId: string;
  defaultSheet: string;
  /** Trả lỗi (chuỗi) nếu không thêm được. */
  onApply: (steps: StepSuggestion[]) => string | null;
  onClose: () => void;
}) {
  const suggestions = useStepSuggestions(exerciseId);
  const aiStatus = useAiStatus();
  const aiWriting = useAiStepSuggestions(exerciseId);
  const ai = aiWriting.data?.ai;
  // Bước bị bỏ chọn (theo vị trí trong danh sách gợi ý); mặc định chọn hết
  const [unchecked, setUnchecked] = useState<ReadonlySet<number>>(new Set());
  const [error, setError] = useState<string | null>(null);
  // Cùng khung, cùng thứ tự: chỉ số bỏ chọn vẫn đúng khi đổi qua lại giữa lời gợi ý và lời AI viết
  const steps = aiWriting.data?.steps ?? suggestions.data?.steps ?? [];
  const skipped = suggestions.data?.skipped ?? [];
  const chosen = steps.filter((_, i) => !unchecked.has(i));

  function toggle(index: number) {
    setUnchecked((current) => {
      const next = new Set(current);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  }

  function apply() {
    setError(onApply(chosen));
  }

  return (
    <Modal
      title="Gợi ý bước từ đề và đáp án"
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Hủy
          </button>
          <button type="button" className="btn btn--primary" disabled={chosen.length === 0} onClick={apply}>
            Thêm {chosen.length} bước
          </button>
        </>
      }
    >
      <p className="small muted">
        So file đề với file đáp án của bài: mỗi loại việc của từng bảng thành một bước (định dạng kiểu dữ liệu
        trước khi nhập), điều kiện kiểm chứng đã thử đạt trên đáp án và chưa đạt trên đề. Bước được thêm vào
        cuối nhóm trang tính của nó; sau đó viết gợi ý cấp 1–2 và sửa lời yêu cầu cho hợp bài.
      </p>
      <ErrorAlert error={suggestions.error} title="Chưa lấy được gợi ý" />
      {aiStatus.data?.available && (suggestions.data?.steps.length ?? 0) > 0 && (
        <div className="suggest-ai">
          {ai ? (
            <>
              <Alert kind="info">
                AI ({ai.model}) đã viết lời cho {ai.written}/{steps.length} bước trong{" "}
                {Math.max(1, Math.round(ai.duration_ms / 1000))} giây: tên bước, yêu cầu, gợi ý cấp 1–2. Khối
                thao tác và điều kiện kiểm chứng giữ nguyên. Đọc lại lời trước khi lưu.
              </Alert>
              {ai.notes.length > 0 && (
                <details className="suggest-skipped">
                  <summary>{ai.notes.length} chỗ giữ lời gợi ý</summary>
                  <ul className="small">
                    {ai.notes.map((note, index) => (
                      <li key={index}>{note}</li>
                    ))}
                  </ul>
                </details>
              )}
              <button type="button" className="btn btn--small" onClick={() => aiWriting.reset()}>
                Dùng lời gợi ý gốc
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn--small"
              disabled={aiWriting.isPending}
              onClick={() => aiWriting.mutate()}
            >
              {aiWriting.isPending ? "AI đang viết lời… (bài dài mất vài chục giây)" : "Viết lời bằng AI"}
            </button>
          )}
          <ErrorAlert error={aiWriting.error} title="AI chưa viết được" />
        </div>
      )}
      {error && <Alert kind="error">{error}</Alert>}
      {suggestions.isLoading && <p className="small muted">Đang so đề và đáp án…</p>}
      {suggestions.data && suggestions.data.total_changes === 0 && (
        <p className="small muted">
          File đề và file đáp án không khác nhau (bài quan sát, tương tác): soạn bước bằng “Thêm bước”.
        </p>
      )}
      {steps.length > 0 && (
        <ul className="template-list" aria-label="Bước gợi ý">
          {steps.map((item, index) => {
            const criteria = item.step.blocks.reduce(
              (n, block) =>
                n + ("criteria" in block && Array.isArray(block.criteria) ? block.criteria.length : 0),
              0,
            );
            return (
              <li key={item.step.id} className="template-item">
                <label className="suggest-step">
                  <input type="checkbox" checked={!unchecked.has(index)} onChange={() => toggle(index)} />
                  <span>
                    <strong>{item.title}</strong>{" "}
                    <span className="node-config__badge">{TASK_LABELS[item.task]}</span>
                    <span className="small muted">
                      {" "}
                      · trang “{item.sheet ?? defaultSheet}” · {criteria} điều kiện
                    </span>
                    {ai && <span className="small suggest-step__task">{taskText(item)}</span>}
                    <span className="small suggest-step__changes">
                      {item.changes.slice(0, 3).map(changeText).join("; ")}
                      {item.changes.length > 3 && ` và ${String(item.changes.length - 3)} thay đổi khác`}
                    </span>
                  </span>
                </label>
              </li>
            );
          })}
        </ul>
      )}
      {skipped.length > 0 && (
        <details className="suggest-skipped">
          <summary>{skipped.length} thay đổi chưa thành bước</summary>
          <ul className="small">
            {skipped.map((item, index) => (
              <li key={index}>
                [{item.sheet}] {changeText(item)}: {item.reason}
              </li>
            ))}
          </ul>
        </details>
      )}
    </Modal>
  );
}

/** Lời khối Yêu cầu bước (để giảng viên đọc lời AI viết ngay trong danh sách). */
function taskText(item: StepSuggestion): string {
  const task = item.step.blocks.find((block) => block.kind === "task");
  return task && "text" in task ? (task.text ?? "") : "";
}
