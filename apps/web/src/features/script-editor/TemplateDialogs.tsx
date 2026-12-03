import { useState } from "react";

import { errorMessage } from "@/api/errors";
import { Alert } from "@/components/Alert";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Field } from "@/components/Field";
import { Modal } from "@/components/Modal";
import { useCurrentUser } from "@/features/auth/authContext";

import { flatSteps, type AuthoringDoc } from "./authoring";
import {
  scriptTemplateDoc,
  stepTemplateDoc,
  type Template,
  type TemplateKind,
  type TemplateSummary,
} from "./templates";
import { fetchTemplate, useArchiveTemplate, useCreateTemplate, useTemplates } from "./templatesApi";

const DATE = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short" });
const KIND_LABEL: Record<TemplateKind, string> = { steps: "Bước", script: "Cả bài" };

/**
 * Lưu bước đang chọn hoặc cả bài thành mẫu (GĐ9 bước 9.1). Mẫu là bản sao lúc lưu: sửa bài sau đó không đổi mẫu.
 */
export function SaveTemplateDialog({
  doc,
  stepIndex,
  onSaved,
  onClose,
}: {
  doc: AuthoringDoc;
  /** Bước đang chọn (theo `flatSteps`), -1 nếu chưa chọn bước nào. */
  stepIndex: number;
  onSaved: (title: string) => void;
  onClose: () => void;
}) {
  const step = flatSteps(doc)[stepIndex]?.step;
  const [kind, setKind] = useState<TemplateKind>(step ? "steps" : "script");
  const defaultTitle = kind === "steps" ? (step?.title ?? "") : (doc.exercise.title ?? "");
  const [title, setTitle] = useState<string | null>(null);
  const [description, setDescription] = useState("");
  const create = useCreateTemplate();
  const value = title ?? defaultTitle;

  function save() {
    const authoring = kind === "steps" ? stepTemplateDoc(doc, stepIndex) : scriptTemplateDoc(doc);
    if (!authoring) return;
    const skills = (kind === "steps" ? step?.skills : undefined) ?? doc.exercise.skills ?? [];
    create.mutate(
      { kind, title: value.trim(), description: description.trim() || null, skills, authoring },
      { onSuccess: (template) => onSaved(template.title) },
    );
  }

  return (
    <Modal
      title="Lưu thành mẫu"
      onClose={onClose}
      busy={create.isPending}
      footer={
        <>
          <button type="button" className="btn" onClick={onClose} disabled={create.isPending}>
            Hủy
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={create.isPending || !value.trim()}
            onClick={save}
          >
            {create.isPending ? "Đang lưu…" : "Lưu mẫu"}
          </button>
        </>
      }
    >
      <ErrorAlert error={create.error} title="Chưa lưu được mẫu" />
      <fieldset className="template-kind">
        <legend>Lưu gì</legend>
        <label>
          <input
            type="radio"
            name="template-kind"
            checked={kind === "steps"}
            disabled={!step}
            onChange={() => setKind("steps")}
          />{" "}
          Bước đang chọn{step ? ` “${step.title ?? ""}”` : " (chưa chọn bước nào)"}
        </label>
        <label>
          <input
            type="radio"
            name="template-kind"
            checked={kind === "script"}
            onChange={() => setKind("script")}
          />{" "}
          Cả bài ({flatSteps(doc).length} bước, kèm tổng quan, nguồn, điều kiện toàn bài)
        </label>
      </fieldset>
      <Field label="Tên mẫu">
        {(p) => <input {...p} value={value} maxLength={200} onChange={(e) => setTitle(e.target.value)} />}
      </Field>
      <Field label="Mô tả" hint="Khi nào nên dùng mẫu này (không bắt buộc).">
        {(p) => (
          <textarea
            {...p}
            rows={3}
            maxLength={2000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        )}
      </Field>
      <p className="small muted">
        Mẫu là bản sao lúc lưu: giảng viên khác cũng dùng được; sửa bài này sau đó không làm đổi mẫu.
      </p>
    </Modal>
  );
}

/**
 * Chọn mẫu để dùng (GĐ9 bước 9.1): mẫu bước chèn bản sao vào cuối nhóm trang tính đang chọn; mẫu cả bài thay
 * bản đang soạn bằng bản sao của mẫu (hỏi lại khi bản đang soạn đã có bước). Mẫu gốc không đổi.
 */
export function UseTemplateDialog({
  hasSteps,
  target,
  onApply,
  onClose,
}: {
  hasSteps: boolean;
  /** Nơi nhận bước của mẫu bước, ví dụ "nhóm trang tính “Bài 01”". */
  target: string;
  /** Trả lỗi (chuỗi) nếu không áp dụng được. */
  onApply: (template: Template) => string | null;
  onClose: () => void;
}) {
  const user = useCurrentUser();
  const [kind, setKind] = useState<TemplateKind | "">("");
  const [q, setQ] = useState("");
  const templates = useTemplates(kind, q);
  const archive = useArchiveTemplate();
  const [loading, setLoading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<Template | null>(null);

  async function choose(summary: TemplateSummary) {
    setError(null);
    setLoading(summary.id);
    try {
      const template = await fetchTemplate(summary.id);
      if (template.kind === "script" && hasSteps) setConfirm(template);
      else apply(template);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(null);
    }
  }

  function apply(template: Template) {
    const problem = onApply(template);
    if (problem) {
      setConfirm(null);
      setError(problem);
    }
  }

  if (confirm) {
    return (
      <ConfirmDialog
        title="Thay bản đang soạn bằng mẫu?"
        confirmLabel="Thay bằng mẫu"
        danger
        onCancel={() => setConfirm(null)}
        onConfirm={() => apply(confirm)}
      >
        <p>
          Bản đang soạn sẽ thành bản sao của mẫu “{confirm.title}” ({confirm.step_count} bước). Có thể hoàn
          tác bằng ↶ Hoàn tác.
        </p>
      </ConfirmDialog>
    );
  }

  return (
    <Modal title="Dùng mẫu" onClose={onClose} wide>
      <div className="template-filter">
        <Field label="Tìm mẫu">
          {(p) => (
            <input
              {...p}
              type="search"
              value={q}
              placeholder="Tên hoặc mô tả"
              onChange={(e) => setQ(e.target.value)}
            />
          )}
        </Field>
        <Field label="Loại">
          {(p) => (
            <select {...p} value={kind} onChange={(e) => setKind(e.target.value as TemplateKind | "")}>
              <option value="">Tất cả</option>
              <option value="steps">Bước</option>
              <option value="script">Cả bài</option>
            </select>
          )}
        </Field>
      </div>
      <p className="small muted">
        Mẫu bước: chèn bản sao vào cuối {target}. Mẫu cả bài: bản đang soạn thành bản sao của mẫu.
      </p>
      {error && <Alert kind="error">{error}</Alert>}
      <ErrorAlert error={templates.error} />
      <ErrorAlert error={archive.error} title="Chưa lưu trữ được mẫu" />
      {templates.isLoading && <p className="small muted">Đang tải mẫu…</p>}
      {templates.data?.length === 0 && (
        <p className="small muted">
          {q || kind ? "Không có mẫu khớp." : "Chưa có mẫu nào. Bấm “Lưu thành mẫu” để tạo mẫu đầu tiên."}
        </p>
      )}
      {templates.data && templates.data.length > 0 && (
        <ul className="template-list" aria-label="Các mẫu">
          {templates.data.map((template) => (
            <li key={template.id} className="template-item">
              <div>
                <strong>{template.title}</strong>{" "}
                <span className="node-config__badge">{KIND_LABEL[template.kind]}</span>
                <p className="small muted">
                  {template.step_count} bước · {template.created_by_name ?? "Không rõ người tạo"} ·{" "}
                  {DATE.format(new Date(template.created_at))}
                </p>
                {template.description && <p className="small">{template.description}</p>}
              </div>
              <div className="template-item__actions">
                <button
                  type="button"
                  className="btn btn--small btn--primary"
                  disabled={loading !== null}
                  aria-label={`Dùng mẫu ${template.title}`}
                  onClick={() => void choose(template)}
                >
                  {loading === template.id ? "Đang mở…" : "Dùng"}
                </button>
                {(user.role === "admin" || template.created_by === user.id) && (
                  <button
                    type="button"
                    className="btn btn--small"
                    disabled={archive.isPending}
                    aria-label={`Lưu trữ mẫu ${template.title}`}
                    onClick={() => archive.mutate(template.id)}
                  >
                    Lưu trữ
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}
