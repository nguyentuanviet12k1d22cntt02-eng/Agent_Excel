import { useState } from "react";

import { errorMessage } from "@/api/errors";
import type { Textbook } from "@/api/types";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { EmptyState } from "@/components/EmptyState";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Loading } from "@/components/Loading";
import { Menu } from "@/components/Menu";
import { PageHeader } from "@/components/PageHeader";

import { useDeleteTextbook, useTextbooks } from "./materialsApi";
import { PassageSearch } from "./PassageSearch";
import { TextbookStatusBadge } from "./TextbookStatusBadge";
import { TextbookUploadDialog } from "./TextbookUploadDialog";

export function TextbooksPage() {
  const textbooks = useTextbooks();
  const remove = useDeleteTextbook();
  const [uploading, setUploading] = useState(false);
  const [deleting, setDeleting] = useState<Textbook | null>(null);

  function confirmDelete() {
    if (!deleting) return;
    remove.mutate(deleting.id, {
      onSuccess: () => {
        setDeleting(null);
      },
    });
  }

  return (
    <>
      <PageHeader
        title="Giáo trình"
        subtitle="Tải lên giáo trình PDF hoặc DOCX để tra cứu và trích dẫn khi soạn kịch bản."
        actions={
          <button type="button" className="btn btn--primary" onClick={() => setUploading(true)}>
            Tải giáo trình lên
          </button>
        }
      />
      {textbooks.isPending && <Loading />}
      <ErrorAlert error={textbooks.error} />
      {textbooks.data?.length === 0 && (
        <EmptyState
          title="Chưa có giáo trình nào."
          description="Tải lên file PDF hoặc DOCX có tiêu đề chương, mục rõ ràng để hệ thống lập chỉ mục."
          action={
            <button type="button" className="btn" onClick={() => setUploading(true)}>
              Tải giáo trình đầu tiên
            </button>
          }
        />
      )}
      {textbooks.data && textbooks.data.length > 0 && (
        <div className="table-wrap table-wrap--menu">
          <table className="table">
            <thead>
              <tr>
                <th>Tên giáo trình</th>
                <th>Loại file</th>
                <th>Trạng thái</th>
                <th className="actions">
                  <span className="sr-only">Thao tác</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {textbooks.data.map((textbook) => (
                <tr key={textbook.id}>
                  <td>{textbook.title}</td>
                  <td>{textbook.file_type?.toUpperCase() ?? "—"}</td>
                  <td>
                    <TextbookStatusBadge textbook={textbook} />
                    {textbook.status === "failed" && textbook.error && (
                      <div className="field__error">{textbook.error}</div>
                    )}
                  </td>
                  <td className="actions">
                    <Menu
                      trigger={<span aria-hidden="true">⋯</span>}
                      triggerLabel={`Thao tác giáo trình ${textbook.title}`}
                      menuLabel={`Thao tác giáo trình ${textbook.title}`}
                      variant="ghost"
                      size="small"
                      align="right"
                      items={[
                        {
                          id: "delete",
                          label: "Xóa",
                          danger: true,
                          onSelect: () => {
                            remove.reset();
                            setDeleting(textbook);
                          },
                        },
                      ]}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <PassageSearch />

      {uploading && <TextbookUploadDialog onClose={() => setUploading(false)} />}
      {deleting && (
        <ConfirmDialog
          title="Xóa giáo trình"
          confirmLabel="Xóa"
          danger
          busy={remove.isPending}
          error={remove.error ? errorMessage(remove.error) : null}
          onConfirm={confirmDelete}
          onCancel={() => setDeleting(null)}
        >
          <p>
            Xóa giáo trình <strong>{deleting.title}</strong> và các đoạn đã lập chỉ mục? Kịch bản đã lưu vẫn
            giữ đoạn trích cũ.
          </p>
        </ConfirmDialog>
      )}
    </>
  );
}
