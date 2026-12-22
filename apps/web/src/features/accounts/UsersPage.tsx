import { useState } from "react";

import type { Role } from "@/api/types";
import { EmptyState } from "@/components/EmptyState";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Loading } from "@/components/Loading";
import { PageHeader } from "@/components/PageHeader";
import { SegmentedControl } from "@/components/SegmentedControl";
import { ROLE_LABELS } from "@/features/auth/authContext";

import { PAGE_SIZE, useUsers } from "./accountsApi";
import { ImportUsersDialog } from "./ImportUsersDialog";
import { UserCreateDialog } from "./UserCreateDialog";

type RoleFilter = "all" | Role;

const FILTERS: readonly { value: RoleFilter; label: string }[] = [
  { value: "all", label: "Tất cả" },
  { value: "teacher", label: "Giảng viên" },
  { value: "student", label: "Học viên" },
  { value: "admin", label: "Quản trị viên" },
];

export function UsersPage() {
  const [role, setRole] = useState<RoleFilter>("all");
  const [page, setPage] = useState(1);
  const [dialog, setDialog] = useState<"create" | "import" | null>(null);
  const users = useUsers(role === "all" ? undefined : role, page);
  const total = users.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <>
      <PageHeader
        title="Tài khoản"
        subtitle="Giảng viên đăng nhập trang này; học viên đăng nhập ứng dụng Gia sư Excel trên máy tính."
        actions={
          <>
            <button type="button" className="btn" onClick={() => setDialog("import")}>
              Nhập từ CSV
            </button>
            <button type="button" className="btn btn--primary" onClick={() => setDialog("create")}>
              Thêm tài khoản
            </button>
          </>
        }
      />
      <div className="toolbar">
        <SegmentedControl
          label="Lọc theo vai trò"
          options={FILTERS}
          value={role}
          onChange={(next) => {
            setRole(next);
            setPage(1);
          }}
        />
      </div>
      {users.isPending && <Loading />}
      <ErrorAlert error={users.error} />
      {users.data && users.data.items.length === 0 && (
        <EmptyState
          title="Không có tài khoản nào."
          description={
            role === "all"
              ? "Thêm từng tài khoản hoặc nhập nhanh danh sách học viên từ file CSV."
              : "Không có tài khoản nào thuộc vai trò đang chọn."
          }
          action={
            role === "all" ? (
              <button type="button" className="btn" onClick={() => setDialog("import")}>
                Nhập danh sách từ CSV
              </button>
            ) : (
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setRole("all");
                  setPage(1);
                }}
              >
                Xem tất cả vai trò
              </button>
            )
          }
        />
      )}
      {users.data && users.data.items.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Họ tên</th>
                <th>Email</th>
                <th>Vai trò</th>
                <th>Trạng thái</th>
              </tr>
            </thead>
            <tbody>
              {users.data.items.map((u) => (
                <tr key={u.id}>
                  <td>{u.full_name}</td>
                  <td>{u.email}</td>
                  <td>{ROLE_LABELS[u.role]}</td>
                  <td>
                    {u.is_active === false ? (
                      <span className="badge">Đã khóa</span>
                    ) : (
                      <span className="badge badge--green">Đang dùng</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {pages > 1 && (
        <div className="row section-gap--small">
          <button
            type="button"
            className="btn btn--small"
            disabled={page <= 1}
            onClick={() => setPage(page - 1)}
          >
            ← Trước
          </button>
          <span className="muted small">
            Trang {page}/{pages} · {total} tài khoản
          </span>
          <button
            type="button"
            className="btn btn--small"
            disabled={page >= pages}
            onClick={() => setPage(page + 1)}
          >
            Sau →
          </button>
        </div>
      )}
      {dialog === "create" && <UserCreateDialog onClose={() => setDialog(null)} />}
      {dialog === "import" && <ImportUsersDialog onClose={() => setDialog(null)} />}
    </>
  );
}
