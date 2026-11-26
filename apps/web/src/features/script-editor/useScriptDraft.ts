import { useCallback, useMemo, useState } from "react";

import type { Script, Step } from "@/api/types";

import { sheetStepGroups } from "./sheetGroups";

interface DraftState {
  versionId: string;
  draft: Script;
}

export interface ScriptDraft {
  draft: Script;
  dirty: boolean;
  update: (change: (script: Script) => Script) => void;
  updateStep: (index: number, change: (step: Step) => Step) => void;
  moveStep: (index: number, delta: number) => void;
  removeStep: (index: number) => void;
  reset: () => void;
}

export const MAX_STEPS = 30;

/** Đổi mã hoặc xóa nguồn và đồng bộ mọi nơi đang trích dẫn. */
export function updateReferenceLinks(script: Script, before: string | undefined, after?: string): Script {
  if (!before || before === after) return script;
  const link = (ids: string[] | undefined) => {
    if (!ids?.includes(before)) return ids;
    const next = [...new Set(ids.flatMap((id) => (id === before ? (after ? [after] : []) : [id])))];
    return next.length ? next : undefined;
  };
  return {
    ...script,
    steps: script.steps.map((step) => ({
      ...step,
      reference_ids: link(step.reference_ids),
      hints: step.hints.map((hint) => ({
        ...hint,
        reference_ids: link(hint.reference_ids),
      })) as Step["hints"],
    })),
  };
}

export interface NewStep {
  title: string;
  task: string;
  sheet: string;
  range: string;
  groupIndex: number;
  beforeIndex?: number;
}

/** Chèn bước tại vị trí đã chọn trong nhóm, hoặc mở nhóm mới. */
export function insertStep(script: Script, input: NewStep): Script {
  if (script.steps.length >= MAX_STEPS) return script;
  const groups = sheetStepGroups(script);
  const group = groups[input.groupIndex];
  const index = group
    ? Math.max(group.start, Math.min(input.beforeIndex ?? group.end, group.end))
    : script.steps.length;
  const ids = new Set(script.steps.map((step) => step.id));
  let number = script.steps.length + 1;
  while (ids.has(`step_${String(number)}`)) number++;
  const cell = { sheet: input.sheet, range: input.range, role: "target" } as const;
  const confirmation = {
    type: "observation_only",
    confirm_text: "Thực hiện yêu cầu rồi bấm Đã xong để tiếp tục.",
  };
  const step: Step = {
    id: `step_${String(number)}`,
    title: input.title,
    task: input.task,
    targets: { cells: [cell] },
    checks: [confirmation],
    hints: [
      { level: 1, text: "Đọc yêu cầu của bước trước khi thực hiện." },
      { level: 2, text: "Kiểm tra trang tính và vùng làm bài." },
      { level: 3, text: "Thực hiện trong vùng được khoanh.", highlight: [{ cells: cell }] },
      { level: 4, text: "Thực hiện yêu cầu rồi kiểm tra kết quả.", actions: ["Thực hiện yêu cầu của bước."] },
    ],
  };
  const steps = [...script.steps.slice(0, index), step, ...script.steps.slice(index)];
  const sheetGroups = groups.map(({ sheet, start, end }, i) => {
    const stepIds = script.steps.slice(start, end).map((item) => item.id);
    if (i === input.groupIndex) stepIds.splice(index - start, 0, step.id);
    return { sheet, step_ids: stepIds };
  });
  if (!group) sheetGroups.push({ sheet: input.sheet, step_ids: [step.id] });
  // Kịch bản cũ có thể quay lại cùng trang tính ở một đoạn sau.
  if (new Set(sheetGroups.map(({ sheet }) => sheet)).size !== sheetGroups.length) return { ...script, steps };
  return { ...script, steps, sheet_groups: sheetGroups };
}

export function replaceAt<T>(items: readonly T[], index: number, value: T): T[] {
  return items.map((item, i) => (i === index ? value : item));
}

export function removeAt<T>(items: readonly T[], index: number): T[] {
  return items.filter((_, i) => i !== index);
}

export function move<T>(items: readonly T[], index: number, delta: number): T[] {
  const target = index + delta;
  if (target < 0 || target >= items.length) return [...items];
  const copy = [...items];
  const [item] = copy.splice(index, 1);
  if (item !== undefined) copy.splice(target, 0, item);
  return copy;
}

/** Xóa bước khỏi nhóm và tiêu chí hoàn thành, bỏ các mục đã rỗng. */
export function withoutStep(script: Script, index: number): Script {
  const id = script.steps[index]?.id;
  const criteria = script.completion?.criteria
    ?.map((c) => ({ ...c, step_ids: c.step_ids.filter((s) => s !== id) }))
    .filter((c) => c.step_ids.length > 0);
  const groups = script.sheet_groups
    ?.map((group) => ({ ...group, step_ids: group.step_ids.filter((stepId) => stepId !== id) }))
    .filter((group) => group.step_ids.length > 0);
  return {
    ...script,
    steps: removeAt(script.steps, index),
    ...(script.completion ? { completion: { ...script.completion, criteria } } : {}),
    ...(groups ? { sheet_groups: groups.length > 0 ? groups : undefined } : {}),
  };
}

/** Đổi thứ tự thực hiện trong một nhóm và đồng bộ danh sách mã của nhóm. */
export function moveWithinSheet(script: Script, index: number, delta: number): Script {
  const groups = sheetStepGroups(script);
  const target = index + delta;
  const groupIndex = groups.findIndex(({ start, end }) => index >= start && index < end);
  const group = groups[groupIndex];
  if (!group || delta === 0 || target < group.start || target >= group.end) return script;
  const steps = move(script.steps, index, delta);
  const savedGroup = script.sheet_groups?.[groupIndex];
  if (!script.sheet_groups || !savedGroup) return { ...script, steps };
  return {
    ...script,
    steps,
    sheet_groups: replaceAt(script.sheet_groups, groupIndex, {
      ...savedGroup,
      step_ids: steps.slice(group.start, group.end).map((step) => step.id),
    }),
  };
}

function withStep(script: Script, index: number, step: Step): Script {
  const previousId = script.steps[index]?.id;
  const steps = replaceAt(script.steps, index, step);
  if (step.id === previousId) return { ...script, steps };
  const rename = (id: string) => (id === previousId ? step.id : id);
  const groups = script.sheet_groups?.map((group) => ({ ...group, step_ids: group.step_ids.map(rename) }));
  const criteria = script.completion?.criteria?.map((item) => ({
    ...item,
    step_ids: item.step_ids.map(rename),
  }));
  return {
    ...script,
    steps,
    ...(script.completion ? { completion: { ...script.completion, criteria } } : {}),
    ...(groups ? { sheet_groups: groups } : {}),
  };
}

/**
 * Bản đang sửa của một revision. Mở revision khác thì tự lấy lại nội dung của revision đó (không giữ bản
 * sửa dở của revision cũ). Sửa nhiều chỗ rồi lưu một lần thành revision mới.
 */
export function useScriptDraft(versionId: string, initial: Script): ScriptDraft {
  const [state, setState] = useState<DraftState>({ versionId, draft: initial });
  const draft = state.versionId === versionId ? state.draft : initial;

  const update = useCallback(
    (change: (script: Script) => Script) => {
      setState((prev) => {
        const current = prev.versionId === versionId ? prev.draft : initial;
        return { versionId, draft: change(current) };
      });
    },
    [versionId, initial],
  );

  const dirty = useMemo(
    () => draft !== initial && JSON.stringify(draft) !== JSON.stringify(initial),
    [draft, initial],
  );

  return {
    draft,
    dirty,
    update,
    updateStep: (index, change) => {
      update((s) => withStep(s, index, change(s.steps[index] as Step)));
    },
    moveStep: (index, delta) => {
      update((s) => moveWithinSheet(s, index, delta));
    },
    removeStep: (index) => {
      update((s) => withoutStep(s, index));
    },
    reset: () => {
      setState({ versionId, draft: initial });
    },
  };
}
