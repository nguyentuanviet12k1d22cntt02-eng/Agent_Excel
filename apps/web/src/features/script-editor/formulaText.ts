/**
 * Dựng công thức của khối Nhập công thức (GĐ5 bước 5.6), giống hệt bộ biên dịch excel_core
 * (`authoring/compile.py`: `argument_text`, `formula_text`) để xem trước trên Web khớp kịch bản thật.
 */
export interface FormulaArgument {
  range?: string;
  absolute?: boolean;
  value?: number | string | boolean;
}

/** Một tham số thành chữ trong công thức; `{}` là tham số để trống; vùng trống thì `null` (chưa nhập). */
export function argumentText(argument: FormulaArgument): string | null {
  if (argument.range !== undefined) {
    const text = argument.range.trim();
    if (!text) return null;
    const bang = text.lastIndexOf("!");
    return bang < 0 ? text.toUpperCase() : text.slice(0, bang + 1) + text.slice(bang + 1).toUpperCase();
  }
  if (argument.value === undefined) return "";
  const value = argument.value;
  if (typeof value === "boolean") return value ? "TRUE" : "FALSE";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : String(value);
  return `"${value.replace(/"/g, '""')}"`;
}

/** Công thức cú pháp tiếng Anh (dấu phẩy); `null` khi còn thiếu hàm hoặc tham số. */
export function formulaText(fn: string | undefined, args: FormulaArgument[], raw?: string): string | null {
  const name = (fn ?? "").trim().toUpperCase();
  if (!name) {
    const text = (raw ?? "").trim();
    if (!text) return null;
    return text.startsWith("=") ? text : `=${text}`;
  }
  const parts: string[] = [];
  for (const argument of args) {
    const text = argumentText(argument);
    if (text === null) return null;
    parts.push(text);
  }
  while (parts.length > 0 && parts[parts.length - 1] === "") parts.pop();
  return `=${name}(${parts.join(",")})`;
}

/** Hiện theo dấu phân cách của máy học viên (máy dùng dấu thập phân "," thì tham số cách nhau ";"). */
export function localFormula(formula: string, separator: "," | ";"): string {
  if (separator === ",") return formula;
  let out = "";
  let quoted: string | null = null;
  for (const ch of formula) {
    if (quoted) {
      if (ch === quoted) quoted = null;
      out += ch;
    } else if (ch === '"' || ch === "'") {
      quoted = ch;
      out += ch;
    } else {
      out += ch === "," ? ";" : ch;
    }
  }
  return out;
}
