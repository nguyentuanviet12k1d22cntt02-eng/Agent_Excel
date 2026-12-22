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
  groups = [],
  groupIndex = 0,
  onSave,
  onClose,
}: {
  step: Step;
  order: number;
  /** Trang tính của các nhóm: chọn nhóm khác để chuyển bước sang đó (dùng được bằng bàn phím). */
  groups?: string[];
  groupIndex?: number;
  onSave: (title: string, groupIndex: number) => void;
  onClose: () => void;
}) {
  const formId = useId();
  const [title, setTitle] = useState(step.title);
  const [group, setGroup] = useState(groupIndex);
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
          onSave(title.trim(), group);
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
        {groups.length > 1 && (
          <Field label="Nhóm trang tính">
            {(props) => (
              <select {...props} value={group} onChange={(e) => setGroup(Number(e.target.value))}>
                {groups.map((sheet, index) => (
                  <option key={`${sheet}-${String(index)}`} value={index}>
                    {sheet}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}
        <p className="muted small">
          Vùng ô và yêu cầu của bước sửa ở thẻ Nội dung (khối Chọn vùng, khối Lời nhắn cho học viên). Chuyển
          bước sang nhóm khác thì vùng mục tiêu của bước chuyển sang trang tính của nhóm đó.
        </p>
      </form>
    </Modal>
  );
}
