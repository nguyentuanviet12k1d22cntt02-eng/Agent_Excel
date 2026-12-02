/** Điều kiện toàn bài (GĐ7 bước 7.2): ghi gọn vào tài liệu soạn, đề xuất vùng giữ dữ liệu từ vùng nguồn. */
import b22Doc from "@schemas/authoring/v1/examples/b22-chuyen-nguoc.json";

import type { AuthoringDoc } from "./authoring";
import { docGlobalChecks, suggestedRanges, withGlobalChecks } from "./globalChecks";

const b22 = () => structuredClone(b22Doc) as AuthoringDoc;

test("ghi điều kiện toàn bài bỏ trường trống; hết điều kiện thì bỏ cả mục", () => {
  const doc = withGlobalChecks(b22(), [
    { type: "is_formula", range: "F9:F19", sheet: "", description: "" },
    { type: "data_unchanged", range: "" },
  ]);
  expect(docGlobalChecks(doc)).toEqual([{ type: "is_formula", range: "F9:F19" }, { type: "data_unchanged" }]);
  expect("global_checks" in withGlobalChecks(doc, [])).toBe(false);
});

test("đề xuất bỏ vùng đã được giữ và vùng chồng lên ô học viên phải làm", () => {
  // b22: C9:E9 nằm trong C9:E19 đang giữ; C9:F19 chồng lên cột Tổng tiền F9:F19 học viên nhập công thức
  expect(suggestedRanges(b22())).toEqual([]);
  const bare = withGlobalChecks(b22(), []);
  expect(suggestedRanges(bare)).toEqual([{ range: "C9:E9", step: 0 }]);
  // Đã thêm điều kiện cho vùng lớn hơn thì vùng nhỏ không còn được đề xuất
  const guarded = withGlobalChecks(bare, [{ type: "data_unchanged", range: "c9:e19" }]);
  expect(suggestedRanges(guarded)).toEqual([]);
  // Giữ công thức không thay cho giữ dữ liệu
  const formula = withGlobalChecks(bare, [{ type: "is_formula", range: "C9:E19" }]);
  expect(suggestedRanges(formula)).toEqual([{ range: "C9:E9", step: 0 }]);
});
