/** Gọi API revision kịch bản (T5.6) và xem trước trang tính cho trình sửa (T6.4). */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { components } from "@/api/schema";
import type { Script, ScriptVersion } from "@/api/types";

// Kiểu trả về của openapi-fetch đi qua bộ biến đổi Readable (bộ 4 cấp gợi ý thành mảng thường) và kiểu
// TutorScript có thêm khóa "$defs" (xem api/types.ts): ép về kiểu kịch bản ở đúng một chỗ này.
const asVersion = (data: unknown) => data as ScriptVersion;
const asContent = (script: Script) => script as unknown as components["schemas"]["TutorScript"];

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

export type WorkbookChange = components["schemas"]["WorkbookSuggestions"]["changes"][number];
export type TransferPreview = Omit<components["schemas"]["ScriptTransferPreview"], "content"> & {
  content: Script;
};
export type TransferInput = components["schemas"]["ScriptTransferRequest"];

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

/** Lưu bản sửa thành revision mới (nháp); Backend kiểm lược đồ, tham chiếu chéo và chạy tự kiểm. */
export function useSaveScript(exerciseId: string, parentVersionId?: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (content: Script) =>
      asVersion(
        await unwrap(
          api.POST("/exercises/{exercise_id}/scripts", {
            params: { path: { exercise_id: exerciseId } },
            body: { parent_version_id: parentVersionId, content: asContent(content) },
          }),
        ),
      ),
    onSuccess: (version) => {
      client.setQueryData(queryKeys.script(version.id), version);
      return client.invalidateQueries({ queryKey: queryKeys.exercise(exerciseId) });
    },
  });
}

export type WorkingScriptDraft = Omit<components["schemas"]["ScriptDraft"], "content"> & { content: Script };

export function useWorkingScriptDraft(exerciseId: string) {
  return useQuery({
    queryKey: queryKeys.scriptDraft(exerciseId),
    queryFn: async () =>
      (await unwrap(
        api.GET("/exercises/{exercise_id}/script-draft", { params: { path: { exercise_id: exerciseId } } }),
      )) as WorkingScriptDraft | null,
    staleTime: Infinity,
    gcTime: 0,
  });
}

export function useSaveWorkingScriptDraft(exerciseId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ content, expectedToken }: { content: Script; expectedToken: string | null }) => {
      const saved = await unwrap(
        api.PUT("/exercises/{exercise_id}/script-draft", {
          params: { path: { exercise_id: exerciseId } },
          body: { content: { ...content }, expected_token: expectedToken },
        }),
      );
      // So sánh với đúng nội dung Web đã gửi vì CSDL có thể đổi thứ tự các khóa JSON.
      return { ...saved, content };
    },
    onSuccess: (saved) => client.setQueryData(queryKeys.scriptDraft(exerciseId), saved),
  });
}

export function useFinalizeWorkingScriptDraft(exerciseId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (token: string) =>
      asVersion(
        await unwrap(
          api.POST("/exercises/{exercise_id}/script-draft/finalize", {
            params: { path: { exercise_id: exerciseId } },
            body: { edit_token: token },
          }),
        ),
      ),
    onSuccess: (version) => {
      client.setQueryData(queryKeys.script(version.id), version);
      client.setQueryData(queryKeys.scriptDraft(exerciseId), null);
      return client.invalidateQueries({ queryKey: queryKeys.exercise(exerciseId) });
    },
  });
}

export function useRerunSelfCheck(versionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      unwrap(api.POST("/scripts/{version_id}/self-check", { params: { path: { version_id: versionId } } })),
    onSuccess: (report) => {
      client.setQueryData<ScriptVersion>(queryKeys.script(versionId), (version) =>
        version ? { ...version, self_check_report: report } : version,
      );
    },
  });
}
