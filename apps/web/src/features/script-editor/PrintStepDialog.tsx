import { useId, useState } from "react";

import { Field } from "@/components/Field";
import { Modal } from "@/components/Modal";

import type { NewStep, SheetStepGroup } from "./authoring";
import { printStep } from "./printStep";

const MAX_PAGE = 1000;
const MAX_COPIES = 100;

function parse(text: string): number | undefined {
  return text.trim() ? Number(text) : undefined;
}

function invalid(value: number | undefined, max: number): boolean {
  return value !== undefined && !(Number.isInteger(value) && value >= 1 && value <= max);
}

/** Thêm bước in từ mẫu: chọn trang tính, khoảng trang và số bản (để trống nếu đề không yêu cầu). */
export function PrintStepDialog({
  groups,
  sheets,
  activeGroup,
  onAdd,
  onClose,
}: {
  groups: SheetStepGroup[];
  sheets: string[];
  activeGroup: number;
  onAdd: (step: NewStep) => void;
  onClose: () => void;
}) {
  const formId = useId();
  const options = [
    ...groups.map(({ sheet }, groupIndex) => ({ sheet, groupIndex })),
    ...sheets
      .filter((sheet) => !groups.some((group) => group.sheet === sheet))
      .map((sheet) => ({ sheet, groupIndex: -1 })),
  ];
  const [position, setPosition] = useState(Math.max(0, activeGroup));
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [copies, setCopies] = useState("");
  const [submitted, setSubmitted] = useState(false);

  const fromPage = parse(from);
  const toPage = parse(to);
  const copyCount = parse(copies);
  const fromError =
    invalid(fromPage, MAX_PAGE) || (fromPage === undefined && toPage !== undefined)
      ? "Nhập số trang từ 1."
      : undefined;
  const toError =
    invalid(toPage, MAX_PAGE) || (toPage === undefined && fromPage !== undefined)
      ? "Nhập số trang từ 1."
      : fromPage !== undefined && toPage !== undefined && toPage < fromPage
        ? "Phải từ trang đầu trở đi."
        : undefined;
  const copiesError = invalid(copyCount, MAX_COPIES) ? `Nhập số từ 1 đến ${String(MAX_COPIES)}.` : undefined;

  return (
    <Modal
      title="Thêm bước in ra PDF"
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Hủy
          </button>
          <button type="submit" className="btn btn--primary" form={formId}>
            Tạo bước in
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
          if (!option || fromError || toError || copiesError) return;
          onAdd({
            sheet: option.sheet,
            groupIndex: option.groupIndex,
            range: "",
            ...printStep({ fromPage, toPage, copies: copyCount }),
          });
        }}
      >
        <p className="small muted">
          File Excel không lưu thao tác in nên phần gợi ý không thấy được. Ứng dụng Desktop kiểm lúc học viên
          bấm Print.
        </p>
        <Field label="Trang tính cần in">
          {(props) => (
            <select {...props} value={position} onChange={(e) => setPosition(Number(e.target.value))}>
              {options.map((option, index) => (
                <option key={index} value={index}>
                  {option.sheet}
                </option>
              ))}
            </select>
          )}
        </Field>
        <div className="form-grid">
          <Field label="Từ trang" hint="Để trống nếu in hết." error={submitted ? fromError : undefined}>
            {(props) => (
              <input
                {...props}
                type="number"
                min={1}
                value={from}
                onChange={(e) => setFrom(e.target.value)}
              />
            )}
          </Field>
          <Field label="Đến trang" error={submitted ? toError : undefined}>
            {(props) => (
              <input {...props} type="number" min={1} value={to} onChange={(e) => setTo(e.target.value)} />
            )}
          </Field>
          <Field
            label="Số bản"
            hint="Để trống nếu đề không yêu cầu."
            error={submitted ? copiesError : undefined}
          >
            {(props) => (
              <input
                {...props}
                type="number"
                min={1}
                value={copies}
                onChange={(e) => setCopies(e.target.value)}
              />
            )}
          </Field>
        </div>
      </form>
    </Modal>
  );
}
