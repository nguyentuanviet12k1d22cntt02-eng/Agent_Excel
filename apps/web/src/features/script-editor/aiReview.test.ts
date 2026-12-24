/**
 * Kiểm thử các hàm thuần cho màn hình duyệt bài AI soạn (GĐ5): ánh xạ trạng thái duyệt,
 * nhảy bước cần xem, dựng dữ liệu viết lại theo giới hạn và ghép lời mới không mất sửa tay.
 */
import type { AuthoringStep } from "./authoring";
import {
  buildRewritePayload,
  MAX_REWRITE_CHANGES,
  MAX_REWRITE_OUTLINE,
  MAX_REWRITE_REQUEST_LEN,
  MAX_REWRITE_SOURCE_LEN,
  MAX_REWRITE_SOURCES,
  mergeRewrittenStep,
  nextReviewStepIndex,
  reviewOfSteps,
  rewriteDiffRows,
  summarizeAiSteps,
  withReviewStepSeen,
} from "./aiReview";
import type { AiComposeJob } from "./scriptApi";
import type { AiStepSuggestion } from "./stepSuggestions";

function makeSuggestion(overrides: Partial<AiStepSuggestion> = {}): AiStepSuggestion {
  const step: AuthoringStep = {
    id: "s1",
    title: "Tính phụ cấp",
    blocks: [
      { id: "b000001", kind: "task", text: "Tính cột Phụ cấp." },
      { id: "b000002", kind: "range", range: "E4:E10" },
      {
        id: "b000003",
        kind: "formula",
        range: "E4",
        function: "IF",
        arguments: [{ expression: "D4>=10" }, { value: 500 }, { value: 0 }],
        argument_notes: { "1": "điều kiện cũ", "2": "mức hưởng cũ" },
      },
      { id: "b000004", kind: "verify", criteria: [{ type: "is_formula", range: "E4:E10" }] },
    ],
    hints: {
      "1": { text: "Gợi ý 1 cũ", reference_ids: ["ref_1"] },
      "2": { text: "Gợi ý 2 cũ" },
      "3": { text: "Gợi ý 3 giữ nguyên" },
    },
  };
  return {
    sheet: "Bài 01",
    task: "formula",
    title: "Tính phụ cấp",
    changes: [{ sheet: "Bài 01", kind: "formula", range: "E4:E10", before: "", after: "=IF(D4>=10,500,0)" }],
    step,
    status: "review",
    sources: [{ id: "d1", sheet: "Bài 01", text: "Câu 2: Tính cột Phụ cấp." }],
    doubts: ["Chưa rõ mốc tính."],
    ...overrides,
  };
}

function makeJob(
  steps: AiStepSuggestion[],
  reviewSteps?: Record<string, { suggestion: number; seen: boolean }>,
): AiComposeJob {
  return {
    id: "job-1",
    exercise_id: "ex-1",
    user_id: "u-1",
    status: "done",
    phase: "check",
    done_calls: 2,
    total_calls: 2,
    result: {
      ordered: true,
      total_changes: steps.length,
      steps,
      skipped: [],
      ai: {
        model: "mo-hinh-thu",
        written: steps.length,
        notes: [],
        calls: 2,
        duration_ms: 1500,
        prompt_tokens: 400,
        completion_tokens: 150,
      },
    },
    error_code: null,
    error_message: null,
    created_at: "2026-12-01T00:00:00Z",
    updated_at: "2026-12-01T00:00:02Z",
    finished_at: "2026-12-01T00:00:02Z",
    handled_at: "2026-12-01T00:00:03Z",
    review: reviewSteps ? { steps: reviewSteps } : null,
  };
}

test("reviewOfSteps ánh xạ đúng checked/review/seen, hỗ trợ kết quả cũ thiếu status và bỏ qua bước đã xóa", () => {
  const sChecked = makeSuggestion({ status: "checked", title: "Bước sạch" });
  const sReview = makeSuggestion({ status: "review", title: "Bước cần xem" });
  const sLegacy = makeSuggestion({ status: undefined, title: "Bước cũ thiếu status" });
  const job = makeJob([sChecked, sReview, sLegacy], {
    step_a: { suggestion: 0, seen: false },
    step_b: { suggestion: 1, seen: false },
    step_c: { suggestion: 2, seen: true },
    step_deleted: { suggestion: 1, seen: false },
    step_oob: { suggestion: 99, seen: false },
  });

  const map = reviewOfSteps(job, ["step_a", "step_b", "step_c", "step_manual", "step_oob"]);
  expect([...map.keys()]).toEqual(["step_a", "step_b", "step_c"]);
  expect(map.get("step_a")?.state).toBe("checked");
  expect(map.get("step_b")?.state).toBe("review");
  expect(map.get("step_c")?.state).toBe("seen");
  expect(map.get("step_deleted")).toBeUndefined();
  expect(map.get("step_oob")).toBeUndefined();
  expect(map.get("step_manual")).toBeUndefined();

  expect(summarizeAiSteps([sChecked, sReview, sLegacy])).toEqual({ total: 3, checked: 1, review: 2 });
});

test("nextReviewStepIndex chọn bước cần xem kế tiếp và vòng lại đầu danh sách", () => {
  const job = makeJob(
    [
      makeSuggestion({ status: "checked" }),
      makeSuggestion({ status: "review" }),
      makeSuggestion({ status: "review" }),
      makeSuggestion({ status: "review" }),
    ],
    {
      s0: { suggestion: 0, seen: false },
      s1: { suggestion: 1, seen: false },
      s2: { suggestion: 2, seen: true },
      s3: { suggestion: 3, seen: false },
    },
  );
  const ids = ["s0", "s1", "s2", "s3"];
  const map = reviewOfSteps(job, ids);

  expect(nextReviewStepIndex(ids, map, -1)).toBe(1);
  expect(nextReviewStepIndex(ids, map, 0)).toBe(1);
  expect(nextReviewStepIndex(ids, map, 1)).toBe(3);
  expect(nextReviewStepIndex(ids, map, 3)).toBe(1);

  const allSeen = withReviewStepSeen(withReviewStepSeen(job.review!, "s1", true), "s3", true);
  expect(nextReviewStepIndex(ids, reviewOfSteps({ ...job, review: allSeen }, ids), 0)).toBe(-1);
});

test("buildRewritePayload cắt đúng giới hạn request, changes, sources và bỏ chính bước đang sửa khỏi outline", () => {
  const suggestion = makeSuggestion({
    changes: Array.from({ length: 65 }, (_, i) => ({
      sheet: "Bài 01",
      kind: "value",
      range: `A${String(i + 1)}`,
      before: "",
      after: String(i),
    })),
    sources: Array.from({ length: 25 }, (_, i) => ({
      id: `d${String(i + 1)}`,
      sheet: "Bài 01",
      text: "x".repeat(1200),
    })),
  });
  const allSteps: AuthoringStep[] = Array.from({ length: 210 }, (_, i) => ({
    id: i === 0 ? "s1" : `other_${String(i)}`,
    title: `Bước ${String(i + 1)}`,
    blocks: [],
  }));

  const payload = buildRewritePayload({
    step: suggestion.step,
    sheet: "Bài 01",
    suggestion,
    allSteps,
    request: `  ${"a".repeat(600)}  `,
  });

  expect(payload.request).toHaveLength(MAX_REWRITE_REQUEST_LEN);
  expect(payload.changes).toHaveLength(MAX_REWRITE_CHANGES);
  expect(payload.sources).toHaveLength(MAX_REWRITE_SOURCES);
  expect(payload.sources?.[0]).toHaveLength(MAX_REWRITE_SOURCE_LEN);
  expect(payload.outline).toHaveLength(MAX_REWRITE_OUTLINE);
  expect(payload.outline?.some((item) => item.id === "s1")).toBe(false);
});

test("mergeRewrittenStep chỉ ghép lời theo mã khối, giữ nguyên khối sửa tay và rewriteDiffRows chỉ hiện phần đổi", () => {
  const suggestion = makeSuggestion();
  const current: AuthoringStep = {
    ...suggestion.step,
    blocks: [
      ...suggestion.step.blocks.map((block) =>
        block.kind === "range" ? { ...block, range: "E4:E12", label: "Sửa tay trong lúc chờ" } : block,
      ),
      { id: "b999999", kind: "notice", text: "Khối mới thêm bằng tay" },
    ],
  };

  const rewritten: Record<string, unknown> = {
    id: "s1",
    title: "Tính cột Phụ cấp",
    blocks: [
      { id: "b000001", kind: "task", text: "Viết công thức tính Phụ cấp cho từng nhân viên." },
      { id: "b000002", kind: "range", range: "E4:E10", label: "Cũ từ lúc gửi" },
      {
        id: "b000003",
        kind: "formula",
        range: "E4",
        function: "SUM",
        argument_notes: { "1": "kiểm tra số năm công tác", "2": "mức hưởng khi đạt" },
      },
      { id: "b000004", kind: "verify", criteria: [] },
    ],
    hints: {
      "1": { text: "Dùng hàm điều kiện để xét số năm công tác." },
      "2": { text: "Gợi ý 2 cũ" },
      "3": { text: "AI cố đổi gợi ý 3 nhưng không được phép" },
    },
  };

  const merged = mergeRewrittenStep(current, rewritten);
  expect(merged.title).toBe("Tính cột Phụ cấp");
  expect(merged.blocks).toHaveLength(5);
  expect(merged.blocks[0]).toEqual({
    id: "b000001",
    kind: "task",
    text: "Viết công thức tính Phụ cấp cho từng nhân viên.",
  });
  // Khối range sửa tay và khối notice mới thêm được giữ nguyên
  expect(merged.blocks[1]).toEqual({
    id: "b000002",
    kind: "range",
    range: "E4:E12",
    label: "Sửa tay trong lúc chờ",
  });
  expect(merged.blocks[4]).toEqual({ id: "b999999", kind: "notice", text: "Khối mới thêm bằng tay" });
  // Khối formula chỉ đổi argument_notes, không bị đổi hàm
  expect(merged.blocks[2]).toMatchObject({
    id: "b000003",
    kind: "formula",
    function: "IF",
    argument_notes: { "1": "kiểm tra số năm công tác", "2": "mức hưởng khi đạt" },
  });
  // Gợi ý 1 giữ reference_ids; gợi ý 3 giữ nguyên
  expect(merged.hints?.["1"]).toEqual({
    text: "Dùng hàm điều kiện để xét số năm công tác.",
    reference_ids: ["ref_1"],
  });
  expect(merged.hints?.["3"]).toEqual({ text: "Gợi ý 3 giữ nguyên" });

  // Chỉ 4 phần có thay đổi (Gợi ý 2 giữ nguyên nên không hiện trong bảng so sánh)
  const diff = rewriteDiffRows(current, rewritten);
  expect(diff.map((row) => row.label)).toEqual(["Tên bước", "Yêu cầu", "Gợi ý 1", "Ý nghĩa tham số"]);
  expect(diff[0]).toEqual({ label: "Tên bước", before: "Tính phụ cấp", after: "Tính cột Phụ cấp" });
  expect(diff[3]?.after).toContain("Tham số 1: kiểm tra số năm công tác");
});
