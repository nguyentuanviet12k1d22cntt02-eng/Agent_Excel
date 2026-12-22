import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

import { useFieldReveal } from "./useFieldReveal";

function Form() {
  const { fieldState } = useFieldReveal(true, 0);
  const field = fieldState("fn", "Chưa chọn hàm.", true);
  return (
    <>
      <input aria-label="Hàm" onBlur={field.onBlur} />
      {field.error && <p role="alert">{field.error}</p>}
      <button type="button">SUM</button>
    </>
  );
}

test("rời ô bằng bàn phím thì báo lỗi ngay", () => {
  render(<Form />);
  fireEvent.blur(screen.getByLabelText("Hàm"));
  expect(screen.getByRole("alert")).toHaveTextContent("Chưa chọn hàm.");
});

test("rời ô bằng nhấn chuột vào nút: chỉ báo lỗi sau khi thả chuột để không đẩy nút khỏi con trỏ", async () => {
  render(<Form />);
  const button = screen.getByRole("button", { name: "SUM" });
  fireEvent.pointerDown(button);
  fireEvent.blur(screen.getByLabelText("Hàm"));
  await act(() => new Promise((resolve) => setTimeout(resolve, 20)));
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  fireEvent.pointerUp(button);
  await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
});
