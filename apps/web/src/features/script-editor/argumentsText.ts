/** Tham số mong đợi của tiêu chí `formula_arguments` (GĐ5 bước 5.3, hàm con và biểu thức từ bước 5.8). */
export interface ArgumentSpec {
  position: number;
  range?: string;
  absolute?: boolean;
  value?: number | string | boolean;
  expression?: string;
  call?: { function: string; arguments: ArgumentSpec[] };
}

function describe(a: ArgumentSpec): string {
  if (a.range !== undefined) return a.range || "…";
  if (a.expression !== undefined) return a.expression || "…";
  if (a.call !== undefined) return describeArguments(a.call.function, a.call.arguments);
  return JSON.stringify(a.value);
}

/** Tóm tắt tiêu chí: "VLOOKUP(C4, $H$4:$I$6, 2, false)", "IF(AND(B2>=5, C2>=5), "Đạt", "Chưa đạt")". */
export function describeArguments(fn: unknown, args: unknown): string {
  if (typeof fn !== "string" || !Array.isArray(args)) return "";
  const parts = (args as ArgumentSpec[])
    .slice()
    .sort((a, b) => a.position - b.position)
    .map(describe);
  return `${fn || "…"}(${parts.join(", ")})`;
}
