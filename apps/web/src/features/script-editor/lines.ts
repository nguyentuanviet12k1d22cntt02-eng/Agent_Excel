/**
 * Danh sách cột/dòng của khối Chọn cột/dòng (GĐ4 bước 4.1). Giảng viên gõ "D, E, H", "D:F" hoặc "3-5";
 * kết quả là danh sách từng cột (chữ in hoa) hoặc dòng (số), giữ thứ tự gõ, như `guide.select.lines` của v1.
 */
import { colIndex, colLetter } from "@/lib/a1";

export type Axis = "cols" | "rows";

export const AXIS_TEXT: Record<Axis, { one: string; example: string }> = {
  cols: { one: "cột", example: "D, E, H hoặc D:F" },
  rows: { one: "dòng", example: "3, 4, 8 hoặc 3-5" },
};

const ONE: Record<Axis, RegExp> = { cols: /^[A-Z]{1,3}$/, rows: /^[1-9][0-9]{0,6}$/ };
const MAX_COL = 16384; // XFD
const MAX_ROW = 1048576;
const MAX_LINES = 50;

function index(axis: Axis, token: string): number {
  return axis === "cols" ? colIndex(token) : Number(token);
}

function name(axis: Axis, n: number): string {
  return axis === "cols" ? colLetter(n) : String(n);
}

function valid(axis: Axis, token: string): boolean {
  if (!ONE[axis].test(token)) return false;
  const n = index(axis, token);
  return n >= 1 && n <= (axis === "cols" ? MAX_COL : MAX_ROW);
}

export interface ParsedLines {
  lines: string[];
  /** Phần gõ sai (không đúng trục, khoảng ngược, quá 50 cột/dòng). */
  invalid: string[];
  duplicated: string[];
}

export function parseLines(text: string, axis: Axis): ParsedLines {
  const lines: string[] = [];
  const invalid: string[] = [];
  const duplicated: string[] = [];
  for (const raw of text
    .toUpperCase()
    .split(/[\s,;]+/)
    .filter(Boolean)) {
    const [from, to, extra] = raw.split(/[:\-–]/);
    if (extra !== undefined || !from || !valid(axis, from) || (to !== undefined && !valid(axis, to))) {
      invalid.push(raw);
      continue;
    }
    const start = index(axis, from);
    const end = to === undefined ? start : index(axis, to);
    if (end < start || end - start >= MAX_LINES) {
      invalid.push(raw);
      continue;
    }
    for (let n = start; n <= end; n++) {
      const line = name(axis, n);
      if (lines.includes(line)) duplicated.push(line);
      else lines.push(line);
    }
  }
  if (lines.length > MAX_LINES) invalid.push(`quá ${String(MAX_LINES)}`);
  return { lines, invalid, duplicated };
}

/** Lỗi của danh sách đã lưu (khối mở từ tài liệu): sai trục hoặc trùng. */
export function linesProblem(lines: string[], axis: Axis): string | undefined {
  if (lines.length === 0) return `Chưa nhập ${axis === "cols" ? "cột" : "dòng"} cần chọn.`;
  const wrong = lines.filter((line) => !valid(axis, line.toUpperCase()));
  if (wrong.length > 0) return `${axis === "cols" ? "Cột" : "Dòng"} không hợp lệ: ${wrong.join(", ")}.`;
  if (new Set(lines).size !== lines.length) return "Danh sách bị trùng.";
  return undefined;
}

export function formatLines(lines: string[]): string {
  return lines.join(", ");
}
