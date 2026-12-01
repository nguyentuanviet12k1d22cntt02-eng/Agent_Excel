/** Khối Chọn cột/dòng và tùy chọn Quan sát nút (GĐ4 bước 4.1). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { type AuthoringStep, blocksOfNodes, nodesOfStep } from "./authoring";
import { autoActions } from "./hints";
import { linesProblem, parseLines } from "./lines";
import { LinesNodeConfig } from "./LinesNodeConfig";
import { nodeProblems } from "./saveReadiness";
import { type LinesNode, summarizeNode } from "./stepContentNodes";

describe("đọc danh sách cột/dòng", () => {
  test("cột rời, khoảng cột, chữ thường", () => {
    expect(parseLines("d, E h", "cols")).toEqual({ lines: ["D", "E", "H"], invalid: [], duplicated: [] });
    expect(parseLines("D:F, H", "cols").lines).toEqual(["D", "E", "F", "H"]);
    expect(parseLines("Y-AB", "cols").lines).toEqual(["Y", "Z", "AA", "AB"]);
  });

  test("dòng và lỗi: sai trục, khoảng ngược, trùng", () => {
    expect(parseLines("3-5; 8", "rows").lines).toEqual(["3", "4", "5", "8"]);
    expect(parseLines("D, 3", "cols").invalid).toEqual(["3"]);
    expect(parseLines("F:D", "cols").invalid).toEqual(["F:D"]);
    expect(parseLines("D, D:E", "cols")).toMatchObject({ lines: ["D", "E"], duplicated: ["D"] });
    expect(linesProblem([], "rows")).toBe("Chưa nhập dòng cần chọn.");
    expect(linesProblem(["D", "3"], "cols")).toBe("Cột không hợp lệ: 3.");
  });
});

describe("khối trong tài liệu soạn", () => {
  const step: AuthoringStep = {
    id: "s",
    blocks: [
      { id: "b000001", kind: "task", text: "Xóa cột." },
      { id: "b000002", kind: "lines", axis: "cols", lines: ["D", "E", "H"] },
      {
        id: "b000003",
        kind: "ribbon",
        control: "FormatCellsMenu",
        tab: "TabHome",
        label: "Format",
        observe: true,
      },
      {
        id: "b000004",
        kind: "lines",
        axis: "rows",
        lines: ["3"],
        instruction: "Bấm tiêu đề dòng 3.",
      },
    ],
  };

  test("khối ↔ node giữ nguyên, tóm tắt trên sơ đồ", () => {
    const nodes = nodesOfStep(step);
    expect(blocksOfNodes(nodes)).toEqual(step.blocks);
    expect(summarizeNode(nodes[1]!)).toMatchObject({ tag: "Chọn cột/dòng", title: "Cột D, E, H" });
    expect(summarizeNode(nodes[2]!).tag).toBe("Quan sát nút");
    expect(nodeProblems(nodes[1]!)).toEqual([]);
  });

  test("gợi ý cấp 4 tự sinh có thao tác chọn cột/dòng và quan sát nút", () => {
    expect(autoActions(step)).toEqual(["Chọn cột D, E, H.", "Quan sát nút Format.", "Bấm tiêu đề dòng 3."]);
  });
});

let latest: LinesNode | undefined;

function Harness() {
  const [node, setNode] = useState<LinesNode>({
    id: "b000002",
    kind: "lines",
    axis: "cols",
    lines: [],
    instruction: "",
  });
  return (
    <LinesNodeConfig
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

test("biểu mẫu: gõ cột không liền nhau, giữ chữ đang gõ, đổi sang dòng", async () => {
  const user = userEvent.setup();
  render(<Harness />);
  const input = screen.getByLabelText("Các cột cần chọn");
  await user.type(input, "D:E, ");
  expect(input).toHaveValue("D:E, ");
  expect(latest?.lines).toEqual(["D", "E"]);
  await user.type(input, "H");
  expect(latest?.lines).toEqual(["D", "E", "H"]);
  expect(screen.getByText("✓ 3 cột: D, E, H")).toBeInTheDocument();
  await user.type(input, ", 7");
  expect(screen.getByText(/Không đọc được: 7/)).toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText("Chọn theo"), "rows");
  await user.clear(screen.getByLabelText("Các dòng cần chọn"));
  await user.type(screen.getByLabelText("Các dòng cần chọn"), "3-4");
  expect(latest).toMatchObject({ axis: "rows", lines: ["3", "4"] });
});
