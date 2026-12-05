import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useBlocker, useLocation, useNavigate, useParams } from "react-router";

import { ApiError } from "@/api/errors";
import { queryKeys } from "@/api/queryKeys";
import type { Exercise, ScriptVersion } from "@/api/types";
import { Alert } from "@/components/Alert";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Loading } from "@/components/Loading";
import { Modal } from "@/components/Modal";
import { useExercise } from "@/features/materials/materialsApi";
import { ReviewActions } from "@/features/publishing/ReviewActions";
import { SubmissionEvidence } from "@/features/publishing/SubmissionEvidence";
import { saveBlob } from "@/lib/download";
import { clearLegacyEditorStorage } from "@/lib/legacyEditorStorage";

import { AddStepDialog } from "./AddStepDialog";
import {
  AUTHORING_FORMAT,
  type AuthoringDoc,
  emptyDoc,
  errorCountByStep,
  fixHint,
  flatSteps,
  insertStep,
  issueStepIndex,
  MAX_STEPS,
  duplicateStep,
  moveGroup,
  moveStep,
  moveStepToGroup,
  nodesOfStep,
  removeStep,
  renameStep,
  scriptView,
  operationSequence,
  setStepNodes,
  stepGroups,
} from "./authoring";
import { BlockCanvas } from "./BlockCanvas";
import { EditStepDialog } from "./EditStepDialog";
import { RecordInExcelDialog } from "./RecordInExcelDialog";
import { RunInExcelDialog } from "./RunInExcelDialog";
import {
  type AuthoringDraft,
  discardDraft,
  finalizeDraft,
  selfCheckDraft,
  tryOutDraft,
  useAuthoringDraftQuery,
  usePreviewRuns,
  useDraftFromVersion,
  useScriptVersion,
  useSheetPreview,
} from "./scriptApi";
import { StepDetailEditor } from "./StepDetailEditor";
import { HintsEditor } from "./HintsEditor";
import { FeedbackEditor } from "./FeedbackEditor";
import {
  feedbackCodes,
  stepFeedback,
  stepSignals,
  stepsWithoutAutoCheck,
  withFeedback,
  withSignals,
} from "./feedback";
import { NoAutoCheckNotice } from "./NoAutoCheckNotice";
import { SignalsEditor } from "./SignalsEditor";
import { changeStep, withHint } from "./hints";
import { GlobalChecksPanel } from "./GlobalChecksPanel";
import { CompletionPanel, ExerciseOverviewPanel, StepSkillsEditor } from "./WholeExercisePanels";
import { withStepSkills } from "./wholeExercise";
import { ReferencesPanel } from "./ReferencesPanel";
import { type DraftSelfCheck, resultsByBlock } from "./selfCheck";
import { SelfCheckPanel } from "./SelfCheckPanel";
import { PreviewRunsPanel } from "./PreviewRunsPanel";
import { SaveTemplateDialog, UseTemplateDialog } from "./TemplateDialogs";
import { SuggestStepsDialog } from "./SuggestStepsDialog";
import { AiComposePanel } from "./AiComposePanel";
import { insertSuggestedSteps, type StepSuggestion } from "./stepSuggestions";
import { CopyToExerciseDialog, TransferDialog } from "./TransferDialogs";
import { exportFile, parseImport, type TransferSource } from "./transfer";
import { docFromScriptTemplate, insertTemplateSteps, type Template } from "./templates";
import { excelResults } from "./previewRuns";
import { type DraftTryOut, TryOutPanel } from "./TryOutPanel";
import { docReferences, withHintReferences, withStepReferences } from "./references";
import { useDraftSync } from "./useDraftSync";

import "./editor.css";

/** Trang một phiên bản: chỉ xem; sửa thì mở thành bản đang soạn (soan-thu-cong.md, quyết định Q1). */
export function ScriptEditorPage() {
  const { versionId = "" } = useParams();
  const version = useScriptVersion(versionId);
  const exercise = useExercise(version.data?.exercise_id ?? "");
  if (version.isPending) return <Loading />;
  if (version.error) return <ErrorAlert error={version.error} />;
  if (exercise.error) return <ErrorAlert error={exercise.error} />;
  if (!exercise.data) return <Loading />;
  return <VersionViewer key={version.data.id} version={version.data} exercise={exercise.data} />;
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
  return <AuthoringEditor key={exercise.data.id} exercise={exercise.data} initial={draft.data} />;
}

function useLegacyStorageNotice(): boolean {
  const [cleared] = useState(() => clearLegacyEditorStorage() > 0);
  return cleared;
}

function LegacyDraftNotice({ exercise, onDiscarded }: { exercise: Exercise; onDiscarded: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  return (
    <div className="script-studio">
      <Alert kind="warning">
        Bản đang soạn của bài “{exercise.title}” được lưu theo trình soạn cũ và còn dở, chưa chuyển sang sơ đồ
        mới được. Bỏ bản này để soạn lại từ đầu, hoặc mở một phiên bản đã lưu trong lịch sử của bài rồi bấm
        “Sửa bản này”.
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

/** Phần toàn bài ở cuối trang soạn ứng với lỗi (lỗi không thuộc bước nào). */
const WHOLE_PANELS = [
  { prefix: /^\/(exercise|meta)(\/|$)/, id: "overview-panel", name: "Tổng quan bài" },
  { prefix: /^\/global_checks(\/|$)/, id: "global-checks-panel", name: "Điều kiện toàn bài" },
  { prefix: /^\/references(\/|$)/, id: "references-panel", name: "Nguồn trích dẫn" },
  { prefix: /^\/completion(\/|$)/, id: "completion-panel", name: "Màn hình hoàn thành" },
];

function wholePanel(path: string): { id: string; name: string } | undefined {
  return WHOLE_PANELS.find(({ prefix }) => prefix.test(path));
}

const STATUS_TEXT = {
  saved: "Đã lưu trên máy chủ.",
  dirty: "Có thay đổi, sắp tự lưu…",
  saving: "Đang lưu…",
  error: "Lưu chưa được (mất kết nối?), đang thử lại…",
  conflict: "Bản đang soạn vừa được lưu ở một cửa sổ khác.",
} as const;

function AuthoringEditor({ exercise, initial }: { exercise: Exercise; initial: AuthoringDraft | null }) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const empty = useMemo(() => emptyDoc(exercise.title, exercise.sheet_name), [exercise]);
  const sync = useDraftSync(exercise.id, initial, empty);
  const { doc, status, issues, update } = sync;
  const legacyCleared = useLegacyStorageNotice();
  const view = useMemo(() => scriptView(doc, exercise.code), [doc, exercise.code]);
  const groups = useMemo(() => stepGroups(doc), [doc]);
  const steps = useMemo(() => flatSteps(doc), [doc]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [focus, setFocus] = useState<{ blockId: string; seq: number } | null>(null);
  const [detailHost, setDetailHost] = useState<HTMLDivElement | null>(null);
  const [adding, setAdding] = useState<{ groupIndex?: number; beforeIndex?: number } | null>(null);
  const [deletingIndex, setDeletingIndex] = useState<number | null>(null);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [discarding, setDiscarding] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [revealProblems, setRevealProblems] = useState(0);
  // Kết quả "Kiểm trên đề và đáp án" và bản soạn lúc kiểm (sửa sau đó thì kết quả đã cũ)
  const [selfCheck, setSelfCheck] = useState<{ report: DraftSelfCheck; doc: AuthoringDoc } | null>(null);
  const [checking, setChecking] = useState(false);
  // Chấm thử file bài làm theo bản đang soạn (GĐ8 bước 8.2)
  const [tryOut, setTryOut] = useState<{ result: DraftTryOut; doc: AuthoringDoc } | null>(null);
  const [tryingOut, setTryingOut] = useState(false);
  const [tryOutError, setTryOutError] = useState<unknown>(null);
  // Mẫu kịch bản (GĐ9 bước 9.1)
  const [templateDialog, setTemplateDialog] = useState<"save" | "use" | null>(null);
  const [templateNotice, setTemplateNotice] = useState<string | null>(null);
  // Gợi ý bước từ đề và đáp án (GĐ9 bước 9.3)
  const [suggesting, setSuggesting] = useState(false);
  const [recording, setRecording] = useState(false);
  // Sao chép từ bài khác, nhập/xuất JSON (GĐ9 bước 9.2): trang phiên bản chuyển sang kèm `state.transfer`
  const location = useLocation();
  const [transfer, setTransfer] = useState<TransferSource | null>(
    () => (location.state as { transfer?: TransferSource } | null)?.transfer ?? null,
  );
  // Soạn bằng AI (T5.5): trang bài chuyển sang kèm `state.aiCompose`
  const [aiCompose, setAiCompose] = useState(
    () => (location.state as { aiCompose?: boolean } | null)?.aiCompose === true,
  );
  const [importError, setImportError] = useState<string | null>(null);
  const importRef = useRef<HTMLInputElement | null>(null);
  const problemsRef = useRef<HTMLDivElement | null>(null);
  const leaving = useRef(false);

  const activeIndex = view.steps.findIndex(({ id }) => id === selectedId);
  const activeStep = activeIndex >= 0 ? (view.steps[activeIndex] ?? null) : null;
  const activeGroup = groups.findIndex(({ start, end }) => activeIndex >= start && activeIndex < end);
  const preview = useSheetPreview(
    adding || activeStep ? exercise.id : undefined,
    "starter",
    doc.exercise.sheet,
  );
  const sheetNames = preview.data?.sheet_names ?? [
    ...new Set([doc.exercise.sheet ?? exercise.sheet_name, ...groups.map(({ sheet }) => sheet)]),
  ];
  const errors = issues.filter((issue) => issue.level === "error");
  const checkResults = useMemo(() => resultsByBlock(selfCheck?.report.results ?? []), [selfCheck]);
  const errorCounts = useMemo(() => errorCountByStep(doc, issues), [doc, issues]);
  const withoutAutoCheck = useMemo(() => stepsWithoutAutoCheck(doc), [doc]);
  const unsaved = status === "dirty" || status === "saving" || status === "error";
  const busy = finalizing || discarding;
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      unsaved && !leaving.current && currentLocation.pathname !== nextLocation.pathname,
  );

  // Ctrl+Z / Ctrl+Y (Ctrl+Shift+Z) hoàn tác trên sơ đồ; đang gõ trong ô nhập thì để ô nhập tự hoàn tác chữ
  const { undo, redo } = sync;
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true']")) return;
      const key = event.key.toLowerCase();
      if (key === "z" && !event.shiftKey) undo();
      else if (key === "y" || (key === "z" && event.shiftKey)) redo();
      else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [undo, redo]);

  useEffect(() => {
    if (!unsaved) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved]);

  function duplicate(index: number) {
    let created = "";
    update((current) => {
      const result = duplicateStep(current, index);
      created = result.stepId;
      return result.doc;
    });
    if (created) setSelectedId(created);
  }

  function applyTemplate(template: Template): string | null {
    if (template.kind === "script") {
      const next = docFromScriptTemplate(template.authoring, {
        title: exercise.title,
        sheet: exercise.sheet_name,
      });
      update(() => next);
      setSelectedId(null);
      setTemplateNotice(`Bản đang soạn đã thành bản sao của mẫu “${template.title}”.`);
    } else {
      const group = activeGroup >= 0 ? activeGroup : undefined;
      const check = insertTemplateSteps(doc, template.authoring, group);
      if ("error" in check) return check.error;
      let created: string[] = [];
      update((current) => {
        const result = insertTemplateSteps(current, template.authoring, group);
        if ("error" in result) return current;
        created = result.stepIds;
        return result.doc;
      });
      setSelectedId(created[0] ?? null);
      setTemplateNotice(`Đã thêm ${String(created.length)} bước từ mẫu “${template.title}”.`);
    }
    setTemplateDialog(null);
    return null;
  }

  // Bỏ `state.transfer`, `state.aiCompose` khỏi lịch sử để tải lại trang không mở lại hộp thoại, không gọi lại AI
  useEffect(() => {
    const state = location.state as { transfer?: unknown; aiCompose?: unknown } | null;
    if (state?.transfer || state?.aiCompose) void navigate(location.pathname, { replace: true, state: null });
  }, [location, navigate]);

  async function importJson(file: File) {
    setImportError(null);
    const parsed = parseImport(await file.text());
    if (typeof parsed === "string") setImportError(`Không nhập được “${file.name}”: ${parsed}`);
    else setTransfer({ doc: parsed, label: `file “${file.name}”` });
  }

  function exportJson() {
    const { name, text } = exportFile(doc, exercise.code);
    saveBlob(new Blob([text], { type: "application/json" }), name);
  }

  function applyTransfer(next: AuthoringDoc) {
    const label = transfer?.label ?? "";
    update(() => next);
    setSelectedId(null);
    setTransfer(null);
    setTemplateNotice(`Bản đang soạn đã thành tài liệu soạn từ ${label}.`);
  }

  /** Thêm các bước gợi ý vào cuối nhóm trang tính của từng bước; trả lỗi (chuỗi) nếu không thêm được. */
  function insertSuggestions(items: StepSuggestion[]): string | null {
    const check = insertSuggestedSteps(doc, items);
    if ("error" in check) return check.error;
    let created: string[] = [];
    update((current) => {
      const result = insertSuggestedSteps(current, items);
      if ("error" in result) return current;
      created = result.stepIds;
      return result.doc;
    });
    setSelectedId(created[0] ?? null);
    return null;
  }

  function applySuggestions(items: StepSuggestion[]): string | null {
    const problem = insertSuggestions(items);
    if (problem) return problem;
    setSuggesting(false);
    setTemplateNotice(
      `Đã thêm ${String(items.length)} bước gợi ý từ đề và đáp án. Viết gợi ý cấp 1–2 và sửa lời yêu cầu cho hợp bài.`,
    );
    return null;
  }

  function showProblems() {
    setRevealProblems((n) => n + 1);
    const first = errors.map((issue) => issueStepIndex(doc, issue.path)).find((i) => i !== undefined);
    if (first !== undefined) setSelectedId(view.steps[first]?.id ?? null);
    window.requestAnimationFrame(() => {
      const el = problemsRef.current;
      if (el && typeof el.scrollIntoView === "function")
        el.scrollIntoView({ behavior: "smooth", block: "center" });
    });
  }

  async function finalize() {
    setActionError(null);
    const token = await sync.flush();
    if (!token) return;
    setFinalizing(true);
    try {
      const version = await finalizeDraft(exercise.id, token);
      client.setQueryData(queryKeys.script(version.id), version);
      client.setQueryData(queryKeys.scriptDraft(exercise.id), null);
      await client.invalidateQueries({ queryKey: queryKeys.exercise(exercise.id) });
      leaving.current = true;
      void navigate(`/scripts/${version.id}`, { state: { savedRevision: version.revision } });
    } catch (error) {
      setActionError(error);
      setFinalizing(false);
    }
  }

  async function runSelfCheck() {
    setActionError(null);
    setChecking(true);
    // Bản giảng viên đang thấy lúc bấm: lưu ngay rồi kiểm đúng lần lưu đó
    const checkedDoc = doc;
    try {
      const token = await sync.flush();
      if (!token) return;
      const report = await selfCheckDraft(exercise.id, token);
      setSelfCheck({ report, doc: checkedDoc });
    } catch (error) {
      setActionError(error);
    } finally {
      setChecking(false);
    }
  }

  async function runTryOut(file: File) {
    setTryOutError(null);
    setTryingOut(true);
    const checkedDoc = doc;
    try {
      const token = await sync.flush();
      if (!token) return;
      setTryOut({ result: await tryOutDraft(exercise.id, token, file), doc: checkedDoc });
    } catch (error) {
      setTryOutError(error);
    } finally {
      setTryingOut(false);
    }
  }

  function openFromSelfCheck(stepIndex: number | undefined, blockId: string | null | undefined) {
    if (stepIndex === undefined) {
      const panel = document.getElementById("global-checks-panel");
      if (panel && typeof panel.scrollIntoView === "function")
        panel.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    setSelectedId(view.steps[stepIndex]?.id ?? null);
    if (blockId) setFocus((previous) => ({ blockId, seq: (previous?.seq ?? 0) + 1 }));
  }

  function saveAsVersion() {
    if (errors.length > 0 || (status === "saved" && !sync.compiledOk)) {
      showProblems();
      return;
    }
    void finalize();
  }

  const noSteps = steps.length === 0;
  const saveDisabled = busy || status === "conflict" || noSteps;
  const saveReason = busy
    ? "Đang xử lý…"
    : status === "conflict"
      ? "Chọn cách xử lý xung đột trước."
      : noSteps
        ? "Thêm ít nhất một bước trước khi lưu."
        : errors.length > 0
          ? `Còn ${String(errors.length)} lỗi: bấm để xem chỗ cần sửa.`
          : "Lưu bản đang soạn thành bản kịch bản để chạy thử và gửi duyệt.";
  const stepToDelete = deletingIndex !== null ? (view.steps[deletingIndex] ?? null) : null;
  const stepToEdit = editingIndex !== null ? (view.steps[editingIndex] ?? null) : null;

  return (
    <div className="script-studio">
      {/* Soạn bằng AI: đặt trên sơ đồ để thấy ngay lúc chờ và khi AI soạn xong */}
      {aiCompose && (
        <AiComposePanel
          exerciseId={exercise.id}
          existingSteps={steps.length}
          onApply={insertSuggestions}
          onClose={() => setAiCompose(false)}
        />
      )}
      <BlockCanvas
        expandSlot={activeStep ? setDetailHost : undefined}
        script={view}
        errorCounts={errorCounts}
        currentIndex={activeIndex}
        groups={groups}
        onSelect={(index) => setSelectedId(view.steps[index]?.id ?? null)}
        onAdd={(slot) => setAdding(slot ?? {})}
        onMove={(from, to) => {
          const step = view.steps[from];
          update((current) => moveStep(current, from, to - from));
          if (step) setSelectedId(step.id);
        }}
        onMoveGroup={(from, to) => update((current) => moveGroup(current, from, to))}
        onMoveToGroup={(from, groupIndex, beforeIndex) => {
          const step = view.steps[from];
          update((current) => moveStepToGroup(current, from, groupIndex, beforeIndex));
          if (step) setSelectedId(step.id);
        }}
        onDuplicate={duplicate}
        onDelete={setDeletingIndex}
        onEdit={setEditingIndex}
        canAdd={!busy && steps.length < MAX_STEPS}
        readOnly={busy}
        actions={
          <>
            {activeGroup >= 0 && groups[activeGroup] && (
              <>
                <button
                  type="button"
                  className="btn"
                  disabled={busy || activeIndex === groups[activeGroup].start}
                  onClick={() => update((current) => moveStep(current, activeIndex, -1))}
                >
                  ← Trước
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={busy || activeIndex === groups[activeGroup].end - 1}
                  onClick={() => update((current) => moveStep(current, activeIndex, 1))}
                >
                  Sau →
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={busy || steps.length >= MAX_STEPS}
                  onClick={() => duplicate(activeIndex)}
                >
                  Nhân bản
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
            <button
              type="button"
              className="btn"
              disabled={busy || !sync.canUndo || status === "conflict"}
              onClick={undo}
              title="Hoàn tác lần sửa trước (Ctrl+Z)"
            >
              ↶ Hoàn tác
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || !sync.canRedo || status === "conflict"}
              onClick={redo}
              title="Làm lại lần sửa vừa hoàn tác (Ctrl+Y)"
            >
              ↷ Làm lại
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || status === "saved" || status === "saving" || status === "conflict"}
              onClick={() => void sync.flush()}
              title="Gửi ngay các thay đổi chưa lưu lên máy chủ"
            >
              Lưu ngay
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || status === "conflict"}
              onClick={() => setTemplateDialog("use")}
              title="Thêm bước từ mẫu, hoặc bắt đầu bài từ mẫu cả bài"
            >
              Dùng mẫu
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || status === "conflict"}
              onClick={() => setSuggesting(true)}
              title="Dựng bước từ chỗ khác nhau giữa file đề và file đáp án (không dùng AI)"
            >
              Gợi ý từ đề/đáp án
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || status === "conflict"}
              onClick={() => {
                void sync.flush();
                setRecording(true);
              }}
              title="Làm mẫu trên file đề bằng ứng dụng Desktop: mỗi bước ghi được thêm vào bản đang soạn"
            >
              Ghi thao tác trên Excel
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || noSteps}
              onClick={() => setTemplateDialog("save")}
              title="Lưu bước đang chọn hoặc cả bài thành mẫu để dùng lại ở bài khác"
            >
              Lưu thành mẫu
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || status === "conflict"}
              onClick={() => importRef.current?.click()}
              title="Nhập tài liệu soạn (file JSON xuất từ bài khác); rà trên file đề, đáp án của bài này trước khi áp dụng"
            >
              Nhập JSON
            </button>
            <input
              ref={importRef}
              type="file"
              accept=".json,application/json"
              hidden
              aria-label="File JSON tài liệu soạn"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) void importJson(file);
              }}
            />
            <button
              type="button"
              className="btn"
              disabled={noSteps}
              onClick={exportJson}
              title="Tải tài liệu soạn về máy (file JSON) để nhập vào bài khác"
            >
              Xuất JSON
            </button>
            <button
              type="button"
              className="btn btn--danger"
              disabled={busy || (initial === null && noSteps)}
              onClick={() => setDiscarding(true)}
              title="Bỏ bản đang soạn; các bản kịch bản đã lưu không đổi"
            >
              Bỏ bản đang soạn
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || checking || status === "conflict" || noSteps}
              onClick={() => void runSelfCheck()}
              title="Chạy các điều kiện trên file đề và file đáp án của bài; không chặn lưu."
            >
              {checking ? "Đang kiểm…" : "Kiểm trên đề và đáp án"}
            </button>
            <button
              type="button"
              className="btn"
              onClick={saveAsVersion}
              disabled={saveDisabled}
              title={saveReason}
              data-blocked={errors.length > 0 || undefined}
            >
              {finalizing ? "Đang lưu…" : "Lưu thành bản kịch bản"}
              {!finalizing && errors.length > 0 && (
                <span className="save-badge" aria-hidden="true">
                  {errors.length}
                </span>
              )}
            </button>
          </>
        }
      >
        <span
          className={`small ${status === "error" || status === "conflict" ? "save-status--error" : "muted"}`}
          role="status"
        >
          {STATUS_TEXT[status]}
          {status === "error" && (
            <>
              {" "}
              <button type="button" className="btn btn--small" onClick={() => void sync.flush()}>
                Thử lại ngay
              </button>
            </>
          )}
        </span>
        {legacyCleared && (
          <Alert kind="info">
            Sơ đồ giờ được lưu trên máy chủ. Các khối còn dở chỉ lưu trên trình duyệt này theo cách cũ đã được
            dọn đi.
          </Alert>
        )}
        <ErrorAlert error={actionError} />
        {/* Không dùng Alert (role="status"): trang đã có dòng trạng thái lưu */}
        {templateNotice && <div className="alert alert--success">{templateNotice}</div>}
        {importError && <Alert kind="error">{importError}</Alert>}
        {adding && <ErrorAlert error={preview.error} />}
        <NoAutoCheckNotice
          steps={withoutAutoCheck}
          onOpen={(index) => setSelectedId(view.steps[index]?.id ?? null)}
        />
        {errors.length > 0 && (
          <div
            ref={problemsRef}
            key={revealProblems}
            className={`save-problems save-problems--blocking${revealProblems > 0 ? " save-problems--flash" : ""}`}
            role="region"
            aria-label="Chỗ cần sửa để lưu thành bản kịch bản"
          >
            <p className="save-problems__title">
              Chưa lưu thành bản kịch bản được: còn {errors.length} lỗi (bản đang soạn vẫn được lưu).
            </p>
            <ul className="save-problems__list">
              {errors.map((issue) => {
                const index = issueStepIndex(doc, issue.path);
                const step = index === undefined ? undefined : view.steps[index];
                return (
                  <li key={`${issue.path}:${issue.code}`} className="save-problem">
                    <p className="save-problem__what">
                      {step ? (
                        <strong>Bước “{step.title || "Bước chưa có tên"}”</strong>
                      ) : (
                        <strong>Cả kịch bản</strong>
                      )}
                      : <span className="save-problem__error">{issue.message}</span>
                    </p>
                    <p className="save-problem__fix">
                      <strong>Cách sửa:</strong> {fixHint(issue)}
                    </p>
                    {!step && wholePanel(issue.path) && (
                      <button
                        type="button"
                        className="btn btn--small"
                        onClick={() => {
                          const panel = document.getElementById(wholePanel(issue.path)?.id ?? "");
                          if (panel && typeof panel.scrollIntoView === "function")
                            panel.scrollIntoView({ behavior: "smooth", block: "start" });
                        }}
                      >
                        Mở phần {wholePanel(issue.path)?.name}
                      </button>
                    )}
                    {step && (
                      <button
                        type="button"
                        className="btn btn--small"
                        onClick={() => {
                          setSelectedId(step.id);
                          if (issue.block_id) {
                            const blockId = issue.block_id;
                            setFocus((previous) => ({ blockId, seq: (previous?.seq ?? 0) + 1 }));
                          }
                        }}
                      >
                        Mở chỗ cần sửa
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </BlockCanvas>
      {selfCheck && (
        <SelfCheckPanel
          report={selfCheck.report}
          doc={doc}
          stale={selfCheck.doc !== doc}
          onOpen={openFromSelfCheck}
        />
      )}
      <TryOutPanel
        doc={doc}
        busy={tryingOut || busy || status === "conflict"}
        result={tryOut?.result ?? null}
        error={tryOutError}
        stale={tryOut !== null && tryOut.doc !== doc}
        onRun={(file) => void runTryOut(file)}
        onOpen={openFromSelfCheck}
      />
      {activeStep && (
        <StepDetailEditor
          exerciseId={exercise.id}
          step={activeStep}
          index={activeIndex}
          total={view.steps.length}
          sheets={sheetNames}
          readOnly={busy}
          issues={issues.filter((issue) => issueStepIndex(doc, issue.path) === activeIndex)}
          nodes={nodesOfStep(steps[activeIndex]?.step ?? { id: "", blocks: [] })}
          focus={focus}
          checkResults={checkResults}
          onChangeNodes={(nodes) => update((current) => setStepNodes(current, activeIndex, nodes))}
          operationSequence={(nodes, blockId) => operationSequence(doc, activeIndex, nodes, blockId)}
          onDeleteStep={() => setDeletingIndex(activeIndex)}
          onClose={() => setSelectedId(null)}
          diagramHost={detailHost}
        />
      )}
      {activeStep && steps[activeIndex] && (
        <HintsEditor
          step={steps[activeIndex].step}
          stepIndex={activeIndex}
          readOnly={busy}
          issues={issues.filter((issue) => issueStepIndex(doc, issue.path) === activeIndex)}
          references={docReferences(doc)}
          onChange={(level, hint) =>
            update((current) => changeStep(current, activeIndex, (step) => withHint(step, level, hint)))
          }
          onChangeReferences={(level, ids) =>
            update((current) =>
              changeStep(current, activeIndex, (step) =>
                level === null ? withStepReferences(step, ids) : withHintReferences(step, level, ids),
              ),
            )
          }
        />
      )}
      {activeStep && steps[activeIndex] && (
        <FeedbackEditor
          stepIndex={activeIndex}
          items={stepFeedback(steps[activeIndex].step)}
          codes={feedbackCodes(doc, steps[activeIndex].step)}
          readOnly={busy}
          issues={issues.filter((issue) => issueStepIndex(doc, issue.path) === activeIndex)}
          onChange={(items) =>
            update((current) => changeStep(current, activeIndex, (step) => withFeedback(step, items)))
          }
        />
      )}
      {activeStep && steps[activeIndex] && (
        <SignalsEditor
          stepIndex={activeIndex}
          signals={stepSignals(steps[activeIndex].step)}
          codes={feedbackCodes(doc, steps[activeIndex].step)}
          readOnly={busy}
          issues={issues.filter((issue) => issueStepIndex(doc, issue.path) === activeIndex)}
          onChange={(signals) =>
            update((current) => changeStep(current, activeIndex, (step) => withSignals(step, signals)))
          }
        />
      )}
      {activeStep && steps[activeIndex] && (
        <StepSkillsEditor
          step={steps[activeIndex].step}
          stepIndex={activeIndex}
          exerciseSkills={doc.exercise.skills ?? []}
          readOnly={busy}
          onChange={(skills) =>
            update((current) => changeStep(current, activeIndex, (step) => withStepSkills(step, skills)))
          }
        />
      )}
      <ExerciseOverviewPanel
        doc={doc}
        readOnly={busy}
        issues={issues.filter((issue) => /^\/(exercise|meta)(\/|$)/.test(issue.path))}
        onChange={update}
      />
      <GlobalChecksPanel
        doc={doc}
        selfCheck={selfCheck?.report ?? null}
        sheets={sheetNames}
        readOnly={busy}
        issues={issues.filter((issue) => issue.path.startsWith("/global_checks"))}
        onChange={update}
      />
      <ReferencesPanel
        doc={doc}
        readOnly={busy}
        issues={issues.filter((issue) => issue.path.startsWith("/references"))}
        onChange={update}
      />
      <CompletionPanel
        doc={doc}
        readOnly={busy}
        issues={issues.filter((issue) => issue.path.startsWith("/completion"))}
        onChange={update}
      />
      {templateDialog === "save" && (
        <SaveTemplateDialog
          doc={doc}
          stepIndex={activeIndex}
          onClose={() => setTemplateDialog(null)}
          onSaved={(title) => {
            setTemplateDialog(null);
            setTemplateNotice(`Đã lưu mẫu “${title}”.`);
          }}
        />
      )}
      {templateDialog === "use" && (
        <UseTemplateDialog
          hasSteps={!noSteps}
          target={`nhóm trang tính “${groups[activeGroup]?.sheet ?? doc.exercise.sheet ?? exercise.sheet_name}”`}
          onApply={applyTemplate}
          onClose={() => setTemplateDialog(null)}
        />
      )}
      {recording && (
        <RecordInExcelDialog
          exerciseId={exercise.id}
          onReload={() => sync.reloadLatest().catch(setActionError)}
          onClose={() => setRecording(false)}
        />
      )}
      {suggesting && (
        <SuggestStepsDialog
          exerciseId={exercise.id}
          defaultSheet={doc.exercise.sheet ?? exercise.sheet_name}
          onApply={applySuggestions}
          onClose={() => setSuggesting(false)}
        />
      )}
      {transfer && (
        <TransferDialog
          exerciseId={exercise.id}
          source={transfer}
          hasSteps={!noSteps}
          onApply={applyTransfer}
          onClose={() => setTransfer(null)}
        />
      )}
      {adding && (
        <AddStepDialog
          groups={groups}
          sheets={sheetNames}
          activeGroup={adding.groupIndex ?? activeGroup}
          beforeIndex={adding.beforeIndex}
          onClose={() => setAdding(null)}
          onAdd={(input) => {
            let created = "";
            update((current) => {
              const result = insertStep(current, input);
              created = result.stepId;
              return result.doc;
            });
            setSelectedId(created || null);
            setAdding(null);
          }}
        />
      )}
      {stepToEdit && editingIndex !== null && (
        <EditStepDialog
          step={stepToEdit}
          order={
            editingIndex -
            (groups.find(({ start, end }) => editingIndex >= start && editingIndex < end)?.start ?? 0) +
            1
          }
          onClose={() => setEditingIndex(null)}
          groups={groups.map(({ sheet }) => sheet)}
          groupIndex={groups.findIndex(({ start, end }) => editingIndex >= start && editingIndex < end)}
          onSave={(title, groupIndex) => {
            const from = groups.findIndex(({ start, end }) => editingIndex >= start && editingIndex < end);
            update((current) => {
              const renamed = renameStep(current, editingIndex, title);
              return groupIndex === from ? renamed : moveStepToGroup(renamed, editingIndex, groupIndex);
            });
            setEditingIndex(null);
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
            update((current) => removeStep(current, deletingIndex));
            if (selectedId === stepToDelete.id) setSelectedId(null);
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
      {discarding && (
        <ConfirmDialog
          title="Bỏ bản đang soạn?"
          confirmLabel="Bỏ bản đang soạn"
          danger
          onCancel={() => setDiscarding(false)}
          onConfirm={() => {
            discardDraft(exercise.id)
              .then(() => {
                leaving.current = true;
                client.setQueryData(queryKeys.scriptDraft(exercise.id), null);
                void navigate(`/exercises/${exercise.id}`);
              })
              .catch((error: unknown) => {
                setActionError(error);
                setDiscarding(false);
              });
          }}
        >
          <p>Mọi thứ trên sơ đồ chưa lưu thành bản kịch bản sẽ mất. Các bản kịch bản đã lưu không đổi.</p>
        </ConfirmDialog>
      )}
      {status === "conflict" && (
        <Modal
          title="Bản đang soạn đã thay đổi ở cửa sổ khác"
          onClose={() => undefined}
          footer={
            <>
              <button
                type="button"
                className="btn"
                onClick={() => void sync.reloadLatest().catch(setActionError)}
              >
                Tải bản mới nhất
              </button>
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => void sync.overwrite().catch(setActionError)}
              >
                Ghi đè bằng bản ở cửa sổ này
              </button>
            </>
          }
        >
          <p>
            Một cửa sổ (hoặc máy) khác vừa lưu bản đang soạn của bài này. Tải bản mới nhất sẽ bỏ phần đang sửa
            ở đây; ghi đè sẽ thay bản trên máy chủ bằng nội dung đang thấy.
          </p>
        </Modal>
      )}
      {blocker.state === "blocked" && (
        <ConfirmDialog
          title="Rời trang khi chưa lưu xong?"
          confirmLabel="Rời trang"
          danger
          onCancel={() => blocker.reset()}
          onConfirm={() => blocker.proceed()}
        >
          <p>Thay đổi mới nhất chưa lên máy chủ và có thể mất.</p>
        </ConfirmDialog>
      )}
    </div>
  );
}

/** Xem một phiên bản (chỉ đọc). Bản có tài liệu soạn hiện đúng các khối; bản cũ hiện khối suy ra từ kịch bản. */
function VersionViewer({ version, exercise }: { version: ScriptVersion; exercise: Exercise }) {
  // Backend luôn trả tài liệu soạn (bản cũ được chuyển ngược khi đọc); chỉ thiếu khi kịch bản sai lược đồ v1
  const authoring = (version.authoring ?? null) as AuthoringDoc | null;
  if (!authoring) {
    return (
      <div className="script-studio">
        <Alert kind="warning">
          Bản {version.revision} không vẽ được thành sơ đồ vì kịch bản không đúng lược đồ v1. Mở bản khác
          trong lịch sử của bài, hoặc soạn lại.
        </Alert>
      </div>
    );
  }
  return <VersionDiagram version={version} exercise={exercise} authoring={authoring} />;
}

function VersionDiagram({
  version,
  exercise,
  authoring,
}: {
  version: ScriptVersion;
  exercise: Exercise;
  authoring: AuthoringDoc;
}) {
  const navigate = useNavigate();
  const location = useLocation();
  const script = useMemo(() => scriptView(authoring, exercise.code), [authoring, exercise.code]);
  const groups = useMemo(() => stepGroups(authoring), [authoring]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detailHost, setDetailHost] = useState<HTMLDivElement | null>(null);
  const [runningInExcel, setRunningInExcel] = useState(false);
  const [askReplace, setAskReplace] = useState(false);
  const [copying, setCopying] = useState(false);
  const fromVersion = useDraftFromVersion(exercise.id);
  const runs = usePreviewRuns(version.id);
  const excelChecks = useMemo(() => resultsByBlock(excelResults(runs.data ?? [])), [runs.data]);
  const totalChecks =
    (version.content.global_checks?.length ?? 0) +
    version.content.steps.reduce((n, step) => n + step.checks.length, 0);
  const stepRefs = useMemo(() => script.steps.map(({ id, title }) => ({ id, title })), [script.steps]);
  const activeIndex = script.steps.findIndex(({ id }) => id === selectedId);
  const activeStep = activeIndex >= 0 ? (script.steps[activeIndex] ?? null) : null;
  const preview = useSheetPreview(activeStep ? exercise.id : undefined, "starter", script.exercise.sheet);
  const sheets = preview.data?.sheet_names ?? [
    ...new Set([script.exercise.sheet, ...groups.map((g) => g.sheet)]),
  ];
  const savedRevision = (location.state as { savedRevision?: number } | null)?.savedRevision;
  const nodes = activeStep
    ? nodesOfStep(flatSteps(authoring)[activeIndex]?.step ?? { id: "", blocks: [] })
    : [];

  function edit(replace: boolean) {
    setAskReplace(false);
    fromVersion.mutate(
      { versionId: version.id, replace },
      {
        onSuccess: () => void navigate(`/exercises/${exercise.id}/compose`),
        onError: (error) => {
          if (error instanceof ApiError && error.code === "script_draft_exists") setAskReplace(true);
        },
      },
    );
  }

  const existsError =
    fromVersion.error instanceof ApiError && fromVersion.error.code === "script_draft_exists";
  return (
    <div className="script-studio">
      <BlockCanvas
        expandSlot={activeStep ? setDetailHost : undefined}
        script={script}
        currentIndex={activeIndex}
        groups={groups}
        onSelect={(index) => setSelectedId(script.steps[index]?.id ?? null)}
        onAdd={() => undefined}
        onMove={() => undefined}
        canAdd={false}
        readOnly
        actions={
          <>
            <button type="button" className="btn" onClick={() => setRunningInExcel(true)}>
              ▶ Chạy thử trên Desktop
            </button>
            <ReviewActions
              version={version}
              exercise={exercise}
              withoutAutoCheck={stepsWithoutAutoCheck(authoring)}
              steps={stepRefs}
              onOpenStep={setSelectedId}
            />
            <button
              type="button"
              className="btn"
              disabled={fromVersion.isPending}
              onClick={() => edit(false)}
              title="Mở bản này thành bản đang soạn để sửa; lưu lại sẽ thành bản kịch bản mới"
            >
              Sửa bản này
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setCopying(true)}
              title="Dùng tài liệu soạn của bản này cho bài khác; trang tính, địa chỉ được rà trên workbook của bài đó"
            >
              Sao chép sang bài khác
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                const { name, text } = exportFile(
                  authoring,
                  exercise.code,
                  `-ban-${String(version.revision)}`,
                );
                saveBlob(new Blob([text], { type: "application/json" }), name);
              }}
              title="Tải tài liệu soạn của bản này về máy (file JSON)"
            >
              Xuất JSON
            </button>
          </>
        }
      >
        <span className="small muted" role="status">
          Bản {version.revision} (chỉ xem). Bấm “Sửa bản này” để sửa thành bản mới.
        </span>
        {savedRevision !== undefined && <Alert kind="success">Đã lưu thành bản {savedRevision}.</Alert>}
        {!existsError && <ErrorAlert error={fromVersion.error} />}
      </BlockCanvas>
      {copying && (
        <CopyToExerciseDialog
          source={{ doc: authoring, label: `bản ${String(version.revision)} của bài “${exercise.title}”` }}
          currentExerciseId={exercise.id}
          onClose={() => setCopying(false)}
        />
      )}
      {version.status !== "draft" && (
        <SubmissionEvidence versionId={version.id} steps={stepRefs} onOpenStep={setSelectedId} />
      )}
      <PreviewRunsPanel
        runs={runs.data}
        totalChecks={totalChecks}
        loading={runs.isLoading}
        error={runs.error}
      />
      {activeStep && (
        <StepDetailEditor
          exerciseId={exercise.id}
          step={activeStep}
          index={activeIndex}
          total={script.steps.length}
          sheets={sheets}
          readOnly
          nodes={nodes}
          checkResults={excelChecks}
          checkLabel="Trên Excel"
          onClose={() => setSelectedId(null)}
          diagramHost={detailHost}
        />
      )}
      {runningInExcel && (
        <RunInExcelDialog version={version} dirty={false} onClose={() => setRunningInExcel(false)} />
      )}
      {askReplace && (
        <ConfirmDialog
          title="Thay bản đang soạn?"
          confirmLabel="Thay bằng bản này"
          danger
          onCancel={() => setAskReplace(false)}
          onConfirm={() => edit(true)}
        >
          <p>
            Bạn đang có một bản đang soạn khác cho bài này. Mở bản {version.revision} để sửa sẽ thay bản đang
            soạn đó (các bản kịch bản đã lưu không đổi).
          </p>
        </ConfirmDialog>
      )}
    </div>
  );
}
