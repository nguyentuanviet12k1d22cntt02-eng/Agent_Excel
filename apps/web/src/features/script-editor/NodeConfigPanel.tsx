import { useMemo, useState } from "react";

import type { Step } from "@/api/types";
import { Field } from "@/components/Field";
import { HelpTip } from "@/components/HelpTip";
import { SegmentedControl } from "@/components/SegmentedControl";
import { parseRange } from "@/lib/a1";

import type { OperationInput } from "./authoring";
import { CheckpointNodeConfig } from "./CheckpointNodeConfig";
import { DialogNodeConfig } from "./DialogNodeConfig";
import { FillNodeConfig, FormulaNodeConfig } from "./FormulaNodeConfig";
import { addSheetText } from "./hints";
import { LinesNodeConfig } from "./LinesNodeConfig";
import { AdvancedSection, FlowOptions, NodeFormHeader } from "./NodeFormParts";
import { OperationNodeConfig } from "./OperationNodeConfig";
import {
  type CatalogLanguage,
  findRibbonTab,
  locateRibbonCommand,
  type RibbonNode,
  type RibbonSearchHit,
  ribbonLabel,
  searchRibbonCommands,
  viewTabFor,
} from "./ribbonCatalog";
import { type RibbonBrowse, RibbonColumns } from "./RibbonColumns";
import type { NodeField } from "./saveReadiness";
import { SheetPicker } from "./SheetPicker";
import type {
  ConfirmNode,
  FunctionNode,
  LockedNode,
  NoticeNode,
  QuestionNode,
  RangeNode,
  SheetNode,
  StepContentNode,
} from "./stepContentNodes";
import { summarizeNode } from "./stepContentNodes";
import type { EditorUiState } from "./useEditorUiState";
import { hintWithRequired, useFieldReveal } from "./useFieldReveal";

import "./nodeForm.css";
import "./ribbonPicker.css";

/** Ô thiếu / sai của khối (tô đỏ, chặn lưu hoặc sẽ không được ghi vào kịch bản). */
type FieldErrors = Partial<Record<NodeField, string>>;

const CONTROL_PATTERN = /^[A-Za-z][A-Za-z0-9_]{1,63}$/;

export function NodeConfigPanel({
  exerciseId,
  stepIndex,
  stepSheet,
  node,
  fieldErrors = {},
  step,
  nodes,
  sheets,
  readOnly,
  uiState,
  onChange,
  sequence,
  onInsertAfter,
  onRequestExpand,
  revealErrorsSignal = 0,
  pristine = false,
}: {
  exerciseId?: string;
  /** Trang tính mặc định của bước (hiển thị khi khối Chọn vùng chưa chọn trang riêng). */
  stepSheet?: string;
  /** Mọi thao tác cấu trúc của bài và vị trí của khối (để xem trước thao tác cấu trúc). */
  sequence?: (blockId: string) => { operations: OperationInput[]; index: number };
  /** Chèn khối mới ngay sau khối đang mở (Điểm kiểm tra đề xuất từ thao tác cấu trúc / công thức). */
  onInsertAfter?: (node: StepContentNode) => void;
  /** Mở rộng cột phải thành ngăn kéo 720px khi bấm công cụ cần nhiều chỗ. */
  onRequestExpand?: () => void;
  /** Tăng mỗi khi bấm "Đến chỗ sửa" để mở phần nâng cao/Accordion chứa ô lỗi. */
  revealErrorsSignal?: number;
  /** Khối vừa thêm và chưa được đụng tới: ô bắt buộc trống hiện "Cần điền", chưa tô đỏ. */
  pristine?: boolean;
  stepIndex: number;
  node: StepContentNode | undefined;
  fieldErrors?: FieldErrors;
  step?: Step;
  /** Mọi khối của bước theo thứ tự luồng. */
  nodes?: StepContentNode[];
  sheets: string[];
  readOnly: boolean;
  uiState?: EditorUiState;
  onChange: (updated: StepContentNode) => void;
}) {
  if (!node) {
    return (
      <div
        className="node-config-panel node-config-panel--empty"
        role="region"
        aria-label={`Cấu hình khối bước ${String(stepIndex + 1)}`}
      >
        <p className="muted small">
          Chọn một khối trong thẻ <strong>Nội dung</strong> (hoặc bấm <strong>+ Thêm khối</strong>) để chỉnh
          sửa cấu hình ở đây.
        </p>
      </div>
    );
  }

  return (
    <div
      className="node-config-panel"
      role="region"
      aria-label={`Cấu hình khối bước ${String(stepIndex + 1)}`}
    >
      {node.kind === "notice" && (
        <NoticeNodeConfig
          key={node.id}
          node={node}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          pristine={pristine}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
      {node.kind === "sheet" && (
        <SheetNodeConfig
          key={node.id}
          node={node}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          pristine={pristine}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
      {node.kind === "function" && (
        <FunctionNodeConfig
          key={node.id}
          node={node}
          errors={fieldErrors}
          readOnly={readOnly}
          pristine={pristine}
          uiState={uiState}
          onRequestExpand={onRequestExpand}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
      {node.kind === "confirm" && (
        <ConfirmNodeConfig
          key={node.id}
          node={node}
          errors={fieldErrors}
          readOnly={readOnly}
          pristine={pristine}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
      {node.kind === "question" && (
        <QuestionNodeConfig
          key={node.id}
          node={node}
          errors={fieldErrors}
          readOnly={readOnly}
          pristine={pristine}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
      {(node.kind === "checkpoint" || node.kind === "verify") && (
        <CheckpointNodeConfig
          key={node.id}
          node={node}
          errors={fieldErrors}
          step={step}
          nodes={nodes}
          exerciseId={exerciseId}
          sheets={sheets}
          readOnly={readOnly}
          pristine={pristine}
          uiState={uiState}
          onRequestExpand={onRequestExpand}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
      {node.kind === "lines" && (
        <LinesNodeConfig
          key={node.id}
          node={node}
          errors={fieldErrors}
          readOnly={readOnly}
          pristine={pristine}
          uiState={uiState}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
      {node.kind === "operation" && (
        <OperationNodeConfig
          key={node.id}
          node={node}
          nodes={nodes ?? []}
          errors={fieldErrors}
          readOnly={readOnly}
          pristine={pristine}
          revealSignal={revealErrorsSignal}
          exerciseId={exerciseId}
          sequence={sequence}
          uiState={uiState}
          onChange={onChange}
          onInsertAfter={onInsertAfter}
        />
      )}
      {node.kind === "formula" && (
        <FormulaNodeConfig
          key={node.id}
          node={node}
          nodes={nodes ?? []}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          pristine={pristine}
          exerciseId={exerciseId}
          uiState={uiState}
          onRequestExpand={onRequestExpand}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
          onInsertAfter={onInsertAfter}
        />
      )}
      {node.kind === "fill" && (
        <FillNodeConfig
          key={node.id}
          node={node}
          nodes={nodes ?? []}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          pristine={pristine}
          exerciseId={exerciseId}
          uiState={uiState}
          onRequestExpand={onRequestExpand}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
          onInsertAfter={onInsertAfter}
        />
      )}
      {node.kind === "dialog" && (
        <DialogNodeConfig
          key={node.id}
          node={node}
          errors={fieldErrors}
          readOnly={readOnly}
          pristine={pristine}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
      {node.kind === "locked" && <LockedNodeView key={node.id} node={node} />}
      {node.kind === "range" && (
        <RangeNodeConfig
          key={node.id}
          exerciseId={exerciseId}
          stepSheet={stepSheet}
          node={node}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          pristine={pristine}
          uiState={uiState}
          onRequestExpand={onRequestExpand}
          revealSignal={revealErrorsSignal}
          onChange={onChange}
        />
      )}
    </div>
  );
}

/** Khối chưa có biểu mẫu trên Web: hiện nội dung để giảng viên biết bước đang có gì, không sửa được. */
function LockedNodeView({ node }: { node: LockedNode }) {
  const summary = summarizeNode(node);
  const content = Object.fromEntries(
    Object.entries(node.block).filter(([key]) => key !== "id" && key !== "kind"),
  );
  return (
    <div className="node-form" data-readonly="true">
      <NodeFormHeader
        kindLabel={summary.tag}
        title="Khối chỉ đọc từ bản cũ"
        summary="Khối này được giữ nguyên từ kịch bản cũ; bạn có thể đổi vị trí hoặc xóa khối."
      />
      <pre className="node-form__locked" aria-label="Nội dung khối chỉ đọc">
        {JSON.stringify(content, null, 2)}
      </pre>
    </div>
  );
}

function NoticeNodeConfig({
  node,
  errors,
  sheets,
  readOnly,
  pristine,
  revealSignal,
  onChange,
}: {
  node: NoticeNode;
  errors: FieldErrors;
  sheets: string[];
  readOnly: boolean;
  pristine: boolean;
  revealSignal: number;
  onChange: (updated: NoticeNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const messageField = fieldState("message", errors.message, !node.message.trim());
  const anchor = node.anchor ?? "";
  const anchorBox = parseRange(anchor.trim());
  const anchorError =
    anchor.trim() && !anchorBox ? "Địa chỉ ô không hợp lệ (ví dụ F9 hoặc B7:B10)." : errors.anchor;
  const sheet = node.sheet ?? sheets[0] ?? "";
  const allSheets = [...new Set([...sheets, sheet].filter(Boolean))];
  const position = anchor.trim() ? `${sheet ? `${sheet}!` : ""}${anchor.trim()}` : null;
  const hasAdvancedValues = Boolean(anchor.trim());

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel="Lời nhắn cho học viên"
        title={node.title || (node.role === "task" ? "Yêu cầu chính của bước" : "Lời nhắn cho học viên")}
      />

      <div className="node-form__body">
        <Field label="Tiêu đề khối thông báo" hint="Tên ngắn hiển thị trong danh sách khối.">
          {(props) => (
            <input
              {...props}
              type="text"
              className="input node-form__input--text"
              disabled={readOnly}
              value={node.title}
              onChange={(e) => onChange({ ...node, title: e.target.value })}
              placeholder="Ví dụ: Yêu cầu bước hoặc Lưu ý định dạng"
            />
          )}
        </Field>

        <Field
          label="Nội dung thông báo"
          hint={hintWithRequired(
            messageField.needsFill,
            "Lời gia sư hiển thị cho học viên (tránh lộ đáp án nếu là yêu cầu chính).",
          )}
          error={messageField.error}
        >
          {(props) => (
            <textarea
              {...props}
              className="input textarea node-form__input--text"
              rows={4}
              disabled={readOnly}
              value={node.message}
              onBlur={messageField.onBlur}
              onChange={(e) => onChange({ ...node, message: e.target.value })}
              placeholder="Nhập nội dung lời nhắn cho học viên..."
            />
          )}
        </Field>

        <div className="node-form__preview">
          <span className="node-form__preview-label">Xem trước hiển thị gia sư</span>
          <div className="node-form__preview-bubble">
            <strong>{node.title || "Lời nhắn"}</strong>
            <p>{node.message.trim() || "Chưa có nội dung thông báo."}</p>
          </div>
          <span className="muted small">
            Vị trí:{" "}
            {position && anchorBox ? (
              <strong>{position}</strong>
            ) : node.role === "task" ? (
              "cạnh cửa sổ gia sư (mặc định)"
            ) : (
              "trong cửa sổ gia sư (mặc định)"
            )}
          </span>
        </div>

        <AdvancedSection
          hasNonDefault={hasAdvancedValues}
          hasError={Boolean(anchorError)}
          revealSignal={revealSignal}
        >
          <Field label="Mục đích hiển thị trong bước">
            {(props) => (
              <select
                {...props}
                className="input node-form__input--select"
                disabled={readOnly}
                value={node.role}
                onChange={(e) => onChange({ ...node, role: e.target.value as "task" | "note" })}
              >
                <option value="task">Yêu cầu chính của bước</option>
                <option value="note">Lời nhắn bổ sung</option>
              </select>
            )}
          </Field>

          <Field label="Trang tính của vị trí">
            {(props) => (
              <select
                {...props}
                className="input node-form__input--select"
                disabled={readOnly}
                value={sheet}
                onChange={(e) => onChange({ ...node, sheet: e.target.value })}
              >
                {allSheets.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            )}
          </Field>

          <Field
            label="Vị trí thông báo"
            help={
              <HelpTip label="Giải thích về vị trí thông báo">
                Nhập ô hoặc vùng (ví dụ F9 hoặc B7:B10) để lời nhắn hiện ngay cạnh ô đó. Để trống thì gia sư
                hiển thị lời nhắn ở vị trí mặc định trong cửa sổ hướng dẫn.
              </HelpTip>
            }
            hint={anchorBox ? `✓ Hiển thị cạnh ${anchor.trim().toUpperCase()}` : "Để trống để dùng mặc định."}
            error={anchorError}
          >
            {(props) => (
              <input
                {...props}
                type="text"
                className="input node-form__input--a1"
                disabled={readOnly}
                value={anchor}
                onChange={(e) => onChange({ ...node, sheet, anchor: e.target.value.toUpperCase() })}
                placeholder="F9"
              />
            )}
          </Field>
        </AdvancedSection>
      </div>
    </div>
  );
}

function browseFor(control: string, tab: string | undefined): RibbonBrowse {
  const hit = locateRibbonCommand(control, tab);
  if (!hit) return { tabId: viewTabFor(tab) ?? "TabHome", groupId: null, path: [] };
  return { tabId: hit.tab.id, groupId: hit.group.id, path: [...hit.ancestors, hit.node].map((n) => n.key) };
}

const CATEGORY_NOTES: Partial<Record<string, string>> = {
  contextual:
    "Thẻ ngữ cảnh chỉ hiện khi học viên chọn đúng đối tượng (bảng, biểu đồ, ảnh...). Hãy nhắc chọn đối tượng trước.",
  special: "Thẻ này chỉ hiện trong chế độ đặc biệt của Excel (xem trước khi in, loại bỏ nền ảnh).",
  context_menu: "Lệnh trong menu chuột phải: học viên bấm chuột phải vào đúng đối tượng để thấy lệnh.",
  off_ribbon: "Lệnh không có sẵn trên thanh công cụ, chỉ dùng được qua Thanh truy cập nhanh hoặc phím tắt.",
};

const RIBBON_LANG_OPTIONS = [
  { value: "both" as const, label: "Song ngữ" },
  { value: "vi" as const, label: "Tiếng Việt" },
  { value: "en" as const, label: "Tiếng Anh" },
];

function FunctionNodeConfig({
  node,
  errors,
  readOnly,
  pristine,
  uiState,
  onRequestExpand,
  revealSignal,
  onChange,
}: {
  node: FunctionNode;
  errors: FieldErrors;
  readOnly: boolean;
  pristine: boolean;
  uiState?: EditorUiState;
  onRequestExpand?: () => void;
  revealSignal: number;
  onChange: (updated: FunctionNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const controlField = fieldState(
    "control",
    !node.control.trim() ? errors.control : undefined,
    !node.control.trim(),
  );
  const savedRibbon = uiState?.getRibbonDraft(node.id);
  const [localQuery, setLocalQuery] = useState(savedRibbon?.query ?? "");
  const [localLang, setLocalLang] = useState<CatalogLanguage>(savedRibbon?.lang ?? "both");
  const [localBrowse, setLocalBrowse] = useState<RibbonBrowse>(
    () => savedRibbon?.browse ?? browseFor(node.control, node.tab),
  );
  const [localBrowsing, setLocalBrowsing] = useState(false);

  const query = savedRibbon?.query ?? localQuery;
  const lang = savedRibbon?.lang ?? localLang;
  const browse = savedRibbon?.browse ?? localBrowse;
  const browsing = uiState
    ? uiState.blockTool?.kind === "ribbon" && uiState.blockTool.blockId === node.id
    : localBrowsing;

  function setQuery(next: string) {
    setLocalQuery(next);
    uiState?.setRibbonDraft(node.id, { query: next, lang, browse });
  }
  function setLang(next: CatalogLanguage) {
    setLocalLang(next);
    uiState?.setRibbonDraft(node.id, { query, lang: next, browse });
  }
  function setBrowse(next: RibbonBrowse) {
    setLocalBrowse(next);
    uiState?.setRibbonDraft(node.id, { query, lang, browse: next });
  }
  function openBrowser() {
    if (uiState) uiState.setBlockTool({ kind: "ribbon", blockId: node.id });
    else setLocalBrowsing(true);
    onRequestExpand?.();
  }
  function closeBrowser() {
    if (uiState) uiState.setBlockTool(null);
    else setLocalBrowsing(false);
  }

  const searching = query.trim().length > 0;
  const hits = useMemo(
    () => (searching ? searchRibbonCommands(query, "ALL", "ALL", lang) : []),
    [searching, query, lang],
  );
  const selectedPath = useMemo(() => locateRibbonCommand(node.control, node.tab), [node.control, node.tab]);
  const currentTab = browse.tabId ? findRibbonTab(browse.tabId) : undefined;
  const validControl = !node.control.trim() || CONTROL_PATTERN.test(node.control.trim());
  const inGuide = node.inGuide ?? true;
  const inTargets = node.inTargets ?? true;
  const hasAdvancedValues =
    Boolean(node.instruction.trim()) || Boolean(node.observe) || !inGuide || !inTargets;
  const controlInvalidError = !validControl
    ? "Mã chỉ gồm chữ cái, số và gạch dưới, bắt đầu bằng chữ cái."
    : undefined;
  const hasAdvancedError = Boolean(controlInvalidError || (!inGuide && !inTargets));

  const searchPlaceholder =
    lang === "en"
      ? "Tìm bằng tiếng Anh (vd: Bold, Hide Rows, AutoSum)..."
      : lang === "vi"
        ? "Tìm bằng tiếng Việt (vd: In đậm, Ẩn dòng, Tính tổng)..."
        : "Tìm tiếng Việt hoặc tiếng Anh (vd: In đậm, Bold, Ẩn dòng)...";

  function pathText(hit: RibbonSearchHit): string {
    return [hit.tab, hit.group, ...hit.ancestors].map((item) => ribbonLabel(item, lang)).join(" › ");
  }

  function pick(item: RibbonNode) {
    if (readOnly) return;
    onChange({ ...node, control: item.id, tab: item.tab || undefined, label: ribbonLabel(item, lang) });
  }

  function pickHit(hit: RibbonSearchHit) {
    pick(hit.node);
    setBrowse({
      tabId: hit.tab.id,
      groupId: hit.group.id,
      path: [...hit.ancestors, hit.node].map((n) => n.key),
    });
    setQuery("");
  }

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel={node.observe ? "Quan sát nút" : "Chọn chức năng"}
        title={node.label || node.control || "Chưa chọn nút lệnh Excel"}
        meta={
          selectedPath ? (
            <span aria-label="Vị trí trên Ribbon">
              {pathText(selectedPath)} › <strong>{ribbonLabel(selectedPath.node, lang)}</strong>
            </span>
          ) : undefined
        }
      />

      <div className="node-form__body">
        <Field
          label="Tìm chức năng Excel"
          hint={hintWithRequired(
            controlField.needsFill,
            "Gõ tên nút lệnh để tìm nhanh, hoặc bấm Duyệt nút lệnh để chọn theo thẻ.",
          )}
          error={controlField.error}
        >
          {(props) => (
            <div className="node-form__inline">
              <input
                {...props}
                type="search"
                className="input node-form__input--select"
                disabled={readOnly}
                value={query}
                onBlur={controlField.onBlur}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={searchPlaceholder}
              />
              {!readOnly && (
                <button
                  type="button"
                  className="btn btn--small"
                  onClick={() => (browsing ? closeBrowser() : openBrowser())}
                >
                  {browsing ? "Thu gọn danh sách" : "Duyệt nút lệnh"}
                </button>
              )}
            </div>
          )}
        </Field>

        {searching && (
          <div className="ribbon-catalog" role="listbox" aria-label="Kết quả tìm chức năng">
            {hits.length === 0 ? (
              <p className="muted small">
                Không tìm thấy nút lệnh phù hợp. Mở Tùy chọn nâng cao nếu cần nhập mã thủ công.
              </p>
            ) : (
              hits.map((hit) => (
                <button
                  key={hit.node.key}
                  type="button"
                  disabled={readOnly}
                  className="ribbon-catalog__item"
                  onClick={() => pickHit(hit)}
                >
                  <span className="ribbon-catalog__name">
                    <strong>{ribbonLabel(hit.node, lang)}</strong>{" "}
                    {lang === "both" && hit.node.hasVi && hit.node.labelEn !== hit.node.labelVi && (
                      <span className="ribbon-catalog__en">{hit.node.labelEn}</span>
                    )}
                    {hit.node.verified && <span className="ribbon-catalog__verified">Đã kiểm</span>}
                  </span>{" "}
                  <span className="ribbon-catalog__meta">
                    <span>{pathText(hit)}</span>
                  </span>
                </button>
              ))
            )}
          </div>
        )}

        {browsing && !searching && (
          <div className="ribbon-picker">
            <div className="ribbon-picker__bar">
              <SegmentedControl
                label="Ngôn ngữ hiển thị và lọc"
                options={RIBBON_LANG_OPTIONS}
                value={lang}
                size="small"
                onChange={setLang}
              />
              <button type="button" className="btn btn--small btn--ghost" onClick={closeBrowser}>
                Xong
              </button>
            </div>
            {currentTab && CATEGORY_NOTES[currentTab.category] && (
              <p className="ribbon-picker__note">{CATEGORY_NOTES[currentTab.category]}</p>
            )}
            <RibbonColumns
              browse={browse}
              lang={lang}
              selectedControl={node.control}
              selectedTab={node.tab}
              readOnly={readOnly}
              onBrowse={setBrowse}
              onPick={pick}
            />
          </div>
        )}

        <Field label="Tên chức năng hiển thị" hint="Tên tiếng Việt hiển thị cho học viên.">
          {(props) => (
            <input
              {...props}
              type="text"
              className="input node-form__input--select"
              disabled={readOnly}
              value={node.label}
              onChange={(e) => onChange({ ...node, label: e.target.value })}
              placeholder="Ví dụ: Tính tổng tự động"
            />
          )}
        </Field>

        <AdvancedSection
          hasNonDefault={hasAdvancedValues}
          hasError={hasAdvancedError}
          revealSignal={revealSignal}
        >
          <Field label="Lời hướng dẫn thao tác" hint="Câu dẫn khi gia sư khoanh vào nút lệnh này.">
            {(props) => (
              <textarea
                {...props}
                className="input textarea node-form__input--text"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
                placeholder="Ví dụ: Bấm nút Tính tổng tự động trên thẻ Trang đầu."
              />
            )}
          </Field>

          <label className="node-form__check">
            <input
              type="checkbox"
              disabled={readOnly || node.inGuide === false}
              checked={node.observe ?? false}
              onChange={(e) => onChange({ ...node, observe: e.target.checked || undefined })}
            />
            <span>Chỉ cho học viên quan sát nút này, không bấm</span>
          </label>

          <FlowOptions
            guideLabel="Dẫn học viên bấm nút này"
            targetLabel="Khoanh nút này ở gợi ý cấp 3"
            inGuide={inGuide}
            inTargets={inTargets}
            readOnly={readOnly}
            onChange={(flags) => onChange({ ...node, ...flags })}
          />

          <Field
            label="Mã điều khiển Excel (idMso)"
            help={
              <HelpTip label="Giải thích về mã điều khiển Excel">
                Mã kỹ thuật của nút trên Excel (ví dụ AutoSum, Bold, MergeCenter). Hệ thống tự điền khi bạn
                chọn nút từ danh sách ở trên.
              </HelpTip>
            }
            error={controlInvalidError ?? (node.control.trim() ? errors.control : undefined)}
          >
            {(props) => (
              <input
                {...props}
                type="text"
                className="input node-form__input--short"
                disabled={readOnly}
                value={node.control}
                onChange={(e) => onChange({ ...node, control: e.target.value })}
                placeholder="CommaStyle"
              />
            )}
          </Field>

          <Field label="Thẻ chứa nút (Tab)" hint="Tự điền khi chọn nút từ danh sách.">
            {(props) => (
              <input
                {...props}
                type="text"
                className="input node-form__input--short"
                disabled={readOnly}
                value={node.tab ?? ""}
                onChange={(e) => onChange({ ...node, tab: e.target.value })}
                placeholder="TabHome"
              />
            )}
          </Field>
        </AdvancedSection>
      </div>
    </div>
  );
}

function RangeNodeConfig({
  exerciseId,
  stepSheet,
  node,
  errors,
  sheets,
  readOnly,
  pristine,
  uiState,
  onRequestExpand,
  revealSignal,
  onChange,
}: {
  exerciseId?: string;
  stepSheet?: string;
  node: RangeNode;
  errors: FieldErrors;
  sheets: string[];
  readOnly: boolean;
  pristine: boolean;
  uiState?: EditorUiState;
  onRequestExpand?: () => void;
  revealSignal: number;
  onChange: (updated: RangeNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const [localPicking, setLocalPicking] = useState(false);
  const picking = uiState
    ? uiState.blockTool?.kind === "sheet" &&
      uiState.blockTool.blockId === node.id &&
      uiState.blockTool.target === "range"
    : localPicking;

  function openPicker() {
    if (uiState) uiState.setBlockTool({ kind: "sheet", blockId: node.id, target: "range" });
    else setLocalPicking(true);
    onRequestExpand?.();
  }
  function closePicker() {
    if (uiState) uiState.setBlockTool(null);
    else setLocalPicking(false);
  }

  const effectiveSheet = node.sheet.trim() || stepSheet?.trim() || sheets[0] || "";
  const allSheets = [...new Set([...sheets, node.sheet, effectiveSheet].filter(Boolean))];
  const rangeBox = parseRange(node.range);
  const cellCount = rangeBox ? (rangeBox.r2 - rangeBox.r1 + 1) * (rangeBox.c2 - rangeBox.c1 + 1) : 0;
  const rangeError = node.range.trim() && !rangeBox ? "Địa chỉ ô không hợp lệ (ví dụ E7:E10)." : errors.range;
  const rangeField = fieldState("range", rangeError, !node.range.trim());
  const inGuide = node.inGuide ?? node.role === "target";
  const inTargets = node.inTargets ?? true;
  const hasAdvancedValues =
    node.role !== "target" ||
    node.inGuide !== undefined ||
    node.inTargets === false ||
    Boolean(node.label.trim()) ||
    Boolean(node.instruction.trim());

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel="Chọn vùng"
        title={node.range ? `${effectiveSheet ? `${effectiveSheet}!` : ""}${node.range}` : "Chưa chọn vùng ô"}
      />

      <div className="node-form__body">
        <Field label="Trang tính làm việc">
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              disabled={readOnly}
              value={node.sheet || effectiveSheet}
              onChange={(e) => onChange({ ...node, sheet: e.target.value })}
            >
              {allSheets.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          )}
        </Field>

        <Field
          label="Địa chỉ vùng ô (A1)"
          hint={hintWithRequired(
            rangeField.needsFill,
            rangeBox ? `✓ Hợp lệ (${String(cellCount)} ô)` : "Ví dụ: B7:B10 hoặc F9",
          )}
          error={rangeField.error}
        >
          {(props) => (
            <div className="node-form__inline">
              <input
                {...props}
                type="text"
                className="input node-form__input--a1"
                disabled={readOnly}
                value={node.range}
                onBlur={rangeField.onBlur}
                onChange={(e) => onChange({ ...node, range: e.target.value.toUpperCase() })}
                placeholder="B7:B10"
              />
              {exerciseId && !readOnly && (
                <button
                  type="button"
                  className="btn btn--small"
                  onClick={() => (picking ? closePicker() : openPicker())}
                >
                  {picking ? "Đóng bảng" : "Chọn trên bảng"}
                </button>
              )}
            </div>
          )}
        </Field>

        {picking && exerciseId && (
          <SheetPicker
            exerciseId={exerciseId}
            sheet={effectiveSheet}
            range={node.range}
            readOnly={readOnly}
            onPick={(range) => onChange({ ...node, range })}
            onClose={closePicker}
          />
        )}

        <AdvancedSection
          hasNonDefault={hasAdvancedValues}
          hasError={!inGuide && !inTargets}
          revealSignal={revealSignal}
        >
          <Field label="Vai trò của vùng">
            {(props) => (
              <select
                {...props}
                className="input node-form__input--select"
                disabled={readOnly}
                value={node.role}
                onChange={(e) => onChange({ ...node, role: e.target.value as "target" | "source" })}
              >
                <option value="target">Vùng học viên thao tác</option>
                <option value="source">Vùng dữ liệu tham chiếu</option>
              </select>
            )}
          </Field>

          <Field label="Tên gọi gợi nhớ" hint="Ví dụ: Cột Thành tiền, Ô Tổng cộng.">
            {(props) => (
              <input
                {...props}
                type="text"
                className="input node-form__input--select"
                disabled={readOnly}
                value={node.label}
                onChange={(e) => onChange({ ...node, label: e.target.value })}
                placeholder="Ví dụ: Cột Thành tiền"
              />
            )}
          </Field>

          <Field label="Lời nhắc khi chọn vùng" hint="Câu hướng dẫn học viên chọn đúng vùng này.">
            {(props) => (
              <textarea
                {...props}
                className="input textarea node-form__input--text"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
                placeholder="Ví dụ: Bôi đen vùng dữ liệu B7:B10."
              />
            )}
          </Field>

          <FlowOptions
            guideLabel="Dẫn học viên chọn vùng này"
            targetLabel="Khoanh vùng này khi gợi ý và kiểm tra"
            inGuide={inGuide}
            inTargets={inTargets}
            readOnly={readOnly}
            onChange={(flags) => onChange({ ...node, ...flags })}
          />
        </AdvancedSection>
      </div>
    </div>
  );
}

const SHEET_MODE_OPTIONS = [
  { value: "select" as const, label: "Mở trang tính có sẵn" },
  { value: "add" as const, label: "Thêm trang tính mới" },
];

/** Khối Chọn trang tính: trang cần mở (hoặc thêm mới) và lời dẫn. */
function SheetNodeConfig({
  node,
  errors,
  sheets,
  readOnly,
  pristine,
  revealSignal,
  onChange,
}: {
  node: SheetNode;
  errors: FieldErrors;
  sheets: string[];
  readOnly: boolean;
  pristine: boolean;
  revealSignal: number;
  onChange: (updated: SheetNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const sheetField = fieldState("sheet", errors.sheet, !node.sheet.trim());
  const allSheets = [...new Set([...sheets, node.sheet].filter(Boolean))];
  const add = node.add ?? false;
  const defaultText = node.sheet
    ? add
      ? addSheetText(node.sheet)
      : `Bấm vào trang tính ${node.sheet} ở đáy cửa sổ Excel.`
    : "";

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel={add ? "Thêm trang tính" : "Chọn trang tính"}
        title={node.sheet || (add ? "Thêm trang tính mới" : "Mở trang tính có sẵn")}
      />

      <div className="node-form__body">
        <Field label="Việc học viên làm">
          {() => (
            <SegmentedControl
              label="Việc học viên làm với trang tính"
              options={SHEET_MODE_OPTIONS}
              value={add ? "add" : "select"}
              disabled={readOnly}
              onChange={(mode) => onChange({ ...node, add: mode === "add" ? true : undefined })}
            />
          )}
        </Field>

        {add ? (
          <Field
            label="Tên trang tính cần thêm"
            help={
              <HelpTip label="Cách gia sư hướng dẫn thêm trang tính">
                Trên ứng dụng Desktop, gia sư khoanh nút + ở đáy cửa sổ Excel rồi nhắc học viên nhấp đúp để
                đổi tên tab đúng như tên này. Nên thêm điều kiện Có trang tính ở khối Kiểm chứng.
              </HelpTip>
            }
            hint={hintWithRequired(
              sheetField.needsFill,
              "Gia sư sẽ nhắc học viên bấm nút + rồi đổi tên tab đúng như tên này.",
            )}
            error={sheetField.error}
          >
            {(props) => (
              <input
                {...props}
                type="text"
                className="input node-form__input--select"
                disabled={readOnly}
                maxLength={31}
                value={node.sheet}
                onBlur={sheetField.onBlur}
                onChange={(e) => onChange({ ...node, sheet: e.target.value })}
                placeholder="Ví dụ: Bài làm - Bảng Báo Giá"
              />
            )}
          </Field>
        ) : (
          <Field
            label="Trang tính cần mở"
            hint={hintWithRequired(
              sheetField.needsFill,
              "Gia sư khoanh tab trang tính này ở đáy cửa sổ Excel cho tới khi học viên bấm vào.",
            )}
            error={sheetField.error}
          >
            {(props) => (
              <select
                {...props}
                className="input node-form__input--select"
                disabled={readOnly}
                value={node.sheet}
                onBlur={sheetField.onBlur}
                onChange={(e) => onChange({ ...node, sheet: e.target.value })}
              >
                <option value="">(Chọn trang tính)</option>
                {allSheets.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            )}
          </Field>
        )}

        <AdvancedSection hasNonDefault={Boolean(node.instruction.trim())} revealSignal={revealSignal}>
          <Field label="Lời dẫn" hint="Để trống: dùng lời dẫn mặc định.">
            {(props) => (
              <textarea
                {...props}
                className="input textarea node-form__input--text"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
                placeholder={defaultText}
              />
            )}
          </Field>
        </AdvancedSection>
      </div>
    </div>
  );
}

function ConfirmNodeConfig({
  node,
  errors,
  readOnly,
  pristine,
  revealSignal,
  onChange,
}: {
  node: ConfirmNode;
  errors: FieldErrors;
  readOnly: boolean;
  pristine: boolean;
  revealSignal: number;
  onChange: (updated: ConfirmNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const messageField = fieldState("message", errors.message, !node.confirmText.trim());
  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel="Học viên bấm Đã xong"
        title="Bước quan sát, nhận xét"
        summary="Dùng khi không chấm trực tiếp trên trang tính; bước có kết quả trên Excel nên dùng Điểm kiểm tra hoặc Kiểm chứng kết quả."
      />
      <div className="node-form__body">
        <Field
          label="Câu nhắc cạnh nút Đã xong"
          hint={hintWithRequired(messageField.needsFill)}
          error={messageField.error}
        >
          {(props) => (
            <textarea
              {...props}
              className="input textarea node-form__input--text"
              rows={2}
              disabled={readOnly}
              value={node.confirmText}
              onBlur={messageField.onBlur}
              onChange={(e) => onChange({ ...node, confirmText: e.target.value })}
            />
          )}
        </Field>
      </div>
    </div>
  );
}

function QuestionNodeConfig({
  node,
  errors,
  readOnly,
  pristine,
  revealSignal,
  onChange,
}: {
  node: QuestionNode;
  errors: FieldErrors;
  readOnly: boolean;
  pristine: boolean;
  revealSignal: number;
  onChange: (updated: QuestionNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const promptField = fieldState("message", errors.message, !node.prompt.trim());
  const answerField = fieldState("answer", errors.answer, !node.answer.trim());
  const correctField = fieldState("passMessage", errors.passMessage, !node.correctMessage.trim());
  const wrongField = fieldState("failMessage", errors.failMessage, !node.wrongMessage.trim());

  return (
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader kindLabel="Câu hỏi trả lời trên Desktop" title={node.prompt || "Chưa nhập câu hỏi"} />
      <div className="node-form__body">
        <Field label="Câu hỏi" hint={hintWithRequired(promptField.needsFill)} error={promptField.error}>
          {(props) => (
            <textarea
              {...props}
              className="input textarea node-form__input--text"
              rows={2}
              disabled={readOnly}
              value={node.prompt}
              onBlur={promptField.onBlur}
              onChange={(e) => onChange({ ...node, prompt: e.target.value })}
            />
          )}
        </Field>

        <Field
          label="Câu trả lời đúng"
          error={answerField.error}
          hint={hintWithRequired(
            answerField.needsFill,
            "Không phân biệt hoa thường, bỏ khoảng trắng hai đầu (tối đa 120 ký tự).",
          )}
        >
          {(props) => (
            <input
              {...props}
              type="text"
              className="input node-form__input--select"
              maxLength={120}
              disabled={readOnly}
              value={node.answer}
              onBlur={answerField.onBlur}
              onChange={(e) => onChange({ ...node, answer: e.target.value })}
            />
          )}
        </Field>

        <Field
          label="Lời khen khi đúng"
          error={correctField.error}
          hint={hintWithRequired(correctField.needsFill, "Giải thích ngắn vì sao đúng.")}
        >
          {(props) => (
            <textarea
              {...props}
              className="input textarea node-form__input--text"
              rows={2}
              disabled={readOnly}
              value={node.correctMessage}
              onBlur={correctField.onBlur}
              onChange={(e) => onChange({ ...node, correctMessage: e.target.value })}
            />
          )}
        </Field>

        <Field
          label="Lời giải thích khi sai"
          error={wrongField.error}
          hint={hintWithRequired(wrongField.needsFill, "Gợi ý để học viên thử lại.")}
        >
          {(props) => (
            <textarea
              {...props}
              className="input textarea node-form__input--text"
              rows={2}
              disabled={readOnly}
              value={node.wrongMessage}
              onBlur={wrongField.onBlur}
              onChange={(e) => onChange({ ...node, wrongMessage: e.target.value })}
            />
          )}
        </Field>
      </div>
    </div>
  );
}
