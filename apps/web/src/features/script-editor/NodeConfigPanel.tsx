import { useMemo, useState } from "react";

import type { Step } from "@/api/types";
import { Field } from "@/components/Field";
import { parseRange } from "@/lib/a1";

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
import { CheckpointNodeConfig } from "./CheckpointNodeConfig";
import { DialogNodeConfig } from "./DialogNodeConfig";
import type { OperationInput } from "./authoring";
import { LinesNodeConfig } from "./LinesNodeConfig";
import { OperationNodeConfig } from "./OperationNodeConfig";
import { FillNodeConfig, FormulaNodeConfig } from "./FormulaNodeConfig";
import { addSheetText } from "./hints";
import { SheetPicker } from "./SheetPicker";
import type { NodeField } from "./saveReadiness";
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

/** Ô thiếu / sai của khối (tô đỏ, chặn lưu hoặc sẽ không được ghi vào kịch bản). */
type FieldErrors = Partial<Record<NodeField, string>>;

const CONTROL_PATTERN = /^[A-Za-z][A-Za-z0-9_]{1,63}$/;

export function NodeConfigPanel({
  exerciseId,
  stepIndex,
  node,
  fieldErrors = {},
  step,
  nodes,
  sheets,
  readOnly,
  onChange,
  sequence,
  onInsertAfter,
}: {
  exerciseId?: string;
  /** Mọi thao tác cấu trúc của bài và vị trí của khối (để xem trước thao tác cấu trúc). */
  sequence?: (blockId: string) => { operations: OperationInput[]; index: number };
  /** Chèn khối mới ngay sau khối đang mở (Red Flag đề xuất từ thao tác cấu trúc). */
  onInsertAfter?: (node: StepContentNode) => void;
  stepIndex: number;
  node: StepContentNode | undefined;
  fieldErrors?: FieldErrors;
  step?: Step;
  /** Mọi khối của bước theo thứ tự luồng. */
  nodes?: StepContentNode[];
  sheets: string[];
  readOnly: boolean;
  onChange: (updated: StepContentNode) => void;
}) {
  if (!node) {
    return (
      <div
        className="node-config-panel node-config-panel--empty"
        role="region"
        aria-label={`Cấu hình node bước ${String(stepIndex + 1)}`}
      >
        <p className="muted small">
          Chọn một khối trên <strong>Sơ đồ nội dung</strong> (hoặc bấm <strong>+ Thêm</strong> để tạo khối
          mới) để mở giao diện cấu hình chi tiết ở đây.
        </p>
      </div>
    );
  }

  return (
    <div
      className="node-config-panel"
      role="region"
      aria-label={`Cấu hình node bước ${String(stepIndex + 1)}`}
    >
      {node.kind === "notice" && (
        <NoticeNodeConfig
          node={node}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          onChange={onChange}
        />
      )}
      {node.kind === "sheet" && (
        <SheetNodeConfig
          node={node}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          onChange={onChange}
        />
      )}
      {node.kind === "function" && (
        <FunctionNodeConfig node={node} errors={fieldErrors} readOnly={readOnly} onChange={onChange} />
      )}
      {node.kind === "confirm" && (
        <ConfirmNodeConfig node={node} errors={fieldErrors} readOnly={readOnly} onChange={onChange} />
      )}
      {node.kind === "question" && (
        <QuestionNodeConfig node={node} errors={fieldErrors} readOnly={readOnly} onChange={onChange} />
      )}
      {(node.kind === "checkpoint" || node.kind === "verify") && (
        <CheckpointNodeConfig
          node={node}
          errors={fieldErrors}
          step={step}
          nodes={nodes}
          exerciseId={exerciseId}
          sheets={sheets}
          readOnly={readOnly}
          onChange={onChange}
        />
      )}
      {node.kind === "lines" && (
        <LinesNodeConfig node={node} errors={fieldErrors} readOnly={readOnly} onChange={onChange} />
      )}
      {node.kind === "operation" && (
        <OperationNodeConfig
          node={node}
          nodes={nodes ?? []}
          errors={fieldErrors}
          readOnly={readOnly}
          exerciseId={exerciseId}
          sequence={sequence}
          onChange={onChange}
          onInsertAfter={onInsertAfter}
        />
      )}
      {node.kind === "formula" && (
        <FormulaNodeConfig
          node={node}
          nodes={nodes ?? []}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          exerciseId={exerciseId}
          onChange={onChange}
          onInsertAfter={onInsertAfter}
        />
      )}
      {node.kind === "fill" && (
        <FillNodeConfig
          node={node}
          nodes={nodes ?? []}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
          exerciseId={exerciseId}
          onChange={onChange}
          onInsertAfter={onInsertAfter}
        />
      )}
      {node.kind === "dialog" && (
        <DialogNodeConfig node={node} errors={fieldErrors} readOnly={readOnly} onChange={onChange} />
      )}
      {node.kind === "locked" && <LockedNodeView node={node} />}
      {node.kind === "range" && (
        <RangeNodeConfig
          exerciseId={exerciseId}
          node={node}
          errors={fieldErrors}
          sheets={sheets}
          readOnly={readOnly}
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
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">{summary.tag}</span>
          <p className="muted small">
            Khối này giữ nguyên từ kịch bản (chỉ đọc). Biểu mẫu để sửa loại khối này sẽ có ở giai đoạn sau của
            trình soạn; hiện có thể xóa khối hoặc đổi vị trí.
          </p>
        </div>
      </header>
      <pre className="node-config__locked" aria-label="Nội dung khối chỉ đọc">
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
  onChange,
}: {
  node: NoticeNode;
  errors: FieldErrors;
  sheets: string[];
  readOnly: boolean;
  onChange: (updated: NoticeNode) => void;
}) {
  const anchor = node.anchor ?? "";
  const anchorBox = parseRange(anchor.trim());
  const sheet = node.sheet ?? sheets[0] ?? "";
  const allSheets = [...new Set([...sheets, sheet].filter(Boolean))];
  const position = anchor.trim() ? `${sheet ? `${sheet}!` : ""}${anchor.trim()}` : null;

  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge node-config__badge--notice">1 · Hiển thị thông báo thường</span>
          <h3>{node.title || "Thông báo hiển thị cho học viên"}</h3>
        </div>
      </header>

      <div className="node-config__grid">
        <div className="node-config__col">
          <Field label="Tiêu đề khối thông báo" hint="Tên ngắn hiển thị trên thẻ sơ đồ.">
            {(props) => (
              <input
                {...props}
                type="text"
                className="input"
                disabled={readOnly}
                value={node.title}
                onChange={(e) => onChange({ ...node, title: e.target.value })}
                placeholder="Ví dụ: Yêu cầu bước hoặc Lưu ý định dạng"
              />
            )}
          </Field>

          <Field label="Mục đích hiển thị trong bước">
            {(props) => (
              <select
                {...props}
                className="input"
                disabled={readOnly}
                value={node.role}
                onChange={(e) => onChange({ ...node, role: e.target.value as "task" | "note" })}
              >
                <option value="task">Thông báo yêu cầu chính của bước (đồng bộ Thẻ yêu cầu)</option>
                <option value="note">Thông báo thường / Ghi chú hướng dẫn</option>
              </select>
            )}
          </Field>

          <Field
            label="Nội dung thông báo"
            hint="Nội dung gia sư sẽ hiển thị cho học viên (tránh làm lộ đáp án nếu là yêu cầu chính)."
            error={errors.message}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={4}
                disabled={readOnly}
                value={node.message}
                onChange={(e) => onChange({ ...node, message: e.target.value })}
                placeholder="Nhập nội dung thông báo hiển thị cho học viên..."
              />
            )}
          </Field>
        </div>

        <div className="node-config__col">
          <div className="node-config__search-row">
            <Field label="Trang tính của vị trí">
              {(props) => (
                <select
                  {...props}
                  className="input"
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
              hint={
                anchorBox
                  ? `✓ Thông báo hiện cạnh ${anchor.trim().toUpperCase()}`
                  : `Ô hoặc vùng trên trang tính của bước, ví dụ F9 hoặc B7:B10. Để trống: ${node.role === "task" ? "gia sư đứng cạnh cửa sổ gia sư" : "chỉ hiện trong cửa sổ gia sư"}.`
              }
              error={
                anchor.trim() && !anchorBox ? "Địa chỉ ô không hợp lệ (ví dụ F9 hoặc B7:B10)." : errors.anchor
              }
            >
              {(props) => (
                <input
                  {...props}
                  type="text"
                  className="input"
                  disabled={readOnly}
                  value={anchor}
                  onChange={(e) => onChange({ ...node, sheet, anchor: e.target.value.toUpperCase() })}
                  placeholder="Ví dụ: F9"
                />
              )}
            </Field>
          </div>

          <div className="node-config__preview">
            <span className="node-config__preview-label">Xem trước hiển thị gia sư</span>
            <div className="node-config__preview-bubble">
              <strong>{node.title || "Thông báo"}</strong>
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
        </div>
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
    "Thẻ ngữ cảnh chỉ hiện khi học viên chọn đúng đối tượng (bảng, biểu đồ, ảnh...). Hãy nhắc bước chọn đối tượng trong lời hướng dẫn.",
  special: "Thẻ này chỉ hiện trong chế độ đặc biệt của Excel (xem trước khi in, loại bỏ nền ảnh).",
  context_menu: "Lệnh trong menu chuột phải: học viên bấm chuột phải vào đúng đối tượng để thấy lệnh.",
  off_ribbon:
    "Lệnh không có sẵn trên Ribbon, chỉ dùng được khi thêm vào Thanh truy cập nhanh hoặc qua phím tắt.",
};

function FunctionNodeConfig({
  node,
  errors,
  readOnly,
  onChange,
}: {
  node: FunctionNode;
  errors: FieldErrors;
  readOnly: boolean;
  onChange: (updated: FunctionNode) => void;
}) {
  const [query, setQuery] = useState("");
  const [lang, setLang] = useState<CatalogLanguage>("both");
  const [browse, setBrowse] = useState<RibbonBrowse>(() => browseFor(node.control, node.tab));
  const searching = query.trim().length > 0;
  const hits = useMemo(
    () => (searching ? searchRibbonCommands(query, "ALL", "ALL", lang) : []),
    [searching, query, lang],
  );
  const selectedPath = useMemo(() => locateRibbonCommand(node.control, node.tab), [node.control, node.tab]);
  const currentTab = browse.tabId ? findRibbonTab(browse.tabId) : undefined;
  const validControl = !node.control.trim() || CONTROL_PATTERN.test(node.control.trim());

  const searchPlaceholder =
    lang === "en"
      ? "Search in English or idMso (e.g. Bold, Hide Rows, AutoSum)..."
      : lang === "vi"
        ? "Tìm bằng tiếng Việt hoặc mã (vd: In đậm, Ẩn dòng, Tính tổng)..."
        : "Tìm tiếng Việt, tiếng Anh hoặc mã (vd: Ẩn dòng, Hide Rows, Bold)...";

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
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge node-config__badge--function">Chọn chức năng</span>
          <h3>{node.label || node.control || "Cấu hình nút lệnh / chức năng Excel"}</h3>
          {selectedPath && (
            <p className="muted small node-config__path" aria-label="Vị trí trên Ribbon">
              {pathText(selectedPath)} › <strong>{ribbonLabel(selectedPath.node, lang)}</strong>
            </p>
          )}
        </div>
        <div className="node-config__lang-switch" role="group" aria-label="Ngôn ngữ hiển thị và lọc">
          <button
            type="button"
            className="node-config__lang-btn"
            aria-pressed={lang === "both"}
            onClick={() => setLang("both")}
          >
            Song ngữ (VI / EN)
          </button>
          <button
            type="button"
            className="node-config__lang-btn"
            aria-pressed={lang === "vi"}
            onClick={() => setLang("vi")}
          >
            Tiếng Việt
          </button>
          <button
            type="button"
            className="node-config__lang-btn"
            aria-pressed={lang === "en"}
            onClick={() => setLang("en")}
          >
            Tiếng Anh
          </button>
        </div>
      </header>
      <FlowOptions
        guideLabel="Dẫn học viên bấm nút này (một thao tác trong luồng)"
        targetLabel="Ghi vào thành phần giao diện của bước (khoanh ở gợi ý cấp 3)"
        inGuide={node.inGuide ?? true}
        inTargets={node.inTargets ?? true}
        readOnly={readOnly}
        onChange={(flags) => onChange({ ...node, ...flags })}
      />
      <label className="node-config__observe">
        <input
          type="checkbox"
          disabled={readOnly || node.inGuide === false}
          checked={node.observe ?? false}
          onChange={(e) => onChange({ ...node, observe: e.target.checked || undefined })}
        />{" "}
        Chỉ cho học viên quan sát nút này, không bấm (thao tác “quan sát” trong luồng)
      </label>

      <div className="node-config__browser">
        <Field
          label="Tìm chức năng Excel"
          hint="Gõ để tìm trên mọi thẻ, kể cả chức năng con; xóa ô tìm để quay lại duyệt theo cột."
        >
          {(props) => (
            <input
              {...props}
              type="search"
              className="input"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={searchPlaceholder}
            />
          )}
        </Field>

        {searching ? (
          <div className="node-config__catalog" role="listbox" aria-label="Kết quả tìm chức năng">
            {hits.length === 0 ? (
              <p className="muted small">Không tìm thấy chức năng phù hợp. Bạn có thể nhập mã ở bên dưới.</p>
            ) : (
              hits.map((hit) => (
                <button
                  key={hit.node.key}
                  type="button"
                  disabled={readOnly}
                  className="node-config__catalog-item"
                  onClick={() => pickHit(hit)}
                >
                  <span className="node-config__catalog-name">
                    <strong>{ribbonLabel(hit.node, lang)}</strong>
                    {lang === "both" && hit.node.hasVi && hit.node.labelEn !== hit.node.labelVi && (
                      <span className="node-config__catalog-en">{hit.node.labelEn}</span>
                    )}
                    {hit.node.verified && <span className="node-config__verified">Đã kiểm</span>}
                  </span>
                  <span className="node-config__catalog-meta">
                    <code>{hit.node.id}</code>
                    <span>{pathText(hit)}</span>
                  </span>
                </button>
              ))
            )}
          </div>
        ) : (
          <>
            {currentTab && CATEGORY_NOTES[currentTab.category] && (
              <p className="muted small node-config__tab-note">{CATEGORY_NOTES[currentTab.category]}</p>
            )}
            <RibbonColumns
              browse={browse}
              lang={lang}
              selectedControl={node.control}
              selectedTab={node.tab}
              onBrowse={setBrowse}
              onPick={pick}
            />
          </>
        )}
      </div>

      <div className="node-config__grid">
        <div className="node-config__col">
          <Field label="Tên chức năng hiển thị" hint="Tên tiếng Việt hiện trên node và cho học viên.">
            {(props) => (
              <input
                {...props}
                type="text"
                className="input"
                disabled={readOnly}
                value={node.label}
                onChange={(e) => onChange({ ...node, label: e.target.value })}
                placeholder="Ví dụ: Tính tổng tự động"
              />
            )}
          </Field>

          <Field
            label="Mã điều khiển Excel (idMso)"
            hint="Mã định danh nút Ribbon (ví dụ AutoSum, CommaStyle, Bold)."
            error={
              !validControl ? "Mã chỉ gồm chữ cái, số và gạch dưới, bắt đầu bằng chữ cái." : errors.control
            }
          >
            {(props) => (
              <input
                {...props}
                type="text"
                className="input"
                disabled={readOnly}
                value={node.control}
                onChange={(e) => onChange({ ...node, control: e.target.value })}
                placeholder="Ví dụ: CommaStyle"
              />
            )}
          </Field>
        </div>

        <div className="node-config__col">
          <Field label="Thẻ Ribbon (Tab)" hint="Tự điền khi chọn ở trên. Ví dụ: TabHome, TabInsert, TabData.">
            {(props) => (
              <input
                {...props}
                type="text"
                className="input"
                disabled={readOnly}
                value={node.tab ?? ""}
                onChange={(e) => onChange({ ...node, tab: e.target.value })}
                placeholder="TabHome"
              />
            )}
          </Field>

          <Field label="Lời hướng dẫn thao tác" hint="Câu dẫn khi gia sư khoanh vào chức năng này.">
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
                placeholder="Ví dụ: Bấm nút Tính tổng tự động trên thẻ Trang đầu."
              />
            )}
          </Field>
        </div>
      </div>
    </div>
  );
}

function RangeNodeConfig({
  exerciseId,
  node,
  errors,
  sheets,
  readOnly,
  onChange,
}: {
  exerciseId?: string;
  node: RangeNode;
  errors: FieldErrors;
  sheets: string[];
  readOnly: boolean;
  onChange: (updated: RangeNode) => void;
}) {
  const [previewRequested, setPreviewRequested] = useState(false);

  const allSheets = [...new Set([...sheets, node.sheet].filter(Boolean))];
  const rangeBox = parseRange(node.range);
  const cellCount = rangeBox ? (rangeBox.r2 - rangeBox.r1 + 1) * (rangeBox.c2 - rangeBox.c1 + 1) : 0;

  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge node-config__badge--range">3 · Chọn vùng</span>
          <h3>{node.range ? `${node.sheet}!${node.range}` : "Cấu hình trang tính và vùng ô"}</h3>
        </div>
      </header>

      <div className="node-config__grid">
        <div className="node-config__col">
          <div className="node-config__search-row">
            <Field label="Trang tính làm việc">
              {(props) => (
                <select
                  {...props}
                  className="input"
                  disabled={readOnly}
                  value={node.sheet}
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

            <Field label="Vai trò của vùng">
              {(props) => (
                <select
                  {...props}
                  className="input"
                  disabled={readOnly}
                  value={node.role}
                  onChange={(e) => onChange({ ...node, role: e.target.value as "target" | "source" })}
                >
                  <option value="target">Vùng thao tác của học viên (target)</option>
                  <option value="source">Vùng dữ liệu tham chiếu (source)</option>
                </select>
              )}
            </Field>
          </div>
          <FlowOptions
            guideLabel="Dẫn học viên chọn vùng này (một thao tác trong luồng)"
            targetLabel="Ghi vào các vùng của bước (khoanh ở gợi ý, kiểm vùng làm bài)"
            inGuide={node.inGuide ?? node.role === "target"}
            inTargets={node.inTargets ?? true}
            readOnly={readOnly}
            onChange={(flags) => onChange({ ...node, ...flags })}
          />

          <Field
            label="Địa chỉ vùng ô (A1)"
            hint={rangeBox ? `✓ Hợp lệ: ${String(cellCount)} ô` : "Ví dụ: B7:B10 hoặc F9"}
            error={node.range.trim() && !rangeBox ? "Địa chỉ ô không hợp lệ (ví dụ E7:E10)." : errors.range}
          >
            {(props) => (
              <input
                {...props}
                type="text"
                className="input"
                disabled={readOnly}
                value={node.range}
                onChange={(e) => onChange({ ...node, range: e.target.value.toUpperCase() })}
                placeholder="B7:B10"
              />
            )}
          </Field>

          <Field label="Tên gọi gợi nhớ (tùy chọn)" hint="Ví dụ: Cột Thành tiền, Ô Tổng cộng.">
            {(props) => (
              <input
                {...props}
                type="text"
                className="input"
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
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
                placeholder="Ví dụ: Bôi đen vùng dữ liệu B7:B10."
              />
            )}
          </Field>
        </div>

        <div className="node-config__col">
          <div className="node-config__preview">
            <div className="node-config__preview-top">
              <span className="node-config__preview-label">Chọn nhanh từ trang tính đề bài</span>
              {exerciseId && !previewRequested && (
                <button
                  type="button"
                  className="btn"
                  disabled={readOnly}
                  onClick={() => setPreviewRequested(true)}
                >
                  Tải bảng để chọn ô
                </button>
              )}
            </div>

            {!previewRequested && (
              <p className="muted small">
                Bấm <strong>Tải bảng để chọn ô</strong> để xem trang tính{" "}
                <strong>{node.sheet || "đề bài"}</strong> của file đề hoặc file đáp án và kéo chọn vùng.
              </p>
            )}

            {previewRequested && exerciseId && (
              <SheetPicker
                exerciseId={exerciseId}
                sheet={node.sheet}
                range={node.range}
                readOnly={readOnly}
                onPick={(range) => onChange({ ...node, range })}
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Khối Chọn trang tính: trang cần mở và lời dẫn (gia sư khoanh tab trang tính trên Excel). */
function SheetNodeConfig({
  node,
  errors,
  sheets,
  readOnly,
  onChange,
}: {
  node: SheetNode;
  errors: FieldErrors;
  sheets: string[];
  readOnly: boolean;
  onChange: (updated: SheetNode) => void;
}) {
  const allSheets = [...new Set([...sheets, node.sheet].filter(Boolean))];
  const add = node.add ?? false;
  const defaultText = node.sheet
    ? add
      ? addSheetText(node.sheet)
      : `Bấm vào trang tính ${node.sheet} ở đáy cửa sổ Excel.`
    : "";
  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge node-config__badge--sheet">
            {add ? "Thêm trang tính" : "Chọn trang tính"}
          </span>
          <h3>{add ? "Thêm trang tính mới và đặt đúng tên" : "Mở đúng trang tính trước khi thao tác"}</h3>
        </div>
      </header>
      <fieldset className="node-config__modes" disabled={readOnly}>
        <legend className="sr-only">Việc học viên làm với trang tính</legend>
        <label>
          <input
            type="radio"
            name={`sheet-mode-${node.id}`}
            checked={!add}
            onChange={() => onChange({ ...node, add: undefined })}
          />{" "}
          Mở trang tính có sẵn
        </label>
        <label>
          <input
            type="radio"
            name={`sheet-mode-${node.id}`}
            checked={add}
            onChange={() => onChange({ ...node, add: true })}
          />{" "}
          Thêm trang tính mới (bấm + rồi đổi tên tab)
        </label>
      </fieldset>
      <div className="node-config__grid">
        <div className="node-config__col">
          {add ? (
            <Field
              label="Tên trang tính cần thêm"
              hint="Trên Desktop, gia sư khoanh nút + ở đáy cửa sổ Excel; có trang mới thì khoanh tab đó, nhắc nhấp đúp rồi gõ đúng tên này. Thêm điều kiện Trang tính tồn tại cho trang này ở khối Kiểm chứng."
              error={errors.sheet}
            >
              {(props) => (
                <input
                  {...props}
                  className="input"
                  disabled={readOnly}
                  maxLength={31}
                  value={node.sheet}
                  onChange={(e) => onChange({ ...node, sheet: e.target.value })}
                  placeholder="Ví dụ: Bài làm - Bảng Báo Giá"
                />
              )}
            </Field>
          ) : (
            <Field
              label="Trang tính cần mở"
              hint="Trên Desktop, gia sư khoanh tab trang tính này ở đáy cửa sổ Excel cho tới khi học viên bấm vào."
              error={errors.sheet}
            >
              {(props) => (
                <select
                  {...props}
                  className="input"
                  disabled={readOnly}
                  value={node.sheet}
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
        </div>
        <div className="node-config__col">
          <Field
            label="Lời dẫn"
            hint={`Để trống: “${add ? "Bấm nút + cạnh các tab …" : "Bấm vào trang tính … ở đáy cửa sổ Excel."}”`}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(e) => onChange({ ...node, instruction: e.target.value })}
                placeholder={defaultText}
              />
            )}
          </Field>
        </div>
      </div>
    </div>
  );
}

/** Khối có vào luồng dẫn (guide) và có ghi vào vùng/thành phần của bước (targets) hay không. */
function FlowOptions({
  guideLabel,
  targetLabel,
  inGuide,
  inTargets,
  readOnly,
  onChange,
}: {
  guideLabel: string;
  targetLabel: string;
  inGuide: boolean;
  inTargets: boolean;
  readOnly: boolean;
  onChange: (flags: { inGuide: boolean; inTargets: boolean }) => void;
}) {
  return (
    <fieldset className="node-config__flow" disabled={readOnly}>
      <legend className="small muted">Khối này dùng để</legend>
      <label>
        <input
          type="checkbox"
          checked={inGuide}
          onChange={(e) => onChange({ inGuide: e.target.checked, inTargets })}
        />{" "}
        {guideLabel}
      </label>
      <label>
        <input
          type="checkbox"
          checked={inTargets}
          onChange={(e) => onChange({ inGuide, inTargets: e.target.checked })}
        />{" "}
        {targetLabel}
      </label>
      {!inGuide && !inTargets && (
        <p className="small save-status--error">
          Khối không vào luồng cũng không vào vùng của bước: sẽ bị bỏ qua.
        </p>
      )}
    </fieldset>
  );
}

function ConfirmNodeConfig({
  node,
  errors,
  readOnly,
  onChange,
}: {
  node: ConfirmNode;
  errors: FieldErrors;
  readOnly: boolean;
  onChange: (updated: ConfirmNode) => void;
}) {
  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Học viên bấm Đã xong</span>
          <h3>Bước quan sát, nhận xét</h3>
          <p className="muted small">
            Gia sư không chấm được trên file: học viên tự bấm Đã xong. Bước có kết quả trên Excel nên dùng Red
            Flag hoặc Kiểm chứng.
          </p>
        </div>
      </header>
      <Field label="Câu nhắc cạnh nút Đã xong" error={errors.message}>
        {(props) => (
          <textarea
            {...props}
            className="input textarea"
            rows={2}
            disabled={readOnly}
            value={node.confirmText}
            onChange={(e) => onChange({ ...node, confirmText: e.target.value })}
          />
        )}
      </Field>
    </div>
  );
}

function QuestionNodeConfig({
  node,
  errors,
  readOnly,
  onChange,
}: {
  node: QuestionNode;
  errors: FieldErrors;
  readOnly: boolean;
  onChange: (updated: QuestionNode) => void;
}) {
  const text = (
    label: string,
    key: "prompt" | "correctMessage" | "wrongMessage",
    error: string | undefined,
    hint?: string,
  ) => (
    <Field label={label} error={error} hint={hint}>
      {(props) => (
        <textarea
          {...props}
          className="input textarea"
          rows={2}
          disabled={readOnly}
          value={node[key]}
          onChange={(e) => onChange({ ...node, [key]: e.target.value })}
        />
      )}
    </Field>
  );
  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Câu hỏi trả lời trên Desktop</span>
          <h3>{node.prompt || "Câu hỏi cho học viên"}</h3>
        </div>
      </header>
      {text("Câu hỏi", "prompt", errors.message)}
      <Field
        label="Câu trả lời đúng"
        error={errors.answer}
        hint="So không phân biệt hoa thường, bỏ khoảng trắng hai đầu. Tối đa 120 ký tự."
      >
        {(props) => (
          <input
            {...props}
            className="input"
            maxLength={120}
            disabled={readOnly}
            value={node.answer}
            onChange={(e) => onChange({ ...node, answer: e.target.value })}
          />
        )}
      </Field>
      {text("Lời khen khi đúng", "correctMessage", errors.passMessage, "Giải thích ngắn vì sao đúng.")}
      {text("Lời giải thích khi sai", "wrongMessage", errors.failMessage, "Gợi ý để học viên thử lại.")}
    </div>
  );
}
