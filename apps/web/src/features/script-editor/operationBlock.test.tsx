/** Khối Thao tác cấu trúc (GĐ4 bước 4.2): dữ liệu, chuỗi thao tác gửi Backend, xem trước và đề xuất Red Flag. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { installFakeApi } from "@/test/fakeApi";
import { EXERCISE_ID } from "@/test/fixtures";
import { signIn } from "@/test/renderApp";

import { type AuthoringDoc, blocksOfNodes, nodesOfStep, operationSequence } from "./authoring";
import { OperationNodeConfig } from "./OperationNodeConfig";
import { nodeProblems } from "./saveReadiness";
import {
  createDefaultNode,
  type OperationNode,
  type StepContentNode,
  summarizeNode,
} from "./stepContentNodes";

const DOC: AuthoringDoc = {
  format: "authoring/1",
  exercise: { sheet: "Bài tập" },
  groups: [
    {
      id: "g1",
      sheet: "Bài tập",
      steps: [
        {
          id: "s1",
          blocks: [
            { id: "b000001", kind: "task", text: "Hiện cột E." },
            { id: "b000002", kind: "range", range: "D2:F10" },
            { id: "b000003", kind: "operation", action: "unhide", axis: "cols", lines: ["E"] },
          ],
        },
        {
          id: "s2",
          blocks: [
            { id: "b000011", kind: "task", text: "Đổi độ rộng." },
            { id: "b000012", kind: "range", range: "I2:J10" },
            { id: "b000013", kind: "lines", axis: "cols", lines: ["I", "J"] },
            { id: "b000014", kind: "operation", action: "resize", axis: "cols", lines: ["I", "J"] },
          ],
        },
      ],
    },
  ],
};

describe("dữ liệu khối thao tác", () => {
  test("khối ↔ node giữ nguyên; số đo của cột không còn trong danh sách bị bỏ", () => {
    const step = DOC.groups[0]!.steps[1]!;
    const nodes = nodesOfStep(step);
    expect(blocksOfNodes(nodes).slice(2)).toEqual(step.blocks.slice(2));
    const op = { ...(nodes[3] as OperationNode), sizes: { I: 14.92, J: 15, K: 9 } };
    expect(blocksOfNodes([op])[0]).toMatchObject({ sizes: { I: 14.92, J: 15 } });
    expect(summarizeNode(op).title).toBe("Đổi kích thước cột I, J");
  });

  test("báo thiếu: chèn nhiều vị trí, đổi kích thước thiếu số đo", () => {
    const base: OperationNode = {
      id: "b1",
      kind: "operation",
      action: "insert",
      axis: "cols",
      lines: ["H", "J"],
      sizes: {},
    };
    expect(nodeProblems(base)[0]?.message).toMatch(/Chèn: chỉ ghi một cột/);
    expect(nodeProblems({ ...base, action: "resize", sizes: { H: 10 } })[0]?.message).toBe(
      "Chưa có kích thước mong đợi của J.",
    );
    expect(nodeProblems({ ...base, action: "delete" })).toEqual([]);
  });

  test("khối mới lấy trục và danh sách của khối Chọn cột/dòng phía trước", () => {
    const nodes = nodesOfStep(DOC.groups[0]!.steps[1]!).slice(0, 3);
    const step = { id: "s2", title: "", task: "", targets: { cells: [] }, checks: [], hints: [] } as never;
    expect(createDefaultNode("operation", nodes, step, ["Bài tập"])).toMatchObject({
      kind: "operation",
      axis: "cols",
      lines: ["I", "J"],
    });
  });

  test("chuỗi thao tác gửi Backend theo thứ tự sơ đồ, bước đang sửa lấy khối chưa lưu", () => {
    const editing = nodesOfStep(DOC.groups[0]!.steps[1]!);
    const changed = editing.map((n) => (n.kind === "operation" ? { ...n, sizes: { I: 14 } } : n));
    expect(operationSequence(DOC, 1, changed, "b000014")).toEqual({
      index: 1,
      operations: [
        { sheet: "Bài tập", operation: { action: "unhide", axis: "cols", lines: ["E"] } },
        {
          sheet: "Bài tập",
          operation: { action: "resize", axis: "cols", lines: ["I", "J"], sizes: { I: 14 } },
        },
      ],
    });
  });
});

function setup(initial: OperationNode, reply: object | Response) {
  const api = installFakeApi();
  api.on("POST", "/exercises/:id/operation-preview", reply);
  signIn();
  const inserted: StepContentNode[] = [];
  let latest = initial;
  function Harness() {
    const [node, setNode] = useState(initial);
    return (
      <OperationNodeConfig
        node={node}
        nodes={[node]}
        errors={{}}
        readOnly={false}
        exerciseId={EXERCISE_ID}
        sequence={() => operationSequence(DOC, 1, [node], node.id)}
        onChange={(next) => {
          latest = next;
          setNode(next);
        }}
        onInsertAfter={(created) => inserted.push(created)}
      />
    );
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <Harness />
    </QueryClientProvider>,
  );
  return { api, inserted, latest: () => latest };
}

const RESIZE: OperationNode = {
  id: "b000014",
  kind: "operation",
  action: "resize",
  axis: "cols",
  lines: ["I", "J"],
  sizes: {},
};

test("xem trạng thái sau thao tác: lấy số đo theo đáp án và thêm Red Flag đề xuất", async () => {
  const user = userEvent.setup();
  const checks = [
    { type: "row_col_size", cols: "I", equals: 14.92, sheet: "Bài tập", description: "Cột I rộng 14,92." },
    { type: "row_col_size", cols: "J", equals: 14.92, sheet: "Bài tập", description: "Cột J rộng 14,92." },
  ];
  const { api, inserted, latest } = setup(RESIZE, {
    sheet: "Bài tập",
    operation: { ...RESIZE, sizes: { I: 14.92, J: 14.92 } },
    changes: [{ kind: "col_width", range: "I:I", before: "8,43", after: "14,92" }],
    checks,
  });
  await user.click(screen.getByRole("button", { name: "Xem trạng thái sau thao tác" }));
  const region = await screen.findByRole("region", { name: "Trạng thái sau thao tác" });
  expect(region).toHaveTextContent("Độ rộng cột I:I (8,43 → 14,92)");
  expect(within(region).getByRole("list", { name: "Điều kiện đề xuất" })).toHaveTextContent(
    "Cột I rộng 14,92.",
  );
  expect(api.callsTo("POST", `/exercises/${EXERCISE_ID}/operation-preview`)[0]?.body).toMatchObject({
    index: 1,
  });

  await user.click(within(region).getByRole("button", { name: "Dùng số đo theo đáp án" }));
  expect(latest().sizes).toEqual({ I: 14.92, J: 14.92 });
  await user.click(within(region).getByRole("button", { name: "Thêm Điểm kiểm tra với 2 điều kiện" }));
  expect(inserted).toEqual([
    expect.objectContaining({
      kind: "checkpoint",
      criteria: checks,
      passMessage: "Đã đổi kích thước đúng cột.",
    }),
  ]);
});

test("thao tác không làm được: báo lỗi của Backend", async () => {
  const user = userEvent.setup();
  setup(
    { ...RESIZE, action: "unhide", lines: ["F"] },
    new Response(
      JSON.stringify({
        code: "operation_invalid",
        message: "Thao tác 2: Cột F đang không ẩn, không cần hiện",
      }),
      {
        status: 422,
        headers: { "Content-Type": "application/problem+json" },
      },
    ),
  );
  await user.click(screen.getByRole("button", { name: "Xem trạng thái sau thao tác" }));
  expect(await screen.findByText(/Cột F đang không ẩn/)).toBeInTheDocument();
});
