/**
 * Đưa tài liệu soạn sang bài khác (GĐ9 bước 9.2): xuất/nhập file JSON, sao chép phiên bản sang bài khác. Backend
 * rà trên workbook của bài nhận (`/authoring-transfer-preview`): đổi trang tính, sửa từng địa chỉ rồi rà lại.
 */
import type { components } from "@/api/schema";

import { AUTHORING_FORMAT, flatSteps, type AuthoringDoc } from "./authoring";

export type TransferPreview = Omit<components["schemas"]["AuthoringTransferPreview"], "content"> & {
  content: AuthoringDoc;
};
export type TransferLocation = TransferPreview["locations"][number];

/** Tài liệu soạn đưa vào bài, kèm nguồn để ghi lên hộp thoại ("file b22.json", "bản 3 của bài …"). */
export interface TransferSource {
  doc: AuthoringDoc;
  label: string;
}

/** Tên file xuất và nội dung JSON (đọc lại được bằng Nhập JSON). */
export function exportFile(doc: AuthoringDoc, code: string, suffix = ""): { name: string; text: string } {
  return { name: `${code}${suffix}-tai-lieu-soan.json`, text: `${JSON.stringify(doc, null, 2)}\n` };
}

/** Đọc file nhập: phải là tài liệu soạn authoring/1. Trả lỗi bằng chữ cho giảng viên. */
export function parseImport(text: string): AuthoringDoc | string {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return "File không phải JSON hợp lệ.";
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) return "File không phải tài liệu soạn.";
  const doc = data as Partial<AuthoringDoc> & { schema_version?: unknown };
  if (doc.format !== AUTHORING_FORMAT) {
    return doc.schema_version !== undefined
      ? "Đây là kịch bản chạy (tutor-script), không phải tài liệu soạn. Dùng “Xuất tệp kịch bản” trên trang soạn hoặc trang phiên bản."
      : `File không phải tài liệu soạn ${AUTHORING_FORMAT}.`;
  }
  if (!Array.isArray(doc.groups) || typeof doc.exercise !== "object") return "Tài liệu soạn thiếu phần bước.";
  return doc as AuthoringDoc;
}

const STEP = /^\/groups\/(\d+)\/steps\/(\d+)(?:\/blocks\/(\d+))?/;
const FIELD: Record<string, string> = {
  range: "vùng",
  from: "ô nguồn",
  sheet: "trang tính",
  data_range: "vùng dữ liệu",
  print_area: "vùng in",
  title_rows: "dòng lặp lại khi in",
  title_cols: "cột lặp lại khi in",
};

/** "Bước 2 “Sao chép” · khối 3 · vùng", "Điều kiện toàn bài 1 · vùng", "Trang tính mở đầu". */
export function describeLocation(location: TransferLocation, doc: AuthoringDoc): string {
  const field = FIELD[location.path.split("/").at(-1) ?? ""] ?? "địa chỉ";
  if (location.path === "/exercise/sheet") return "Trang tính mở đầu của bài";
  const global = /^\/global_checks\/(\d+)/.exec(location.path);
  if (global) return `Điều kiện toàn bài ${String(Number(global[1]) + 1)} · ${field}`;
  const group = /^\/groups\/(\d+)\/sheet$/.exec(location.path);
  if (group) return `Nhóm trang tính ${String(Number(group[1]) + 1)}`;
  const match = STEP.exec(location.path);
  if (!match) return field;
  const [g, s] = [Number(match[1]), Number(match[2])];
  const steps = flatSteps(doc);
  const index = steps.findIndex((item) => item.group === g && item.position === s);
  if (index < 0) return field;
  const step = `Bước ${String(index + 1)} “${steps[index]?.step.title ?? ""}”`;
  if (match[3] === undefined) return `${step} · ${field}`;
  return `${step} · khối ${String(Number(match[3]) + 1)} · ${field}`;
}

/** Địa chỉ sửa được tại chỗ (chỗ lệch là một địa chỉ ô, không phải tên trang tính). */
export const editable = (location: TransferLocation) =>
  location.range !== null && location.range !== undefined && !location.path.endsWith("/sheet");
