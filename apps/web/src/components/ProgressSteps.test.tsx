import { render, screen, within } from "@testing-library/react";

import { ProgressSteps, type ProgressStepItem } from "./ProgressSteps";

const STEPS: ProgressStepItem[] = [
  { id: "compose", label: "Soạn", state: "done" },
  { id: "preview", label: "Chạy thử", state: "current" },
  { id: "submit", label: "Gửi duyệt", state: "upcoming" },
  { id: "approve", label: "Duyệt", state: "upcoming" },
  { id: "publish", label: "Phát hành", state: "upcoming" },
];

describe("ProgressSteps", () => {
  test("hiện đủ 5 chặng, đánh dấu aria-current ở chặng hiện tại, kèm chữ trạng thái và ghi chú", () => {
    render(<ProgressSteps steps={STEPS} note="Học viên chưa thấy bài này" />);
    const region = screen.getByRole("region", { name: "Tiến trình phát hành kịch bản" });
    const items = within(region).getAllByRole("listitem");

    expect(items).toHaveLength(5);
    expect(items[0]).toHaveAttribute("data-state", "done");
    expect(items[0]).toHaveTextContent("Soạn (đã hoàn thành)");
    expect(items[0]).not.toHaveAttribute("aria-current");

    expect(items[1]).toHaveAttribute("data-state", "current");
    expect(items[1]).toHaveAttribute("aria-current", "step");
    expect(items[1]).toHaveTextContent("Chạy thử (đang ở chặng này)");

    expect(items[4]).toHaveAttribute("data-state", "upcoming");
    expect(items[4]).toHaveTextContent("Phát hành (chưa tới)");

    expect(within(region).getByText("Học viên chưa thấy bài này")).toBeInTheDocument();
  });

  test("hiển thị ghi chú tông thành công khi đã phát hành", () => {
    render(
      <ProgressSteps
        steps={STEPS.map((step) => ({ ...step, state: "done" }))}
        note="Học viên đang thấy bản này"
        noteTone="success"
      />,
    );
    const note = screen.getByText("Học viên đang thấy bản này");
    expect(note).toHaveClass("ui-progress__note--success");
  });
});
