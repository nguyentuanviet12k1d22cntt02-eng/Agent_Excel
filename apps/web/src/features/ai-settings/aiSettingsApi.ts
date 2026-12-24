/** Cài đặt dịch vụ AI (T5.5). Khóa API chỉ gửi đi, máy chủ không bao giờ trả lại. */
import { useMutation, useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { components } from "@/api/schema";

export type AiSettings = components["schemas"]["AiSettings"];
export type AiSettingsUpdate = components["schemas"]["AiSettingsUpdate"];

export function useAiSettings() {
  return useQuery({
    queryKey: queryKeys.aiSettings,
    queryFn: () => unwrap(api.GET("/ai/settings")),
  });
}

/** Cất cấu hình mới, làm mới trạng thái AI để nút “Soạn bằng AI” hiện hoặc ẩn ngay. */
async function store(client: QueryClient, settings: AiSettings) {
  client.setQueryData(queryKeys.aiSettings, settings);
  await client.invalidateQueries({ queryKey: queryKeys.aiStatus });
}

export function useSaveAiSettings() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: AiSettingsUpdate) => unwrap(api.PUT("/ai/settings", { body })),
    onSuccess: (settings) => store(client, settings),
  });
}

export function useDeleteAiKey() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.DELETE("/ai/settings/key")),
    onSuccess: (settings) => store(client, settings),
  });
}

export function useTestAiSettings() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => unwrap(api.POST("/ai/settings/test")),
    // Lần thử cũng tốn token: làm mới số đã dùng
    onSettled: () => client.invalidateQueries({ queryKey: queryKeys.aiSettings }),
  });
}
