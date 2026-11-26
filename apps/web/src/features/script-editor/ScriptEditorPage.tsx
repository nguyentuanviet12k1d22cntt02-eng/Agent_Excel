import { useEffect, useMemo, useRef, useState } from "react";
import { useBlocker, useLocation, useNavigate, useParams } from "react-router";

import { ApiError } from "@/api/errors";
import type { Exercise, Script, ScriptVersion } from "@/api/types";
import { Alert } from "@/components/Alert";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Loading } from "@/components/Loading";
import { useExercise } from "@/features/materials/materialsApi";

import { AddStepDialog } from "./AddStepDialog";
import { BlockCanvas } from "./BlockCanvas";
import { RunInExcelDialog } from "./RunInExcelDialog";
import { StepDetailEditor } from "./StepDetailEditor";
import {
  clearStepNodeMap,
  loadStepNodeMap,
  repairStep,
  resolveStepNodes,
  saveStepNodeMap,
  type StepContentNode,
  type StepNodeMap,
  stepNodesStorageKey,
} from "./stepContentNodes";
import {
  fixHint,
  issueCountByStep,
  issuePlace,
  nodeProblems,
  reportIssues,
  stepIndexOf,
} from "./saveReadiness";
import {
  type WorkingScriptDraft,
  useFinalizeWorkingScriptDraft,
  useSaveScript,
  useSaveWorkingScriptDraft,
  useScriptVersion,
  useSheetPreview,
  useWorkingScriptDraft,
} from "./scriptApi";
import { validateScript } from "./scriptSchema";
import { sheetStepGroups } from "./sheetGroups";
import { insertStep, MAX_STEPS, useScriptDraft } from "./useScriptDraft";

import "./editor.css";

const AUTOSAVE_DELAY_MS = 800;

export function ScriptEditorPage() {
  const { versionId = "" } = useParams();
  const version = useScriptVersion(versionId);
  const exercise = useExercise(version.data?.exercise_id ?? "");
  if (version.isPending) return <Loading />;
  if (version.error) return <ErrorAlert error={version.error} />;
  if (exercise.error) return <ErrorAlert error={exercise.error} />;
  if (!exercise.data) return <Loading />;
  return <DiagramEditor key={version.data.id} version={version.data} exercise={exercise.data} />;
}

export function ManualScriptEditorPage() {
  const { exerciseId = "" } = useParams();
  const exercise = useExercise(exerciseId);
  const working = useWorkingScriptDraft(exerciseId);
  if (exercise.error) return <ErrorAlert error={exercise.error} />;
  if (working.error) return <ErrorAlert error={working.error} />;
  if (!exercise.data || working.data === undefined) return <Loading />;
  return <DiagramEditor key={exercise.data.id} exercise={exercise.data} working={working.data} />;
}

type EditorProps = { exercise: Exercise } & (
  { version: ScriptVersion; working?: never } | { version?: never; working: WorkingScriptDraft | null }
);

/** Giữ sơ đồ và thao tác lưu; nội dung của bản cũ không bị đổi khi chỉ mở trang. */
function DiagramEditor({ exercise, version, working }: EditorProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const initial = useMemo<Script>(
    () =>
      version?.content ??
      working?.content ?? {
        schema_version: "1",
        revision: 1,
        exercise: { id: exercise.code, title: exercise.title, sheet: exercise.sheet_name },
        steps: [],
      },
    [version?.content, working?.content, exercise],
  );
  const { draft, dirty, update, moveStep, updateStep, removeStep, reset } = useScriptDraft(
    version?.id ?? exercise.id,
    initial,
  );
  const save = useSaveScript(exercise.id, version?.id);
  const saveWorking = useSaveWorkingScriptDraft(exercise.id);
  const finalize = useFinalizeWorkingScriptDraft(exercise.id);
  const [revealProblems, setRevealProblems] = useState(0);
  const problemsRef = useRef<HTMLDivElement | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [adding, setAdding] = useState<{ groupIndex?: number; beforeIndex?: number } | null>(null);
  const [deletingIndex, setDeletingIndex] = useState<number | null>(null);
  const [runningInExcel, setRunningInExcel] = useState(false);
  const nodeStorageKey = stepNodesStorageKey(exercise.id, version?.id);
  const [stepNodeMap, setStepNodeMap] = useState<StepNodeMap>(() => loadStepNodeMap(nodeStorageKey));
  const leaving = useRef(false);

  function updateStepNodes(stepId: string, nodes: StepContentNode[]) {
    setStepNodeMap((previous) => {
      const next = { ...previous, [stepId]: nodes };
      saveStepNodeMap(nodeStorageKey, next);
      return next;
    });
  }

  function removeStepNodes(stepId: string) {
    setStepNodeMap((previous) => {
      if (!(stepId in previous)) return previous;
      const next = Object.fromEntries(Object.entries(previous).filter(([id]) => id !== stepId));
      saveStepNodeMap(nodeStorageKey, next);
      return next;
    });
  }

  function resetAll() {
    reset();
    setStepNodeMap({});
    clearStepNodeMap(nodeStorageKey);
  }
  const groups = useMemo(() => sheetStepGroups(draft), [draft]);
  const issues = useMemo(() => validateScript(draft), [draft]);
  const preview = useSheetPreview(adding ? exercise.id : undefined, "starter", draft.exercise.sheet);
  const activeIndex = draft.steps.findIndex(({ id }) => id === selectedId);
  const activeStep = activeIndex >= 0 ? (draft.steps[activeIndex] ?? null) : null;
  const activeGroup = groups.findIndex(({ start, end }) => activeIndex >= start && activeIndex < end);
  const busy = save.isPending || saveWorking.isPending || finalize.isPending;
  const sheetNames = preview.data?.sheet_names ?? [
    ...new Set([draft.exercise.sheet, ...groups.map(({ sheet }) => sheet)]),
  ];
  // Kết quả tự kiểm (tầng 3) của bản đang mở: chỉ đúng khi sơ đồ chưa đổi so với bản đã lưu
  const report = version && !dirty ? version.self_check_report : undefined;
  const reportErrors = useMemo(() => reportIssues(report?.errors ?? [], draft), [report?.errors, draft]);
  const reportWarnings = report?.warnings ?? [];
  const shownIssues = useMemo(() => [...issues, ...reportErrors], [issues, reportErrors]);
  const errorCounts = useMemo(() => issueCountByStep(shownIssues), [shownIssues]);
  const incomplete = draft.steps
    .map((step, index) => ({
      index,
      step,
      count: resolveStepNodes(step, sheetNames, stepNodeMap[step.id]).flatMap(nodeProblems).length,
    }))
    .filter(({ count }) => count > 0);
  const expectedToken = working?.edit_token ?? null;
  const { mutate: persist, isPending: persisting, isError: persistFailed } = saveWorking;
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      dirty && !leaving.current && currentLocation.pathname !== nextLocation.pathname,
  );

  useEffect(() => {
    if (version || !dirty || persisting || persistFailed) return;
    const timer = window.setTimeout(() => persist({ content: draft, expectedToken }), AUTOSAVE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [version, dirty, persisting, persistFailed, persist, draft, expectedToken]);

  useEffect(() => {
    leaving.current = false;
  }, [version?.id]);

  // Dữ liệu soạn trước đây có thể mang lỗi giảng viên không sửa được trên sơ đồ (yêu cầu bước trống, gợi ý
  // cấp 3 khoanh vùng cũ): tự sửa khi mở trang để không chặn lưu
  const needsRepair = draft.steps.some((step) => repairStep(step, draft.exercise.sheet) !== step);
  useEffect(() => {
    if (!needsRepair) return;
    update((current) => ({
      ...current,
      steps: current.steps.map((step) => repairStep(step, current.exercise.sheet)),
    }));
  }, [needsRepair, update]);

  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  function moveBlock(from: number, to: number) {
    const step = draft.steps[from];
    if (!step) return;
    moveStep(from, to - from);
    setSelectedId(step.id);
  }

  /** Không lưu được vì lỗi: mở bảng chỗ cần sửa, chọn bước lỗi đầu tiên. */
  function showProblems() {
    setRevealProblems((n) => n + 1);
    const first = issues.map((issue) => stepIndexOf(issue.path)).find((index) => index !== undefined);
    if (first !== undefined) setSelectedId(draft.steps[first]?.id ?? null);
    window.requestAnimationFrame(() => {
      const el = problemsRef.current;
      if (el && typeof el.scrollIntoView === "function") {
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });
  }

  function finished(saved: ScriptVersion) {
    if (Object.keys(stepNodeMap).length > 0) {
      saveStepNodeMap(stepNodesStorageKey(exercise.id, saved.id), stepNodeMap);
    }
    leaving.current = true;
    void navigate(`/scripts/${saved.id}`, { state: { savedRevision: saved.revision } });
  }

  async function finalizeWorking() {
    // Ghi nốt bản đang soạn (nếu tự lưu chưa kịp) rồi chuyển nó thành bản kịch bản có số hiệu.
    const token =
      dirty || !working
        ? (await saveWorking.mutateAsync({ content: draft, expectedToken })).edit_token
        : working.edit_token;
    finished(await finalize.mutateAsync(token));
  }

  function saveDiagram() {
    if (issues.length > 0) {
      showProblems();
      return;
    }
    if (!version) {
      finalizeWorking().catch(() => undefined);
      return;
    }
    save.mutate(draft, {
      onSuccess: finished,
    });
  }

  const savedRevision = (location.state as { savedRevision?: number } | null)?.savedRevision;
  const group = groups[activeGroup];
  const stepToDelete = deletingIndex !== null ? (draft.steps[deletingIndex] ?? null) : null;
  const conflict =
    (saveWorking.error instanceof ApiError && saveWorking.error.code === "script_draft_conflict") ||
    (finalize.error instanceof ApiError && finalize.error.code === "script_draft_conflict");
  const nothingToSave = version ? !dirty : draft.steps.length === 0;
  const saveDisabled = busy || conflict || nothingToSave;
  const saveReason = busy
    ? "Đang lưu…"
    : conflict
      ? "Bài này đang được sửa ở nơi khác: tải lại trang để lấy bản mới nhất."
      : nothingToSave
        ? version
          ? "Chưa có thay đổi nào so với bản đã lưu."
          : "Thêm ít nhất một bước trước khi lưu."
        : issues.length > 0
          ? `Còn ${String(issues.length)} lỗi: bấm để xem chỗ cần sửa.`
          : version
            ? "Lưu thành bản kịch bản mới (Backend kiểm lại và tự kiểm trên file đề, đáp án)."
            : "Lưu bản đang soạn thành bản kịch bản để chạy thử và gửi duyệt.";
  const statusText = busy
    ? "Đang lưu sơ đồ…"
    : issues.length > 0
      ? `Chưa lưu được: còn ${String(issues.length)} lỗi cần sửa.`
      : version
        ? dirty
          ? "Có thay đổi chưa lưu."
          : "Sơ đồ đã được lưu."
        : "Bản nháp tự lưu khi bạn sửa. Bấm “Lưu thành bản kịch bản” để chạy thử và gửi duyệt.";

  return (
    <div className="script-studio">
      <BlockCanvas
        script={draft}
        errorCounts={errorCounts}
        currentIndex={activeIndex}
        groups={groups}
        onSelect={(index) => setSelectedId(draft.steps[index]?.id ?? null)}
        onAdd={(slot) => setAdding(slot ?? {})}
        onMove={moveBlock}
        onDelete={setDeletingIndex}
        canAdd={!busy && draft.steps.length < MAX_STEPS}
        readOnly={busy}
        actions={
          <>
            {group && (
              <>
                <button
                  type="button"
                  className="btn"
                  disabled={busy || activeIndex === group.start}
                  onClick={() => moveBlock(activeIndex, activeIndex - 1)}
                >
                  ← Trước
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={busy || activeIndex === group.end - 1}
                  onClick={() => moveBlock(activeIndex, activeIndex + 1)}
                >
                  Sau →
                </button>
                <button
                  type="button"
                  className="btn btn--danger"
                  disabled={busy}
                  onClick={() => setDeletingIndex(activeIndex)}
                >
                  Xóa bước
                </button>
              </>
            )}
            {dirty && (
              <button type="button" className="btn" disabled={busy} onClick={resetAll}>
                Bỏ thay đổi
              </button>
            )}
            <button
              type="button"
              className="btn"
              disabled={!version}
              title={
                version
                  ? "Mở ứng dụng gia sư Desktop để chạy thử bản kịch bản đã lưu trên Excel"
                  : "Lưu sơ đồ thành bản kịch bản trước để chạy thử trên Desktop"
              }
              onClick={() => setRunningInExcel(true)}
            >
              ▶ Chạy thử trên Desktop
            </button>
            <button
              type="button"
              className="btn"
              onClick={saveDiagram}
              disabled={saveDisabled}
              title={saveReason}
              data-blocked={issues.length > 0 || undefined}
            >
              {busy ? "Đang lưu…" : version ? "Lưu sơ đồ" : "Lưu thành bản kịch bản"}
              {!busy && issues.length > 0 && (
                <span className="save-badge" aria-hidden="true">
                  {issues.length}
                </span>
              )}
            </button>
          </>
        }
      >
        <span className={`small ${issues.length > 0 ? "save-status--error" : "muted"}`} role="status">
          {statusText}
        </span>
        {!dirty && savedRevision !== undefined && (
          <Alert kind="success">Đã lưu thành bản {savedRevision}.</Alert>
        )}
        <ErrorAlert error={save.error} />
        <ErrorAlert error={saveWorking.error} />
        {adding && <ErrorAlert error={preview.error} />}
        <ErrorAlert error={finalize.error} />
        {(reportErrors.length > 0 || reportWarnings.length > 0) && (
          <div
            className={`save-problems${reportErrors.length > 0 ? " save-problems--blocking" : ""}`}
            role="region"
            aria-label="Tự kiểm trên file đề và đáp án"
          >
            <p className="save-problems__title">
              {reportErrors.length > 0
                ? `Tự kiểm bản ${String(version?.revision ?? "")} trên file đề và đáp án: ${String(reportErrors.length)} lỗi (chặn gửi duyệt, gia sư Desktop sẽ chấm sai).`
                : `Tự kiểm bản ${String(version?.revision ?? "")}: không có lỗi, còn ${String(reportWarnings.length)} điểm nên xem lại.`}
            </p>
            {reportErrors.length > 0 && (
              <ul className="save-problems__list">
                {reportErrors.map((issue) => {
                  const index = stepIndexOf(issue.path);
                  const step = index === undefined ? undefined : draft.steps[index];
                  return (
                    <li key={issue.path + issue.message} className="save-problem">
                      <p className="save-problem__what">
                        <strong>{step ? `Bước “${step.title || "Bước chưa có tên"}”` : "Cả kịch bản"}</strong>
                        : <span className="save-problem__error">{issue.message}</span>
                      </p>
                      {step && (
                        <button
                          type="button"
                          className="btn btn--small"
                          onClick={() => setSelectedId(step.id)}
                        >
                          Mở chỗ cần sửa
                        </button>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
            {reportWarnings.length > 0 && (
              <details>
                <summary className="save-problems__title save-problems__title--warn">
                  {reportWarnings.length} điểm nên xem lại
                </summary>
                <ul>
                  {reportWarnings.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        )}
        {(issues.length > 0 || incomplete.length > 0) && (
          <div
            ref={problemsRef}
            key={revealProblems}
            className={`save-problems${issues.length > 0 ? " save-problems--blocking" : ""}${
              revealProblems > 0 ? " save-problems--flash" : ""
            }`}
            role="region"
            aria-label="Chỗ cần sửa để lưu sơ đồ"
          >
            {issues.length > 0 && (
              <>
                <p className="save-problems__title">Chưa lưu được sơ đồ: còn {issues.length} lỗi cần sửa.</p>
                <ul className="save-problems__list">
                  {issues.map((issue) => {
                    const index = stepIndexOf(issue.path);
                    const step = index === undefined ? undefined : draft.steps[index];
                    return (
                      <li key={issue.path + issue.message} className="save-problem">
                        <p className="save-problem__what">
                          {step ? (
                            <strong>Bước “{step.title || "Bước chưa có tên"}”</strong>
                          ) : (
                            <strong>Cả kịch bản</strong>
                          )}{" "}
                          › <span className="save-problem__field">{issuePlace(issue.path, draft)}</span>:{" "}
                          <span className="save-problem__error">{issue.message}</span>
                        </p>
                        <p className="save-problem__fix">
                          <strong>Cách sửa:</strong> {fixHint(issue.path)}
                        </p>
                        {step && (
                          <button
                            type="button"
                            className="btn btn--small"
                            onClick={() => {
                              setSelectedId(step.id);
                              window.requestAnimationFrame(() => {
                                const box = document.querySelector(".step-process-canvas");
                                if (box && typeof box.scrollIntoView === "function") {
                                  box.scrollIntoView({ behavior: "smooth", block: "center" });
                                }
                              });
                            }}
                          >
                            Mở chỗ cần sửa
                          </button>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
            {incomplete.length > 0 && (
              <>
                <p className="save-problems__title save-problems__title--warn">
                  Khối chưa hoàn chỉnh (không chặn lưu, nhưng phần đó sẽ không được ghi vào kịch bản):
                </p>
                <ul>
                  {incomplete.map(({ index, step, count }) => (
                    <li key={step.id}>
                      <button
                        type="button"
                        className="save-problems__link"
                        onClick={() => setSelectedId(step.id)}
                      >
                        Bước {index + 1} “{step.title || "Bước chưa có tên"}”
                      </button>{" "}
                      · {count} chỗ thiếu
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}
      </BlockCanvas>
      {activeStep && (
        <StepDetailEditor
          exerciseId={exercise.id}
          step={activeStep}
          index={activeIndex}
          total={draft.steps.length}
          sheets={sheetNames}
          readOnly={busy}
          issues={shownIssues}
          savedNodes={stepNodeMap[activeStep.id]}
          onChangeNodes={(nextNodes) => updateStepNodes(activeStep.id, nextNodes)}
          onChange={(updated) => updateStep(activeIndex, () => updated)}
          onDeleteStep={() => setDeletingIndex(activeIndex)}
          onClose={() => setSelectedId(null)}
        />
      )}
      {runningInExcel && version && (
        <RunInExcelDialog version={version} dirty={dirty} onClose={() => setRunningInExcel(false)} />
      )}
      {adding && (
        <AddStepDialog
          groups={groups}
          sheets={sheetNames}
          activeGroup={adding.groupIndex ?? activeGroup}
          beforeIndex={adding.beforeIndex}
          onClose={() => setAdding(null)}
          onAdd={(input) => {
            const next = insertStep(draft, input);
            const index = input.beforeIndex ?? groups[input.groupIndex]?.end ?? draft.steps.length;
            const createdId = next.steps[index]?.id ?? null;
            update(() => next);
            if (createdId) {
              updateStepNodes(createdId, []);
            }
            setSelectedId(createdId);
            setAdding(null);
          }}
        />
      )}
      {stepToDelete && deletingIndex !== null && (
        <ConfirmDialog
          title="Xóa bước khỏi kịch bản?"
          confirmLabel="Xóa bước"
          danger
          onCancel={() => setDeletingIndex(null)}
          onConfirm={() => {
            const stepId = stepToDelete.id;
            removeStep(deletingIndex);
            removeStepNodes(stepId);
            if (selectedId === stepId) {
              setSelectedId(null);
            }
            setDeletingIndex(null);
          }}
        >
          <p>
            Bạn có chắc chắn muốn xóa bước{" "}
            <strong>
              {deletingIndex + 1}. {stepToDelete.title || "Bước chưa có tên"}
            </strong>{" "}
            khỏi quy trình?
          </p>
          <p className="small muted">
            Thao tác này sẽ gỡ bước khỏi quy trình và các tiêu chí hoàn thành liên quan.
          </p>
        </ConfirmDialog>
      )}
      {blocker.state === "blocked" && (
        <ConfirmDialog
          title="Rời trang khi chưa lưu?"
          confirmLabel="Bỏ thay đổi và rời trang"
          danger
          onCancel={() => blocker.reset()}
          onConfirm={() => blocker.proceed()}
        >
          <p>Các thay đổi chưa lưu sẽ mất.</p>
        </ConfirmDialog>
      )}
    </div>
  );
}
