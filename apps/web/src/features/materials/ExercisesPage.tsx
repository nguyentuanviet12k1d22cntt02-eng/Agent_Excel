import { useDeferredValue, useState } from "react";
import { Link, useNavigate } from "react-router";

import type { Exercise } from "@/api/types";
import { EmptyState } from "@/components/EmptyState";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Loading } from "@/components/Loading";
import { Menu, type MenuItem } from "@/components/Menu";
import { PageHeader } from "@/components/PageHeader";
import { ScriptStatusBadge } from "@/components/ScriptStatusBadge";

import { useExercises } from "./materialsApi";

/** Đích làm tiếp phù hợp nhất theo dữ liệu phiên bản hiện có của bài tập. */
function nextActionOf(exercise: Exercise): { to: string; label: string } {
  const latest = exercise.latest_version;
  if (!latest && !exercise.published_version) {
    return { to: `/exercises/${exercise.id}/compose`, label: "Soạn kịch bản" };
  }
  if (latest?.status === "draft") {
    return { to: `/scripts/${latest.id}`, label: "Mở bản nháp" };
  }
  if (latest?.status === "pending_review") {
    return { to: `/scripts/${latest.id}`, label: "Xem để duyệt" };
  }
  if (latest?.status === "approved") {
    return { to: `/scripts/${latest.id}`, label: "Phát hành" };
  }
  return { to: `/exercises/${exercise.id}`, label: "Chi tiết & giao lớp" };
}

export function ExercisesPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const query = useDeferredValue(search.trim());
  const exercises = useExercises(query);

  return (
    <>
      <PageHeader
        title="Bài tập"
        subtitle="Quản lý file đề, file đáp án và trạng thái kịch bản của từng bài."
        actions={
          <Link to="/exercises/new" className="btn btn--primary">
            Tạo bài tập
          </Link>
        }
      />
      <div className="toolbar">
        <input
          type="search"
          aria-label="Tìm bài tập"
          placeholder="Tìm theo tên hoặc mã bài"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>
      {exercises.isPending && <Loading />}
      <ErrorAlert error={exercises.error} />
      {exercises.data?.length === 0 && (
        <EmptyState
          title={query ? "Không có bài nào khớp." : "Chưa có bài tập nào."}
          description={
            query
              ? "Thử tìm bằng từ khóa khác hoặc xóa ô tìm kiếm để xem tất cả bài."
              : "Tạo bài tập mới với file đề và file đáp án Excel để bắt đầu soạn kịch bản."
          }
          action={
            query ? (
              <button type="button" className="btn" onClick={() => setSearch("")}>
                Xóa tìm kiếm
              </button>
            ) : (
              <Link to="/exercises/new" className="btn">
                Tạo bài tập đầu tiên
              </Link>
            )
          }
        />
      )}
      {exercises.data && exercises.data.length > 0 && (
        <div className="table-wrap table-wrap--menu">
          <table className="table">
            <thead>
              <tr>
                <th>Bài tập</th>
                <th>Trang tính</th>
                <th>Kịch bản mới nhất</th>
                <th>Phát hành cho học viên</th>
                <th className="actions">
                  <span className="sr-only">Thao tác</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {exercises.data.map((exercise) => {
                const next = nextActionOf(exercise);
                const latest = exercise.latest_version;
                const menuItems: MenuItem[] = [
                  {
                    id: "detail",
                    label: "Chi tiết bài tập",
                    onSelect: () => void navigate(`/exercises/${exercise.id}`),
                  },
                  {
                    id: "compose",
                    label: "Soạn thủ công",
                    onSelect: () => void navigate(`/exercises/${exercise.id}/compose`),
                  },
                  ...(latest
                    ? [
                        {
                          id: "latest",
                          label: `Mở bản ${String(latest.revision)}`,
                          onSelect: () => void navigate(`/scripts/${latest.id}`),
                        } satisfies MenuItem,
                      ]
                    : []),
                ];
                return (
                  <tr
                    key={exercise.id}
                    className="table__row--clickable"
                    onClick={(event) => {
                      const target = event.target as HTMLElement | null;
                      if (target?.closest("a, button, [role='menu']")) return;
                      void navigate(next.to);
                    }}
                  >
                    <td>
                      <div>
                        <Link to={`/exercises/${exercise.id}`}>{exercise.title}</Link>
                        {(exercise.warnings?.length ?? 0) > 0 && (
                          <span
                            className="badge badge--yellow badge--inline"
                            title={exercise.warnings?.join("\n")}
                          >
                            {exercise.warnings?.length} cảnh báo
                          </span>
                        )}
                      </div>
                      <code className="muted small">{exercise.code}</code>
                    </td>
                    <td>{exercise.sheet_name}</td>
                    <td>
                      {exercise.latest_version ? (
                        <span className="row">
                          <span className="muted small">bản {exercise.latest_version.revision}</span>
                          <ScriptStatusBadge status={exercise.latest_version.status} />
                        </span>
                      ) : (
                        <span className="badge">Chưa có bản</span>
                      )}
                    </td>
                    <td>
                      {exercise.published_version ? (
                        <span className="row">
                          <span className="badge badge--green">Đã phát hành</span>
                          <span className="small">Bản {exercise.published_version.revision}</span>
                        </span>
                      ) : (
                        <span className="muted small">Chưa phát hành</span>
                      )}
                    </td>
                    <td className="actions">
                      <span className="table__actions-row">
                        <Link to={next.to} className="btn btn--small">
                          {next.label}
                        </Link>
                        <Menu
                          trigger={<span aria-hidden="true">⋯</span>}
                          triggerLabel={`Thao tác bài ${exercise.title}`}
                          menuLabel={`Thao tác bài ${exercise.title}`}
                          items={menuItems}
                          variant="ghost"
                          size="small"
                          align="right"
                        />
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
