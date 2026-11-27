import { useId, useState } from "react";

import type { Step } from "@/api/types";
import { Field } from "@/components/Field";
import { Modal } from "@/components/Modal";

/**
 * Sửa thông tin riêng của khối bước trên sơ đồ kịch bản. Vùng ô và yêu cầu của bước lấy từ các khối trong
 * sơ đồ nội dung (Chọn vùng, Yêu cầu bước) nên sửa ở đó, không sửa ở đây.
 */
export function EditStepDialog({
  step,
  order,
  onSave,
  onClose,
}: {
  step: Step;
  order: number;
  onSave: (title: string) => void;
  onClose: () => void;
}) {
  const formId = useId();
  const [title, setTitle] = useState(step.title);
  const [submitted, setSubmitted] = useState(false);
  const empty = !title.trim();

  return (
    <Modal
      title={`Sửa bước ${String(order)}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Hủy
          </button>
          <button type="submit" className="btn btn--primary" form={formId}>
            Lưu
          </button>
        </>
      }
    >
      <form
        id={formId}
        className="stack"
        onSubmit={(event) => {
          event.preventDefault();
          setSubmitted(true);
          if (empty) return;
          onSave(title.trim());
        }}
      >
        <Field label="Tên bước" error={submitted && empty ? "Nhập tên bước." : undefined}>
          {(props) => (
            <input
              {...props}
              autoFocus
              maxLength={120}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          )}
        </Field>
        <p className="muted small">
          Vùng ô và yêu cầu của bước sửa trong sơ đồ nội dung (khối Chọn vùng, khối Yêu cầu bước).
        </p>
      </form>
    </Modal>
  );
}
