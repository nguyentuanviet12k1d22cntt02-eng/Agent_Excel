/** Câu nhắc của trình duyệt khi bỏ trống hoặc nhập sai ô bắt buộc, đổi sang tiếng Việt cho mọi biểu mẫu. */

type FormControl = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;

function isControl(target: EventTarget | null): target is FormControl {
  return (
    target instanceof HTMLInputElement ||
    target instanceof HTMLSelectElement ||
    target instanceof HTMLTextAreaElement
  );
}

export function validationMessage(control: FormControl): string {
  const { validity } = control;
  if (validity.valueMissing) {
    if (control instanceof HTMLSelectElement) return "Hãy chọn một mục.";
    if (control.type === "file") return "Hãy chọn file.";
    if (control.type === "checkbox" || control.type === "radio") return "Hãy đánh dấu ô này.";
    return "Hãy điền ô này.";
  }
  if (validity.typeMismatch && control.type === "email") return "Email chưa đúng (ví dụ ten@truong.edu.vn).";
  if (validity.tooShort && "minLength" in control) return `Nhập ít nhất ${String(control.minLength)} ký tự.`;
  if (validity.rangeUnderflow && "min" in control) return `Nhập số từ ${control.min} trở lên.`;
  if (validity.rangeOverflow && "max" in control) return `Nhập số không quá ${control.max}.`;
  return "Nội dung ô này chưa đúng.";
}

export function installValidationMessages(root: Document = document): void {
  // Sự kiện "invalid" không nổi bọt: phải bắt ở pha capture
  root.addEventListener(
    "invalid",
    ({ target }) => {
      if (!isControl(target)) return;
      target.setCustomValidity("");
      if (!target.validity.valid) target.setCustomValidity(validationMessage(target));
    },
    true,
  );
  const clear = ({ target }: Event) => {
    if (isControl(target)) target.setCustomValidity("");
  };
  root.addEventListener("input", clear, true);
  root.addEventListener("change", clear, true);
}
