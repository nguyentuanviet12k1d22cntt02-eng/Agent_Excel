import { act, render, screen } from "@testing-library/react";

import { Loading } from "./Loading";

afterEach(() => {
  vi.useRealTimers();
});

test("hiện trạng thái đang tải và chỉ hiện câu máy chủ đang khởi động sau 5 giây", () => {
  vi.useFakeTimers();
  render(<Loading />);
  expect(screen.getByRole("status")).toHaveTextContent("Đang tải…");
  expect(screen.queryByText("Máy chủ đang khởi động, có thể mất khoảng 1 phút")).not.toBeInTheDocument();

  act(() => {
    vi.advanceTimersByTime(4999);
  });
  expect(screen.queryByText("Máy chủ đang khởi động, có thể mất khoảng 1 phút")).not.toBeInTheDocument();

  act(() => {
    vi.advanceTimersByTime(1);
  });
  expect(screen.getByText("Máy chủ đang khởi động, có thể mất khoảng 1 phút")).toBeInTheDocument();
});
