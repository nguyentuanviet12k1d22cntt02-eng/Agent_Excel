/**
 * Dựng công thức của khối Nhập công thức (GĐ5 bước 5.6), giống hệt bộ biên dịch excel_core
 * (`authoring/compile.py`: `argument_text`, `formula_text`) để xem trước trên Web khớp kịch bản thật.
 */
export interface FormulaArgument {
  range?: string;
  absolute?: boolean;
  value?: number | string | boolean;
  /** Biểu thức như B2>=5 (không có dấu =). */
  expression?: string;
  /** Hàm con (hàm lồng nhau, GĐ5 bước 5.8). */
  call?: FormulaCall;
}

export interface FormulaCall {
  function: string;
  arguments: FormulaArgument[];
}

const FUNCTION_NAME = /^[A-Z][A-Z0-9.]{0,30}$/;

/** Một tham số thành chữ trong công thức; `{}` là tham số để trống; vùng trống thì `null` (chưa nhập). */
export function argumentText(argument: FormulaArgument): string | null {
  if (argument.range !== undefined) {
    const text = argument.range.trim();
    if (!text) return null;
    const bang = text.lastIndexOf("!");
    return bang < 0 ? text.toUpperCase() : text.slice(0, bang + 1) + text.slice(bang + 1).toUpperCase();
  }
  if (argument.expression !== undefined) {
    const text = argument.expression.trim().replace(/^=/, "");
    return text || null;
  }
  if (argument.call !== undefined) return callText(argument.call);
  if (argument.value === undefined) return "";
  const value = argument.value;
  if (typeof value === "boolean") return value ? "TRUE" : "FALSE";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : String(value);
  return `"${value.replace(/"/g, '""')}"`;
}

/** Lời gọi hàm không có dấu =: "AND(B2>=5,C2>=5)"; `null` khi thiếu tên hàm hoặc tham số. */
export function callText(call: FormulaCall): string | null {
  const name = call.function.trim().toUpperCase();
  if (!FUNCTION_NAME.test(name)) return null;
  const parts: string[] = [];
  for (const argument of call.arguments) {
    const text = argumentText(argument);
    if (text === null) return null;
    parts.push(text);
  }
  while (parts.length > 0 && parts[parts.length - 1] === "") parts.pop();
  return `${name}(${parts.join(",")})`;
}

/** Công thức cú pháp tiếng Anh (dấu phẩy); `null` khi còn thiếu hàm hoặc tham số. */
export function formulaText(fn: string | undefined, args: FormulaArgument[], raw?: string): string | null {
  const name = (fn ?? "").trim().toUpperCase();
  if (!name) {
    const text = (raw ?? "").trim();
    if (!text) return null;
    return text.startsWith("=") ? text : `=${text}`;
  }
  const text = callText({ function: name, arguments: args });
  return text === null ? null : `=${text}`;
}

/**
 * Gợi ý cấp 4 tách nhỏ công thức có hàm con (giống `breakdown` của bộ biên dịch): mở hàm ngoài, gõ lần lượt
 * từng tham số, đóng ngoặc. Không có hàm con thì rỗng.
 */
export function breakdown(where: string, name: string, args: FormulaArgument[]): string[] {
  if (!args.some((argument) => argument.call !== undefined)) return [];
  const steps = [`Chọn ${where} rồi gõ =${name}(`];
  for (const [i, argument] of args.entries()) {
    const text = argumentText(argument);
    if (text === null) return [];
    const what =
      argument.call !== undefined
        ? `hàm con ${text}`
        : argument.expression !== undefined
          ? `điều kiện ${text}`
          : text === ""
            ? "(bỏ trống)"
            : text;
    const end = i === args.length - 1 ? " rồi gõ ) và Enter." : " rồi gõ dấu ngăn cách tham số.";
    steps.push(`Gõ ${what}${end}`);
  }
  return steps;
}

/** Hiện theo dấu phân cách của máy học viên (máy dùng dấu thập phân "," thì tham số cách nhau ";"). */
export function localFormula(formula: string, separator: "," | ";"): string {
  if (separator === ",") return formula;
  let out = "";
  let quoted: string | null = null;
  // Ngoặc vuông của Excel Table: chỉ đổi dấu phẩy giữa hai cột "],[", giữ dấu phẩy trong tên cột
  let depth = 0;
  let escaped = false;
  for (const ch of formula) {
    if (depth > 0) {
      out += ch === "," && depth === 1 && out.endsWith("]") ? ";" : ch;
      if (escaped || ch === "'") escaped = !escaped;
      else depth += ch === "[" ? 1 : ch === "]" ? -1 : 0;
    } else if (quoted) {
      if (ch === quoted) quoted = null;
      out += ch;
    } else if (ch === '"' || ch === "'") {
      quoted = ch;
      out += ch;
    } else {
      if (ch === "[") depth = 1;
      out += ch === "," ? ";" : ch;
    }
  }
  return out;
}
