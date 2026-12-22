import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { Tabs, type TabItem } from "./Tabs";

function StatefulInput({ label }: { label: string }) {
  const [text, setText] = useState("");
  return <input aria-label={label} value={text} onChange={(e) => setText(e.target.value)} />;
}

function Harness({ keepMounted = true }: { keepMounted?: boolean }) {
  const [tab, setTab] = useState<"content" | "hints" | "feedback" | "other">("content");
  const items: TabItem<"content" | "hints" | "feedback" | "other">[] = [
    { id: "content", label: "Nội dung", count: 4, content: <StatefulInput label="Ô nội dung" /> },
    { id: "hints", label: "Gợi ý", count: 2, hasError: true, content: <StatefulInput label="Ô gợi ý" /> },
    { id: "feedback", label: "Phản hồi", disabled: true, content: <p>Bị khóa</p> },
    { id: "other", label: "Khác", content: <p>Cài đặt khác</p> },
  ];
  return <Tabs label="Thẻ của bước" items={items} value={tab} onChange={setTab} keepMounted={keepMounted} />;
}

describe("Tabs", () => {
  test("hiện đúng vai trò tablist/tab/tabpanel, số mục và chấm lỗi có chữ cho trình đọc màn hình", () => {
    render(<Harness />);
    expect(screen.getByRole("tablist", { name: "Thẻ của bước" })).toBeInTheDocument();
    const contentTab = screen.getByRole("tab", { name: /Nội dung/ });
    const hintsTab = screen.getByRole("tab", { name: /Gợi ý/ });
    expect(contentTab).toHaveAttribute("aria-selected", "true");
    expect(contentTab).toHaveTextContent("4");
    expect(hintsTab).toHaveAttribute("aria-selected", "false");
    expect(hintsTab).toHaveAccessibleName("Gợi ý 2 (có lỗi cần sửa)");
    expect(screen.getByRole("tabpanel", { name: /Nội dung/ })).toBeVisible();
  });

  test("điều hướng bằng phím mũi tên, Home, End và bỏ qua thẻ bị khóa", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const contentTab = screen.getByRole("tab", { name: /Nội dung/ });
    const hintsTab = screen.getByRole("tab", { name: /Gợi ý/ });
    const otherTab = screen.getByRole("tab", { name: "Khác" });

    contentTab.focus();
    await user.keyboard("{ArrowRight}");
    expect(hintsTab).toHaveFocus();
    expect(hintsTab).toHaveAttribute("aria-selected", "true");

    // Bỏ qua thẻ "Phản hồi" đang disabled
    await user.keyboard("{ArrowRight}");
    expect(otherTab).toHaveFocus();
    expect(otherTab).toHaveAttribute("aria-selected", "true");

    await user.keyboard("{ArrowRight}");
    expect(contentTab).toHaveFocus();

    await user.keyboard("{End}");
    expect(otherTab).toHaveFocus();

    await user.keyboard("{Home}");
    expect(contentTab).toHaveFocus();

    await user.keyboard("{ArrowLeft}");
    expect(otherTab).toHaveFocus();
  });

  test("keepMounted mặc định giữ nguyên chữ đang gõ khi chuyển thẻ rồi quay lại", async () => {
    const user = userEvent.setup();
    render(<Harness keepMounted />);
    const input = screen.getByLabelText("Ô nội dung");
    await user.type(input, "Hàm LEFT");
    await user.click(screen.getByRole("tab", { name: /Gợi ý/ }));
    expect(input).not.toBeVisible();
    await user.click(screen.getByRole("tab", { name: /Nội dung/ }));
    expect(screen.getByLabelText("Ô nội dung")).toHaveValue("Hàm LEFT");
  });

  test("keepMounted=false gỡ panel không chọn khỏi DOM", async () => {
    const user = userEvent.setup();
    render(<Harness keepMounted={false} />);
    await user.type(screen.getByLabelText("Ô nội dung"), "Tạm thời");
    await user.click(screen.getByRole("tab", { name: /Gợi ý/ }));
    expect(screen.queryByLabelText("Ô nội dung")).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /Nội dung/ }));
    expect(screen.getByLabelText("Ô nội dung")).toHaveValue("");
  });
});
