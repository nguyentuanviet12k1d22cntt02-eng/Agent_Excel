import { describe, expect, test } from "vitest";

import schema from "@schemas/tutor-script/v1/tutor-script.schema.json";

import { describeCode, hasCodeDescription } from "./errorCodes";
import { codesForCheckType } from "./scriptSchema";

const CHECK_TYPES = (schema.$defs.check.oneOf as { $ref: string }[]).map((ref) =>
  ref.$ref.replace("#/$defs/check_", ""),
);

describe("danh mục mã lỗi", () => {
  test("mọi mã mà lược đồ liệt kê đều có mô tả tiếng Việt", () => {
    const codes = CHECK_TYPES.flatMap(codesForCheckType);
    expect(codes.length).toBeGreaterThan(50);
    expect(codes.filter((code) => !hasCodeDescription(code))).toEqual([]);
  });

  test("mô tả mã đã biết, mã lạ giữ nguyên", () => {
    expect(describeCode("not_merged")).toBe("Vùng chưa được gộp ô");
    expect(describeCode("magic")).toBe("magic");
  });
});
