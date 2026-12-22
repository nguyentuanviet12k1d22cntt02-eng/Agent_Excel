import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Menu, type MenuItem } from "./Menu";

function renderMenu(overrides: Partial<MenuItem>[] = []) {
  const onSave = vi.fn();
  const onExport = vi.fn();
  const onDiscard = vi.fn();
  const items: MenuItem[] = [
    { id: "save", label: "Lưu ngay", onSelect: onSave, ...overrides[0] },
    { id: "disabled", label: "Tạm khóa", disabled: true, onSelect: vi.fn(), ...overrides[1] },
    { id: "export", label: "Xuất tệp kịch bản", onSelect: onExport, ...overrides[2] },
    { id: "discard", label: "Bỏ bản đang soạn", danger: true, separatorBefore: true, onSelect: onDiscard },
  ];
  render(
    <div>
      <Menu trigger="⋯" triggerLabel="Thao tác khác" items={items} />
      <button type="button">Bên ngoài</button>
    </div>,
  );
  return { onSave, onExport, onDiscard };
}

describe("Menu", () => {
  test("mở bằng click, chọn mục gọi onSelect, đóng menu và trả focus về nút mở", async () => {
    const user = userEvent.setup();
    const { onExport } = renderMenu();
    const trigger = screen.getByRole("button", { name: "Thao tác khác" });
    expect(trigger).toHaveAttribute("aria-haspopup", "menu");
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    await user.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("menu", { name: "Thao tác khác" })).toBeInTheDocument();
    expect(screen.getByRole("separator")).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Lưu ngay" })).toHaveFocus();

    await user.click(screen.getByRole("menuitem", { name: "Xuất tệp kịch bản" }));
    expect(onExport).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });

  test("điều hướng bàn phím ↑/↓/Home/End (bỏ qua mục khóa) và đóng bằng Esc trả focus về nút mở", async () => {
    const user = userEvent.setup();
    const { onDiscard } = renderMenu();
    const trigger = screen.getByRole("button", { name: "Thao tác khác" });
    trigger.focus();

    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("menuitem", { name: "Lưu ngay" })).toHaveFocus();

    // Bỏ qua "Tạm khóa"
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("menuitem", { name: "Xuất tệp kịch bản" })).toHaveFocus();

    await user.keyboard("{End}");
    expect(screen.getByRole("menuitem", { name: "Bỏ bản đang soạn" })).toHaveFocus();

    await user.keyboard("{Home}");
    expect(screen.getByRole("menuitem", { name: "Lưu ngay" })).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();

    // Mở bằng ArrowUp focus ngay mục cuối
    await user.keyboard("{ArrowUp}");
    expect(screen.getByRole("menuitem", { name: "Bỏ bản đang soạn" })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(onDiscard).toHaveBeenCalledTimes(1);
    expect(trigger).toHaveFocus();
  });

  test("bấm ra ngoài thì đóng menu", async () => {
    const user = userEvent.setup();
    renderMenu();
    await user.click(screen.getByRole("button", { name: "Thao tác khác" }));
    expect(screen.getByRole("menu")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Bên ngoài" }));
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
  });
});
