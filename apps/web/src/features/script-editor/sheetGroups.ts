import type { Script } from "@/api/types";

export interface SheetStepGroup {
  sheet: string;
  start: number;
  end: number;
}

/** Nhóm các bước liền nhau trong bản cũ theo vùng làm bài chính, giữ nguyên thứ tự thực hiện. */
export function sheetStepGroups(script: Script): SheetStepGroup[] {
  if (script.sheet_groups) {
    let start = 0;
    return script.sheet_groups.map(({ sheet, step_ids }) => {
      const end = start + step_ids.length;
      const group = { sheet, start, end };
      start = end;
      return group;
    });
  }
  const groups: SheetStepGroup[] = [];
  script.steps.forEach((step, index) => {
    const cells = step.targets.cells;
    const primary = cells.find((cell) => cell.role === "target") ?? cells[0];
    const sheet = primary?.sheet ?? script.exercise.sheet;
    const last = groups.at(-1);
    if (last?.sheet === sheet) last.end = index + 1;
    else groups.push({ sheet, start: index, end: index + 1 });
  });
  return groups;
}
