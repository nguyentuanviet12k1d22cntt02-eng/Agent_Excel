/** Duyệt, phát hành, lịch sử revision, tải file đề đã nhúng mã bài (T5.6). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, downloadFile, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { ScriptVersion, ScriptVersionSummary } from "@/api/types";
import { saveBlob } from "@/lib/download";

import type { SubmissionCheck } from "./submission";

export function useScriptVersions(exerciseId: string) {
  return useQuery({
    queryKey: queryKeys.scriptVersions(exerciseId),
    queryFn: () =>
      unwrap(api.GET("/exercises/{exercise_id}/scripts", { params: { path: { exercise_id: exerciseId } } })),
    enabled: !!exerciseId,
  });
}

/** Điều kiện gửi duyệt và bằng chứng cho người duyệt (GĐ8 bước 8.4); chỉ đọc, chạy tầng 3 trên file. */
export function useSubmissionCheck(versionId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.submissionCheck(versionId),
    queryFn: (): Promise<SubmissionCheck> =>
      unwrap(
        api.GET("/scripts/{version_id}/submission-check", { params: { path: { version_id: versionId } } }),
      ),
    enabled: !!versionId && enabled,
  });
}

export type ReviewAction = "submit" | "approve" | "reject" | "publish";
export type Waiver = { key: string; note: string };

function callAction(versionId: string, action: ReviewAction, note: string | undefined, waivers?: Waiver[]) {
  const params = { path: { version_id: versionId } };
  switch (action) {
    case "submit":
      return unwrap(api.POST("/scripts/{version_id}/submit", { params, body: { waivers: waivers ?? [] } }));
    case "approve":
      return unwrap(api.POST("/scripts/{version_id}/approve", { params }));
    case "reject":
      return unwrap(api.POST("/scripts/{version_id}/reject", { params, body: { note: note ?? "" } }));
    case "publish":
      return unwrap(api.POST("/scripts/{version_id}/publish", { params }));
  }
}

/** Chuyển trạng thái một revision; xong thì cập nhật revision đang mở, lịch sử và thông tin bài. */
export function useReviewAction(version: { id: string; exercise_id: string }) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ action, note, waivers }: { action: ReviewAction; note?: string; waivers?: Waiver[] }) =>
      callAction(version.id, action, note, waivers),
    onSuccess: (summary: ScriptVersionSummary) => {
      client.setQueryData<ScriptVersion>(queryKeys.script(version.id), (current) =>
        current ? { ...current, ...summary } : current,
      );
      // Phát hành bản mới thì bản phát hành cũ thành "lưu trữ": làm mới mọi revision của bài
      void client.invalidateQueries({ queryKey: ["scripts"] });
      return client.invalidateQueries({ queryKey: queryKeys.exercise(version.exercise_id) });
    },
    // Gửi duyệt bị chặn thì Backend đã lưu báo cáo mới: lấy lại phiên bản và điều kiện gửi duyệt
    onError: () => client.invalidateQueries({ queryKey: queryKeys.script(version.id) }),
  });
}

/** Tải file đề đã nhúng mã bài và revision (chỉ có khi đã phát hành) để phát cho học viên. */
export async function downloadStarterFile(exerciseId: string, fallbackName: string): Promise<void> {
  const { blob, filename } = await downloadFile(`/exercises/${exerciseId}/starter-file`);
  saveBlob(blob, filename ?? fallbackName);
}

/** Xóa một revision kịch bản (trừ bản đang phát hành hoặc đã có phiên thực hành). */
export function useDeleteScriptVersion(exerciseId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (versionId: string) =>
      unwrap(api.DELETE("/scripts/{version_id}", { params: { path: { version_id: versionId } } })),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: queryKeys.scriptVersions(exerciseId) });
      return client.invalidateQueries({ queryKey: queryKeys.exercise(exerciseId) });
    },
  });
}
