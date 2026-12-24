/**
 * Hàm thuần cho màn hình duyệt bài AI soạn trên Web (GĐ5): ánh xạ bước trong bản soạn tới gợi ý AI,
 * chọn bước cần xem kế tiếp, dựng dữ liệu nhờ AI viết lại và ghép lời mới vào bước hiện tại.
 */
import type { AuthoringStep, Block } from "./authoring";
import type { AiComposeJob, AiComposeReview, AiRewriteStepOut, AiRewriteStepRequest } from "./scriptApi";
import type { AiStepSuggestion } from "./stepSuggestions";

export type AiReviewState = "checked" | "review" | "seen";

export interface StepRewriteState {
  open: boolean;
  requestText: string;
  pending: boolean;
  result: AiRewriteStepOut | null;
  error: unknown;
  notice: string | null;
}

export const IDLE_REWRITE: StepRewriteState = {
  open: false,
  requestText: "",
  pending: false,
  result: null,
  error: null,
  notice: null,
};

export interface StepReviewInfo {
  /** Thứ tự gợi ý trong `job.result.steps` (từ 0). */
  index: number;
  suggestion: AiStepSuggestion;
  state: AiReviewState;
}

export interface AiStepsSummary {
  total: number;
  checked: number;
  review: number;
}

export interface RewriteDiffRow {
  label: string;
  before: string;
  after: string;
}

export const MAX_REWRITE_REQUEST_LEN = 500;
export const MAX_REWRITE_CHANGES = 50;
export const MAX_REWRITE_SOURCES = 20;
export const MAX_REWRITE_SOURCE_LEN = 1000;
export const MAX_REWRITE_OUTLINE = 200;

/**
 * Ánh xạ từng mã bước đang có trong bản soạn tới gợi ý AI và trạng thái duyệt:
 * - Bước không còn trong `stepIds` thì bỏ qua.
 * - Gợi ý có `status === "checked"` → `"checked"`.
 * - Còn lại (kể cả kết quả cũ chưa có `status`): `seen ? "seen" : "review"`.
 */
export function reviewOfSteps(
  job: AiComposeJob | null | undefined,
  stepIds: readonly string[],
): Map<string, StepReviewInfo> {
  const out = new Map<string, StepReviewInfo>();
  const mapping = job?.review?.steps;
  const suggestions = job?.result?.steps;
  if (!mapping || !suggestions || suggestions.length === 0) return out;
  for (const stepId of stepIds) {
    const entry = mapping[stepId];
    if (!entry) continue;
    const { suggestion: idx, seen } = entry;
    if (!Number.isInteger(idx) || idx < 0 || idx >= suggestions.length) continue;
    const suggestion = suggestions[idx];
    if (!suggestion) continue;
    const state: AiReviewState = suggestion.status === "checked" ? "checked" : seen ? "seen" : "review";
    out.set(stepId, { index: idx, suggestion, state });
  }
  return out;
}

/** Đếm số bước đã kiểm và cần xem từ kết quả AI trả về (kết quả cũ thiếu `status` tính là cần xem). */
export function summarizeAiSteps(steps: readonly AiStepSuggestion[]): AiStepsSummary {
  let checked = 0;
  for (const item of steps) {
    if (item.status === "checked") checked += 1;
  }
  return { total: steps.length, checked, review: steps.length - checked };
}

/**
 * Tìm chỉ số bước ở trạng thái `"review"` đứng sau `currentIndex` (vòng lại đầu danh sách);
 * trả -1 nếu không còn bước nào cần xem.
 */
export function nextReviewStepIndex(
  stepIds: readonly string[],
  reviews: ReadonlyMap<string, StepReviewInfo>,
  currentIndex: number,
): number {
  const total = stepIds.length;
  if (total === 0) return -1;
  const start = currentIndex >= 0 && currentIndex < total ? currentIndex + 1 : 0;
  for (let offset = 0; offset < total; offset += 1) {
    const index = (start + offset) % total;
    const id = stepIds[index];
    if (id && reviews.get(id)?.state === "review") return index;
  }
  return -1;
}

/** Tạo bản `AiComposeReview` mới với cờ `seen` đã đổi cho một bước. */
export function withReviewStepSeen(review: AiComposeReview, stepId: string, seen: boolean): AiComposeReview {
  const current = review.steps[stepId];
  if (!current) return review;
  return {
    steps: {
      ...review.steps,
      [stepId]: { ...current, seen },
    },
  };
}

/** Dựng thân gửi API nhờ AI viết lại một bước, cắt đúng các giới hạn kích thước của máy chủ. */
export function buildRewritePayload(params: {
  step: AuthoringStep;
  sheet: string | null;
  suggestion: AiStepSuggestion;
  allSteps: readonly AuthoringStep[];
  request: string;
}): AiRewriteStepRequest {
  const { step, sheet, suggestion, allSteps, request } = params;
  const changes = suggestion.changes.slice(0, MAX_REWRITE_CHANGES);
  const sources = (suggestion.sources ?? [])
    .map((line) => line.text.trim())
    .filter((text) => text.length > 0)
    .slice(0, MAX_REWRITE_SOURCES)
    .map((text) => text.slice(0, MAX_REWRITE_SOURCE_LEN));
  const outline = allSteps
    .filter((other) => other.id !== step.id)
    .slice(0, MAX_REWRITE_OUTLINE)
    .map((other) => ({ id: other.id, title: other.title ?? "" }));

  return {
    step: { ...step },
    sheet,
    request: request.trim().slice(0, MAX_REWRITE_REQUEST_LEN),
    task: suggestion.task,
    changes,
    sources,
    outline,
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function asString(value: unknown): string | undefined {
  return typeof value === "string" ? value : undefined;
}

function asStringMap(value: unknown): Record<string, string> | undefined {
  if (!isRecord(value)) return undefined;
  const out: Record<string, string> = {};
  for (const [key, entry] of Object.entries(value)) {
    if (typeof entry === "string") out[key] = entry;
  }
  return out;
}

function blocksById(raw: Record<string, unknown>): Map<string, Record<string, unknown>> {
  const map = new Map<string, Record<string, unknown>>();
  if (!Array.isArray(raw.blocks)) return map;
  for (const entry of raw.blocks) {
    if (!isRecord(entry)) continue;
    const id = asString(entry.id);
    if (id) map.set(id, entry);
  }
  return map;
}

function mergeBlock(block: Block, rewritten: Record<string, unknown> | undefined): Block {
  if (!rewritten || rewritten.kind !== block.kind) return block;
  if (block.kind === "task") {
    const text = asString(rewritten.text);
    return text !== undefined ? { ...block, text } : block;
  }
  if (block.kind === "formula") {
    const notes = asStringMap(rewritten.argument_notes);
    return notes !== undefined ? { ...block, argument_notes: notes } : block;
  }
  return block;
}

function mergeHints(
  current: Record<string, Record<string, unknown>> | undefined,
  rawHints: unknown,
): Record<string, Record<string, unknown>> | undefined {
  if (!isRecord(rawHints)) return current;
  let changed = false;
  const next: Record<string, Record<string, unknown>> = { ...(current ?? {}) };
  for (const level of ["1", "2"] as const) {
    const entry = rawHints[level];
    if (!isRecord(entry)) continue;
    const text = asString(entry.text);
    if (text === undefined) continue;
    next[level] = { ...(current?.[level] ?? {}), text };
    changed = true;
  }
  return changed ? next : current;
}

/**
 * Ghép lời AI vừa viết lại vào bước HIỆN TẠI theo đúng mã khối: chỉ cập nhật `title`, chữ của khối `task`,
 * `hints` cấp 1–2 và `argument_notes` của khối `formula`. Các khối khác, điều kiện và phần giảng viên vừa
 * sửa tay trong lúc chờ đều được giữ nguyên.
 */
export function mergeRewrittenStep(
  current: AuthoringStep,
  rewritten: Record<string, unknown>,
): AuthoringStep {
  const byId = blocksById(rewritten);
  const title = asString(rewritten.title);
  const blocks = current.blocks.map((block) => mergeBlock(block, byId.get(block.id)));
  const hints = mergeHints(current.hints, rewritten.hints);
  return {
    ...current,
    ...(title !== undefined ? { title } : {}),
    blocks,
    ...(hints !== undefined ? { hints } : {}),
  };
}

function formatArgumentNotes(notes: Record<string, string> | undefined): string {
  if (!notes) return "";
  return Object.entries(notes)
    .filter(([, text]) => text.trim().length > 0)
    .sort(([a], [b]) => Number(a) - Number(b) || a.localeCompare(b))
    .map(([pos, text]) => `Tham số ${pos}: ${text}`)
    .join("\n");
}

function hintText(step: AuthoringStep, level: "1" | "2"): string {
  const entry = step.hints?.[level];
  return entry && typeof entry.text === "string" ? entry.text : "";
}

/** So sánh từng phần có thay đổi giữa bước hiện tại và bản AI viết lại để hiện bảng Cũ | Mới. */
export function rewriteDiffRows(
  current: AuthoringStep,
  rewritten: Record<string, unknown>,
): RewriteDiffRow[] {
  const merged = mergeRewrittenStep(current, rewritten);
  const rows: RewriteDiffRow[] = [];

  const oldTitle = current.title ?? "";
  const newTitle = merged.title ?? "";
  if (oldTitle !== newTitle) {
    rows.push({ label: "Tên bước", before: oldTitle, after: newTitle });
  }

  const taskBlocks = current.blocks
    .map((block, index) => ({ block, next: merged.blocks[index] }))
    .filter(
      (
        pair,
      ): pair is {
        block: Extract<Block, { kind: "task" }>;
        next: Extract<Block, { kind: "task" }>;
      } => pair.block.kind === "task" && pair.next?.kind === "task",
    );
  const changedTasks = taskBlocks.filter(({ block, next }) => (block.text ?? "") !== (next.text ?? ""));
  changedTasks.forEach(({ block, next }, index) => {
    rows.push({
      label: changedTasks.length > 1 ? `Yêu cầu ${String(index + 1)}` : "Yêu cầu",
      before: block.text ?? "",
      after: next.text ?? "",
    });
  });

  for (const level of ["1", "2"] as const) {
    const before = hintText(current, level);
    const after = hintText(merged, level);
    if (before !== after) {
      rows.push({ label: `Gợi ý ${level}`, before, after });
    }
  }

  const formulaBlocks = current.blocks
    .map((block, index) => ({ block, next: merged.blocks[index] }))
    .filter(
      (
        pair,
      ): pair is {
        block: Extract<Block, { kind: "formula" }>;
        next: Extract<Block, { kind: "formula" }>;
      } => pair.block.kind === "formula" && pair.next?.kind === "formula",
    );
  const changedNotes = formulaBlocks
    .map(({ block, next }) => ({
      before: formatArgumentNotes(block.argument_notes),
      after: formatArgumentNotes(next.argument_notes),
    }))
    .filter(({ before, after }) => before !== after);
  changedNotes.forEach(({ before, after }, index) => {
    rows.push({
      label: changedNotes.length > 1 ? `Ý nghĩa tham số ${String(index + 1)}` : "Ý nghĩa tham số",
      before,
      after,
    });
  });

  return rows;
}
