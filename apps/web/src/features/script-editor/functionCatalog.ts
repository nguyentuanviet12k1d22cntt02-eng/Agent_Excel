/**
 * Danh mục hàm Excel trong phạm vi môn học (GĐ5 bước 5.4), đọc thẳng từ dữ liệu dùng chung với excel_core
 * (`data/functions.json`, quyết định D5: chưa cần API `/catalog/functions`). Khối Nhập công thức (5.6) chọn hàm,
 * tham số từ đây.
 */
import catalog from "@excel-data/functions.json";
import { stripAccents } from "@/lib/text";

export type ParameterType = "number" | "range" | "text" | "logical" | "criteria" | "any";

export interface FunctionParameter {
  name: string;
  type: ParameterType;
  description: string;
  optional?: boolean;
  repeat?: boolean;
}

export interface FunctionInfo {
  name: string;
  group: string;
  description: string;
  syntax: string;
  parameters: FunctionParameter[];
}

export const FUNCTION_GROUPS: { id: string; label: string }[] = catalog.groups;
export const FUNCTIONS: FunctionInfo[] = catalog.functions as FunctionInfo[];

const BY_NAME = new Map(FUNCTIONS.map((info) => [info.name, info]));

export function findFunction(name: string): FunctionInfo | undefined {
  return BY_NAME.get(name.trim().toUpperCase());
}

const fold = (text: string) => stripAccents(text).toLowerCase();

/** Tìm theo tên hàm (ưu tiên khớp đầu tên) hoặc theo mô tả tiếng Việt, gõ có dấu hay không dấu đều được. */
export function searchFunctions(query: string, group?: string): FunctionInfo[] {
  const q = fold(query.trim());
  const pool = group ? FUNCTIONS.filter((info) => info.group === group) : FUNCTIONS;
  if (!q) return pool;
  const byName = pool.filter((info) => info.name.toLowerCase().startsWith(q));
  const rest = pool.filter(
    (info) =>
      !byName.includes(info) && (info.name.toLowerCase().includes(q) || fold(info.description).includes(q)),
  );
  return [...byName, ...rest];
}
