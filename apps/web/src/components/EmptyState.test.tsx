import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { EmptyState } from "./EmptyState";

describe("EmptyState", () => {
  test("hiện tiêu đề, hướng dẫn và chạy nút hành động ngay", async () => {
    const user = userEvent.setup();
    const onAdd = vi.fn();
    render(
      <EmptyState
        title="Chưa có phản hồi riêng"
        description="Lỗi nào chưa viết riêng thì gia sư dùng câu có sẵn."
        action={
          <button type="button" className="btn btn--primary" onClick={onAdd}>
            Viết phản hồi đầu tiên
          </button>
        }
      />,
    );

    expect(screen.getByText("Chưa có phản hồi riêng")).toBeInTheDocument();
    expect(screen.getByText("Lỗi nào chưa viết riêng thì gia sư dùng câu có sẵn.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Viết phản hồi đầu tiên" }));
    expect(onAdd).toHaveBeenCalledTimes(1);
  });

  test("ẩn biểu tượng khỏi trình đọc màn hình và hỗ trợ chế độ compact", () => {
    const { container } = render(
      <EmptyState title="Chưa có bước nào" compact icon={<svg data-testid="empty-icon" />} />,
    );
    expect(container.firstElementChild).toHaveClass("ui-empty--compact");
    expect(screen.getByTestId("empty-icon").parentElement).toHaveAttribute("aria-hidden", "true");
  });
});
