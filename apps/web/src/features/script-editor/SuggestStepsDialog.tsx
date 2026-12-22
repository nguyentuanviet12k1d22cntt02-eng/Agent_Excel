import { useState } from "react";

import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Modal } from "@/components/Modal";

import type { GlobalCheck } from "./globalChecks";
import { useStepSuggestions } from "./scriptApi";
import { changeText, TASK_LABELS, type StepSuggestion } from "./stepSuggestions";

/**
 * Gợi ý bước từ chỗ khác nhau giữa file đề và file đáp án (GĐ9 bước 9.3), không gọi LLM: mỗi bước gợi ý đã
 * có Yêu cầu bước, vùng, khối công thức khi có, và Kiểm chứng gồm điều kiện đạt trên đáp án, chưa đạt trên đề.
 * Giảng viên bỏ chọn bước không cần rồi thêm vào cuối nhóm trang tính của từng bước.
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
  onApply: (steps: StepSuggestion[], globalChecks: GlobalCheck[]) => string | null;
  onClose: () => void;
}) {
  const suggestions = useStepSuggestions(exerciseId);
  // Bước bị bỏ chọn (theo vị trí trong danh sách gợi ý); mặc định chọn hết
  const [unchecked, setUnchecked] = useState<ReadonlySet<number>>(new Set());
  const [error, setError] = useState<string | null>(null);
  const steps = suggestions.data?.steps ?? [];
  const skipped = suggestions.data?.skipped ?? [];
  const globalChecks = suggestions.data?.global_checks ?? [];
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
    setError(onApply(chosen, globalChecks));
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
        cuối nhóm trang tính của nó; sau đó đọc lại lời yêu cầu, gợi ý cấp 1–2 và sửa cho hợp bài.
      </p>
      <ErrorAlert error={suggestions.error} title="Chưa lấy được gợi ý" />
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
                    <strong>{item.title}</strong> <span className="badge">{TASK_LABELS[item.task]}</span>
                    <span className="small muted">
                      {" "}
                      · trang “{item.sheet ?? defaultSheet}” · {criteria} điều kiện
                    </span>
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
      {steps.length > 0 && globalChecks.length > 0 && (
        <p className="small muted">
          Thêm kèm {globalChecks.length} điều kiện toàn bài “Dữ liệu gốc không bị sửa”: học viên ghi đè tiêu
          đề hay số liệu của đề thì bị báo. Xem lại ở mục Cả bài.
        </p>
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
