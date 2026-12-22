/** Khối Chọn trang tính, tùy chọn Thêm trang tính mới (thao tác add_sheet: bấm + rồi đổi tên tab). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { type AuthoringStep, blocksOfNodes, nodesOfStep } from "./authoring";
import { autoActions } from "./hints";
import { NodeConfigPanel } from "./NodeConfigPanel";
import { nodeProblems } from "./saveReadiness";
import { type SheetNode, type StepContentNode, summarizeNode } from "./stepContentNodes";

const SHEET = "Bài làm - Bảng Báo Giá";

describe("khối trong tài liệu soạn", () => {
  const step: AuthoringStep = {
    id: "s",
    blocks: [
      { id: "b000001", kind: "task", text: "Thêm trang tính." },
      { id: "b000002", kind: "range", range: "A1", role: "target", in_guide: false },
      { id: "b000003", kind: "sheet", sheet: SHEET, add: true },
    ],
  };

  test("khối ↔ node giữ cờ add, tóm tắt và lời dẫn cấp 4 như bộ biên dịch", () => {
    const nodes = nodesOfStep(step);
    expect(blocksOfNodes(nodes)).toEqual(step.blocks);
    expect(summarizeNode(nodes[2]!)).toMatchObject({ tag: "Thêm trang tính", title: SHEET });
    expect(autoActions(step)).toEqual([
      `Bấm nút + cạnh các tab ở đáy cửa sổ Excel, nhấp đúp vào tab mới rồi gõ tên ${SHEET}.`,
    ]);
  });

  test("thiếu tên trang mới thì báo đúng việc cần làm", () => {
    const node: SheetNode = { id: "b000003", kind: "sheet", sheet: " ", add: true, instruction: "" };
    expect(nodeProblems(node)).toEqual([{ field: "sheet", message: "Chưa nhập tên trang tính cần thêm." }]);
  });
});

test("chuyển khối sang Thêm trang tính mới rồi gõ tên trang (tên chưa có trong file đề)", async () => {
  const user = userEvent.setup();
  const changes: StepContentNode[] = [];
  function Harness() {
    const [node, setNode] = useState<StepContentNode>({
      id: "b000003",
      kind: "sheet",
      sheet: "",
      instruction: "",
    });
    return (
      <NodeConfigPanel
        stepIndex={0}
        node={node}
        sheets={["Bảng Báo Giá"]}
        readOnly={false}
        onChange={(updated) => {
          changes.push(updated);
          setNode(updated);
        }}
      />
    );
  }
  render(<Harness />);
  expect(screen.getByRole("combobox", { name: "Trang tính cần mở" })).toBeInTheDocument();

  await user.click(screen.getByRole("radio", { name: /Thêm trang tính mới/ }));
  await user.type(screen.getByRole("textbox", { name: "Tên trang tính cần thêm" }), SHEET);
  expect(changes.at(-1)).toMatchObject({ kind: "sheet", add: true, sheet: SHEET });
  await user.click(screen.getByRole("button", { name: /Tùy chọn nâng cao/ }));
  expect(screen.getByRole("textbox", { name: "Lời dẫn" })).toHaveAttribute(
    "placeholder",
    `Bấm nút + cạnh các tab ở đáy cửa sổ Excel, nhấp đúp vào tab mới rồi gõ tên ${SHEET}.`,
  );

  await user.click(screen.getByRole("radio", { name: "Mở trang tính có sẵn" }));
  expect(changes.at(-1)).not.toHaveProperty("add", true);
});
