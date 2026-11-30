/** Chọn vùng trên lưới xem trước (bước 2.4): kéo chuột, Shift + bấm, bàn phím, file đáp án, sai trang tính. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { installFakeApi } from "@/test/fakeApi";
import { EXERCISE_ID } from "@/test/fixtures";
import { signIn } from "@/test/renderApp";

import { SheetPicker } from "./SheetPicker";

function preview(file: string) {
  return {
    sheet: "Bài 01",
    sheet_names: ["Bài 01", "Bài 02"],
    range: "A1:F10",
    rows: 10,
    cols: 6,
    truncated: false,
    cells: [
      {
        address: "B2",
        text: file === "solution" ? "Đáp án" : "Đề",
        bold: false,
        italic: false,
        number: false,
        wrap: false,
      },
    ],
    merged: [],
    col_widths: {},
    row_heights: {},
    hidden_rows: [],
    hidden_cols: [],
  };
}

function setup(sheet = "Bài 01", range = "") {
  const api = installFakeApi();
  api.on("GET", "/exercises/:id/sheet-preview", (request) =>
    preview(new URL(request.url).searchParams.get("file") ?? "starter"),
  );
  signIn();
  const onPick = vi.fn();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <SheetPicker exerciseId={EXERCISE_ID} sheet={sheet} range={range} readOnly={false} onPick={onPick} />
    </QueryClientProvider>,
  );
  return { api, onPick };
}

const cell = (address: string) => screen.getByRole("button", { name: new RegExp(`^Ô ${address}(:|$)`) });

test("kéo chuột từ ô đầu tới ô cuối chọn đúng vùng (kéo ngược cũng ra vùng chuẩn)", async () => {
  const { onPick } = setup();
  await screen.findByRole("table", { name: /Lưới Bài 01 · đề/ });
  fireEvent.mouseDown(cell("D4"), { button: 0 });
  fireEvent.mouseEnter(cell("C3"));
  fireEvent.mouseEnter(cell("B2"));
  expect(screen.getByText(/Đang chọn B2:D4/)).toBeInTheDocument();
  fireEvent.mouseUp(cell("B2"));
  expect(onPick).toHaveBeenLastCalledWith("B2:D4");
  fireEvent.mouseDown(cell("E5"), { button: 0 });
  fireEvent.mouseUp(cell("E5"));
  expect(onPick).toHaveBeenLastCalledWith("E5");
});

test("Shift + bấm mở rộng từ góc đầu của vùng đang chọn", async () => {
  const { onPick } = setup("Bài 01", "B2");
  await screen.findByRole("table", { name: /Lưới Bài 01/ });
  fireEvent.mouseDown(cell("D6"), { button: 0, shiftKey: true });
  fireEvent.mouseUp(cell("D6"));
  expect(onPick).toHaveBeenLastCalledWith("B2:D6");
});

test("bàn phím: Enter ở ô đầu rồi ô cuối chốt vùng", async () => {
  const { onPick } = setup();
  await screen.findByRole("table", { name: /Lưới Bài 01/ });
  const user = userEvent.setup();
  cell("A1").focus();
  await user.keyboard("{Enter}");
  expect(onPick).toHaveBeenLastCalledWith("A1");
  cell("C2").focus();
  await user.keyboard("{Enter}");
  expect(onPick).toHaveBeenLastCalledWith("A1:C2");
});

test("xem file đáp án; trang tính không có trong file thì báo tại chỗ", async () => {
  const { api } = setup();
  await screen.findByRole("table", { name: /Lưới Bài 01 · đề/ });
  expect(cell("B2")).toHaveTextContent("Đề");
  await userEvent.setup().click(screen.getByRole("button", { name: "File đáp án" }));
  const grid = await screen.findByRole("table", { name: /Lưới Bài 01 · đáp án/ });
  expect(within(grid).getByRole("button", { name: /^Ô B2(:|$)/ })).toHaveTextContent("Đáp án");
  expect(
    api
      .callsTo("GET", `/exercises/${EXERCISE_ID}/sheet-preview`)
      .some((c) => c.search.includes("file=solution")),
  ).toBe(true);
});

test("trang tính sai: báo lỗi và không vẽ lưới; vùng ngoài phần có dữ liệu chỉ nhắc", async () => {
  setup("Bài 9");
  expect(await screen.findByRole("alert")).toHaveTextContent("Trang tính “Bài 9” không có trong file đề");
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
});

test("vùng vượt phần có dữ liệu thì nhắc nhưng vẫn hợp lệ", async () => {
  setup("Bài 01", "A1:H20");
  await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("vượt ra ngoài phần có dữ liệu"));
});

test("lưới chừa thêm ô trống quanh phần có dữ liệu để chọn được vùng học viên sẽ nhập", async () => {
  const { onPick } = setup();
  await screen.findByRole("table", { name: /Lưới Bài 01/ });
  fireEvent.mouseDown(cell("H15"), { button: 0 });
  fireEvent.mouseUp(cell("H15"));
  expect(onPick).toHaveBeenLastCalledWith("H15");
});
