import { useId, useState } from "react";

import { Field } from "@/components/Field";
import { Modal } from "@/components/Modal";
import { parseRange } from "@/lib/a1";

import { groupLabel, newGroupOptions } from "./authoring";
import type { NewStep, SheetStepGroup } from "./authoring";

export function AddStepDialog({
  groups,
  sheets,
  activeGroup,
  beforeIndex,
  onAdd,
  onClose,
}: {
  groups: SheetStepGroup[];
  sheets: string[];
  activeGroup: number;
  beforeIndex?: number;
  onAdd: (step: NewStep) => void;
  onClose: () => void;
}) {
  const formId = useId();
  const options = [
    ...groups.map(({ sheet, visit, end, start }, groupIndex) => ({
      sheet,
      groupIndex,
      label:
        activeGroup === groupIndex && beforeIndex !== undefined && beforeIndex < end
          ? `${groupLabel({ sheet, visit })} · trước bước ${String(beforeIndex - start + 1)}`
          : `${groupLabel({ sheet, visit })} · sau bước ${String(end - start)}`,
    })),
    ...newGroupOptions(groups, sheets),
  ];
  const [position, setPosition] = useState(Math.max(0, activeGroup));
  const [title, setTitle] = useState("");
  const [task, setTask] = useState("");
  const [range, setRange] = useState("");
  const [submitted, setSubmitted] = useState(false);

  return (
    <Modal
      title="Thêm bước vào quy trình"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Hủy
          </button>
          <button type="submit" className="btn btn--primary" form={formId}>
            Tạo bước
          </button>
        </>
      }
    >
      <form
        id={formId}
        className="stack"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          setSubmitted(true);
          const option = options[position];
          if (!option || !title.trim() || !task.trim() || (range && !parseRange(range))) return;
          onAdd({
            sheet: option.sheet,
            groupIndex: option.groupIndex,
            title: title.trim(),
            task: task.trim(),
            range,
            ...(option.groupIndex === activeGroup && beforeIndex !== undefined && { beforeIndex }),
          });
        }}
      >
        <Field label="Tên bước" error={submitted && !title.trim() ? "Nhập tên bước." : undefined}>
          {(props) => (
            <input
              {...props}
              required
              maxLength={120}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          )}
        </Field>
        <div className="form-grid">
          <Field label="Trang tính của bước">
            {(props) => (
              <select {...props} value={position} onChange={(e) => setPosition(Number(e.target.value))}>
                {options.map((option, index) => (
                  <option key={index} value={index}>
                    {option.label}
                  </option>
                ))}
              </select>
            )}
          </Field>
          <Field
            label="Vùng ô"
            hint="Để trống nếu bước chỉ bấm nút lệnh, ví dụ In, hoặc chọn cả dòng, cột."
            error={submitted && range && !parseRange(range) ? "Nhập vùng ô hợp lệ." : undefined}
          >
            {(props) => (
              <input
                {...props}
                placeholder="Ví dụ B7 hoặc B16:B17"
                value={range}
                onChange={(e) => setRange(e.target.value.toUpperCase().replace(/\s/g, ""))}
              />
            )}
          </Field>
        </div>
        <Field
          label="Yêu cầu dành cho học viên"
          error={submitted && !task.trim() ? "Nhập yêu cầu của bước." : undefined}
        >
          {(props) => (
            <textarea
              {...props}
              required
              rows={3}
              maxLength={600}
              value={task}
              onChange={(e) => setTask(e.target.value)}
            />
          )}
        </Field>
      </form>
    </Modal>
  );
}
