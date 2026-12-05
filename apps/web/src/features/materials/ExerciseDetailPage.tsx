import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { errorMessage } from "@/api/errors";
import { Alert } from "@/components/Alert";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Loading } from "@/components/Loading";
import { PageHeader } from "@/components/PageHeader";
import { AssignDialog } from "@/features/accounts/AssignDialog";
import { VersionHistory } from "@/features/publishing/VersionHistory";
import { useAiStatus } from "@/features/script-editor/scriptApi";

import { ExerciseEditDialog } from "./ExerciseEditDialog";
import { ExerciseInfoCard } from "./ExerciseInfoCard";
import { useDeleteExercise, useExercise } from "./materialsApi";

export function ExerciseDetailPage() {
  const { exerciseId = "" } = useParams();
  const navigate = useNavigate();
  const exercise = useExercise(exerciseId);
  const remove = useDeleteExercise();
  const ai = useAiStatus();
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [assigning, setAssigning] = useState(false);

  if (exercise.isPending) return <Loading />;
  if (exercise.error) return <ErrorAlert error={exercise.error} />;
  const data = exercise.data;

  return (
    <>
      <PageHeader
        back={<Link to="/exercises">← Bài tập</Link>}
        title={data.title}
        subtitle={
          <>
            Mã bài <code>{data.code}</code> · Trang tính mở đầu <strong>{data.sheet_name}</strong>
          </>
        }
        actions={
          <>
            <Link className="btn btn--primary" to={`/exercises/${data.id}/compose`}>
              Soạn thủ công
            </Link>
            {ai.data?.available && (
              <Link
                className="btn btn--primary"
                to={`/exercises/${data.id}/compose`}
                state={{ aiCompose: true }}
                title="AI soạn quy trình từ file đề và file đáp án rồi mở trình soạn để sửa"
              >
                Soạn bằng AI
              </Link>
            )}
            <button type="button" className="btn" onClick={() => setAssigning(true)}>
              Giao cho lớp
            </button>
            <button type="button" className="btn" onClick={() => setEditing(true)}>
              Sửa thông tin
            </button>
            <button
              type="button"
              className="btn btn--danger"
              onClick={() => {
                remove.reset();
                setDeleting(true);
              }}
            >
              Xóa bài
            </button>
          </>
        }
      />
      {(data.warnings?.length ?? 0) > 0 && (
        <Alert kind="warning" title="Cần xem lại file đề và đáp án">
          <ul>
            {data.warnings?.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        </Alert>
      )}
      <ExerciseInfoCard exercise={data} />
      <VersionHistory exercise={data} />

      {editing && <ExerciseEditDialog exercise={data} onClose={() => setEditing(false)} />}
      {assigning && <AssignDialog exerciseId={data.id} onClose={() => setAssigning(false)} />}
      {deleting && (
        <ConfirmDialog
          title="Xóa bài tập"
          confirmLabel="Xóa bài"
          danger
          busy={remove.isPending}
          error={remove.error ? errorMessage(remove.error) : null}
          onCancel={() => setDeleting(false)}
          onConfirm={() =>
            remove.mutate(data.id, {
              onSuccess: () => void navigate("/exercises", { replace: true }),
            })
          }
        >
          <p>
            Xóa bài <strong>{data.title}</strong> cùng file đề, file đáp án và mọi bản kịch bản? Bài đã có học
            viên làm thì không xóa được.
          </p>
        </ConfirmDialog>
      )}
    </>
  );
}
