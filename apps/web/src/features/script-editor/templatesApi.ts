/** Gọi API mẫu kịch bản (GĐ9 bước 9.1). */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "@/api/client";
import { queryKeys } from "@/api/queryKeys";
import type { components } from "@/api/schema";

import type { AuthoringDoc } from "./authoring";
import type { Template, TemplateKind } from "./templates";

const asTemplate = (data: unknown) => data as Template;

export function useTemplates(kind: TemplateKind | "", q: string) {
  return useQuery({
    queryKey: queryKeys.templateList(kind, q),
    queryFn: () =>
      unwrap(
        api.GET("/script-templates", {
          params: { query: { ...(kind ? { kind } : {}), ...(q.trim() ? { q: q.trim() } : {}) } },
        }),
      ),
    placeholderData: keepPreviousData,
  });
}

export async function fetchTemplate(id: string): Promise<Template> {
  return asTemplate(
    await unwrap(api.GET("/script-templates/{template_id}", { params: { path: { template_id: id } } })),
  );
}

export type NewTemplate = Omit<components["schemas"]["ScriptTemplateCreate"], "authoring"> & {
  authoring: AuthoringDoc;
};

export function useCreateTemplate() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: NewTemplate) =>
      asTemplate(
        await unwrap(
          // Kiểu sinh từ openapi coi tài liệu soạn là đối tượng tự do
          api.POST("/script-templates", {
            body: { ...body, authoring: body.authoring as unknown as Record<string, unknown> },
          }),
        ),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.templates }),
  });
}

export function useArchiveTemplate() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) =>
      unwrap(
        api.PATCH("/script-templates/{template_id}", {
          params: { path: { template_id: id } },
          body: { archived: true },
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.templates }),
  });
}
