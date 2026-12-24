/** Gọi API revision kịch bản (T5.6) và xem trước trang tính cho trình sửa (T6.4). */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, sendForm, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { components } from "@/api/schema";
import type { Script, ScriptVersion } from "@/api/types";

import type { AuthoringDoc } from "./authoring";
import type { GlobalCheck } from "./globalChecks";
import type { DraftSelfCheck } from "./selfCheck";
import type { StepSuggestion } from "./stepSuggestions";
import type { TransferPreview as AuthoringTransferPreview } from "./transfer";
import type { DraftTryOut } from "./TryOutPanel";

// Kiểu trả về của openapi-fetch đi qua bộ biến đổi Readable (bộ 4 cấp gợi ý thành mảng thường) và kiểu
// TutorScript có thêm khóa "$defs" (xem api/types.ts): ép về kiểu kịch bản ở đúng một chỗ này.
const asVersion = (data: unknown) => data as ScriptVersion;

export type PreviewFile = "starter" | "solution";

export function useScriptVersion(versionId: string) {
  return useQuery({
    queryKey: queryKeys.script(versionId),
    queryFn: async () =>
      asVersion(
        await unwrap(api.GET("/scripts/{version_id}", { params: { path: { version_id: versionId } } })),
      ),
    enabled: !!versionId,
  });
}

/** Các lần chạy thử phiên bản trên Excel, mới nhất trước (GĐ8 bước 8.3). */
export function usePreviewRuns(versionId: string) {
  return useQuery({
    queryKey: queryKeys.previewRuns(versionId),
    queryFn: () =>
      unwrap(api.GET("/scripts/{version_id}/preview-runs", { params: { path: { version_id: versionId } } })),
    enabled: !!versionId,
  });
}

export type WorkbookChange = components["schemas"]["WorkbookSuggestions"]["changes"][number];
export type TransferPreview = Omit<components["schemas"]["ScriptTransferPreview"], "content"> & {
  content: Script;
};
export type TransferInput = components["schemas"]["ScriptTransferRequest"];
type SkippedChange = components["schemas"]["StepSuggestions"]["skipped"][number];

export function useWorkbookSuggestions(
  exerciseId: string | undefined,
  sheet: string,
  offset: number,
  range = "",
) {
  return useQuery({
    queryKey: [...queryKeys.exercise(exerciseId ?? ""), "script-suggestions", sheet, offset, range],
    queryFn: ({ signal }) =>
      unwrap(
        api.GET("/exercises/{exercise_id}/script-suggestions", {
          params: {
            path: { exercise_id: exerciseId ?? "" },
            query: { ...(sheet ? { sheet } : {}), ...(range ? { range } : {}), offset },
          },
          signal,
        }),
      ),
    enabled: !!exerciseId,
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  });
}

/** Gợi ý bước từ chỗ khác nhau giữa đề và đáp án (GĐ9 bước 9.3); file đề, đáp án không đổi nên giữ mãi. */
export function useStepSuggestions(exerciseId: string) {
  return useQuery({
    queryKey: [...queryKeys.exercise(exerciseId), "step-suggestions"],
    queryFn: async () =>
      (await unwrap(
        api.GET("/exercises/{exercise_id}/step-suggestions", {
          params: { path: { exercise_id: exerciseId } },
        }),
      )) as unknown as {
        total_changes: number;
        steps: StepSuggestion[];
        skipped: SkippedChange[];
        global_checks?: GlobalCheck[];
      },
    staleTime: Infinity,
  });
}

/** Thống kê lần AI viết lời (T5.5): mô hình, số bước đã viết, trường giữ lời gợi ý và lý do. */
export type AiWriting = components["schemas"]["AiStepSuggestions"]["ai"];

/** Quản trị viên đã bật dịch vụ AI chưa: chưa thì không hiện nút "Soạn bằng AI". */
export function useAiStatus() {
  return useQuery({
    queryKey: queryKeys.aiStatus,
    queryFn: async () => await unwrap(api.GET("/ai/status")),
    staleTime: Infinity,
  });
}

/**
 * Gợi ý bước từ đề/đáp án rồi AI viết tên bước, yêu cầu, gợi ý cấp 1–2 (T5.5). Khung (khối, điều kiện) giống hệt
 * gợi ý không dùng AI; gọi lâu (vài chục giây với bài dài) nên chỉ chạy khi giảng viên bấm “Soạn bằng AI”.
 */
export function useAiStepSuggestions(exerciseId: string) {
  return useMutation({
    mutationFn: async () =>
      (await unwrap(
        api.POST("/exercises/{exercise_id}/step-suggestions/ai", {
          params: { path: { exercise_id: exerciseId } },
        }),
      )) as unknown as {
        total_changes: number;
        steps: StepSuggestion[];
        skipped: SkippedChange[];
        global_checks?: GlobalCheck[];
        ai: AiWriting;
      },
  });
}

export function useTransferPreview(exerciseId: string) {
  return useMutation({
    mutationFn: async (body: TransferInput) =>
      (await unwrap(
        api.POST("/exercises/{exercise_id}/script-transfer-preview", {
          params: { path: { exercise_id: exerciseId } },
          body,
        }),
      )) as unknown as TransferPreview,
  });
}

/**
 * Rà tài liệu soạn của bài khác trên workbook của bài này (GĐ9 bước 9.2): không lưu gì, trả tài liệu đã đổi trang
 * tính, sửa địa chỉ và các chỗ lệch.
 */
export function useAuthoringTransferPreview(exerciseId: string) {
  return useMutation({
    mutationFn: async (body: {
      content: AuthoringDoc;
      sheet_map: Record<string, string>;
      range_map: Record<string, string>;
    }) =>
      (await unwrap(
        api.POST("/exercises/{exercise_id}/authoring-transfer-preview", {
          params: { path: { exercise_id: exerciseId } },
          body: { ...body, content: { ...body.content } },
        }),
      )) as unknown as AuthoringTransferPreview,
  });
}

export function useSheetPreview(
  exerciseId: string | undefined,
  file: PreviewFile,
  sheet: string | undefined,
) {
  return useQuery({
    queryKey: queryKeys.sheetPreview(exerciseId ?? "", file, sheet ?? ""),
    queryFn: () =>
      unwrap(
        api.GET("/exercises/{exercise_id}/sheet-preview", {
          params: { path: { exercise_id: exerciseId ?? "" }, query: { file, ...(sheet ? { sheet } : {}) } },
        }),
      ),
    enabled: !!exerciseId,
    staleTime: Infinity, // file đề, đáp án không đổi sau khi tạo bài
    placeholderData: keepPreviousData,
  });
}

export type DraftOut = components["schemas"]["ScriptDraft"];
/** Bản đang soạn: `content` là tài liệu soạn khi `format` = authoring/1 (bản kiểu cũ còn dở thì giữ nguyên). */
export type AuthoringDraft = Omit<DraftOut, "content"> & { content: AuthoringDoc };

/** Mở bản đang soạn của người đăng nhập; bản kiểu cũ đủ cấu trúc được Backend chuyển ngược sang tài liệu soạn. */
export async function fetchDraft(exerciseId: string): Promise<AuthoringDraft | null> {
  return (await unwrap(
    api.GET("/exercises/{exercise_id}/script-draft", {
      params: { path: { exercise_id: exerciseId }, query: { as_authoring: true } },
    }),
  )) as AuthoringDraft | null;
}

export function useAuthoringDraftQuery(exerciseId: string) {
  return useQuery({
    queryKey: queryKeys.scriptDraft(exerciseId),
    queryFn: () => fetchDraft(exerciseId),
    staleTime: Infinity,
    gcTime: 0,
  });
}

/** Lưu dở; Backend biên dịch và trả lỗi gắn khối. Sai `expectedToken` → ApiError 409 script_draft_conflict. */
export async function putDraft(
  exerciseId: string,
  content: AuthoringDoc,
  expectedToken: string | null,
): Promise<AuthoringDraft> {
  const saved = await unwrap(
    api.PUT("/exercises/{exercise_id}/script-draft", {
      params: { path: { exercise_id: exerciseId } },
      body: { content: { ...content }, expected_token: expectedToken },
    }),
  );
  // Giữ đúng nội dung Web đã gửi vì CSDL có thể đổi thứ tự các khóa JSON.
  return { ...saved, content };
}

export async function finalizeDraft(exerciseId: string, token: string): Promise<ScriptVersion> {
  return asVersion(
    await unwrap(
      api.POST("/exercises/{exercise_id}/script-draft/finalize", {
        params: { path: { exercise_id: exerciseId } },
        body: { edit_token: token },
      }),
    ),
  );
}

/** Tự kiểm bản đang soạn (đúng lần lưu `token`) trên file đề và đáp án; chỉ đọc, không chặn lưu (GĐ8 bước 8.1). */
export async function selfCheckDraft(exerciseId: string, token: string): Promise<DraftSelfCheck> {
  return unwrap(
    api.POST("/exercises/{exercise_id}/script-draft/self-check", {
      params: { path: { exercise_id: exerciseId } },
      body: { edit_token: token },
    }),
  );
}

/** Chấm thử file bài làm theo bản đang soạn (đúng lần lưu `token`), như Desktop sẽ chấm (GĐ8 bước 8.2). */
export async function tryOutDraft(exerciseId: string, token: string, file: File): Promise<DraftTryOut> {
  const form = new FormData();
  form.append("edit_token", token);
  form.append("file", file);
  return sendForm<DraftTryOut>("POST", `/exercises/${exerciseId}/script-draft/try-out`, form);
}

export async function discardDraft(exerciseId: string): Promise<void> {
  await unwrap(
    api.DELETE("/exercises/{exercise_id}/script-draft", { params: { path: { exercise_id: exerciseId } } }),
  );
}

/** Mở một phiên bản thành bản đang soạn (409 script_draft_exists khi đang có bản khác và chưa cho thay). */
export function useDraftFromVersion(exerciseId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ versionId, replace }: { versionId: string; replace: boolean }) =>
      (await unwrap(
        api.POST("/exercises/{exercise_id}/script-draft/from-version/{version_id}", {
          params: { path: { exercise_id: exerciseId, version_id: versionId } },
          body: { replace },
        }),
      )) as unknown as AuthoringDraft,
    onSuccess: (draft) => client.setQueryData(queryKeys.scriptDraft(exerciseId), draft),
  });
}

export type OperationPreview = components["schemas"]["OperationPreview"];

/** Xem trước thao tác cấu trúc: trạng thái sau thao tác và điều kiện đề xuất cho Red Flag (GĐ4 bước 4.2). */
export function useOperationPreview(exerciseId: string) {
  return useMutation({
    mutationFn: (body: components["schemas"]["OperationPreviewRequest"]) =>
      unwrap(
        api.POST("/exercises/{exercise_id}/operation-preview", {
          params: { path: { exercise_id: exerciseId } },
          body,
        }),
      ),
  });
}
