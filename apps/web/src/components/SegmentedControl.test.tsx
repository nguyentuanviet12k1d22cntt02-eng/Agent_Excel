import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { SegmentedControl, type SegmentedOption } from "./SegmentedControl";

type Severity = "error" | "info" | "locked";

const OPTIONS: SegmentedOption<Severity>[] = [
  { value: "error", label: "Lỗi, phải sửa" },
  { value: "locked", label: "Không dùng", disabled: true },
  { value: "info", label: "Nhắc nhẹ, vẫn cho qua" },
];

function Harness({ disabled = false }: { disabled?: boolean }) {
  const [value, setValue] = useState<Severity>("error");
  return (
    <SegmentedControl
      label="Mức độ phản hồi"
      options={OPTIONS}
      value={value}
      onChange={setValue}
      disabled={disabled}
    />
  );
}

describe("SegmentedControl", () => {
  test("dùng đúng vai trò radiogroup/radio và đổi giá trị khi bấm", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    expect(screen.getByRole("radiogroup", { name: "Mức độ phản hồi" })).toBeInTheDocument();

    const err = screen.getByRole("radio", { name: "Lỗi, phải sửa" });
    const info = screen.getByRole("radio", { name: "Nhắc nhẹ, vẫn cho qua" });
    const locked = screen.getByRole("radio", { name: "Không dùng" });

    expect(err).toHaveAttribute("aria-checked", "true");
    expect(info).toHaveAttribute("aria-checked", "false");
    expect(locked).toBeDisabled();

    await user.click(info);
    expect(info).toHaveAttribute("aria-checked", "true");
    expect(err).toHaveAttribute("aria-checked", "false");
  });

  test("điều hướng và chọn bằng phím mũi tên, Home, End (bỏ qua mục khóa)", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const err = screen.getByRole("radio", { name: "Lỗi, phải sửa" });
    const info = screen.getByRole("radio", { name: "Nhắc nhẹ, vẫn cho qua" });

    err.focus();
    await user.keyboard("{ArrowRight}");
    expect(info).toHaveFocus();
    expect(info).toHaveAttribute("aria-checked", "true");

    await user.keyboard("{ArrowLeft}");
    expect(err).toHaveFocus();
    expect(err).toHaveAttribute("aria-checked", "true");

    await user.keyboard("{End}");
    expect(info).toHaveFocus();
    expect(info).toHaveAttribute("aria-checked", "true");

    await user.keyboard("{Home}");
    expect(err).toHaveFocus();
    expect(err).toHaveAttribute("aria-checked", "true");
  });

  test("khóa toàn bộ nút khi disabled=true", () => {
    render(<Harness disabled />);
    for (const radio of screen.getAllByRole("radio")) {
      expect(radio).toBeDisabled();
    }
  });
});
