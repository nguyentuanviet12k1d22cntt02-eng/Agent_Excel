import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { Drawer } from "./Drawer";
import { Menu } from "./Menu";
import { Modal } from "./Modal";

function Harness({ busy = false }: { busy?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button type="button" onClick={() => setOpen(true)}>
        Mở rộng
      </button>
      <Drawer
        open={open}
        title="Cấu hình chi tiết"
        subtitle="Chọn vùng trên lưới Excel"
        size="wide"
        busy={busy}
        onClose={() => setOpen(false)}
        footer={
          <button type="button" onClick={() => setOpen(false)}>
            Xong
          </button>
        }
      >
        <label>
          Địa chỉ ô
          <input type="text" />
        </label>
      </Drawer>
    </div>
  );
}

describe("Drawer", () => {
  test("mở dạng dialog modal, đưa focus vào bên trong và trả focus về nút mở khi đóng bằng Esc", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const opener = screen.getByRole("button", { name: "Mở rộng" });
    await user.click(opener);

    const dialog = screen.getByRole("dialog", { name: "Cấu hình chi tiết" });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(within(dialog).getByLabelText("Địa chỉ ô")).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
  });

  test("giữ focus bên trong ngăn kéo khi bấm Tab và Shift+Tab", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    await user.click(screen.getByRole("button", { name: "Mở rộng" }));

    const dialog = screen.getByRole("dialog", { name: "Cấu hình chi tiết" });
    const closeBtn = within(dialog).getByRole("button", { name: "Đóng" });
    const input = within(dialog).getByLabelText("Địa chỉ ô");
    const doneBtn = within(dialog).getByRole("button", { name: "Xong" });

    // Thứ tự DOM: closeBtn -> input -> doneBtn; focus ban đầu ở input
    expect(input).toHaveFocus();
    await user.tab();
    expect(doneBtn).toHaveFocus();
    // Tab từ phần tử cuối vòng về phần tử đầu
    await user.tab();
    expect(closeBtn).toHaveFocus();
    // Shift+Tab từ phần tử đầu vòng về phần tử cuối
    await user.tab({ shift: true });
    expect(doneBtn).toHaveFocus();
  });

  test("đóng khi bấm nền tối; khi busy thì khóa đóng bằng Esc và nền", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<Harness busy />);
    await user.click(screen.getByRole("button", { name: "Mở rộng" }));
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.getByRole("dialog")).toBeInTheDocument();

    rerender(<Harness busy={false} />);
    const backdrop = screen.getByRole("dialog").parentElement;
    if (!backdrop) throw new Error("thiếu nền ngăn kéo");
    await user.click(backdrop);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  test("Esc khi Menu bên trong đang mở chỉ đóng Menu, không đóng Drawer", async () => {
    const user = userEvent.setup();
    function WithMenu() {
      const [open, setOpen] = useState(true);
      return (
        <Drawer open={open} title="Ngăn kéo có menu" onClose={() => setOpen(false)}>
          <Menu trigger="Mở menu" items={[{ id: "one", label: "Mục một", onSelect: vi.fn() }]} />
        </Drawer>
      );
    }
    render(<WithMenu />);
    await user.click(screen.getByRole("button", { name: "Mở menu" }));
    expect(screen.getByRole("menu")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Ngăn kéo có menu" })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Ngăn kéo có menu" })).not.toBeInTheDocument();
  });

  test("Modal mở chồng lên Drawer: Esc chỉ đóng Modal, Tab không bị Drawer kéo ngược", async () => {
    const user = userEvent.setup();
    function Stacked() {
      const [drawerOpen, setDrawerOpen] = useState(true);
      const [modalOpen, setModalOpen] = useState(false);
      return (
        <>
          <Drawer open={drawerOpen} title="Ngăn kéo dưới" onClose={() => setDrawerOpen(false)}>
            <button type="button" onClick={() => setModalOpen(true)}>
              Mở hộp thoại
            </button>
          </Drawer>
          {modalOpen && (
            <Modal title="Hộp thoại trên" onClose={() => setModalOpen(false)}>
              <input aria-label="Ô trong hộp thoại" />
              <button type="button">Xác nhận</button>
            </Modal>
          )}
        </>
      );
    }
    render(<Stacked />);
    await user.click(screen.getByRole("button", { name: "Mở hộp thoại" }));
    const modal = screen.getByRole("dialog", { name: "Hộp thoại trên" });
    expect(within(modal).getByLabelText("Ô trong hộp thoại")).toHaveFocus();

    await user.tab();
    expect(within(modal).getByRole("button", { name: "Xác nhận" })).toHaveFocus();

    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Hộp thoại trên" })).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Ngăn kéo dưới" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Mở hộp thoại" })).toHaveFocus();
  });
});
