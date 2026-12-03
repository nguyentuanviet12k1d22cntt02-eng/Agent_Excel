/** Đưa tài liệu soạn sang bài khác (GĐ9 bước 9.2): đọc file nhập, tên file xuất, ghi vị trí chỗ lệch thành chữ. */
import b22Doc from "@schemas/authoring/v1/examples/b22-chuyen-nguoc.json";
import b22Script from "@schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json";

import type { AuthoringDoc } from "./authoring";
import { describeLocation, editable, exportFile, parseImport, type TransferLocation } from "./transfer";

const doc = () => structuredClone(b22Doc) as AuthoringDoc;
const at = (path: string, range: string | null = "F9"): TransferLocation => ({
  path,
  sheet: "Bài 01",
  range,
  level: "error",
  message: "Trang tính “Bài 01” không có trong file đề.",
});

test("xuất rồi nhập lại được đúng tài liệu soạn", () => {
  const { name, text } = exportFile(doc(), "b22-ham-tinh-tong", "-ban-3");
  expect(name).toBe("b22-ham-tinh-tong-ban-3-tai-lieu-soan.json");
  expect(parseImport(text)).toEqual(doc());
});

test("file nhập không phải tài liệu soạn thì báo bằng chữ", () => {
  expect(parseImport("{")).toBe("File không phải JSON hợp lệ.");
  expect(parseImport("[1]")).toBe("File không phải tài liệu soạn.");
  expect(parseImport(JSON.stringify(b22Script))).toMatch(/kịch bản chạy \(tutor-script\)/);
  expect(parseImport(JSON.stringify({ format: "authoring/1" }))).toBe("Tài liệu soạn thiếu phần bước.");
});

test("vị trí chỗ lệch ghi theo bước, khối, trường", () => {
  const d = doc();
  const title = d.groups[0]?.steps[1]?.title ?? "";
  expect(describeLocation(at("/exercise/sheet"), d)).toBe("Trang tính mở đầu của bài");
  expect(describeLocation(at("/groups/0/sheet"), d)).toBe("Nhóm trang tính 1");
  expect(describeLocation(at("/groups/0/steps/1/blocks/2/criteria/0/range"), d)).toBe(
    `Bước 2 “${title}” · khối 3 · vùng`,
  );
  expect(describeLocation(at("/groups/0/steps/1/blocks/1/from"), d)).toBe(
    `Bước 2 “${title}” · khối 2 · ô nguồn`,
  );
  expect(describeLocation(at("/global_checks/0/range"), d)).toBe("Điều kiện toàn bài 1 · vùng");
});

test("chỉ địa chỉ ô sửa được tại chỗ; trang tính đổi bằng bảng trang tính", () => {
  expect(editable(at("/groups/0/steps/0/blocks/1/range"))).toBe(true);
  expect(editable(at("/groups/0/sheet", null))).toBe(false);
  expect(editable(at("/groups/0/steps/0/blocks/1/sheet", null))).toBe(false);
});
