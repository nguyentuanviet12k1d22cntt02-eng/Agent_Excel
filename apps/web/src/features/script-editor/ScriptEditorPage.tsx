import { useState } from "react";
import { useParams } from "react-router";

import type { Exercise } from "@/api/types";
import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Loading } from "@/components/Loading";
import { useExercise } from "@/features/materials/materialsApi";

import { AUTHORING_FORMAT, type AuthoringDoc } from "./authoring";
import { AuthoringWorkspace } from "./AuthoringWorkspace";
import { discardDraft, useAuthoringDraftQuery, useScriptVersion } from "./scriptApi";
import { VersionWorkspace } from "./VersionWorkspace";

import "./editor.css";
import "./stepDetail.css";

/** Trang một phiên bản: chỉ xem; sửa thì mở thành bản đang soạn (soan-thu-cong.md, quyết định Q1). */
export function ScriptEditorPage() {
  const { versionId = "" } = useParams();
  const version = useScriptVersion(versionId);
  const exercise = useExercise(version.data?.exercise_id ?? "");
  if (version.isPending) return <Loading />;
  if (version.error) return <ErrorAlert error={version.error} />;
  if (exercise.error) return <ErrorAlert error={exercise.error} />;
  if (!exercise.data) return <Loading />;
  const authoring = (version.data.authoring ?? null) as AuthoringDoc | null;
  if (!authoring) {
    return (
      <div className="script-studio">
        <Alert kind="warning">
          Bản {version.data.revision} không mở được trên trình soạn vì kịch bản không đúng định dạng v1. Mở
          bản khác trong lịch sử của bài, hoặc soạn lại.
        </Alert>
      </div>
    );
  }
  return (
    <VersionWorkspace
      key={version.data.id}
      version={version.data}
      exercise={exercise.data}
      authoring={authoring}
    />
  );
}

/** Trang soạn thủ công của một bài: mở bản đang soạn trên máy chủ (chưa có thì bắt đầu trống). */
export function ManualScriptEditorPage() {
  const { exerciseId = "" } = useParams();
  const exercise = useExercise(exerciseId);
  const draft = useAuthoringDraftQuery(exerciseId);
  if (exercise.error) return <ErrorAlert error={exercise.error} />;
  if (draft.error) return <ErrorAlert error={draft.error} />;
  if (!exercise.data || draft.data === undefined) return <Loading />;
  if (draft.data && draft.data.format !== AUTHORING_FORMAT) {
    return <LegacyDraftNotice exercise={exercise.data} onDiscarded={() => void draft.refetch()} />;
  }
  return <AuthoringWorkspace key={exercise.data.id} exercise={exercise.data} initial={draft.data} />;
}

function LegacyDraftNotice({ exercise, onDiscarded }: { exercise: Exercise; onDiscarded: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  return (
    <div className="script-studio content">
      <Alert kind="warning">
        Bản đang soạn của bài “{exercise.title}” được lưu theo trình soạn cũ và còn dở, chưa chuyển sang định
        dạng mới được. Bỏ bản này để soạn lại từ đầu, hoặc mở một phiên bản đã lưu trong lịch sử của bài rồi
        bấm “Sửa bản này”.
      </Alert>
      <ErrorAlert error={error} />
      <button
        type="button"
        className="btn btn--danger"
        disabled={busy}
        onClick={() => {
          setBusy(true);
          discardDraft(exercise.id)
            .then(onDiscarded)
            .catch(setError)
            .finally(() => setBusy(false));
        }}
      >
        Bỏ bản cũ và soạn lại
      </button>
    </div>
  );
}
