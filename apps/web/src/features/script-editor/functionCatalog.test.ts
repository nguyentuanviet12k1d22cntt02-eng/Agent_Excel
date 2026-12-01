import schema from "@schemas/tutor-script/v1/tutor-script.schema.json";

import { findFunction, FUNCTION_GROUPS, FUNCTIONS, searchFunctions } from "./functionCatalog";

describe("danh mục hàm", () => {
  test("nhóm hàm đúng các kỹ năng function_* của lược đồ, mỗi hàm thuộc một nhóm", () => {
    const skills = [...JSON.stringify(schema).matchAll(/"(function_[a-z_]+)"/g)].map((m) => m[1]);
    expect(new Set(FUNCTION_GROUPS.map((g) => g.id))).toEqual(new Set(skills));
    const groups = new Set(FUNCTION_GROUPS.map((g) => g.id));
    expect(FUNCTIONS.every((info) => groups.has(info.group))).toBe(true);
    expect(new Set(FUNCTIONS.map((info) => info.name)).size).toBe(FUNCTIONS.length);
  });

  test("tra theo tên, tham số tùy chọn và lặp lại", () => {
    const lookup = findFunction("vlookup");
    expect(lookup?.parameters.map((p) => [p.name, p.type, p.optional ?? false])).toEqual([
      ["lookup_value", "any", false],
      ["table_array", "range", false],
      ["col_index_num", "number", false],
      ["range_lookup", "logical", true],
    ]);
    expect(findFunction("SUM")?.syntax).toBe("SUM(number1, [number2, ...])");
    expect(findFunction("KHONGCO")).toBeUndefined();
  });

  test("tìm theo đầu tên trước, rồi theo mô tả tiếng Việt gõ không dấu; lọc theo nhóm", () => {
    expect(
      searchFunctions("count")
        .map((f) => f.name)
        .slice(0, 5),
    ).toEqual(["COUNT", "COUNTA", "COUNTBLANK", "COUNTIF", "COUNTIFS"]);
    expect(searchFunctions("lam tron").map((f) => f.name)).toEqual(["ROUND", "ROUNDUP", "ROUNDDOWN", "INT"]);
    expect(searchFunctions("", "function_logical").map((f) => f.name)).toEqual([
      "IF",
      "IFS",
      "AND",
      "OR",
      "NOT",
      "IFERROR",
    ]);
  });
});
