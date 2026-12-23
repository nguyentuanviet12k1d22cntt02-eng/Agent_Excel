import { useMemo, useState } from "react";
import { useLocation, useNavigate } from "react-router";

import { ApiError } from "@/api/errors";
import type { Exercise, ScriptStatus, ScriptVersion } from "@/api/types";
import { Alert } from "@/components/Alert";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { EmptyState } from "@/components/EmptyState";
import { ErrorAlert } from "@/components/ErrorAlert";
import type { MenuItem } from "@/components/Menu";
import type { ProgressStepItem } from "@/components/ProgressSteps";
import { Tabs, type TabItem } from "@/components/Tabs";
import { ReviewActions } from "@/features/publishing/ReviewActions";
import { SubmissionEvidence } from "@/features/publishing/SubmissionEvidence";
import { saveBlob } from "@/lib/download";

import { type AuthoringDoc, flatSteps, groupLabel, nodesOfStep, scriptView, stepGroups } from "./authoring";
import { EditorTopbar } from "./EditorTopbar";
import { feedbackCodes, stepFeedback, stepSignals, stepsWithoutAutoCheck } from "./feedback";
import { FeedbackEditor } from "./FeedbackEditor";
import { GlobalChecksPanel } from "./GlobalChecksPanel";
import { docGlobalChecks } from "./globalChecks";
import { HINT_LEVELS, stepHint } from "./hints";
import { HintsEditor } from "./HintsEditor";
import { NodeConfigPanel } from "./NodeConfigPanel";
import { excelResults } from "./previewRuns";
import { PreviewRunsPanel } from "./PreviewRunsPanel";
import type { StepTabId, WholeTabId } from "./problemTarget";
import { docReferences } from "./references";
import { ReferencesPanel } from "./ReferencesPanel";
import { RunInExcelDialog } from "./RunInExcelDialog";
import { useDraftFromVersion, usePreviewRuns, useSheetPreview } from "./scriptApi";
import { resultsByBlock } from "./selfCheck";
import { SignalsEditor } from "./SignalsEditor";
import { StepBlocksList } from "./StepBlocksList";
import { type SidebarArea, StepSidebar } from "./StepSidebar";
import { StudioLayout } from "./StudioLayout";
import { exportFile } from "./transfer";
import { CopyToExerciseDialog } from "./TransferDialogs";
import { useEditorUiState } from "./useEditorUiState";
import { docCompletion } from "./wholeExercise";
import { CompletionPanel, ExerciseOverviewPanel, StepSkillsEditor } from "./WholeExercisePanels";

const NOOP = () => undefined;

function progressForVersion(
  status: ScriptStatus,
  hasRuns: boolean,
): { steps: ProgressStepItem[]; note: string; tone: "muted" | "success" | "warning" } {
  if (status === "published") {
    return {
      steps: [
        { id: "compose", label: "Soạn", state: "done" },
        { id: "preview", label: "Chạy thử", state: "done" },
        { id: "submit", label: "Gửi duyệt", state: "done" },
        { id: "approve", label: "Duyệt", state: "done" },
        { id: "publish", label: "Phát hành", state: "done" },
      ],
      note: "Học viên đang thấy bài này",
      tone: "success",
    };
  }
  if (status === "archived") {
    return {
      steps: [
        { id: "compose", label: "Soạn", state: "done" },
        { id: "preview", label: "Chạy thử", state: "done" },
        { id: "submit", label: "Gửi duyệt", state: "done" },
        { id: "approve", label: "Duyệt", state: "done" },
        { id: "publish", label: "Phát hành", state: "done" },
      ],
      note: "Bản đã lưu trữ · học viên không dùng bản này",
      tone: "warning",
    };
  }
  if (status === "approved") {
    return {
      steps: [
        { id: "compose", label: "Soạn", state: "done" },
        { id: "preview", label: "Chạy thử", state: "done" },
        { id: "submit", label: "Gửi duyệt", state: "done" },
        { id: "approve", label: "Duyệt", state: "done" },
        { id: "publish", label: "Phát hành", state: "current" },
      ],
      note: "Học viên chưa thấy bài này",
      tone: "muted",
    };
  }
  if (status === "pending_review") {
    return {
      steps: [
        { id: "compose", label: "Soạn", state: "done" },
        { id: "preview", label: "Chạy thử", state: "done" },
        { id: "submit", label: "Gửi duyệt", state: "done" },
        { id: "approve", label: "Duyệt", state: "current" },
        { id: "publish", label: "Phát hành", state: "upcoming" },
      ],
      note: "Học viên chưa thấy bài này",
      tone: "muted",
    };
  }
  // draft
  return {
    steps: [
      { id: "compose", label: "Soạn", state: "done" },
      { id: "preview", label: "Chạy thử", state: hasRuns ? "done" : "current" },
      { id: "submit", label: "Gửi duyệt", state: hasRuns ? "current" : "upcoming" },
      { id: "approve", label: "Duyệt", state: "upcoming" },
      { id: "publish", label: "Phát hành", state: "upcoming" },
    ],
    note: "Học viên chưa thấy bài này",
    tone: "muted",
  };
}

/** Trang chỉ xem một phiên bản kịch bản: cùng bố cục 3 cột, khóa ô nhập, đủ 4 thẻ bước + Cả bài + Chạy thử + Bằng chứng duyệt. */
export function VersionWorkspace({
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
  const steps = useMemo(() => flatSteps(authoring), [authoring]);

  const [activeArea, setActiveArea] = useState<SidebarArea>("step");
  const [selectedId, setSelectedId] = useState<string | null>(() => script.steps[0]?.id ?? null);
  const [stepTab, setStepTab] = useState<StepTabId>("content");
  const [wholeTab, setWholeTab] = useState<WholeTabId>("overview");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [rightDrawerOpen, setRightDrawerOpen] = useState(false);
  const [rightExpanded, setRightExpanded] = useState(false);
  const [leftDrawerOpen, setLeftDrawerOpen] = useState(false);
  const [runningInExcel, setRunningInExcel] = useState(false);
  const [askReplace, setAskReplace] = useState(false);
  const [copying, setCopying] = useState(false);
  const uiState = useEditorUiState();

  const fromVersion = useDraftFromVersion(exercise.id);
  const runs = usePreviewRuns(version.id);
  const hasRuns = (runs.data?.length ?? 0) > 0;
  const excelChecks = useMemo(() => resultsByBlock(excelResults(runs.data ?? [])), [runs.data]);
  const totalChecks =
    (version.content.global_checks?.length ?? 0) +
    version.content.steps.reduce((n, step) => n + step.checks.length, 0);
  const stepRefs = useMemo(() => script.steps.map(({ id, title }) => ({ id, title })), [script.steps]);

  const rawIndex = script.steps.findIndex(({ id }) => id === selectedId);
  const activeIndex = rawIndex >= 0 ? rawIndex : script.steps.length > 0 ? 0 : -1;
  const activeStep = activeIndex >= 0 ? (script.steps[activeIndex] ?? null) : null;
  const activeAuthoringStep = activeIndex >= 0 ? (steps[activeIndex]?.step ?? null) : null;
  const activeGroup = groups.findIndex(({ start, end }) => activeIndex >= start && activeIndex < end);
  const currentGroup = groups[activeGroup];
  const activeNodes = useMemo(
    () => (activeAuthoringStep ? nodesOfStep(activeAuthoringStep) : []),
    [activeAuthoringStep],
  );
  const activeNode = activeNodes.find((n) => n.id === selectedNodeId) ?? activeNodes[0];

  const preview = useSheetPreview(activeStep ? exercise.id : undefined, "starter", script.exercise.sheet);
  const sheets = preview.data?.sheet_names ?? [
    ...new Set([script.exercise.sheet, ...groups.map((g) => g.sheet)]),
  ];
  const savedRevision = (location.state as { savedRevision?: number } | null)?.savedRevision;
  const existsError =
    fromVersion.error instanceof ApiError && fromVersion.error.code === "script_draft_exists";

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

  function openStepById(stepId: string) {
    setSelectedId(stepId);
    setActiveArea("step");
    setStepTab("content");
    setSelectedNodeId(null);
  }

  const progress = progressForVersion(version.status, hasRuns);
  const runIsPrimary = version.status === "draft" && !hasRuns;
  const editIsPrimary = version.status === "archived";

  const moreItems: MenuItem[] = [
    {
      id: "copy-to-exercise",
      label: "Sao chép sang bài khác",
      onSelect: () => setCopying(true),
    },
    {
      id: "export",
      label: "Xuất tệp kịch bản",
      onSelect: () => {
        const { name, text } = exportFile(authoring, exercise.code, `-ban-${String(version.revision)}`);
        saveBlob(new Blob([text], { type: "application/json" }), name);
      },
    },
  ];

  const stepTabs: TabItem<StepTabId>[] =
    activeStep && activeAuthoringStep
      ? [
          {
            id: "content",
            label: "Nội dung",
            count: activeNodes.length,
            content: (
              <StepBlocksList
                step={activeStep}
                stepIndex={activeIndex}
                stepSheet={currentGroup?.sheet ?? authoring.exercise.sheet ?? exercise.sheet_name}
                sheets={sheets}
                nodes={activeNodes}
                selectedNodeId={activeNode?.id ?? null}
                readOnly
                checkResults={excelChecks}
                checkLabel="Trên Excel"
                onSelectNode={(nodeId) => {
                  setSelectedNodeId(nodeId);
                  setRightDrawerOpen(true);
                }}
              />
            ),
          },
          {
            id: "hints",
            label: "Gợi ý",
            count: HINT_LEVELS.filter((lvl) => Boolean(stepHint(activeAuthoringStep, lvl).text?.trim()))
              .length,
            content: (
              <HintsEditor
                step={activeAuthoringStep}
                stepIndex={activeIndex}
                readOnly
                references={docReferences(authoring)}
                onChange={NOOP}
                onChangeReferences={NOOP}
              />
            ),
          },
          {
            id: "feedback",
            label: "Phản hồi khi sai",
            count: stepFeedback(activeAuthoringStep).length,
            content: (
              <FeedbackEditor
                stepIndex={activeIndex}
                items={stepFeedback(activeAuthoringStep)}
                codes={feedbackCodes(authoring, activeAuthoringStep)}
                readOnly
                onChange={NOOP}
              />
            ),
          },
          {
            id: "other",
            label: "Khác",
            count:
              (Object.keys(stepSignals(activeAuthoringStep)).length > 0 ? 1 : 0) +
              (activeAuthoringStep.skills?.length ? 1 : 0),
            content: (
              <div className="studio__other-stack">
                <SignalsEditor
                  stepIndex={activeIndex}
                  signals={stepSignals(activeAuthoringStep)}
                  codes={feedbackCodes(authoring, activeAuthoringStep)}
                  readOnly
                  onChange={NOOP}
                />
                <StepSkillsEditor
                  step={activeAuthoringStep}
                  stepIndex={activeIndex}
                  exerciseSkills={authoring.exercise.skills ?? []}
                  readOnly
                  onChange={NOOP}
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
      content: <ExerciseOverviewPanel doc={authoring} readOnly onChange={NOOP} />,
    },
    {
      id: "global_checks",
      label: "Điều kiện toàn bài",
      count: docGlobalChecks(authoring).length,
      content: <GlobalChecksPanel doc={authoring} sheets={sheets} readOnly onChange={NOOP} />,
    },
    {
      id: "references",
      label: "Nguồn trích dẫn",
      count: docReferences(authoring).length,
      content: <ReferencesPanel doc={authoring} readOnly onChange={NOOP} />,
    },
    {
      id: "completion",
      label: "Màn hình hoàn thành",
      count: docCompletion(authoring).criteria?.length ?? 0,
      content: <CompletionPanel doc={authoring} readOnly onChange={NOOP} />,
    },
  ];

  const showRightColumn = activeArea === "step" && activeStep !== null && stepTab === "content";
  const rightContent = showRightColumn ? (
    <NodeConfigPanel
      exerciseId={exercise.id}
      stepIndex={activeIndex}
      stepSheet={currentGroup?.sheet ?? authoring.exercise.sheet ?? exercise.sheet_name}
      node={activeNode}
      step={activeStep}
      nodes={activeNodes}
      sheets={sheets}
      readOnly
      uiState={uiState}
      onRequestExpand={() => setRightExpanded(true)}
      onChange={NOOP}
    />
  ) : undefined;

  const runButton = (
    <button
      type="button"
      className={runIsPrimary ? "btn btn--primary" : "btn"}
      onClick={() => setRunningInExcel(true)}
    >
      Chạy thử trên Desktop
    </button>
  );

  const editButton = (
    <button
      type="button"
      className={editIsPrimary ? "btn btn--primary" : "btn"}
      disabled={fromVersion.isPending}
      onClick={() => edit(false)}
      title="Mở bản này thành bản đang soạn để sửa; lưu lại sẽ thành bản kịch bản mới"
    >
      Sửa bản này
    </button>
  );

  const reviewActions = (
    <ReviewActions
      version={version}
      exercise={exercise}
      withoutAutoCheck={stepsWithoutAutoCheck(authoring)}
      steps={stepRefs}
      onOpenStep={openStepById}
      submitPrimary={!runIsPrimary}
    />
  );

  return (
    <div className="script-studio studio">
      <StudioLayout
        topbar={({ showLeftToggle, onOpenLeft }) => (
          <EditorTopbar
            exerciseId={exercise.id}
            exerciseTitle={authoring.exercise.title || exercise.title}
            showLeftToggle={showLeftToggle}
            onOpenLeft={onOpenLeft}
            statusSlot={
              <span className="muted" role="status">
                Bản {version.revision} (chỉ xem)
              </span>
            }
            secondaryActions={
              <>
                {!editIsPrimary && editButton}
                {!runIsPrimary && runButton}
                {runIsPrimary && reviewActions}
              </>
            }
            primaryAction={editIsPrimary ? editButton : runIsPrimary ? runButton : reviewActions}
            moreItems={moreItems}
            progressSteps={progress.steps}
            progressNote={progress.note}
            progressTone={progress.tone}
          />
        )}
        left={
          <StepSidebar
            script={script}
            groups={groups}
            activeArea={activeArea}
            currentIndex={activeIndex}
            readOnly
            canAdd={false}
            tryOutLabel="Chạy thử"
            tryOutBadge={runs.data && runs.data.length > 0 ? String(runs.data.length) : undefined}
            showEvidence={version.status !== "draft"}
            onSelectStep={(index) => {
              const step = script.steps[index];
              if (!step) return;
              setSelectedId(step.id);
              setActiveArea("step");
              setSelectedNodeId(null);
              setLeftDrawerOpen(false);
            }}
            onSelectArea={(area) => {
              setActiveArea(area);
              setLeftDrawerOpen(false);
            }}
          />
        }
        center={
          <>
            <div className="studio-banners">
              {savedRevision !== undefined && <Alert kind="success">Đã lưu thành bản {savedRevision}.</Alert>}
              {!existsError && <ErrorAlert error={fromVersion.error} />}
            </div>

            {activeArea === "step" && activeStep && (
              <>
                <div className="studio-center__head">
                  <h1>
                    Bước {activeIndex + 1}: {activeStep.title || "Bước chưa có tên"}
                  </h1>
                  {currentGroup && <span className="muted small">Trang {groupLabel(currentGroup)}</span>}
                </div>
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
                title="Phiên bản chưa có bước nào"
                description="Bấm “Sửa bản này” để tạo bản đang soạn và thêm bước."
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
                  <h1>Chạy thử trên Excel</h1>
                </div>
                <PreviewRunsPanel
                  runs={runs.data}
                  totalChecks={totalChecks}
                  loading={runs.isLoading}
                  error={runs.error}
                />
              </>
            )}

            {activeArea === "evidence" && version.status !== "draft" && (
              <>
                <div className="studio-center__head">
                  <h1>Bằng chứng gửi duyệt</h1>
                </div>
                <SubmissionEvidence versionId={version.id} steps={stepRefs} onOpenStep={openStepById} />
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

      {copying && (
        <CopyToExerciseDialog
          source={{ doc: authoring, label: `bản ${String(version.revision)} của bài “${exercise.title}”` }}
          currentExerciseId={exercise.id}
          onClose={() => setCopying(false)}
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
