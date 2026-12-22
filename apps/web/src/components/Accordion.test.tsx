import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { Accordion, type AccordionItem } from "./Accordion";

const ITEMS: AccordionItem[] = [
  {
    id: "level-1",
    title: "Cấp 1 · Định hướng",
    summary: "Đọc kỹ yêu cầu của bước",
    badge: <span>Đã viết</span>,
    content: <p>Nội dung cấp 1</p>,
  },
  {
    id: "level-2",
    title: "Cấp 2 · Công cụ",
    summary: "Dùng hàm LEFT",
    hasError: true,
    content: <p>Nội dung cấp 2</p>,
  },
  {
    id: "level-3",
    title: "Cấp 3 · Chỉ vị trí",
    content: <p>Nội dung cấp 3</p>,
  },
];

describe("Accordion", () => {
  test("mặc định thu gọn và mở một mục một lần, ẩn tóm tắt khi mở", async () => {
    const user = userEvent.setup();
    render(<Accordion items={ITEMS} />);
    const first = screen.getByRole("button", { name: /Cấp 1/ });
    const second = screen.getByRole("button", { name: /Cấp 2/ });

    expect(first).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText("Đọc kỹ yêu cầu của bước")).toBeInTheDocument();
    expect(screen.queryByText("Nội dung cấp 1")).not.toBeInTheDocument();

    await user.click(first);
    expect(first).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("region", { name: /Cấp 1/ })).toHaveTextContent("Nội dung cấp 1");
    expect(screen.queryByText("Đọc kỹ yêu cầu của bước")).not.toBeInTheDocument();

    await user.click(second);
    expect(first).toHaveAttribute("aria-expanded", "false");
    expect(second).toHaveAttribute("aria-expanded", "true");
    expect(screen.queryByText("Nội dung cấp 1")).not.toBeInTheDocument();
    expect(screen.getByText("Nội dung cấp 2")).toBeVisible();
  });

  test("chế độ multiple cho phép mở nhiều mục cùng lúc", async () => {
    const user = userEvent.setup();
    render(<Accordion items={ITEMS} multiple defaultOpenIds={["level-1"]} />);
    expect(screen.getByText("Nội dung cấp 1")).toBeVisible();
    await user.click(screen.getByRole("button", { name: /Cấp 2/ }));
    expect(screen.getByText("Nội dung cấp 1")).toBeVisible();
    expect(screen.getByText("Nội dung cấp 2")).toBeVisible();
  });

  test("di chuyển giữa các tiêu đề bằng phím ↑/↓/Home/End và tách nút actions khỏi nút tiêu đề", async () => {
    const user = userEvent.setup();
    const onDelete = vi.fn();
    const items: AccordionItem[] = ITEMS.map((item) =>
      item.id === "level-1"
        ? {
            ...item,
            actions: (
              <button type="button" onClick={onDelete}>
                Xóa mục 1
              </button>
            ),
          }
        : item,
    );
    render(<Accordion items={items} />);
    const first = screen.getByRole("button", { name: /Cấp 1/ });
    const second = screen.getByRole("button", { name: /Cấp 2/ });
    const third = screen.getByRole("button", { name: /Cấp 3/ });

    first.focus();
    await user.keyboard("{ArrowDown}");
    expect(second).toHaveFocus();
    await user.keyboard("{End}");
    expect(third).toHaveFocus();
    await user.keyboard("{Home}");
    expect(first).toHaveFocus();
    await user.keyboard("{ArrowUp}");
    expect(third).toHaveFocus();

    // Bấm nút action không tự mở mục accordion
    await user.click(screen.getByRole("button", { name: "Xóa mục 1" }));
    expect(onDelete).toHaveBeenCalledTimes(1);
    expect(first).toHaveAttribute("aria-expanded", "false");
  });
});
