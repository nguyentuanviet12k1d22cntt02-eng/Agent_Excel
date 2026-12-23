/** Khối Nhập công thức và Sao chép công thức (GĐ5 bước 5.6). */
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { type AuthoringStep, blocksOfNodes, nodesOfStep } from "./authoring";
import { criterionIssues, summarizeCriterion } from "./criteriaCatalog";
import { formulaText, localFormula } from "./formulaText";
import { autoActions } from "./hints";
import { FillNodeConfig, FormulaNodeConfig } from "./FormulaNodeConfig";
import { nodeProblems } from "./saveReadiness";
import { type FillNode, type FormulaNode, type StepContentNode, summarizeNode } from "./stepContentNodes";

describe("dựng công thức", () => {
  test("giống bộ biên dịch: in hoa địa chỉ, giữ tên trang tính, chuỗi có nháy kép, bỏ tham số trống ở cuối", () => {
    expect(
      formulaText("vlookup", [
        { range: "c4" },
        { range: "'Bảng giá'!$h$4:$i$6" },
        { value: 2 },
        { value: false },
      ]),
    ).toBe("=VLOOKUP(C4,'Bảng giá'!$H$4:$I$6,2,FALSE)");
    expect(formulaText("IF", [{ range: "C9" }, { value: 'Đạt "tốt"' }, {}])).toBe('=IF(C9,"Đạt ""tốt""")');
    expect(formulaText("SUM", [{ range: "" }])).toBeNull();
    expect(formulaText("", [], "C9*D9")).toBe("=C9*D9");
  });

  test("hiện theo dấu phân cách của máy, không đổi dấu phẩy trong chuỗi", () => {
    expect(localFormula('=IF(B2>=5,"Đạt, tốt",ROUND(B2,1))', ";")).toBe('=IF(B2>=5;"Đạt, tốt";ROUND(B2;1))');
    expect(localFormula("=SUM(tbA[[#All],[Giá, VND]],[@[Số '[1']]],2)", ";")).toBe(
      "=SUM(tbA[[#All];[Giá, VND]];[@[Số '[1']]];2)",
    );
  });

  test("khối ↔ node giữ nguyên, tóm tắt và báo thiếu", () => {
    const step: AuthoringStep = {
      id: "s",
      blocks: [
        {
          id: "b000001",
          kind: "formula",
          range: "F9",
          label: "ô Tổng",
          function: "SUM",
          arguments: [{ range: "C9:E9" }],
        },
        { id: "b000002", kind: "fill", from: "F9", range: "F10:F19", method: "copy_paste" },
        { id: "b000003", kind: "formula", range: "G9", formula: "=C9*D9" },
      ],
    };
    const nodes = nodesOfStep(step);
    expect(blocksOfNodes(nodes)).toEqual(step.blocks);
    expect(summarizeNode(nodes[0]!).title).toBe("=SUM(C9:E9)");
    expect(summarizeNode(nodes[1]!).title).toBe("F9 → F10:F19");
    expect(nodeProblems({ ...(nodes[0] as FormulaNode), fn: "", raw: "" })[0]?.message).toBe(
      "Chưa chọn hàm.",
    );
  });
});

function setupFormula(initial: FormulaNode) {
  const inserted: StepContentNode[] = [];
  let latest = initial;
  function Harness() {
    const [node, setNode] = useState(initial);
    return (
      <FormulaNodeConfig
        node={node}
        nodes={[node]}
        errors={{}}
        sheets={["Bang_luong"]}
        readOnly={false}
        onChange={(next) => {
          latest = next;
          setNode(next);
        }}
        onInsertAfter={(created) => inserted.push(created)}
      />
    );
  }
  render(<Harness />);
  return { inserted, latest: () => latest };
}

test("soạn VLOOKUP: tìm hàm không dấu, tham số theo danh mục, cố định $, thêm Red Flag kiểm từng tham số", async () => {
  const user = userEvent.setup();
  const start: FormulaNode = {
    id: "b000010",
    kind: "formula",
    sheet: "Bang_luong",
    range: "E4",
    label: "",
    fn: "",
    args: [],
    raw: "",
    instruction: "",
  };
  const { inserted, latest } = setupFormula(start);
  await user.type(screen.getByLabelText("Hàm"), "theo cot dau");
  const found = screen.getByRole("list", { name: "Hàm tìm được" });
  await user.click(within(found).getByRole("button", { name: "VLOOKUP" }));
  expect(latest().args).toHaveLength(3); // 3 tham số bắt buộc, range_lookup tùy chọn
  await user.type(screen.getByLabelText("Vùng của tham số 1"), "C4");
  await user.type(screen.getByLabelText("Vùng của tham số 2"), "H4:I6");
  await user.click(screen.getAllByLabelText("Cố định $")[1]!);
  await user.selectOptions(screen.getByLabelText("Loại tham số 3"), "number");
  await user.clear(screen.getByLabelText("Giá trị của tham số 3"));
  await user.type(screen.getByLabelText("Giá trị của tham số 3"), "2");
  await user.selectOptions(screen.getByLabelText("Loại tham số 4"), "boolean");
  expect(formulaText(latest().fn, latest().args)).toBe("=VLOOKUP(C4,$H$4:$I$6,2,FALSE)");
  expect(screen.getByRole("heading", { name: "=VLOOKUP(C4,$H$4:$I$6,2,FALSE)" })).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Thêm Điểm kiểm tra công thức" }));
  expect(inserted[0]).toMatchObject({
    kind: "checkpoint",
    range: "E4",
    criteria: [
      {
        type: "formula_arguments",
        function: "VLOOKUP",
        arguments: [
          { position: 1, range: "C4" },
          { position: 2, range: "$H$4:$I$6", absolute: true },
          { position: 3, value: 2 },
          { position: 4, value: false },
        ],
      },
      { type: "value_equals", expected: { from: "solution" } },
    ],
  });
});

test("sao chép công thức: Red Flag kiểm sao chép đồng nhất trên cả ô nguồn và vùng đích", async () => {
  const user = userEvent.setup();
  const inserted: StepContentNode[] = [];
  const node: FillNode = {
    id: "b000020",
    kind: "fill",
    sheet: "Bài 01",
    from: "F9",
    range: "",
    label: "",
    method: "fill_handle",
    instruction: "",
  };
  function Harness() {
    const [current, setCurrent] = useState(node);
    return (
      <FillNodeConfig
        node={current}
        nodes={[current]}
        errors={{}}
        sheets={["Bài 01"]}
        readOnly={false}
        onChange={setCurrent}
        onInsertAfter={(created) => inserted.push(created)}
      />
    );
  }
  render(<Harness />);
  await user.type(screen.getByLabelText("Vùng đích"), "f10:f19");
  await user.click(screen.getByRole("button", { name: "Thêm Điểm kiểm tra sao chép" }));
  expect(inserted[0]).toMatchObject({
    kind: "checkpoint",
    range: "F9:F19",
    criteria: [
      { type: "formula_consistent", range: "F9:F19" },
      { type: "value_equals", range: "F9:F19" },
    ],
  });
});

test("IF lồng AND: chọn hàm con, nhập biểu thức, gợi ý cấp 4 tách nhỏ và Red Flag kiểm hàm con", async () => {
  // GĐ5 bước 5.8
  const user = userEvent.setup();
  const start: FormulaNode = {
    id: "b000030",
    kind: "formula",
    sheet: "Ket_qua",
    range: "D2",
    label: "",
    fn: "IF",
    args: [{ range: "" }, { range: "" }],
    raw: "",
    instruction: "",
  };
  const { inserted, latest } = setupFormula(start);
  await user.selectOptions(screen.getByLabelText("Loại tham số 1"), "call");
  await user.type(screen.getByLabelText("Hàm con của tham số 1"), "and");
  await user.selectOptions(screen.getByLabelText("Loại tham số 1.1"), "expression");
  await user.type(screen.getByLabelText("Biểu thức của tham số 1.1"), "B2>=5");
  await user.click(screen.getByRole("button", { name: "+ Thêm tham số cho hàm con AND" }));
  await user.selectOptions(screen.getByLabelText("Loại tham số 1.2"), "expression");
  await user.type(screen.getByLabelText("Biểu thức của tham số 1.2"), "C2>=5");
  await user.selectOptions(screen.getByLabelText("Loại tham số 2"), "text");
  await user.type(screen.getByLabelText("Giá trị của tham số 2"), "Đạt");
  await user.selectOptions(screen.getByLabelText("Loại tham số 3"), "text");
  await user.type(screen.getByLabelText("Giá trị của tham số 3"), "Chưa đạt");
  expect(formulaText(latest().fn, latest().args)).toBe('=IF(AND(B2>=5,C2>=5),"Đạt","Chưa đạt")');

  const step: AuthoringStep = { id: "s", blocks: blocksOfNodes([latest()]) };
  expect(autoActions(step)).toEqual([
    "Chọn ô D2 rồi gõ =IF(",
    "Gõ hàm con AND(B2>=5,C2>=5) rồi gõ dấu ngăn cách tham số.",
    'Gõ "Đạt" rồi gõ dấu ngăn cách tham số.',
    'Gõ "Chưa đạt" rồi gõ ) và Enter.',
  ]);

  await user.click(screen.getByRole("button", { name: "Thêm Điểm kiểm tra công thức" }));
  const criteria = (inserted[0] as { criteria: Record<string, unknown>[] }).criteria;
  expect(criteria[0]).toMatchObject({
    type: "formula_arguments",
    function: "IF",
    arguments: [
      {
        position: 1,
        call: {
          function: "AND",
          arguments: [
            { position: 1, expression: "B2>=5" },
            { position: 2, expression: "C2>=5" },
          ],
        },
      },
      { position: 2, value: "Đạt" },
      { position: 3, value: "Chưa đạt" },
    ],
  });
  expect(criterionIssues(criteria[0] as never)).toEqual([]); // hợp lệ theo lược đồ v1 ngay trên Web
  expect(summarizeCriterion(criteria[0] as never)).toContain('IF(AND(B2>=5, C2>=5), "Đạt", "Chưa đạt")');
});

test("dẫn từng bước khi gõ: mặc định bật, tắt thì ghi stepwise=false, bật lại thì bỏ trường", async () => {
  const node: FormulaNode = {
    id: "b000001",
    kind: "formula",
    sheet: "",
    range: "F9",
    label: "",
    fn: "SUM",
    args: [{ range: "C9:E9" }],
    raw: "",
    instruction: "",
  };
  const { latest } = setupFormula(node);
  const user = userEvent.setup();
  await user.click(screen.getByRole("button", { name: /Tùy chọn nâng cao/ }));
  const box = screen.getByRole("checkbox", { name: "Dẫn từng bước khi gõ trên Excel" });
  expect(box).toBeChecked();
  await user.click(box);
  expect(latest().stepwise).toBe(false);
  expect(blocksOfNodes([latest()])[0]).toMatchObject({ kind: "formula", stepwise: false });
  await user.click(box);
  expect("stepwise" in latest()).toBe(false);
  expect(blocksOfNodes([latest()])[0]).not.toHaveProperty("stepwise");
});

test("ý nghĩa tham số: AI/phần gợi ý viết sẵn, giảng viên sửa, thêm cho vùng; lời trống không lưu", async () => {
  const step: AuthoringStep = {
    id: "s",
    blocks: [
      {
        id: "b000001",
        kind: "formula",
        range: "E4",
        function: "VLOOKUP",
        arguments: [{ range: "C4" }, { range: "$H$4:$I$6", absolute: true }, { value: 2 }, { value: false }],
        argument_notes: { C4: "cột Chức vụ" },
      },
    ],
  };
  const [node] = nodesOfStep(step) as FormulaNode[];
  expect(blocksOfNodes([node!])).toEqual(step.blocks); // chuyển qua lại giữ nguyên
  const { latest } = setupFormula(node!);
  const user = userEvent.setup();
  const chuc = screen.getByRole("textbox", { name: "Ý nghĩa tham số C4" });
  expect(chuc).toHaveValue("cột Chức vụ");
  await user.clear(chuc);
  await user.type(chuc, "chức vụ cần tra");
  await user.type(screen.getByRole("textbox", { name: "Ý nghĩa tham số $H$4:$I$6" }), "bảng phụ cấp");
  expect(screen.getByRole("textbox", { name: "Ý nghĩa tham số FALSE" })).toHaveValue("");
  expect(blocksOfNodes([latest()])[0]).toMatchObject({
    argument_notes: { C4: "chức vụ cần tra", "$H$4:$I$6": "bảng phụ cấp" },
  });
  await user.click(screen.getByRole("checkbox", { name: /Dẫn từng bước khi gõ/ }));
  expect(screen.queryByRole("textbox", { name: "Ý nghĩa tham số C4" })).toBeNull(); // tắt dẫn thì ẩn
});
