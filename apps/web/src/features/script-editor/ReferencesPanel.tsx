import { type SubmitEvent, useState } from "react";

import { Accordion, type AccordionItem } from "@/components/Accordion";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { EmptyState } from "@/components/EmptyState";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Field } from "@/components/Field";
import { Loading } from "@/components/Loading";
import { useSearchPassages } from "@/features/materials/materialsApi";

import type { AuthoringDoc, AuthoringIssue } from "./authoring";
import {
  addReference,
  describeUse,
  docReferences,
  MAX_LOCATION,
  MAX_QUOTE,
  MAX_REFERENCES,
  MAX_TITLE,
  newReferenceId,
  type Reference,
  REFERENCE_KINDS,
  type ReferenceKind,
  referenceFromPassage,
  referenceLabel,
  referenceOfPassage,
  referenceUses,
  removeReference,
  updateReference,
} from "./references";
import type { PassageSearchDraft } from "./useEditorUiState";

import "./editorPanels.css";

const PREVIEW_CHARS = 300;

function revealedRefId(references: readonly Reference[], path?: string): string[] {
  const match = path ? /\/references\/(\d+)(\/|$)/.exec(path) : null;
  if (!match?.[1]) return [];
  const ref = references[Number(match[1])];
  return ref ? [ref.id] : [];
}

/**
 * Nguồn trích dẫn của bài (GĐ4): tìm đoạn giáo trình để thêm, hoặc nhập tay; danh sách nguồn dạng Accordion.
 */
export function ReferencesPanel({
  doc,
  readOnly,
  issues = [],
  search,
  revealTarget = null,
  onSearchChange,
  onChange,
}: {
  doc: AuthoringDoc;
  readOnly: boolean;
  issues?: AuthoringIssue[];
  search?: PassageSearchDraft;
  /** Từ nút "Đến chỗ sửa": tự mở dòng nguồn trích dẫn chứa lỗi. */
  revealTarget?: { seq: number; path: string } | null;
  onSearchChange?: (next: PassageSearchDraft) => void;
  onChange: (change: (doc: AuthoringDoc) => AuthoringDoc) => void;
}) {
  const references = docReferences(doc);
  const [openIds, setOpenIds] = useState<string[]>(() => revealedRefId(references, revealTarget?.path));
  const [lastRevealSeq, setLastRevealSeq] = useState(revealTarget?.seq ?? 0);
  const [deleting, setDeleting] = useState<Reference | null>(null);

  if (revealTarget && revealTarget.seq !== lastRevealSeq) {
    setLastRevealSeq(revealTarget.seq);
    const target = revealedRefId(references, revealTarget.path);
    if (target.length > 0) setOpenIds(target);
  }

  const full = references.length >= MAX_REFERENCES;
  const deletingUses = deleting ? referenceUses(doc, deleting.id) : [];

  function remove(ref: Reference) {
    if (referenceUses(doc, ref.id).length > 0) setDeleting(ref);
    else onChange((current) => removeReference(current, ref.id));
  }

  function addManual() {
    const id = newReferenceId(doc);
    onChange((current) => addReference(current, { id, kind: "teacher_note" }));
    setOpenIds([id]);
  }

  const accordionItems: AccordionItem[] = references.map((ref, index) => {
    const name = referenceLabel(ref);
    const uses = referenceUses(doc, ref.id).map(describeUse);
    const refIssues = issues.filter((issue) =>
      new RegExp(`^/references/${String(index)}(/|$)`).test(issue.path),
    );
    const hasError = refIssues.some((issue) => issue.level === "error");
    const kindLabel = ref.kind ? REFERENCE_KINDS[ref.kind] : undefined;

    return {
      id: ref.id,
      title: name,
      summary: uses.length > 0 ? `Dùng ở: ${uses.join(", ")}.` : "Chưa gắn vào bước hay cấp gợi ý nào.",
      hasError,
      badge: hasError ? (
        <span className="editor-pill editor-pill--error">Cần sửa</span>
      ) : kindLabel ? (
        <span className="editor-pill">{kindLabel}</span>
      ) : undefined,
      actions: !readOnly ? (
        <button
          type="button"
          className="btn btn--small btn--ghost"
          aria-label={`Xóa nguồn ${name}`}
          onClick={() => remove(ref)}
        >
          Xóa
        </button>
      ) : undefined,
      content: (
        <ReferenceBody
          reference={ref}
          uses={uses}
          readOnly={readOnly}
          issues={refIssues}
          onChange={(patch) => onChange((current) => updateReference(current, ref.id, patch))}
        />
      ),
    };
  });

  return (
    <section
      id="references-panel"
      className="editor-panel"
      data-readonly={readOnly ? "true" : undefined}
      aria-label="Nguồn trích dẫn của bài"
    >
      <header className="editor-panel__head">
        <h3>Nguồn trích dẫn</h3>
        <p className="muted small">
          Đoạn giáo trình hoặc ghi chú gia sư dẫn ra khi giải thích; sau khi thêm có thể gắn vào thẻ Gợi ý của
          từng bước.
        </p>
      </header>

      {!readOnly && (
        <PassageFinder
          doc={doc}
          disabled={full}
          search={search}
          onSearchChange={onSearchChange}
          onAdd={(passage) =>
            onChange((current) =>
              addReference(current, referenceFromPassage(passage, newReferenceId(current))),
            )
          }
        />
      )}

      {references.length === 0 ? (
        <EmptyState
          compact
          title="Bài chưa có nguồn trích dẫn nào"
          description={
            readOnly
              ? "Phiên bản này không gắn nguồn trích dẫn."
              : "Tìm đoạn giáo trình ở trên hoặc bấm + Nguồn nhập tay để thêm."
          }
        />
      ) : (
        <Accordion
          items={accordionItems}
          openIds={openIds}
          onOpenChange={setOpenIds}
          multiple={false}
          keepMounted
          headingLevel={4}
        />
      )}

      {!readOnly && (
        <div>
          <button
            type="button"
            className="btn btn--small"
            disabled={full}
            title={full ? `Mỗi bài tối đa ${String(MAX_REFERENCES)} nguồn.` : undefined}
            onClick={addManual}
          >
            + Nguồn nhập tay
          </button>
        </div>
      )}

      {deleting && (
        <ConfirmDialog
          title="Xóa nguồn đang được dùng?"
          confirmLabel="Xóa nguồn"
          danger
          onCancel={() => setDeleting(null)}
          onConfirm={() => {
            onChange((current) => removeReference(current, deleting.id));
            setDeleting(null);
          }}
        >
          <p>
            Nguồn <strong>{referenceLabel(deleting)}</strong> đang được dùng ở:
          </p>
          <ul>
            {deletingUses.map((use) => (
              <li key={describeUse(use)}>{describeUse(use)}</li>
            ))}
          </ul>
          <p className="small muted">Xóa nguồn sẽ gỡ nó khỏi các bước và cấp gợi ý trên.</p>
        </ConfirmDialog>
      )}
    </section>
  );
}

function ReferenceBody({
  reference,
  uses,
  readOnly,
  issues,
  onChange,
}: {
  reference: Reference;
  uses: string[];
  readOnly: boolean;
  issues: AuthoringIssue[];
  onChange: (patch: Partial<Reference>) => void;
}) {
  const fieldError = (field: string) =>
    issues.find((issue) => issue.level === "error" && issue.path.endsWith(`/${field}`))?.message;
  const other = issues.filter(
    (issue) => issue.level === "error" && !/\/(kind|title|location|quote)$/.test(issue.path),
  );
  return (
    <div className="editor-panel__stack">
      <Field label="Loại nguồn" error={fieldError("kind")}>
        {(props) => (
          <select
            {...props}
            className="input node-form__input--select"
            disabled={readOnly}
            value={reference.kind ?? ""}
            onChange={(event) => onChange({ kind: (event.target.value || undefined) as ReferenceKind })}
          >
            {!reference.kind && <option value="">— Chọn loại —</option>}
            {Object.entries(REFERENCE_KINDS).map(([kind, label]) => (
              <option key={kind} value={kind}>
                {label}
              </option>
            ))}
          </select>
        )}
      </Field>

      <Field label="Tên nguồn" error={fieldError("title")}>
        {(props) => (
          <input
            {...props}
            type="text"
            className="input"
            disabled={readOnly}
            maxLength={MAX_TITLE}
            value={reference.title ?? ""}
            placeholder="Ví dụ: Giáo trình Tin học văn phòng"
            onChange={(event) => onChange({ title: event.target.value })}
          />
        )}
      </Field>

      <Field label="Vị trí (tùy chọn)" error={fieldError("location")}>
        {(props) => (
          <input
            {...props}
            type="text"
            className="input"
            disabled={readOnly}
            maxLength={MAX_LOCATION}
            value={reference.location ?? ""}
            placeholder="Chương, mục, trang hoặc trang tính/ô"
            onChange={(event) => onChange({ location: event.target.value })}
          />
        )}
      </Field>

      <Field label="Đoạn trích (tùy chọn)" error={fieldError("quote")}>
        {(props) => (
          <textarea
            {...props}
            className="input textarea"
            rows={2}
            disabled={readOnly}
            maxLength={MAX_QUOTE}
            value={reference.quote ?? ""}
            placeholder="Đoạn ngắn nguyên văn gia sư dẫn ra."
            onChange={(event) => onChange({ quote: event.target.value })}
          />
        )}
      </Field>

      <p className="small muted">
        {uses.length > 0 ? `Đang gắn vào: ${uses.join(", ")}.` : "Chưa gắn vào bước hay cấp gợi ý nào."}
        {reference.textbook_chunk_id ? " Lấy từ giáo trình đã lập chỉ mục." : ""}
      </p>

      {other.map((issue) => (
        <p key={`${issue.path}:${issue.code}`} className="field__error" role="alert">
          {issue.message}
        </p>
      ))}
    </div>
  );
}

function PassageFinder({
  doc,
  disabled,
  search,
  onSearchChange,
  onAdd,
}: {
  doc: AuthoringDoc;
  disabled: boolean;
  search?: PassageSearchDraft;
  onSearchChange?: (next: PassageSearchDraft) => void;
  onAdd: (passage: Parameters<typeof referenceFromPassage>[0]) => void;
}) {
  const [internal, setInternal] = useState<PassageSearchDraft>({ input: "", query: "" });
  const current = search ?? internal;
  const setSearch = onSearchChange ?? setInternal;
  const result = useSearchPassages(current.query);

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setSearch({ ...current, query: current.input.trim() });
  }

  return (
    <div className="references-panel__finder">
      <form
        className="references-panel__search"
        onSubmit={handleSubmit}
        role="search"
        aria-label="Tìm đoạn giáo trình"
      >
        <input
          type="search"
          className="input"
          aria-label="Từ khóa tìm trong giáo trình"
          placeholder="Tìm trong giáo trình, ví dụ “hàm SUM”"
          maxLength={500}
          value={current.input}
          onChange={(event) => setSearch({ ...current, input: event.target.value })}
        />
        <button type="submit" className="btn btn--small" disabled={!current.input.trim()}>
          Tìm
        </button>
      </form>
      {result.isFetching && <Loading label="Đang tìm…" />}
      <ErrorAlert error={result.error} />
      {result.data?.length === 0 && (
        <p className="small muted">
          Không tìm thấy đoạn nào. Giáo trình chưa lập chỉ mục thì bấm “+ Nguồn nhập tay”.
        </p>
      )}
      {result.data && result.data.length > 0 && (
        <ol className="passages" aria-label="Đoạn giáo trình tìm được">
          {result.data.map((passage) => {
            const added = referenceOfPassage(doc, passage.chunk_id);
            return (
              <li key={passage.chunk_id}>
                <div className="passages__head">
                  <strong>{passage.heading}</strong>
                  <span className="muted small">
                    {passage.textbook_title}
                    {passage.page != null && ` · trang ${String(passage.page)}`}
                  </span>
                  <button
                    type="button"
                    className="btn btn--small"
                    disabled={disabled || added !== undefined}
                    aria-label={`Thêm làm nguồn: ${passage.heading}`}
                    onClick={() => onAdd(passage)}
                  >
                    {added ? "Đã thêm" : "Thêm làm nguồn"}
                  </button>
                </div>
                <p className="passages__text">
                  {passage.content.length > PREVIEW_CHARS
                    ? `${passage.content.slice(0, PREVIEW_CHARS)}…`
                    : passage.content}
                </p>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
