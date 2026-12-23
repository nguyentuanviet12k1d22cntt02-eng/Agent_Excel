/** Khối Trong hộp thoại (GĐ6 bước 6.3): danh mục hộp thoại, chuyển khối ↔ node, lời dẫn, biểu mẫu. */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { type AuthoringStep, blocksOfNodes, nodesOfStep } from "./authoring";
import { DIALOGS, dialogInstruction, findDialog } from "./dialogCatalog";
import { DialogNodeConfig } from "./DialogNodeConfig";
import { autoActions } from "./hints";
import { nodeProblems } from "./saveReadiness";
import { createDefaultNode, type DialogNode, summarizeNode } from "./stepContentNodes";

describe("danh mục hộp thoại", () => {
  test("đọc từ dữ liệu dùng chung: các hộp thoại đã kiểm trên Excel thật", () => {
    expect(DIALOGS.map((d) => d.id)).toEqual([
      "FormatCells",
      "Sort",
      "PageSetup",
      "InsertChart",
      "RowHeight",
      "ColumnWidth",
      "CustomFilter",
      "InsertFunction",
      "CreateTable",
      "CreatePivotTable",
      "Print",
    ]);
    expect(findDialog("FormatCells")?.openers[0]).toEqual({
      control: "FormatCellsNumberDialog",
      tab: "TabHome",
    });
  });

  test("lời dẫn mặc định theo tên Excel hiện, như excel_core", () => {
    expect(dialogInstruction("FormatCells", undefined, "category_currency")).toBe(
      "Trong hộp thoại Format Cells, tab Number: chọn Currency.",
    );
    expect(dialogInstruction("FormatCells", undefined, "wrap_text")).toBe(
      "Trong hộp thoại Format Cells, tab Alignment: đánh dấu Wrap text.",
    );
    expect(dialogInstruction("FormatCells", "border", undefined)).toBe(
      "Trong hộp thoại Format Cells, mở tab Border.",
    );
    expect(dialogInstruction("Sort", undefined, "ok")).toBe("Trong hộp thoại Sort: bấm OK.");
    expect(dialogInstruction("Print", undefined, "copies")).toBe("Trong trang Print: đặt Copies.");
    expect(dialogInstruction("FormatCells", "border", "category_currency")).toBeNull();
    expect(dialogInstruction("Khong", undefined, "ok")).toBeNull();
  });
});

describe("khối Trong hộp thoại", () => {
  const step: AuthoringStep = {
    id: "s",
    blocks: [
      { id: "b000001", kind: "dialog", dialog: "FormatCells", control: "category_currency" },
      {
        id: "b000002",
        kind: "dialog",
        dialog: "FormatCells",
        tab: "number",
        control: "decimal_places",
        instruction: "Đặt Decimal places là 2.",
      },
      { id: "b000003", kind: "dialog", dialog: "PageSetup", tab: "page" },
    ],
  };

  test("khối ↔ node giữ nguyên, tóm tắt và cấp 4", () => {
    const nodes = nodesOfStep(step);
    expect(blocksOfNodes(nodes)).toEqual(step.blocks);
    expect(summarizeNode(nodes[0]!)).toEqual({
      tag: "Trong hộp thoại",
      title: "Loại Tiền tệ",
      meta: "Định dạng ô · Số",
    });
    expect(summarizeNode(nodes[2]!).title).toBe("Mở tab Trang");
    expect(autoActions(step)).toEqual([
      "Trong hộp thoại Format Cells, tab Number: chọn Currency.",
      "Đặt Decimal places là 2.",
      "Trong hộp thoại Page Setup, mở tab Page.",
    ]);
  });

  test("báo thiếu hộp thoại, thiếu điều khiển và điều khiển khác tab", () => {
    const node = nodesOfStep(step)[0] as DialogNode;
    expect(nodeProblems(node)).toEqual([]);
    expect(nodeProblems({ ...node, dialog: "Khong" })[0]?.message).toBe("Chưa chọn hộp thoại.");
    expect(nodeProblems({ ...node, control: "" })[0]?.message).toBe(
      "Chọn tab hoặc điều khiển trong hộp thoại.",
    );
    expect(nodeProblems({ ...node, tab: "border" })[0]?.message).toBe("Điều khiển không nằm ở tab đã chọn.");
  });

  test("khối mới lấy cùng hộp thoại với khối Trong hộp thoại đứng trước", () => {
    const previous: DialogNode = { ...(nodesOfStep(step)[2] as DialogNode) };
    const created = createDefaultNode("dialog", [previous], { targets: { cells: [] } } as never, []);
    expect(created).toMatchObject({ kind: "dialog", dialog: "PageSetup", tab: "", control: "" });
  });
});

function setup(initial: DialogNode) {
  let latest = initial;
  function Harness() {
    const [node, setNode] = useState(initial);
    return (
      <DialogNodeConfig
        node={node}
        errors={{}}
        readOnly={false}
        onChange={(next) => {
          latest = next;
          setNode(next);
        }}
      />
    );
  }
  render(<Harness />);
  return () => latest;
}

test("soạn Format Cells → Number → Currency rồi đổi sang Sort", async () => {
  const user = userEvent.setup();
  const latest = setup({
    id: "b000010",
    kind: "dialog",
    dialog: "FormatCells",
    tab: "",
    control: "",
    instruction: "",
  });

  await user.selectOptions(screen.getByLabelText("Tab"), "number");
  const control = screen.getByLabelText("Điều khiển");
  // Chọn tab Number: chỉ còn điều khiển của tab Number và các nút chung (OK, Cancel)
  expect(screen.queryByRole("option", { name: /Gạch chân/ })).toBeNull();
  expect(screen.getByRole("option", { name: "Nút OK — OK" })).toBeInTheDocument();
  await user.selectOptions(control, "category_currency");
  expect(latest()).toMatchObject({ dialog: "FormatCells", tab: "number", control: "category_currency" });
  await user.click(screen.getByRole("button", { name: /Tùy chọn nâng cao/ }));
  expect(
    screen.getByText("Để trống: “Trong hộp thoại Format Cells, tab Number: chọn Currency.”"),
  ).toBeInTheDocument();
  expect(screen.getByRole("option", { name: "Số chữ số thập phân — Decimal places" })).toBeInTheDocument();
  await user.selectOptions(control, "decimal_places");
  expect(screen.getByText("Chỉ hiện sau khi loại tiền tệ.")).toBeInTheDocument();

  // Đổi sang tab khác: điều khiển không thuộc tab đó bị bỏ chọn
  await user.selectOptions(screen.getByLabelText("Tab"), "border");
  expect(latest().control).toBe("");

  // Đổi hộp thoại: bỏ tab và điều khiển; Sort không có tab
  await user.selectOptions(screen.getByLabelText("Hộp thoại"), "Sort");
  expect(latest()).toMatchObject({ dialog: "Sort", tab: "", control: "" });
  expect(screen.queryByLabelText("Tab")).toBeNull();
  await user.selectOptions(screen.getByLabelText("Điều khiển"), "then_by");
  expect(latest().control).toBe("then_by");
});

test("ví dụ định dạng số qua Format Cells mở được trên trình soạn, không có khối chỉ đọc", async () => {
  const { default: doc } = await import("@schemas/authoring/v1/examples/dinh-dang-hop-thoai.json");
  const step = (doc as { groups: { steps: AuthoringStep[] }[] }).groups[0]!.steps[0]!;
  const nodes = nodesOfStep(step);
  expect(nodes.some((node) => node.kind === "locked")).toBe(false);
  expect(nodes.filter((node) => node.kind === "dialog")).toHaveLength(3);
  const dialogs = (blocks: AuthoringStep["blocks"]) => blocks.filter((block) => block.kind === "dialog");
  expect(dialogs(blocksOfNodes(nodes))).toEqual(dialogs(step.blocks));
  expect(autoActions(step).slice(2)).toEqual([
    "Trong hộp thoại Format Cells, tab Number: chọn Currency.",
    "Trong hộp thoại Format Cells, đặt Decimal places là 2.",
    "Trong hộp thoại Format Cells: bấm OK.",
  ]);
});
