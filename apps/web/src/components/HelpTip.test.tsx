import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { HelpTip } from "./HelpTip";

describe("HelpTip", () => {
  test("mở bằng bàn phím (Enter) và đóng bằng Esc vẫn giữ focus ở nút (?)", async () => {
    const user = userEvent.setup();
    render(
      <div>
        <HelpTip label="Giải thích về điểm kiểm tra">
          <p>Điểm kiểm tra xác nhận học viên đã làm đúng đoạn trước đó.</p>
        </HelpTip>
        <button type="button">Nút khác</button>
      </div>,
    );

    const button = screen.getByRole("button", { name: "Giải thích về điểm kiểm tra" });
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("region")).not.toBeInTheDocument();

    button.focus();
    await user.keyboard("{Enter}");
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("region", { name: "Giải thích về điểm kiểm tra" })).toHaveTextContent(
      "Điểm kiểm tra xác nhận học viên đã làm đúng đoạn trước đó.",
    );

    await user.keyboard("{Escape}");
    expect(button).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("region")).not.toBeInTheDocument();
    expect(button).toHaveFocus();
  });

  test("bấm ra ngoài thì đóng khung giải thích", async () => {
    const user = userEvent.setup();
    render(
      <div>
        <HelpTip label="Giải thích gợi ý">
          <p>Gia sư đưa lần lượt từ cấp 1 đến cấp 4.</p>
        </HelpTip>
        <button type="button">Bên ngoài</button>
      </div>,
    );

    await user.click(screen.getByRole("button", { name: "Giải thích gợi ý" }));
    expect(screen.getByText("Gia sư đưa lần lượt từ cấp 1 đến cấp 4.")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "Bên ngoài" }));
    expect(screen.queryByText("Gia sư đưa lần lượt từ cấp 1 đến cấp 4.")).not.toBeInTheDocument();
  });
});
