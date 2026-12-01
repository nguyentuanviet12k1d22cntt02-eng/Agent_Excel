/** Tiện ích cho tham số của khối Nhập công thức (GĐ5 bước 5.6–5.8). */
import { findFunction } from "./functionCatalog";
import type { FormulaArgument } from "./formulaText";

/** "$H$4:$I$6" ↔ "H4:I6" (giữ tên trang tính). */
export function toggleAbsolute(range: string, absolute: boolean): string {
  const bang = range.lastIndexOf("!");
  const sheet = range.slice(0, bang + 1);
  const address = range.slice(bang + 1).replace(/\$/g, "");
  return sheet + (absolute ? address.replace(/([A-Za-z]+)(\d+)/g, "$$$1$$$2") : address);
}

/** Tham số bắt buộc của hàm theo danh mục (để dựng sẵn dòng khi chọn hàm). */
export function requiredArguments(name: string, current: FormulaArgument[]): FormulaArgument[] {
  const info = findFunction(name);
  const required = info ? info.parameters.filter((p) => !p.optional).length : 1;
  const args = current.slice(0, Math.max(required, current.length));
  while (args.length < required) args.push({ range: "" });
  return args;
}

/** Tham số mong đợi của Red Flag (`formula_arguments`) từ tham số của khối, kể cả hàm con và biểu thức. */
export function expectedArguments(args: FormulaArgument[]): Record<string, unknown>[] {
  return args.flatMap((argument, i): Record<string, unknown>[] => {
    const position = i + 1;
    if (argument.range !== undefined) {
      const range = argument.range.trim();
      return [{ position, range, ...(range.includes("$") ? { absolute: true } : {}) }];
    }
    if (argument.expression !== undefined) return [{ position, expression: argument.expression.trim() }];
    if (argument.call !== undefined) {
      return [
        {
          position,
          call: {
            function: argument.call.function.toUpperCase(),
            arguments: expectedArguments(argument.call.arguments),
          },
        },
      ];
    }
    return argument.value === undefined ? [] : [{ position, value: argument.value }];
  });
}
