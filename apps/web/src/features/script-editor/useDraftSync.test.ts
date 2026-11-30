/** Lịch sử hoàn tác của trình soạn (bước 1.7): tối đa HISTORY_LIMIT lần, chỉ trong bộ nhớ. */
import { act, renderHook } from "@testing-library/react";

import { type AuthoringDoc, emptyDoc } from "./authoring";
import { HISTORY_LIMIT, useDraftSync } from "./useDraftSync";

const rename = (title: string) => (doc: AuthoringDoc) => ({ ...doc, exercise: { ...doc.exercise, title } });

test("giữ tối đa HISTORY_LIMIT lần hoàn tác, sửa mới thì bỏ nhánh làm lại", () => {
  let now = 1_000_000;
  const clock = vi.spyOn(Date, "now").mockImplementation(() => now);
  const { result } = renderHook(() => useDraftSync("bai-thu", null, emptyDoc("Bài", "Sheet1")));
  for (let i = 1; i <= HISTORY_LIMIT + 5; i++) {
    now += 1000; // mỗi lần sửa cách nhau, không gộp
    act(() => result.current.update(rename(`Bài ${String(i)}`)));
  }
  let undone = 0;
  while (result.current.canUndo) {
    act(() => result.current.undo());
    undone++;
  }
  expect(undone).toBe(HISTORY_LIMIT);
  expect(result.current.doc.exercise.title).toBe("Bài 5");
  act(() => result.current.redo());
  expect(result.current.doc.exercise.title).toBe("Bài 6");
  now += 1000;
  act(() => result.current.update(rename("Nhánh mới")));
  expect(result.current.canRedo).toBe(false);
  clock.mockRestore();
});

test("sửa không đổi nội dung thì không ghi lịch sử, không đánh dấu chưa lưu", () => {
  const { result } = renderHook(() => useDraftSync("bai-thu", null, emptyDoc("Bài", "Sheet1")));
  act(() => result.current.update((doc) => ({ ...doc })));
  expect(result.current.canUndo).toBe(false);
  expect(result.current.status).toBe("saved");
});
