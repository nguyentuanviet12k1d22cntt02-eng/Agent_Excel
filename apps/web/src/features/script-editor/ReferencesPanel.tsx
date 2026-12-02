import { type SubmitEvent, useState } from "react";

import { ConfirmDialog } from "@/components/ConfirmDialog";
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

const PREVIEW_CHARS = 300;

/**
 * Nguồn trích dẫn của bài (GĐ7 bước 7.1): tìm đoạn giáo trình đã lập chỉ mục qua `/textbooks/search` để thêm,
 * hoặc nhập tay khi giáo trình chưa lập chỉ mục. Sửa nguồn thì mọi bước, cấp gợi ý đang dùng thấy ngay; xóa
 * nguồn thì gỡ khỏi mọi nơi dùng. Lỗi của Backend lấy theo đường dẫn `/references/<i>/…`.
 */
export function ReferencesPanel({
  doc,
  readOnly,
  issues = [],
  onChange,
}: {
  doc: AuthoringDoc;
  readOnly: boolean;
  issues?: AuthoringIssue[];
  onChange: (change: (doc: AuthoringDoc) => AuthoringDoc) => void;
}) {
  const references = docReferences(doc);
  const [deleting, setDeleting] = useState<Reference | null>(null);
  const full = references.length >= MAX_REFERENCES;
  const deletingUses = deleting ? referenceUses(doc, deleting.id) : [];

  function remove(ref: Reference) {
    if (referenceUses(doc, ref.id).length > 0) setDeleting(ref);
    else onChange((current) => removeReference(current, ref.id));
  }

  return (
    <section
      id="references-panel"
      className="node-config-panel references-panel"
      aria-label="Nguồn trích dẫn của bài"
    >
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Toàn bài</span>
          <h3>Nguồn trích dẫn</h3>
          <p className="muted small">
            Đoạn giáo trình hoặc ghi chú gia sư dẫn ra khi giải thích. Thêm nguồn ở đây rồi gắn vào bước hoặc
            từng cấp gợi ý (phần Gợi ý 4 cấp của bước).
          </p>
        </div>
      </header>

      <PassageFinder
        doc={doc}
        readOnly={readOnly || full}
        onAdd={(passage) =>
          onChange((current) => addReference(current, referenceFromPassage(passage, newReferenceId(current))))
        }
      />

      {references.length === 0 ? (
        <p className="small muted">Bài chưa có nguồn trích dẫn nào.</p>
      ) : (
        <ol className="references-panel__list" aria-label="Các nguồn của bài">
          {references.map((ref, index) => (
            <ReferenceCard
              key={ref.id}
              reference={ref}
              uses={referenceUses(doc, ref.id).map(describeUse)}
              readOnly={readOnly}
              issues={issues.filter((issue) =>
                new RegExp(`^/references/${String(index)}(/|$)`).test(issue.path),
              )}
              onChange={(patch) => onChange((current) => updateReference(current, ref.id, patch))}
              onRemove={() => remove(ref)}
            />
          ))}
        </ol>
      )}
      <div>
        <button
          type="button"
          className="btn btn--small"
          disabled={readOnly || full}
          title={full ? `Mỗi bài tối đa ${String(MAX_REFERENCES)} nguồn.` : undefined}
          onClick={() =>
            onChange((current) =>
              addReference(current, { id: newReferenceId(current), kind: "teacher_note" }),
            )
          }
        >
          + Nguồn nhập tay
        </button>
      </div>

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

function ReferenceCard({
  reference,
  uses,
  readOnly,
  issues,
  onChange,
  onRemove,
}: {
  reference: Reference;
  uses: string[];
  readOnly: boolean;
  issues: AuthoringIssue[];
  onChange: (patch: Partial<Reference>) => void;
  onRemove: () => void;
}) {
  const name = referenceLabel(reference);
  const fieldError = (field: string) =>
    issues.find((issue) => issue.level === "error" && issue.path.endsWith(`/${field}`))?.message;
  const other = issues.filter(
    (issue) => issue.level === "error" && !/\/(kind|title|location|quote)$/.test(issue.path),
  );
  return (
    <li
      className="references-panel__item"
      data-invalid={issues.some((i) => i.level === "error") || undefined}
    >
      <div className="references-panel__row">
        <Field label="Loại nguồn" error={fieldError("kind")}>
          {(props) => (
            <select
              {...props}
              className="input"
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
              className="input"
              disabled={readOnly}
              maxLength={MAX_LOCATION}
              value={reference.location ?? ""}
              placeholder="Chương, mục, trang hoặc sheet/ô"
              onChange={(event) => onChange({ location: event.target.value })}
            />
          )}
        </Field>
        <button
          type="button"
          className="btn btn--small btn--danger"
          aria-label={`Xóa nguồn ${name}`}
          disabled={readOnly}
          onClick={onRemove}
        >
          Xóa
        </button>
      </div>
      <Field label="Đoạn trích (tùy chọn)" error={fieldError("quote")} full>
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
        {uses.length > 0 ? `Dùng ở: ${uses.join(", ")}.` : "Chưa gắn vào bước hay cấp gợi ý nào."}
        {reference.textbook_chunk_id ? " Lấy từ giáo trình đã lập chỉ mục." : ""}
      </p>
      {other.map((issue) => (
        <p key={`${issue.path}:${issue.code}`} className="field__error" role="alert">
          {issue.message}
        </p>
      ))}
    </li>
  );
}

function PassageFinder({
  doc,
  readOnly,
  onAdd,
}: {
  doc: AuthoringDoc;
  readOnly: boolean;
  onAdd: (passage: Parameters<typeof referenceFromPassage>[0]) => void;
}) {
  const [input, setInput] = useState("");
  const [query, setQuery] = useState("");
  const result = useSearchPassages(query);

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuery(input.trim());
  }

  return (
    <div className="references-panel__finder">
      <form className="row" onSubmit={handleSubmit} role="search" aria-label="Tìm đoạn giáo trình">
        <input
          type="search"
          className="input grow"
          aria-label="Từ khóa tìm trong giáo trình"
          placeholder="Tìm trong giáo trình, ví dụ “hàm SUM”"
          maxLength={500}
          value={input}
          onChange={(event) => setInput(event.target.value)}
        />
        <button type="submit" className="btn btn--small" disabled={!input.trim()}>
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
                    disabled={readOnly || added !== undefined}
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
