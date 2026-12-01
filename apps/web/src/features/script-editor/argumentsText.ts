/** Tham số mong đợi của tiêu chí `formula_arguments` (GĐ5 bước 5.3). */
export interface ArgumentSpec {
  position: number;
  range?: string;
  absolute?: boolean;
  value?: number | string | boolean;
}

/** Tóm tắt tiêu chí: "VLOOKUP(C4, $H$4:$I$6, 2, false)". */
export function describeArguments(fn: unknown, args: unknown): string {
  if (typeof fn !== "string" || !Array.isArray(args)) return "";
  const parts = (args as ArgumentSpec[])
    .slice()
    .sort((a, b) => a.position - b.position)
    .map((a) => (a.range !== undefined ? a.range || "…" : JSON.stringify(a.value)));
  return `${fn || "…"}(${parts.join(", ")})`;
}
