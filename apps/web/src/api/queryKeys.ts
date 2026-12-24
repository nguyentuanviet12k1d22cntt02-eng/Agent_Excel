/** Khóa cache TanStack Query dùng chung, để sửa ở chỗ này thì làm mới đúng danh sách ở chỗ khác. */
export const queryKeys = {
  textbooks: ["textbooks"] as const,
  passages: (q: string) => ["textbooks", "search", q] as const,
  exercises: ["exercises"] as const,
  exerciseList: (q: string) => ["exercises", "list", q] as const,
  exercise: (id: string) => ["exercises", "detail", id] as const,
  scriptVersions: (exerciseId: string) => ["exercises", "detail", exerciseId, "scripts"] as const,
  sheetPreview: (exerciseId: string, file: string, sheet: string) =>
    ["exercises", "detail", exerciseId, "preview", file, sheet] as const,
  script: (versionId: string) => ["scripts", versionId] as const,
  previewRuns: (versionId: string) => ["scripts", versionId, "preview-runs"] as const,
  submissionCheck: (versionId: string) => ["scripts", versionId, "submission-check"] as const,
  scriptDraft: (exerciseId: string) => ["script-drafts", exerciseId] as const,
  templates: ["script-templates"] as const,
  templateList: (kind: string, q: string) => ["script-templates", "list", kind, q] as const,
  users: ["users"] as const,
  classes: ["classes"] as const,
  aiStatus: ["ai-status"] as const,
  aiSettings: ["ai-settings"] as const,
};
