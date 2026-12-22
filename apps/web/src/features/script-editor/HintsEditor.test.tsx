/** Biểu mẫu gợi ý 4 cấp (GĐ3 bước 3.2): viết cấp 1–2, xem trước và tự soạn cấp 3–4, cảnh báo của Backend. */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import type { AuthoringIssue, AuthoringStep } from "./authoring";
import { HintsEditor } from "./HintsEditor";
import { stepHint, withHint } from "./hints";

const STEP: AuthoringStep = {
  id: "gop",
  title: "Gộp tiêu đề",
  blocks: [
    { id: "b000001", kind: "task", text: "Gộp B2:F2." },
    { id: "b000002", kind: "range", range: "b2:f2", label: "dòng tiêu đề" },
    { id: "b000003", kind: "range", range: "A1", role: "source", in_guide: false },
    { id: "b000004", kind: "ribbon", control: "MergeCenter", tab: "TabHome", label: "Merge & Center" },
  ],
};

let latest: AuthoringStep = STEP;

function Harness({ issues = [] }: { issues?: AuthoringIssue[] }) {
  const [step, setStep] = useState(STEP);
  return (
    <HintsEditor
      step={step}
      stepIndex={0}
      readOnly={false}
      issues={issues}
      onChange={(level, hint) => {
        latest = withHint(step, level, hint);
        setStep(latest);
      }}
    />
  );
}

function card(level: number) {
  const heading = screen.getByRole("heading", { name: new RegExp(`^Cấp ${String(level)} ·`) });
  const item = heading.closest(".ui-accordion__item");
  if (!item) throw new Error("thiếu thẻ gợi ý");
  return within(item as HTMLElement);
}

async function openLevel(user: ReturnType<typeof userEvent.setup>, level: number) {
  const trigger = screen.getByRole("button", { name: new RegExp(`^Cấp ${String(level)} ·`) });
  if (trigger.getAttribute("aria-expanded") !== "true") await user.click(trigger);
  return card(level);
}

beforeEach(() => {
  latest = STEP;
});

describe("gợi ý 4 cấp", () => {
  test("mặc định mở cấp đầu tiên còn trống", () => {
    render(<Harness />);
    expect(screen.getByRole("button", { name: /^Cấp 1 ·/ })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: /^Cấp 2 ·/ })).toHaveAttribute("aria-expanded", "false");
  });

  test("cấp 1–2 trống báo dùng câu mặc định; gõ vào thì ghi vào tài liệu", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    expect(card(1).getByText(/Còn trống: gia sư dùng câu mặc định/)).toBeInTheDocument();
    await user.type(card(1).getByLabelText("Lời gợi ý cấp 1"), "Tiêu đề nằm giữa bảng.");
    expect(stepHint(latest, 1).text).toBe("Tiêu đề nằm giữa bảng.");
    expect(card(1).queryByText(/Còn trống/)).not.toBeInTheDocument();
    await user.clear(card(1).getByLabelText("Lời gợi ý cấp 1"));
    expect(latest.hints).toBeUndefined();
  });

  test("cấp 3 tự sinh khoanh vùng làm bài và nút, bỏ vùng nguồn", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const level3 = await openLevel(user, 3);
    const marks = level3.getByRole("list", { name: "Vị trí khoanh tự sinh" });
    expect(
      within(marks)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["Vùng B2:F2", "Nút MergeCenter (TabHome)"]);
  });

  test("tắt tự sinh cấp 3 rồi bỏ khoanh vùng ô, chỉ khoanh nút", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const level3 = await openLevel(user, 3);
    await user.click(level3.getByLabelText("Tự sinh từ khối"));
    expect(stepHint(latest, 3)).toMatchObject({ auto: false });
    expect(level3.getByLabelText("Vùng A1")).not.toBeChecked();
    await user.click(level3.getByLabelText("Vùng B2:F2"));
    expect(stepHint(latest, 3).highlight).toEqual([{ ui: { tab: "TabHome", control: "MergeCenter" } }]);
    await user.click(level3.getByLabelText("Vùng A1"));
    expect(stepHint(latest, 3).highlight).toEqual([
      { cells: { range: "A1", role: "source" } },
      { ui: { tab: "TabHome", control: "MergeCenter" } },
    ]);
    await user.click(level3.getByLabelText("Tự sinh từ khối"));
    expect(latest.hints).toBeUndefined();
  });

  test("cấp 4: xem trước thao tác theo thứ tự khối, tắt tự sinh để sửa từng thao tác", async () => {
    const user = userEvent.setup();
    render(<Harness />);
    const level4 = await openLevel(user, 4);
    const list = level4.getByRole("list", { name: "Thao tác tự sinh" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((li) => li.textContent),
    ).toEqual(["Chọn vùng dòng tiêu đề.", "Bấm Merge & Center."]);
    await user.click(level4.getByLabelText("Tự sinh từ khối"));
    expect(stepHint(latest, 4).actions).toEqual(["Chọn vùng dòng tiêu đề.", "Bấm Merge & Center."]);
    await user.clear(level4.getByLabelText("Thao tác 2"));
    await user.type(level4.getByLabelText("Thao tác 2"), "Bấm nút gộp.");
    await user.click(level4.getByRole("button", { name: "+ Thêm thao tác" }));
    await user.type(level4.getByLabelText("Thao tác 3"), "Kiểm tra lại.");
    await user.click(level4.getByRole("button", { name: "Xóa thao tác 1" }));
    expect(stepHint(latest, 4)).toEqual({ auto: false, actions: ["Bấm nút gộp.", "Kiểm tra lại."] });
    await user.type(level4.getByLabelText("Cách làm khác (tùy chọn)"), "Ctrl+1");
    expect(stepHint(latest, 4).alternative).toBe("Ctrl+1");
  });

  test("hiện cảnh báo và lỗi của Backend đúng cấp", async () => {
    const user = userEvent.setup();
    render(
      <Harness
        issues={[
          {
            level: "warning",
            code: "hint_default_text",
            path: "/groups/0/steps/0/hints/2",
            message: "Gợi ý cấp 2 còn trống, đang dùng câu mặc định.",
          },
          {
            level: "error",
            code: "field_missing",
            path: "/groups/0/steps/0/hints/4/actions",
            message: "Thiếu các thao tác của gợi ý cấp 4.",
          },
        ]}
      />,
    );
    expect(card(1).queryByText(/Nên viết lời gợi ý riêng/)).not.toBeInTheDocument();
    const level2 = await openLevel(user, 2);
    expect(level2.getByText(/Nên viết lời gợi ý riêng/)).toBeInTheDocument();
    const level4 = await openLevel(user, 4);
    expect(level4.getByRole("alert")).toHaveTextContent("Thiếu các thao tác của gợi ý cấp 4.");
  });
});
