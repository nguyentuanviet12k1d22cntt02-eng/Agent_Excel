import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { useBlocker, useLocation, useNavigate } from "react-router";

import { queryKeys } from "@/api/queryKeys";
import type { Exercise } from "@/api/types";
import { Alert } from "@/components/Alert";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { EmptyState } from "@/components/EmptyState";
import { ErrorAlert } from "@/components/ErrorAlert";
import type { MenuItem } from "@/components/Menu";
import { Modal } from "@/components/Modal";
import type { ProgressStepItem } from "@/components/ProgressSteps";
import { Tabs, type TabItem } from "@/components/Tabs";
import { saveBlob } from "@/lib/download";
import { clearLegacyEditorStorage } from "@/lib/legacyEditorStorage";

import { AddStepDialog } from "./AddStepDialog";
import { PrintStepDialog } from "./PrintStepDialog";
import { type AiApplyOutcome, AiComposePanel } from "./AiComposePanel";
import {
  buildRewritePayload,
  IDLE_REWRITE,
  mergeRewrittenStep,
  nextReviewStepIndex,
  reviewOfSteps,
  type StepRewriteState,
  withReviewStepSeen,
} from "./aiReview";
import { AiStepReview } from "./AiStepReview";
import {
  type AuthoringDoc,
  type AuthoringIssue,
  duplicateStep,
  emptyDoc,
  errorCountByStep,
  flatSteps,
  insertStep,
  issueStepIndex,
  MAX_STEPS,
  moveGroup,
  moveStep,
  moveStepToGroup,
  type NewStep,
  nodesOfStep,
  operationSequence,
  removeStep,
  renameStep,
  scriptView,
  setStepNodes,
  groupLabel,
  stepGroups,
} from "./authoring";
import { EditStepDialog } from "./EditStepDialog";
import { EditorTopbar } from "./EditorTopbar";
import {
  feedbackCodes,
  stepFeedback,
  stepSignals,
  stepsWithoutAutoCheck,
  withFeedback,
  withSignals,
} from "./feedback";
import { FeedbackEditor } from "./FeedbackEditor";
import { GlobalChecksPanel } from "./GlobalChecksPanel";
import { addGlobalChecks, docGlobalChecks, type GlobalCheck } from "./globalChecks";
import { changeStep, HINT_LEVELS, stepHint, withHint } from "./hints";
import { HintsEditor } from "./HintsEditor";
import { NoAutoCheckNotice } from "./NoAutoCheckNotice";
import { NodeConfigPanel } from "./NodeConfigPanel";
import { ProblemsPopover } from "./ProblemsPopover";
import {
  resolveProblemTarget,
  stepTabErrors,
  type StepTabId,
  wholeTabErrors,
  type WholeTabId,
} from "./problemTarget";
import { RecordInExcelDialog } from "./RecordInExcelDialog";
import { docReferences, withHintReferences, withStepReferences } from "./references";
import { ReferencesPanel } from "./ReferencesPanel";
import { fieldErrorsByNode, stepProblems } from "./saveReadiness";
import {
  type AuthoringDraft,
  discardDraft,
  finalizeDraft,
  isAiComposeActive,
  selfCheckDraft,
  tryOutDraft,
  useAiStatus,
  useLatestAiComposeJob,
  useRewriteStep,
  useSheetPreview,
  useUpdateAiReview,
} from "./scriptApi";
import { type DraftSelfCheck, resultsByBlock } from "./selfCheck";
import { SelfCheckPanel } from "./SelfCheckPanel";
import { SignalsEditor } from "./SignalsEditor";
import { StepBlocksList } from "./StepBlocksList";
import { type SidebarArea, StepSidebar } from "./StepSidebar";
import { type AiOptionalStep, insertSuggestedSteps, type StepSuggestion } from "./stepSuggestions";
import { StudioLayout } from "./StudioLayout";
import { SuggestStepsDialog } from "./SuggestStepsDialog";
import { SaveTemplateDialog, UseTemplateDialog } from "./TemplateDialogs";
import { docFromScriptTemplate, insertTemplateSteps, type Template } from "./templates";
import { exportFile, parseImport, type TransferSource } from "./transfer";
import { TransferDialog } from "./TransferDialogs";
import { type DraftTryOut, TryOutPanel } from "./TryOutPanel";
import { useDraftSync } from "./useDraftSync";
import { useEditorUiState } from "./useEditorUiState";
import { docCompletion, withStepSkills } from "./wholeExercise";
import { CompletionPanel, ExerciseOverviewPanel, StepSkillsEditor } from "./WholeExercisePanels";

const STATUS_TEXT = {
  saved: "Đã lưu",
  dirty: "Chưa lưu…",
  saving: "Đang lưu…",
  error: "Lưu chưa được",
  conflict: "Xung đột",
} as const;

const COMPOSE_PROGRESS: readonly ProgressStepItem[] = [
  { id: "compose", label: "Soạn", state: "current" },
  { id: "preview", label: "Chạy thử", state: "upcoming" },
  { id: "submit", label: "Gửi duyệt", state: "upcoming" },
  { id: "approve", label: "Duyệt", state: "upcoming" },
  { id: "publish", label: "Phát hành", state: "upcoming" },
];

function useLegacyStorageNotice(): boolean {
  const [cleared] = useState(() => clearLegacyEditorStorage() > 0);
  return cleared;
}

export function AuthoringWorkspace({
  exercise,
  initial,
}: {
  exercise: Exercise;
  initial: AuthoringDraft | null;
}) {
  const navigate = useNavigate();
  const location = useLocation();
  const client = useQueryClient();
  const empty = useMemo(() => emptyDoc(exercise.title, exercise.sheet_name), [exercise]);
  const sync = useDraftSync(exercise.id, initial, empty);
  const { doc, status, issues, update, undo, redo } = sync;
  const uiState = useEditorUiState();
  const aiStatus = useAiStatus();
  const aiAvailable = aiStatus.data?.available === true;
  const legacyCleared = useLegacyStorageNotice();

  const view = useMemo(() => scriptView(doc, exercise.code), [doc, exercise.code]);
  const groups = useMemo(() => stepGroups(doc), [doc]);
  const steps = useMemo(() => flatSteps(doc), [doc]);

  const [activeArea, setActiveArea] = useState<SidebarArea>("step");
  const [selectedId, setSelectedId] = useState<string | null>(() => view.steps[0]?.id ?? null);
  const [stepTab, setStepTab] = useState<StepTabId>("content");
  const [wholeTab, setWholeTab] = useState<WholeTabId>("overview");
  const [tryOutTab, setTryOutTab] = useState<"self_check" | "try_out">("self_check");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [problemsOpen, setProblemsOpen] = useState(false);
  const [rightDrawerOpen, setRightDrawerOpen] = useState(false);
  const [rightExpanded, setRightExpanded] = useState(false);
  const [leftDrawerOpen, setLeftDrawerOpen] = useState(false);
  const [focusRequest, setFocusRequest] = useState<{
    seq: number;
    area: "step" | "whole";
    tab: StepTabId | WholeTabId;
    path: string;
  } | null>(null);
  const [pristineBlockIds, setPristineBlockIds] = useState<ReadonlySet<string>>(() => new Set());

  const [adding, setAdding] = useState<{ groupIndex?: number; beforeIndex?: number } | null>(null);
  const [addingPrint, setAddingPrint] = useState(false);
  const [deletingIndex, setDeletingIndex] = useState<number | null>(null);
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const [discarding, setDiscarding] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);
  const [selfCheck, setSelfCheck] = useState<{ report: DraftSelfCheck; doc: AuthoringDoc } | null>(null);
  const [checking, setChecking] = useState(false);
  const [tryOut, setTryOut] = useState<{ result: DraftTryOut; doc: AuthoringDoc } | null>(null);
  const [tryingOut, setTryingOut] = useState(false);
  const [tryOutError, setTryOutError] = useState<unknown>(null);
  const [templateDialog, setTemplateDialog] = useState<"save" | "use" | null>(null);
  const [templateNotice, setTemplateNotice] = useState<string | null>(null);
  const [suggesting, setSuggesting] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transfer, setTransfer] = useState<TransferSource | null>(
    () => (location.state as { transfer?: TransferSource } | null)?.transfer ?? null,
  );
  const [aiCompose, setAiCompose] = useState(
    () => (location.state as { aiCompose?: boolean } | null)?.aiCompose === true,
  );
  // Kết quả AI vừa thêm trong lần mở trang này: vẫn giữ khung báo cho tới khi giảng viên đóng
  const [addedAiJobId, setAddedAiJobId] = useState<string | null>(null);
  const [dismissedJobId, setDismissedJobId] = useState<string | null>(null);
  const [showAiReport, setShowAiReport] = useState(false);
  const [addedOptionalByJob, setAddedOptionalByJob] = useState<Record<string, number[]>>({});
  const [seenErrorByStep, setSeenErrorByStep] = useState<Record<string, unknown>>({});
  const [rewritesByStep, setRewritesByStep] = useState<Record<string, StepRewriteState>>({});
  const rewriteSeqRef = useRef<Record<string, number>>({});
  const docRef = useRef(doc);
  const latestAiJob = useLatestAiComposeJob(exercise.id);
  const latestJob = latestAiJob.data ?? null;
  const updateAiReview = useUpdateAiReview(exercise.id);
  const rewriteStep = useRewriteStep(exercise.id);
  const autoShowAiCompose =
    latestJob !== null &&
    dismissedJobId !== latestJob.id &&
    (isAiComposeActive(latestJob) || !latestJob.handled_at || latestJob.id === addedAiJobId);
  const showAiCompose = aiCompose || autoShowAiCompose || showAiReport;
  const [importError, setImportError] = useState<string | null>(null);
  const importRef = useRef<HTMLInputElement | null>(null);
  const leaving = useRef(false);

  useEffect(() => {
    docRef.current = doc;
  }, [doc]);

  const draftStepIds = useMemo(() => steps.map(({ step }) => step.id), [steps]);
  const aiReviews = useMemo(() => reviewOfSteps(latestJob, draftStepIds), [latestJob, draftStepIds]);
  const remainingReviewCount = useMemo(
    () => draftStepIds.filter((id) => aiReviews.get(id)?.state === "review").length,
    [draftStepIds, aiReviews],
  );
  const addedOptionalIndices = useMemo(
    () => new Set(latestJob ? (addedOptionalByJob[latestJob.id] ?? []) : []),
    [addedOptionalByJob, latestJob],
  );

  const rawIndex = view.steps.findIndex(({ id }) => id === selectedId);
  const activeIndex = rawIndex >= 0 ? rawIndex : view.steps.length > 0 ? 0 : -1;
  const activeStep = activeIndex >= 0 ? (view.steps[activeIndex] ?? null) : null;
  const activeAuthoringStep = activeIndex >= 0 ? (steps[activeIndex]?.step ?? null) : null;
  const activeAiReview = activeAuthoringStep ? aiReviews.get(activeAuthoringStep.id) : undefined;
  const activeGroup = groups.findIndex(({ start, end }) => activeIndex >= start && activeIndex < end);
  const currentGroup = groups[activeGroup];

  const activeNodes = useMemo(
    () => (activeAuthoringStep ? nodesOfStep(activeAuthoringStep) : []),
    [activeAuthoringStep],
  );
  const activeNode = activeNodes.find((n) => n.id === selectedNodeId) ?? activeNodes[0];

  const preview = useSheetPreview(
    adding || addingPrint || activeStep ? exercise.id : undefined,
    "starter",
    doc.exercise.sheet,
  );
  const sheetNames = preview.data?.sheet_names ?? [
    ...new Set([doc.exercise.sheet ?? exercise.sheet_name, ...groups.map(({ sheet }) => sheet)]),
  ];

  const errors = useMemo(() => issues.filter((issue) => issue.level === "error"), [issues]);
  const checkResults = useMemo(() => resultsByBlock(selfCheck?.report.results ?? []), [selfCheck]);
  const errorCounts = useMemo(() => errorCountByStep(doc, issues), [doc, issues]);
  const wholeErrors = useMemo(() => wholeTabErrors(issues), [issues]);
  const totalWholeErrors =
    wholeErrors.overview + wholeErrors.global_checks + wholeErrors.references + wholeErrors.completion;
  const withoutAutoCheck = useMemo(() => stepsWithoutAutoCheck(doc), [doc]);

  const activeStepIssues = useMemo(
    () => (activeIndex >= 0 ? issues.filter((issue) => issueStepIndex(doc, issue.path) === activeIndex) : []),
    [doc, issues, activeIndex],
  );
  const activeTabErrors = useMemo(() => stepTabErrors(activeStepIssues), [activeStepIssues]);
  const activeFieldErrors = useMemo(
    () => fieldErrorsByNode(stepProblems(activeNodes, activeStepIssues)),
    [activeNodes, activeStepIssues],
  );

  const unsaved = status === "dirty" || status === "saving" || status === "error";
  const busy = finalizing || discarding;
  const noSteps = steps.length === 0;
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      unsaved && !leaving.current && currentLocation.pathname !== nextLocation.pathname,
  );

  // Ctrl+Z / Ctrl+Y hoàn tác trên kịch bản; đang gõ trong ô nhập thì để ô nhập tự xử lý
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

  // Bỏ state.transfer, state.aiCompose khỏi lịch sử để tải lại trang không chạy lại
  useEffect(() => {
    const state = location.state as { transfer?: unknown; aiCompose?: unknown } | null;
    if (state?.transfer || state?.aiCompose) void navigate(location.pathname, { replace: true, state: null });
  }, [location, navigate]);

  // Đặt con trỏ vào đúng ô sai sau khi "Đến chỗ sửa" chuyển bước/thẻ/khối (cả khi ô nằm trong phần nâng cao/Accordion)
  useEffect(() => {
    if (!focusRequest) return;
    const frame = window.requestAnimationFrame(() => {
      const container =
        focusRequest.area === "step" && focusRequest.tab === "content"
          ? document.querySelector<HTMLElement>('[aria-label^="Cấu hình khối bước "]')
          : document.querySelector<HTMLElement>('.studio__center [role="tabpanel"]:not([hidden])');
      if (!container) return;
      const isVisible = (el: HTMLElement) => !el.closest("[hidden]");
      const invalidControl = Array.from(
        container.querySelectorAll<HTMLElement>(
          'input[aria-invalid="true"]:not([disabled]), textarea[aria-invalid="true"]:not([disabled]), select[aria-invalid="true"]:not([disabled])',
        ),
      ).find(isVisible);
      const invalidGroup = Array.from(container.querySelectorAll<HTMLElement>('[aria-invalid="true"]')).find(
        isVisible,
      );
      const groupControl = invalidGroup
        ? Array.from(
            invalidGroup.querySelectorAll<HTMLElement>(
              "input:not([disabled]), textarea:not([disabled]), select:not([disabled])",
            ),
          ).find(isVisible)
        : undefined;
      const fallbackControl = Array.from(
        container.querySelectorAll<HTMLElement>(
          "input:not([disabled]), textarea:not([disabled]), select:not([disabled])",
        ),
      ).find(isVisible);
      const target = invalidControl ?? groupControl ?? fallbackControl;
      if (target) {
        if (typeof target.scrollIntoView === "function") target.scrollIntoView({ block: "nearest" });
        target.focus();
      }
    });
    return () => window.cancelAnimationFrame(frame);
  }, [focusRequest]);

  function selectStep(index: number) {
    const step = view.steps[index];
    if (!step) return;
    setSelectedId(step.id);
    setActiveArea("step");
    setSelectedNodeId(null);
    uiState.setBlockTool(null);
    setLeftDrawerOpen(false);
  }

  function selectBlock(nodeId: string) {
    setSelectedNodeId(nodeId);
    if (uiState.blockTool && uiState.blockTool.blockId !== nodeId) uiState.setBlockTool(null);
    setRightDrawerOpen(true);
  }

  function goToIssue(issue: AuthoringIssue) {
    setPristineBlockIds(new Set());
    const target = resolveProblemTarget(doc, issue);
    if (target.area === "step") {
      const step = view.steps[target.stepIndex];
      if (step) setSelectedId(step.id);
      setActiveArea("step");
      setStepTab(target.tab);
      if (target.blockId) setSelectedNodeId(target.blockId);
      if (target.tab === "content") setRightDrawerOpen(true);
      setFocusRequest((prev) => ({
        seq: (prev?.seq ?? 0) + 1,
        area: "step",
        tab: target.tab,
        path: issue.path,
      }));
    } else {
      setActiveArea("whole");
      setWholeTab(target.wholeTab);
      setFocusRequest((prev) => ({
        seq: (prev?.seq ?? 0) + 1,
        area: "whole",
        tab: target.wholeTab,
        path: issue.path,
      }));
    }
  }

  function openFromCheck(stepIndex: number | undefined, blockId: string | null | undefined) {
    if (stepIndex === undefined) {
      setActiveArea("whole");
      setWholeTab("global_checks");
      return;
    }
    const step = view.steps[stepIndex];
    if (step) setSelectedId(step.id);
    setActiveArea("step");
    setStepTab("content");
    if (blockId) {
      setSelectedNodeId(blockId);
      setRightDrawerOpen(true);
    }
  }

  function duplicate(index: number) {
    let created = "";
    update((current) => {
      const result = duplicateStep(current, index);
      created = result.stepId;
      return result.doc;
    });
    if (created) {
      setSelectedId(created);
      setActiveArea("step");
      setSelectedNodeId(null);
    }
  }

  function applyTemplate(template: Template): string | null {
    if (template.kind === "script") {
      const next = docFromScriptTemplate(template.authoring, {
        title: exercise.title,
        sheet: exercise.sheet_name,
      });
      update(() => next);
      setSelectedId(null);
      setActiveArea("step");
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
      setActiveArea("step");
      setTemplateNotice(`Đã thêm ${String(created.length)} bước từ mẫu “${template.title}”.`);
    }
    setTemplateDialog(null);
    return null;
  }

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
    setActiveArea("step");
    setTransfer(null);
    setTemplateNotice(`Bản đang soạn đã thành tài liệu soạn từ ${label}.`);
  }

  function insertSuggestions(
    items: StepSuggestion[],
    globalChecks: GlobalCheck[],
    ordered = false,
    replace = false,
  ): AiApplyOutcome {
    // Thay cả bản đang soạn: bỏ các bước cũ, giữ điều kiện toàn bài (Hoàn tác lấy lại được)
    const base = (current: typeof doc) => (replace ? { ...current, groups: [] } : current);
    const check = insertSuggestedSteps(base(doc), items, { ordered });
    if ("error" in check) return { error: check.error };
    let created: string[] = [];
    update((current) => {
      const result = insertSuggestedSteps(base(current), items, { ordered });
      if ("error" in result) return current;
      created = result.stepIds;
      return addGlobalChecks(result.doc, globalChecks);
    });
    setSelectedId(created[0] ?? null);
    setActiveArea("step");
    return { stepIds: created };
  }

  function applySuggestions(items: StepSuggestion[], globalChecks: GlobalCheck[]): string | null {
    const outcome = insertSuggestions(items, globalChecks);
    if ("error" in outcome) return outcome.error;
    setSuggesting(false);
    setTemplateNotice(
      `Đã thêm ${String(items.length)} bước gợi ý từ đề và đáp án. Viết gợi ý cấp 1–2 và sửa lời yêu cầu cho hợp bài.`,
    );
    return null;
  }

  function addOptionalStep(item: AiOptionalStep, index: number, jobId: string): string | null {
    const outcome = insertSuggestions([item], [], true);
    if ("error" in outcome) return outcome.error;
    setAddedOptionalByJob((prev) => {
      const list = prev[jobId] ?? [];
      return list.includes(index) ? prev : { ...prev, [jobId]: [...list, index] };
    });
    return null;
  }

  function jumpToReviewStep(fromIndex: number) {
    const next = nextReviewStepIndex(draftStepIds, aiReviews, fromIndex);
    if (next >= 0) {
      selectStep(next);
      return;
    }
    // Ngay sau khi thêm bước, nếu máy chủ chưa kịp trả về nhãn duyệt thì nhảy tới bước cần xem đầu tiên trong kết quả
    const fallbackIndex = latestJob?.result?.steps.findIndex((item) => item.status !== "checked") ?? -1;
    if (fallbackIndex >= 0 && fallbackIndex < view.steps.length) {
      selectStep(fallbackIndex);
    }
  }

  function toggleStepSeen(stepId: string, seen: boolean) {
    if (!latestJob?.review) return;
    const nextReview = withReviewStepSeen(latestJob.review, stepId, seen);
    setSeenErrorByStep((prev) => ({ ...prev, [stepId]: null }));
    updateAiReview.mutate(
      { jobId: latestJob.id, review: nextReview, optimistic: true },
      {
        onError: (error) => {
          setSeenErrorByStep((prev) => ({ ...prev, [stepId]: error }));
        },
      },
    );
  }

  function patchStepRewrite(stepId: string, updater: (prev: StepRewriteState) => StepRewriteState) {
    setRewritesByStep((prev) => ({
      ...prev,
      [stepId]: updater(prev[stepId] ?? IDLE_REWRITE),
    }));
  }

  function submitStepRewrite(stepId: string) {
    const entryIndex = steps.findIndex(({ step }) => step.id === stepId);
    const entry = entryIndex >= 0 ? steps[entryIndex] : undefined;
    const review = aiReviews.get(stepId);
    if (!entry || !review) return;
    const stepGroup = doc.groups[entry.group];
    const sheet = stepGroup?.sheet ?? review.suggestion.sheet ?? doc.exercise.sheet ?? null;
    const requestText = (rewritesByStep[stepId] ?? IDLE_REWRITE).requestText;
    const seq = (rewriteSeqRef.current[stepId] ?? 0) + 1;
    rewriteSeqRef.current[stepId] = seq;

    patchStepRewrite(stepId, (prev) => ({
      ...prev,
      open: true,
      pending: true,
      result: null,
      error: null,
      notice: null,
    }));

    const payload = buildRewritePayload({
      step: entry.step,
      sheet,
      suggestion: review.suggestion,
      allSteps: steps.map(({ step }) => step),
      request: requestText,
    });

    void rewriteStep
      .mutateAsync(payload)
      .then((out) => {
        if (rewriteSeqRef.current[stepId] !== seq) return;
        const stillExists = flatSteps(docRef.current).some(({ step }) => step.id === stepId);
        if (!stillExists) {
          patchStepRewrite(stepId, () => IDLE_REWRITE);
          setTemplateNotice("Bước vừa nhờ AI viết lại không còn trong bản soạn.");
          return;
        }
        patchStepRewrite(stepId, (prev) => ({
          ...prev,
          open: true,
          pending: false,
          result: out,
          error: null,
          notice: null,
        }));
      })
      .catch((error: unknown) => {
        if (rewriteSeqRef.current[stepId] !== seq) return;
        patchStepRewrite(stepId, (prev) => ({
          ...prev,
          open: true,
          pending: false,
          error,
        }));
      });
  }

  function cancelStepRewrite(stepId: string) {
    rewriteSeqRef.current[stepId] = (rewriteSeqRef.current[stepId] ?? 0) + 1;
    patchStepRewrite(stepId, (prev) => ({
      ...prev,
      pending: false,
    }));
  }

  function applyStepRewrite(stepId: string) {
    const out = rewritesByStep[stepId]?.result;
    if (!out) return;
    const exists = flatSteps(doc).some(({ step }) => step.id === stepId);
    if (!exists) {
      patchStepRewrite(stepId, (prev) => ({
        ...prev,
        result: null,
        notice: "Bước này không còn trong bản soạn.",
      }));
      return;
    }
    update((current) => {
      const idx = flatSteps(current).findIndex(({ step }) => step.id === stepId);
      if (idx < 0) return current;
      return changeStep(current, idx, (step) => mergeRewrittenStep(step, out.step));
    });
    patchStepRewrite(stepId, () => IDLE_REWRITE);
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
    setPristineBlockIds(new Set());
    setActionError(null);
    setChecking(true);
    setActiveArea("tryout");
    setTryOutTab("self_check");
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

  function addStep(input: NewStep) {
    let created = "";
    update((current) => {
      const result = insertStep(current, input);
      created = result.stepId;
      return result.doc;
    });
    if (created) {
      setSelectedId(created);
      setActiveArea("step");
      setStepTab("content");
      setSelectedNodeId(null);
    }
    setAdding(null);
    setAddingPrint(false);
  }

  function saveAsVersion() {
    setPristineBlockIds(new Set());
    if (errors.length > 0 || (status === "saved" && !sync.compiledOk)) {
      setProblemsOpen(true);
      return;
    }
    void finalize();
  }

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

  const addMenuItems: MenuItem[] = [
    {
      id: "empty",
      label: "Bước trống",
      description: "Tạo bước mới và tự thêm khối",
      disabled: busy || steps.length >= MAX_STEPS,
      onSelect: () => setAdding({}),
    },
    {
      id: "record",
      label: "Ghi thao tác trên Excel",
      description: "Làm mẫu trực tiếp trên ứng dụng Desktop",
      disabled: busy || status === "conflict",
      onSelect: () => {
        void sync.flush();
        setRecording(true);
      },
    },
    {
      id: "suggest",
      label: "Gợi ý từ đề/đáp án",
      description: "Dựng bước từ chỗ khác nhau giữa 2 file",
      disabled: busy || status === "conflict",
      onSelect: () => setSuggesting(true),
    },
    ...(aiAvailable
      ? [
          {
            id: "ai",
            label: "Soạn bằng AI",
            description: "AI viết tên bước, yêu cầu và gợi ý cấp 1–2",
            disabled: busy || status === "conflict",
            onSelect: () => setAiCompose(true),
          } satisfies MenuItem,
        ]
      : []),
    {
      id: "print",
      label: "Bước in ra PDF",
      description: "Chọn khoảng trang, số bản; app kiểm lúc học viên in",
      disabled: busy || steps.length >= MAX_STEPS,
      onSelect: () => setAddingPrint(true),
    },
    {
      id: "template",
      label: "Dùng mẫu",
      description: "Thêm bước hoặc khung bài từ mẫu có sẵn",
      disabled: busy || status === "conflict",
      separatorBefore: true,
      onSelect: () => setTemplateDialog("use"),
    },
  ];

  const moreMenuItems: MenuItem[] = [
    {
      id: "save-now",
      label: "Lưu ngay",
      disabled: busy || status === "saved" || status === "saving" || status === "conflict",
      onSelect: () => void sync.flush(),
    },
    ...(latestJob?.review && latestJob.result
      ? [
          {
            id: "ai-report",
            label: "Báo cáo AI soạn",
            onSelect: () => {
              setDismissedJobId(null);
              setShowAiReport(true);
            },
          },
        ]
      : []),
    {
      id: "save-template",
      label: "Lưu thành mẫu",
      disabled: busy || noSteps,
      onSelect: () => setTemplateDialog("save"),
    },
    {
      id: "import",
      label: "Nhập tệp kịch bản",
      disabled: busy || status === "conflict",
      separatorBefore: true,
      onSelect: () => importRef.current?.click(),
    },
    {
      id: "export",
      label: "Xuất tệp kịch bản",
      disabled: noSteps,
      onSelect: exportJson,
    },
    {
      id: "discard",
      label: "Bỏ bản đang soạn",
      danger: true,
      separatorBefore: true,
      disabled: busy || (initial === null && noSteps),
      onSelect: () => setDiscarding(true),
    },
  ];

  const stepTabs: TabItem<StepTabId>[] =
    activeStep && activeAuthoringStep
      ? [
          {
            id: "content",
            label: "Nội dung",
            count: activeNodes.length,
            hasError: activeTabErrors.content > 0,
            content: (
              <StepBlocksList
                step={activeStep}
                stepIndex={activeIndex}
                stepSheet={currentGroup?.sheet ?? doc.exercise.sheet ?? exercise.sheet_name}
                sheets={sheetNames}
                nodes={activeNodes}
                selectedNodeId={activeNode?.id ?? null}
                readOnly={busy}
                issues={activeStepIssues}
                checkResults={checkResults}
                onSelectNode={selectBlock}
                onChangeNodes={(nodes) => update((current) => setStepNodes(current, activeIndex, nodes))}
                onNodeAdded={(nodeId) => setPristineBlockIds((prev) => new Set([...prev, nodeId]))}
              />
            ),
          },
          {
            id: "hints",
            label: "Gợi ý",
            count: HINT_LEVELS.filter((lvl) => Boolean(stepHint(activeAuthoringStep, lvl).text?.trim()))
              .length,
            hasError: activeTabErrors.hints > 0,
            content: (
              <HintsEditor
                step={activeAuthoringStep}
                stepIndex={activeIndex}
                readOnly={busy}
                issues={activeStepIssues}
                references={docReferences(doc)}
                revealTarget={
                  focusRequest && focusRequest.area === "step" && focusRequest.tab === "hints"
                    ? { seq: focusRequest.seq, path: focusRequest.path }
                    : null
                }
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
            ),
          },
          {
            id: "feedback",
            label: "Phản hồi khi sai",
            count: stepFeedback(activeAuthoringStep).length,
            hasError: activeTabErrors.feedback > 0,
            content: (
              <FeedbackEditor
                stepIndex={activeIndex}
                items={stepFeedback(activeAuthoringStep)}
                codes={feedbackCodes(doc, activeAuthoringStep)}
                readOnly={busy}
                issues={activeStepIssues}
                revealTarget={
                  focusRequest && focusRequest.area === "step" && focusRequest.tab === "feedback"
                    ? { seq: focusRequest.seq, path: focusRequest.path }
                    : null
                }
                onChange={(items) =>
                  update((current) => changeStep(current, activeIndex, (step) => withFeedback(step, items)))
                }
              />
            ),
          },
          {
            id: "other",
            label: "Khác",
            count:
              (Object.keys(stepSignals(activeAuthoringStep)).length > 0 ? 1 : 0) +
              (activeAuthoringStep.skills?.length ? 1 : 0),
            hasError: activeTabErrors.other > 0,
            content: (
              <div className="studio__other-stack">
                <SignalsEditor
                  stepIndex={activeIndex}
                  signals={stepSignals(activeAuthoringStep)}
                  codes={feedbackCodes(doc, activeAuthoringStep)}
                  readOnly={busy}
                  issues={activeStepIssues}
                  onChange={(signals) =>
                    update((current) =>
                      changeStep(current, activeIndex, (step) => withSignals(step, signals)),
                    )
                  }
                />
                <StepSkillsEditor
                  step={activeAuthoringStep}
                  stepIndex={activeIndex}
                  exerciseSkills={doc.exercise.skills ?? []}
                  readOnly={busy}
                  onChange={(skills) =>
                    update((current) =>
                      changeStep(current, activeIndex, (step) => withStepSkills(step, skills)),
                    )
                  }
                />
              </div>
            ),
          },
        ]
      : [];

  const wholeTabs: TabItem<WholeTabId>[] = [
    {
      id: "overview",
      label: "Tổng quan",
      hasError: wholeErrors.overview > 0,
      content: (
        <ExerciseOverviewPanel
          doc={doc}
          readOnly={busy}
          issues={issues.filter((issue) => /^\/(exercise|meta)(\/|$)/.test(issue.path))}
          onChange={update}
        />
      ),
    },
    {
      id: "global_checks",
      label: "Điều kiện toàn bài",
      count: docGlobalChecks(doc).length,
      hasError: wholeErrors.global_checks > 0,
      content: (
        <GlobalChecksPanel
          doc={doc}
          selfCheck={selfCheck?.report ?? null}
          sheets={sheetNames}
          readOnly={busy}
          issues={issues.filter((issue) => issue.path.startsWith("/global_checks"))}
          onChange={update}
        />
      ),
    },
    {
      id: "references",
      label: "Nguồn trích dẫn",
      count: docReferences(doc).length,
      hasError: wholeErrors.references > 0,
      content: (
        <ReferencesPanel
          doc={doc}
          readOnly={busy}
          issues={issues.filter((issue) => issue.path.startsWith("/references"))}
          search={uiState.passageSearch}
          revealTarget={
            focusRequest && focusRequest.area === "whole" && focusRequest.tab === "references"
              ? { seq: focusRequest.seq, path: focusRequest.path }
              : null
          }
          onSearchChange={uiState.setPassageSearch}
          onChange={update}
        />
      ),
    },
    {
      id: "completion",
      label: "Màn hình hoàn thành",
      count: docCompletion(doc).criteria?.length ?? 0,
      hasError: wholeErrors.completion > 0,
      content: (
        <CompletionPanel
          doc={doc}
          readOnly={busy}
          issues={issues.filter((issue) => issue.path.startsWith("/completion"))}
          revealTarget={
            focusRequest && focusRequest.area === "whole" && focusRequest.tab === "completion"
              ? { seq: focusRequest.seq, path: focusRequest.path }
              : null
          }
          onChange={update}
        />
      ),
    },
  ];

  const tryOutTabs: TabItem<"self_check" | "try_out">[] = [
    {
      id: "self_check",
      label: "Kiểm trên đề & đáp án",
      hasError: selfCheck ? (selfCheck.report.counts.failed ?? 0) > 0 : false,
      content: (
        <div className="studio__other-stack">
          <NoAutoCheckNotice steps={withoutAutoCheck} onOpen={selectStep} />
          {selfCheck ? (
            <SelfCheckPanel
              report={selfCheck.report}
              doc={doc}
              stale={selfCheck.doc !== doc}
              onOpen={openFromCheck}
            />
          ) : (
            <EmptyState
              title="Chưa chạy kiểm trên đề và đáp án"
              description="Chạy thử tất cả điều kiện trên file đề và file đáp án gốc để phát hiện lỗi sớm."
              action={
                <button
                  type="button"
                  className="btn btn--primary"
                  disabled={busy || checking || status === "conflict" || noSteps}
                  onClick={() => void runSelfCheck()}
                >
                  {checking ? "Đang kiểm…" : "Kiểm trên đề và đáp án"}
                </button>
              }
            />
          )}
        </div>
      ),
    },
    {
      id: "try_out",
      label: "Chấm thử file bài làm",
      content: (
        <TryOutPanel
          doc={doc}
          busy={tryingOut || busy || status === "conflict"}
          result={tryOut?.result ?? null}
          error={tryOutError}
          stale={tryOut !== null && tryOut.doc !== doc}
          file={uiState.tryOutFile}
          onFileChange={uiState.setTryOutFile}
          onRun={(file) => void runTryOut(file)}
          onOpen={openFromCheck}
        />
      ),
    },
  ];

  const showRightColumn = activeArea === "step" && activeStep !== null && stepTab === "content";
  const rightContent = showRightColumn ? (
    <NodeConfigPanel
      exerciseId={exercise.id}
      stepIndex={activeIndex}
      stepSheet={currentGroup?.sheet ?? doc.exercise.sheet ?? exercise.sheet_name}
      node={activeNode}
      fieldErrors={activeNode ? activeFieldErrors.get(activeNode.id) : undefined}
      step={activeStep}
      nodes={activeNodes}
      sheets={sheetNames}
      readOnly={busy}
      pristine={activeNode ? pristineBlockIds.has(activeNode.id) : false}
      uiState={uiState}
      onRequestExpand={() => setRightExpanded(true)}
      revealErrorsSignal={focusRequest?.seq ?? 0}
      onChange={(updated) => {
        const nextNodes = activeNodes.map((n) => (n.id === updated.id ? updated : n));
        update((current) => setStepNodes(current, activeIndex, nextNodes));
      }}
      sequence={(blockId) => operationSequence(doc, activeIndex, activeNodes, blockId)}
      onInsertAfter={
        busy
          ? undefined
          : (inserted) => {
              const at = activeNode ? activeNodes.indexOf(activeNode) + 1 : activeNodes.length;
              update((current) =>
                setStepNodes(current, activeIndex, [
                  ...activeNodes.slice(0, at),
                  inserted,
                  ...activeNodes.slice(at),
                ]),
              );
              setSelectedNodeId(inserted.id);
            }
      }
    />
  ) : undefined;

  const stepToDelete = deletingIndex !== null ? (view.steps[deletingIndex] ?? null) : null;
  const stepToEdit = editingIndex !== null ? (view.steps[editingIndex] ?? null) : null;

  return (
    <div className="script-studio studio">
      <input
        ref={importRef}
        type="file"
        accept=".json,application/json"
        hidden
        aria-label="Tệp kịch bản"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void importJson(file);
        }}
      />

      <StudioLayout
        topbar={({ showLeftToggle, onOpenLeft }) => (
          <EditorTopbar
            exerciseId={exercise.id}
            exerciseTitle={doc.exercise.title || exercise.title}
            showLeftToggle={showLeftToggle}
            onOpenLeft={onOpenLeft}
            statusSlot={
              <span
                className={status === "error" || status === "conflict" ? "save-status--error" : "muted"}
                role="status"
              >
                <span className={`studio-status-dot studio-status-dot--${status}`} aria-hidden="true" />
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
            }
            undoRedo={{
              canUndo: sync.canUndo,
              canRedo: sync.canRedo,
              disabled: busy || status === "conflict",
              onUndo: undo,
              onRedo: redo,
            }}
            problemsSlot={
              <ProblemsPopover
                doc={doc}
                script={view}
                errors={errors}
                open={problemsOpen}
                onOpenChange={setProblemsOpen}
                onGoTo={goToIssue}
              />
            }
            secondaryActions={
              <button
                type="button"
                className="btn"
                disabled={busy || checking || status === "conflict" || noSteps}
                onClick={() => void runSelfCheck()}
                title="Kiểm trên đề và đáp án (không chặn lưu)"
              >
                {checking ? "Đang kiểm…" : "Kiểm tra"}
              </button>
            }
            primaryAction={
              <button
                type="button"
                className="btn btn--primary"
                onClick={saveAsVersion}
                disabled={saveDisabled}
                title={saveReason}
                data-blocked={errors.length > 0 || undefined}
              >
                {finalizing ? "Đang lưu…" : "Lưu thành bản kịch bản"}
              </button>
            }
            moreItems={moreMenuItems}
            progressSteps={COMPOSE_PROGRESS}
            progressNote="Học viên chưa thấy bài này"
          />
        )}
        left={
          <StepSidebar
            script={view}
            groups={groups}
            activeArea={activeArea}
            currentIndex={activeIndex}
            errorCounts={errorCounts}
            aiReviews={aiReviews}
            wholeErrorCount={totalWholeErrors}
            readOnly={busy}
            canAdd={!busy && steps.length < MAX_STEPS}
            addMenuItems={addMenuItems}
            tryOutLabel="Chấm thử"
            onSelectStep={selectStep}
            onNextReview={() => jumpToReviewStep(activeArea === "step" ? activeIndex : -1)}
            onSelectArea={(area) => {
              setActiveArea(area);
              setLeftDrawerOpen(false);
            }}
            onMoveStep={(from, to) => {
              const step = view.steps[from];
              update((current) => moveStep(current, from, to - from));
              if (step) setSelectedId(step.id);
            }}
            onMoveGroup={(from, to) => update((current) => moveGroup(current, from, to))}
            onMoveStepToGroup={(from, groupIndex, beforeIndex) => {
              const step = view.steps[from];
              update((current) => moveStepToGroup(current, from, groupIndex, beforeIndex));
              if (step) setSelectedId(step.id);
            }}
            onEditStep={setEditingIndex}
            onDuplicateStep={duplicate}
            onDeleteStep={setDeletingIndex}
            onAddEmptyStep={() => setAdding({})}
          />
        }
        center={
          <>
            <div className="studio-banners">
              {showAiCompose && (
                <AiComposePanel
                  exerciseId={exercise.id}
                  existingSteps={steps.length}
                  autoStart={aiCompose}
                  initialJob={latestJob}
                  latestPending={latestAiJob.isPending}
                  remainingReviewCount={remainingReviewCount}
                  addedOptionalIndices={addedOptionalIndices}
                  onHandled={setAddedAiJobId}
                  onApply={insertSuggestions}
                  onAddOptional={addOptionalStep}
                  onJumpFirstReview={() => jumpToReviewStep(-1)}
                  onClose={() => {
                    setAiCompose(false);
                    setShowAiReport(false);
                    if (latestJob) setDismissedJobId(latestJob.id);
                  }}
                />
              )}
              {legacyCleared && (
                <Alert kind="info">
                  Kịch bản giờ được lưu trên máy chủ. Các khối còn dở chỉ lưu trên trình duyệt này theo cách
                  cũ đã được dọn đi.
                </Alert>
              )}
              <ErrorAlert error={actionError} />
              {adding && <ErrorAlert error={preview.error} />}
              {templateNotice && (
                <div className="alert alert--success studio-banner">
                  <span>{templateNotice}</span>
                  <button
                    type="button"
                    className="btn btn--ghost btn--small"
                    onClick={() => setTemplateNotice(null)}
                  >
                    Đóng
                  </button>
                </div>
              )}
              {importError && <Alert kind="error">{importError}</Alert>}
            </div>

            {activeArea === "step" && activeStep && (
              <>
                <div className="studio-center__head">
                  <h1>
                    Bước {activeIndex + 1}: {activeStep.title || "Bước chưa có tên"}
                  </h1>
                  {currentGroup && <span className="muted small">Trang {groupLabel(currentGroup)}</span>}
                </div>
                {activeAuthoringStep && activeAiReview && (
                  <AiStepReview
                    key={activeAuthoringStep.id}
                    step={activeAuthoringStep}
                    review={activeAiReview}
                    aiAvailable={aiAvailable}
                    readOnly={busy}
                    savingSeen={updateAiReview.isPending}
                    seenError={seenErrorByStep[activeAuthoringStep.id] ?? null}
                    rewrite={rewritesByStep[activeAuthoringStep.id] ?? IDLE_REWRITE}
                    onToggleSeen={(seen) => toggleStepSeen(activeAuthoringStep.id, seen)}
                    onOpenRewrite={() =>
                      patchStepRewrite(activeAuthoringStep.id, (prev) => ({
                        ...prev,
                        open: true,
                        notice: null,
                      }))
                    }
                    onChangeRewriteText={(text) =>
                      patchStepRewrite(activeAuthoringStep.id, (prev) => ({
                        ...prev,
                        requestText: text,
                      }))
                    }
                    onSubmitRewrite={() => submitStepRewrite(activeAuthoringStep.id)}
                    onCancelRewrite={() => cancelStepRewrite(activeAuthoringStep.id)}
                    onApplyRewrite={() => applyStepRewrite(activeAuthoringStep.id)}
                    onKeepOld={() =>
                      patchStepRewrite(activeAuthoringStep.id, (prev) => ({
                        ...prev,
                        open: false,
                        result: null,
                        error: null,
                        notice: null,
                      }))
                    }
                    onRetryRewrite={() =>
                      patchStepRewrite(activeAuthoringStep.id, (prev) => ({
                        ...prev,
                        open: true,
                        result: null,
                        error: null,
                        notice: null,
                      }))
                    }
                  />
                )}
                <Tabs
                  label="Các phần của bước"
                  items={stepTabs}
                  value={stepTab}
                  onChange={setStepTab}
                  keepMounted
                />
              </>
            )}

            {activeArea === "step" && !activeStep && (
              <EmptyState
                title="Bắt đầu soạn kịch bản"
                description="Thêm bước trống, ghi thao tác trên Excel hoặc lấy gợi ý từ file đề và đáp án."
                action={
                  <button type="button" className="btn btn--primary" onClick={() => setAdding({})}>
                    Tạo bước đầu tiên
                  </button>
                }
              />
            )}

            {activeArea === "whole" && (
              <>
                <div className="studio-center__head">
                  <h1>Cấu hình cả bài</h1>
                </div>
                <Tabs
                  label="Các phần cấu hình cả bài"
                  items={wholeTabs}
                  value={wholeTab}
                  onChange={setWholeTab}
                  keepMounted
                />
              </>
            )}

            {activeArea === "tryout" && (
              <>
                <div className="studio-center__head">
                  <h1>Kiểm tra và chấm thử</h1>
                </div>
                <Tabs
                  label="Công cụ kiểm tra và chấm thử"
                  items={tryOutTabs}
                  value={tryOutTab}
                  onChange={setTryOutTab}
                  keepMounted
                />
              </>
            )}
          </>
        }
        right={rightContent}
        rightTitle="Khối đang chọn"
        rightDrawerOpen={rightDrawerOpen}
        onRightDrawerOpenChange={setRightDrawerOpen}
        rightExpanded={rightExpanded}
        onRightExpandedChange={(expanded) => {
          setRightExpanded(expanded);
          if (!expanded) uiState.setBlockTool(null);
        }}
        leftDrawerOpen={leftDrawerOpen}
        onLeftDrawerOpenChange={setLeftDrawerOpen}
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
          onAdd={addStep}
        />
      )}
      {addingPrint && (
        <PrintStepDialog
          groups={groups}
          sheets={sheetNames}
          activeGroup={activeGroup}
          onClose={() => setAddingPrint(false)}
          onAdd={addStep}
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
          groups={groups.map(groupLabel)}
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
          <p>Mọi thay đổi chưa lưu thành bản kịch bản sẽ mất. Các bản kịch bản đã lưu không đổi.</p>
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
