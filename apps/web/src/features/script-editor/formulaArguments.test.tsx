/** Tiêu chí "Đúng hàm và tham số" (`formula_arguments`, GĐ5 bước 5.3) trong Red Flag. */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";

import { ArgumentsField } from "./ArgumentsField";
import type { ArgumentSpec } from "./argumentsText";
import { criterionIssues, criterionType, summarizeCriterion } from "./criteriaCatalog";
import { codesForCheckType } from "./scriptSchema";

const LOOKUP = {
  type: "formula_arguments",
  range: "E4:E9",
  function: "VLOOKUP",
  arguments: [
    { position: 1, range: "C4" },
    { position: 2, range: "$H$4:$I$6", absolute: true },
    { position: 3, value: 2 },
    { position: 4, value: false },
  ],
};

test("tiêu chí hợp lệ theo lược đồ, tóm tắt thành lời gọi hàm, có đủ mã lỗi", () => {
  expect(criterionType("formula_arguments")?.label).toBe("Đúng hàm và tham số");
  expect(criterionIssues(LOOKUP)).toEqual([]);
  expect(summarizeCriterion(LOOKUP)).toContain("VLOOKUP(C4, $H$4:$I$6, 2, false)");
  expect(codesForCheckType("formula_arguments")).toContain("argument_not_absolute");
  expect(criterionIssues({ ...LOOKUP, function: "vlookup" }).length).toBeGreaterThan(0);
});

let latest: ArgumentSpec[] = [];

function Harness() {
  const [items, setItems] = useState<ArgumentSpec[]>([{ position: 1, range: "" }]);
  return (
    <ArgumentsField
      label="Tham số"
      value={items}
      onChange={(next) => {
        latest = next;
        setItems(next);
      }}
    />
  );
}

test("nhập vùng có bắt buộc $, thêm tham số giá trị đúng/sai, xóa tham số", async () => {
  const user = userEvent.setup();
  render(<Harness />);
  await user.type(screen.getByLabelText("Vùng của tham số 1"), "$h$4:$i$6");
  await user.click(screen.getByLabelText("Bắt buộc dấu $"));
  await user.click(screen.getByRole("button", { name: "+ Thêm tham số" }));
  await user.selectOptions(screen.getByLabelText("Loại tham số 2"), "boolean");
  expect(latest).toEqual([
    { position: 1, range: "$H$4:$I$6", absolute: true },
    { position: 2, value: false },
  ]);
  await user.click(screen.getByLabelText("Bắt buộc dấu $"));
  expect(latest[0]).toEqual({ position: 1, range: "$H$4:$I$6" });
  await user.click(screen.getByRole("button", { name: "Xóa tham số 1" }));
  expect(latest).toEqual([{ position: 2, value: false }]);
});
