import { useState } from "react";
import { Link, useLocation, useParams } from "react-router";

import type { Exercise, ScriptVersionSummary } from "@/api/types";
import { Alert } from "@/components/Alert";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Loading } from "@/components/Loading";
import { useExercise } from "@/features/materials/materialsApi";
import { useScriptVersions } from "@/features/publishing/publishingApi";
import { formatDateTime } from "@/lib/format";

import { AUTHORING_FORMAT, type AuthoringDoc } from "./authoring";
import { AuthoringWorkspace } from "./AuthoringWorkspace";
import {
  type AuthoringDraft,
  discardDraft,
  useAuthoringDraftQuery,
  useDraftFromVersion,
  useScriptVersion,
} from "./scriptApi";
import { VersionWorkspace } from "./VersionWorkspace";

import "./editor.css";
import "./stepDetail.css";
import "./aiReview.css";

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

/** Trang soạn thủ công của một bài: mở bản đang soạn trên máy chủ (chưa có thì xem `ComposeEntry`). */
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
  return <ComposeEntry key={exercise.data.id} exercise={exercise.data} draft={draft.data} />;
}

/**
 * Lưu thành bản thì máy chủ xóa bản đang soạn. Vào soạn lại mà mở ngay trang trống thì giảng viên tưởng mất bài, nên
 * bài đã có bản kịch bản thì hỏi: sửa tiếp bản mới nhất hay soạn mới. Soạn bằng AI, chép từ bài khác thì vào thẳng.
 */
function ComposeEntry({ exercise, draft }: { exercise: Exercise; draft: AuthoringDraft | null }) {
  const location = useLocation();
  // Đã mở trình soạn thì không hỏi lại: lưu thành bản xong bản đang soạn về null, danh sách bản được tải lại
  const [asking, setAsking] = useState(() => {
    const state = location.state as { aiCompose?: boolean; transfer?: unknown } | null;
    return draft === null && !state?.aiCompose && !state?.transfer;
  });
  const versions = useScriptVersions(asking ? exercise.id : "");
  if (asking && (draft || versions.data?.length === 0)) setAsking(false);
  else if (asking) {
    if (versions.isPending) return <Loading />;
    if (versions.error) return <ErrorAlert error={versions.error} />;
    const latest = versions.data.reduce<ScriptVersionSummary | null>(
      (best, version) => (best && best.revision >= version.revision ? best : version),
      null,
    );
    if (latest) {
      return <SavedVersionNotice exercise={exercise} latest={latest} onStartEmpty={() => setAsking(false)} />;
    }
  }
  return <AuthoringWorkspace exercise={exercise} initial={draft} />;
}

function SavedVersionNotice({
  exercise,
  latest,
  onStartEmpty,
}: {
  exercise: Exercise;
  latest: ScriptVersionSummary;
  onStartEmpty: () => void;
}) {
  const fromVersion = useDraftFromVersion(exercise.id);
  return (
    <div className="script-studio content">
      <section className="card">
        <h1>Bài này đã có kịch bản</h1>
        <p>
          Bài “{exercise.title}” đã lưu bản {latest.revision} ({formatDateTime(latest.created_at)}) và không
          có bản nào đang soạn dở. Sửa tiếp thì bản đã lưu vẫn giữ nguyên, lưu xong sẽ thành bản mới.
        </p>
        <ErrorAlert error={fromVersion.error} />
        <div className="compose-entry__actions">
          <button
            type="button"
            className="btn btn--primary"
            disabled={fromVersion.isPending}
            onClick={() => fromVersion.mutate({ versionId: latest.id, replace: false })}
          >
            Sửa tiếp bản {latest.revision}
          </button>
          <Link className="btn" to={`/scripts/${latest.id}`}>
            Xem bản {latest.revision}
          </Link>
          <button type="button" className="btn" disabled={fromVersion.isPending} onClick={onStartEmpty}>
            Soạn mới từ đầu
          </button>
        </div>
      </section>
    </div>
  );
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
