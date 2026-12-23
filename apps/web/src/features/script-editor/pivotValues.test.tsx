/** Ô nhập số liệu của PivotTable và lời tóm tắt điều kiện. */
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";

import { criteriaForControl, criterionIssues, summarizeCriterion } from "./criteriaCatalog";
import { describeCriterionSentence } from "./criterionSummary";
import { PivotValuesField } from "./PivotValuesField";

const CHECK = {
  type: "pivot_table",
  sheet: "Bài 03",
  range: "L25",
  row_fields: ["Loại sản phẩm", "Tên sản phẩm"],
  values: [{ field: "Doanh thu", function: "sum", label: "Tổng thu" }],
  layout: "tabular",
  total_col: false,
};

test("điều kiện PivotTable hợp lệ và có lời tóm tắt đọc được", () => {
  expect(criterionIssues(CHECK)).toEqual([]);
  const summary = summarizeCriterion(CHECK);
  expect(summary).toContain("hàng Loại sản phẩm, Tên sản phẩm");
  expect(summary).toContain("Tổng Doanh thu ghi “Tổng thu”");
  expect(summary).toContain("không cột Grand Total");
  expect(describeCriterionSentence(CHECK)).toMatch(/^PivotTable ở L25/);
  expect(describeCriterionSentence({ ...CHECK, exists: false })).toBe("Không còn PivotTable ở L25");
});

test("nút PivotTable trên Ribbon gợi ý sẵn điều kiện", () => {
  const scope = { sheet: "Bài 03", range: "L25" };
  expect(criteriaForControl("InsertPivotTableDropdown", scope)[0]?.type).toBe("pivot_table");
  expect(criteriaForControl("PivotTableLayoutShowInTabularForm", scope)[0]).toMatchObject({
    layout: "tabular",
  });
});

test("thêm, sửa, xóa số liệu; bỏ trống cách tính và tên hiển thị thì không ghi vào điều kiện", () => {
  const onChange = vi.fn();
  const { rerender } = render(<PivotValuesField label="Số liệu" value={undefined} onChange={onChange} />);
  fireEvent.click(screen.getByRole("button", { name: "Thêm số liệu" }));
  expect(onChange).toHaveBeenLastCalledWith([{ field: "", function: "sum" }]);

  const value = [{ field: "Doanh thu", function: "sum", label: "Tổng" }];
  rerender(<PivotValuesField label="Số liệu" value={value} onChange={onChange} />);
  fireEvent.change(screen.getByLabelText("Cách tính của số liệu 1"), { target: { value: "" } });
  expect(onChange).toHaveBeenLastCalledWith([{ field: "Doanh thu", label: "Tổng" }]);
  fireEvent.change(screen.getByLabelText("Tên hiển thị của số liệu 1"), { target: { value: "" } });
  expect(onChange).toHaveBeenLastCalledWith([{ field: "Doanh thu", function: "sum" }]);
  fireEvent.click(screen.getByRole("button", { name: "Xóa số liệu 1" }));
  expect(onChange).toHaveBeenLastCalledWith(undefined);
});
