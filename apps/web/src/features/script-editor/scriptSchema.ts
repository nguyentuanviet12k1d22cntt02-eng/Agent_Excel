/**
 * Kiểm kịch bản theo lược đồ v1 ngay trên trình duyệt (cùng file schemas/tutor-script/v1 với Backend và
 * Desktop), đổi lỗi của Ajv thành câu tiếng Việt kèm vị trí dễ đọc (luoc-do-kich-ban.md, mục "Điểm chưa
 * chắc chắn" 2). Backend vẫn kiểm lại khi lưu: Web kiểm trước để giảng viên sửa ngay khi gõ.
 */
import type { ErrorObject } from "ajv";
import Ajv2020 from "ajv/dist/2020";
import addFormats from "ajv-formats";

import schema from "@schemas/tutor-script/v1/tutor-script.schema.json";
import type { Script, Step } from "@/api/types";
import { parseRange } from "@/lib/a1";

import { findDialog, findDialogControl, findDialogTab } from "./dialogCatalog";
import { describePath } from "./scriptPaths";

export interface ScriptIssue {
  path: string; // JSON pointer, ví dụ "/steps/0/hints/3/actions/1"
  where: string; // "Bước 1 “Nhập số lượng” › Gợi ý cấp 4 › Thao tác 2"
  message: string;
}

const ajv = new Ajv2020({ allErrors: true, strict: false });
addFormats(ajv);
const validate = ajv.compile(schema);

type Defs = Record<string, { description?: string } | undefined>;
const DEFS = schema.$defs as Defs;

/** Mã lỗi của từng loại điều kiện, lấy từ câu "Mã lỗi: …" trong mô tả của lược đồ (danh sách đóng). */
export function codesForCheckType(type: string): string[] {
  const match = /Mã lỗi: ([^.]+)\./.exec(DEFS[`check_${type}`]?.description ?? "");
  return match?.[1] ? match[1].split(",").map((code) => code.trim()) : [];
}

/** Mã lỗi các điều kiện của bước có thể trả về (để chọn mã cho phản hồi, mã phản hồi ngay). */
export function stepCodes(step: Step): string[] {
  return [...new Set(step.checks.flatMap((c) => codesForCheckType(c.type)))];
}

const PATTERN_MESSAGES: Record<string, string> = {
  range: "Địa chỉ vùng không hợp lệ (ví dụ F10:F14 hoặc H10, không ghi tên sheet, không ghép nhiều vùng).",
  print_area: "Địa chỉ vùng in không hợp lệ (ví dụ A1:H20 hoặc cả cột B:I).",
  title_rows: "Dòng lặp lại viết dạng 11 hoặc 10:11.",
  title_cols: "Cột lặp lại viết dạng A hoặc A:B.",
  data_range: "Địa chỉ vùng không hợp lệ (ví dụ A1:H20).",
  id: "Mã chỉ gồm chữ thường không dấu, số, gạch dưới và bắt đầu bằng chữ (ví dụ nhap_so_luong).",
  code: "Mã lỗi chỉ gồm chữ thường không dấu, số, gạch dưới.",
  color: "Màu viết dạng #RRGGBB, ví dụ #FFFF00.",
  rows: "Dải dòng viết dạng 5:7.",
  cols: "Dải cột viết dạng C:D.",
  control: "Mã nút Ribbon không hợp lệ (ví dụ CommaStyle).",
  tab: "Mã thẻ Ribbon không hợp lệ (ví dụ TabHome).",
  r1c1: "Công thức mẫu phải bắt đầu bằng dấu =.",
};

function lastNamedSegment(path: string): string {
  const parts = path.split("/").filter((p) => p && !/^\d+$/.test(p));
  return parts.at(-1) ?? "";
}

function limit(error: ErrorObject): number {
  return (error.params as { limit?: number }).limit ?? 0;
}

function messageFor(error: ErrorObject): string {
  const params = error.params as Record<string, unknown>;
  switch (error.keyword) {
    case "required":
      return `Thiếu mục bắt buộc “${String(params.missingProperty)}”.`;
    case "minLength":
      return limit(error) <= 1 ? "Không được để trống." : `Cần ít nhất ${limit(error)} ký tự.`;
    case "maxLength":
      return `Dài quá: tối đa ${limit(error)} ký tự.`;
    case "pattern": {
      const key = lastNamedSegment(error.instancePath);
      const parent = error.instancePath.split("/").at(-2) ?? "";
      if (key === "step_ids" || key === "reference_ids") return PATTERN_MESSAGES.id ?? "";
      if (key === "immediate_codes") return PATTERN_MESSAGES.code ?? "";
      if (key === "functions") return "Tên hàm viết hoa, không dấu, ví dụ SUM.";
      return PATTERN_MESSAGES[key] ?? PATTERN_MESSAGES[parent] ?? "Sai định dạng.";
    }
    case "minimum":
      return `Phải từ ${limit(error)} trở lên.`;
    case "exclusiveMinimum":
      return `Phải lớn hơn ${limit(error)}.`;
    case "maximum":
      return `Tối đa ${limit(error)}.`;
    case "minItems":
      return limit(error) <= 1 ? "Cần ít nhất một mục." : `Cần ít nhất ${limit(error)} mục.`;
    case "maxItems":
      return `Tối đa ${limit(error)} mục.`;
    case "uniqueItems":
      return "Có mục bị trùng.";
    case "enum":
    case "const":
      return "Giá trị không nằm trong danh sách cho phép.";
    case "type":
      return "Sai kiểu dữ liệu.";
    case "additionalProperties":
      return `Có mục không thuộc lược đồ: “${String(params.additionalProperty)}”.`;
    case "unevaluatedProperties":
      return `Có mục không thuộc lược đồ: “${String(params.unevaluatedProperty)}”.`;
    case "minProperties":
      return "Cần ghi thêm ít nhất một thuộc tính để kiểm.";
    case "format":
      return "Sai định dạng ngày giờ.";
    default:
      return "Không khớp lược đồ kịch bản.";
  }
}

const CHECK_PATH = /^(\/steps\/\d+\/checks\/\d+|\/global_checks\/\d+)/;
const COMBINATORS = new Set(["oneOf", "anyOf", "allOf", "if"]);
const GLOBAL_CHECK_TYPES = new Set(
  schema.$defs.global_check.oneOf.map(({ $ref }) => $ref.slice("#/$defs/check_".length)),
);

function nodeAt(script: unknown, pointer: string): unknown {
  let node: unknown = script;
  for (const part of pointer.split("/").filter(Boolean)) {
    node = typeof node === "object" && node !== null ? (node as Record<string, unknown>)[part] : undefined;
  }
  return node;
}

function subschemaErrors(def: string, value: unknown, prefix: string): ErrorObject[] {
  const check = ajv.getSchema(`${schema.$id}#/$defs/${def}`);
  if (!check || check(value)) return [];
  return (check.errors ?? []).map((e) => ({ ...e, instancePath: prefix + e.instancePath }));
}

/**
 * Một điều kiện sai thì Ajv báo lỗi của cả 25 nhánh oneOf, và lỗi đi qua $ref mất dấu nhánh. Nên bỏ hết lỗi
 * nằm trong điều kiện rồi kiểm lại điều kiện đó theo đúng định nghĩa của loại (`type`) của nó.
 */
function checkErrors(script: unknown, checkPath: string): ErrorObject[] {
  const check = nodeAt(script, checkPath);
  const type = (check as { type?: unknown } | undefined)?.type;
  const isGlobal = checkPath.startsWith("/global_checks/");
  if (typeof type !== "string" || !DEFS[`check_${type}`] || (isGlobal && !GLOBAL_CHECK_TYPES.has(type))) {
    return [
      { instancePath: `${checkPath}/type`, keyword: "enum", params: {}, schemaPath: "" } as ErrorObject,
    ];
  }
  return [
    ...subschemaErrors("check_common", check, checkPath),
    ...subschemaErrors(`check_${type}`, check, checkPath),
  ];
}

/** Trường lẻ có oneOf (ví dụ màu nền: #RRGGBB hoặc "any") báo lỗi của mọi nhánh: chỉ giữ một câu. */
function collapseCombinators(errors: ErrorObject[]): ErrorObject[] {
  const combinedAt = new Set(errors.filter((e) => COMBINATORS.has(e.keyword)).map((e) => e.instancePath));
  const seen = new Set<string>();
  return errors.filter((e) => {
    if (COMBINATORS.has(e.keyword)) return false;
    const key = combinedAt.has(e.instancePath) ? e.instancePath : `${e.instancePath}|${messageFor(e)}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/** Lỗi của một biểu mẫu, giữ đường dẫn tới cả trường bắt buộc đang thiếu. */
export function formIssues(def: string, value: unknown, checkType?: string) {
  const errors = [
    ...subschemaErrors(checkType ? `check_${checkType}` : def, value, ""),
    ...(checkType ? subschemaErrors("check_common", value, "") : []),
  ];
  const expected = (value as { expected?: { from?: string } } | null)?.expected?.from;
  const branch = ["solution", "range", "literal"].indexOf(expected ?? "");
  const relevant = errors.filter(
    (error) =>
      !error.instancePath.startsWith("/expected") ||
      branch === -1 ||
      !error.schemaPath.includes("/oneOf/") ||
      error.schemaPath.includes(`/oneOf/${String(branch)}/`),
  );
  const specific = collapseCombinators(relevant);
  return (specific.length ? specific : relevant).map((error) => {
    const params = error.params as Record<string, unknown>;
    return {
      path:
        error.keyword === "required"
          ? `${error.instancePath}/${String(params.missingProperty)}`
          : error.instancePath,
      message: error.keyword === "required" ? "Cần điền mục này." : messageFor(error),
    };
  });
}

export function operationIssues(operation: Partial<NonNullable<Step["operation"]>>) {
  const errors = formIssues("operation", operation);
  const lines = (operation.lines ?? []).filter(Boolean);
  const axisPattern = operation.axis === "cols" ? /^[A-Z]{1,3}$/ : /^[1-9][0-9]{0,6}$/;
  if (operation.axis && lines.some((line) => !axisPattern.test(line))) {
    errors.push({ path: "/lines", message: "Các vị trí phải cùng loại dòng hoặc cột đã chọn." });
  }
  if (operation.action === "insert" && new Set(lines).size > 1) {
    errors.push({ path: "/lines", message: "Chọn một vị trí bắt đầu và nhập số dòng hoặc cột cần chèn." });
  }
  if (operation.action === "resize" && lines.some((line) => operation.sizes?.[line] === undefined)) {
    errors.push({ path: "/sizes", message: "Nhập kích thước cho từng dòng hoặc cột cần đổi." });
  }
  return errors;
}

export function checkWorkflowIssues(check: { type?: string; range?: unknown; expected?: unknown }) {
  const expected = check.expected as { from?: string; range?: unknown } | undefined;
  if (check.type === "visible_rows" && expected?.from && expected.from !== "solution") {
    return [{ path: "/expected/from", message: "Điều kiện này dùng các dòng hiện trên file đáp án." }];
  }
  if (expected?.from !== "range" || typeof expected.range !== "string" || typeof check.range !== "string") {
    return [];
  }
  const first = parseRange(check.range);
  const second = parseRange(expected.range);
  return first &&
    second &&
    (first.c2 - first.c1 !== second.c2 - second.c1 || first.r2 - first.r1 !== second.r2 - second.r1)
    ? [{ path: "/expected/range", message: "Vùng kỳ vọng phải có cùng số dòng và cột với vùng kiểm chứng." }]
    : [];
}

function relevantErrors(errors: ErrorObject[], script: unknown): ErrorObject[] {
  const checkPaths = new Set<string>();
  const others: ErrorObject[] = [];
  for (const error of errors) {
    const checkPath = CHECK_PATH.exec(error.instancePath)?.[1];
    if (checkPath) checkPaths.add(checkPath);
    else others.push(error);
  }
  const fromChecks = [...checkPaths].flatMap((path) => checkErrors(script, path));
  return collapseCombinators([...others, ...fromChecks]);
}

export { describePath };

/** Kiểm phần JSON đang sửa mà không xét các trường khác trong bản nháp. */
export function validatePart(def: "step" | "check" | "global_check", value: unknown): string | undefined {
  const errors =
    def === "step"
      ? relevantErrors(subschemaErrors(def, value, "/steps/0"), { steps: [value] })
      : checkErrors(
          {
            [def === "check" ? "steps" : "global_checks"]: def === "check" ? [{ checks: [value] }] : [value],
          },
          def === "check" ? "/steps/0/checks/0" : "/global_checks/0",
        );
  const error = errors[0];
  return error ? messageFor(error) : undefined;
}

export function validateScript(script: unknown): ScriptIssue[] {
  if (validate(script)) return workflowIssues(script as Script);
  return relevantErrors(validate.errors ?? [], script)
    .map((error) => ({
      path: error.instancePath,
      where: describePath(error.instancePath, script),
      message: messageFor(error),
    }))
    .sort((a, b) => a.path.localeCompare(b.path, "en", { numeric: true }));
}

/** Các ràng buộc thứ tự và tương tác được kiểm ngay trong biểu mẫu trước khi gửi Backend. */
function workflowIssues(script: Script): ScriptIssue[] {
  const issues: ScriptIssue[] = [];
  const references = new Set(script.references?.map(({ id }) => id));
  const stepIds = new Set(script.steps.map(({ id }) => id));
  function add(path: string, message: string) {
    issues.push({ path, where: describePath(path, script), message });
  }
  script.steps.forEach((step, index) => {
    const base = `/steps/${String(index)}`;
    if (script.steps.some((other, n) => n !== index && other.id === step.id)) {
      add(`${base}/id`, "Mã bước đã được sử dụng.");
    }
    function checkReferences(ids: string[] | undefined, path: string) {
      ids?.forEach((id, i) => {
        if (!references.has(id)) add(`${path}/${String(i)}`, `Không tìm thấy nguồn trích dẫn “${id}”.`);
      });
    }
    checkReferences(step.reference_ids, `${base}/reference_ids`);
    step.hints.forEach((hint, i) =>
      checkReferences(hint.reference_ids, `${base}/hints/${String(i)}/reference_ids`),
    );
    if (step.operation) {
      for (const error of operationIssues(step.operation))
        add(`${base}/operation${error.path}`, error.message);
    }
    step.checks.forEach((check, checkIndex) => {
      for (const error of checkWorkflowIssues(check))
        add(`${base}/checks/${String(checkIndex)}${error.path}`, error.message);
    });
    const sheet = script.exercise.sheet;
    const boxes = step.targets.cells.map((cell) => ({
      sheet: cell.sheet ?? sheet,
      box: parseRange(cell.range),
    }));
    step.hints[2].highlight.forEach((mark, markIndex) => {
      const path = `${base}/hints/2/highlight/${String(markIndex)}`;
      if (mark.cells) {
        const box = parseRange(mark.cells.range);
        const markSheet = mark.cells.sheet ?? sheet;
        if (
          box &&
          !boxes.some(
            (target) =>
              target.sheet === markSheet &&
              target.box &&
              target.box.r1 <= box.r1 &&
              target.box.r2 >= box.r2 &&
              target.box.c1 <= box.c1 &&
              target.box.c2 >= box.c2,
          )
        ) {
          add(path, "Vùng khoanh phải nằm trong một vùng liên quan của bước.");
        }
      } else if (mark.ui && !step.targets.ui?.some((target) => target.control === mark.ui?.control)) {
        add(path, "Thêm mã điều khiển này vào Thành phần Excel ở phần Nội dung trước.");
      }
    });
    const types = step.checks.map((check) => check.type);
    stepRuleIssues(script, step, index, add);
    const answers = types.filter((type) => type === "learner_answer").length;
    if (answers > 1 || (answers === 1 && types.includes("observation_only"))) {
      add(`${base}/checks`, "Bước có câu hỏi chỉ nhận một câu trả lời và không dùng xác nhận Đã xong.");
    }
    const starts = new Set((step.checkpoints ?? []).map(({ after }) => after));
    for (const [path, guide, segments] of [
      [`${base}/guide`, step.guide, starts],
      [`${base}/hints/3/guide`, step.hints[3].guide, new Set<number>()],
    ] as const) {
      if (!guide) continue;
      guide.forEach((item, i) => {
        if (item.action !== "dialog") return;
        const problem = dialogProblem(item.dialog, item.tab, item.control);
        if (problem) add(`${path}/${String(i)}`, problem);
      });
      const actions = guide.map(({ action }) => action);
      const last = actions.length - 1;
      actions.forEach((action, i) => {
        if (i === 0 || segments.has(i) || !["select", "select_cells", "select_sheet"].includes(action))
          return;
        const segment = Math.max(0, ...[...segments].filter((start) => start < i));
        // Mở trang tính rồi chọn vùng trên trang đó
        if (actions.slice(segment, i).every((previous) => previous === "select_sheet")) return;
        if (action === "select_sheet") {
          add(
            `${path}/${String(i)}`,
            "Chọn trang tính phải đứng đầu quy trình hoặc ngay sau một khối Điểm kiểm tra.",
          );
          return;
        }
        const opened = actions.slice(segment, i);
        const returns =
          i === last && action === "select_cells" && (opened.includes("click") || opened.includes("dialog"));
        if (!returns) {
          add(
            `${path}/${String(i)}`,
            "Lần chọn vùng này cần một khối Điểm kiểm tra ngay trước nó (gia sư chỉ dẫn vùng mới khi đã kiểm xong các thao tác trước).",
          );
        } else if (!types.includes("number_format")) {
          add(path, "Thêm điều kiện Định dạng số để biết khi nào quay lại vùng nhập.");
        } else if (types.every((type) => type === "number_format")) {
          add(path, "Thêm điều kiện nhập dữ liệu hoặc xác nhận để hoàn tất bước.");
        }
      });
    }
  });
  scriptRuleIssues(script, add);
  script.completion?.criteria?.forEach((criterion, index) => {
    const missing = criterion.step_ids.filter((id) => !stepIds.has(id));
    if (missing.length > 0)
      add(`/completion/criteria/${String(index)}/step_ids`, `Không tìm thấy bước ${missing.join(", ")}.`);
  });
  return issues;
}

type AddIssue = (path: string, message: string) => void;

/** Thao tác trong hộp thoại phải chỉ tới hộp thoại, tab, điều khiển có trong danh mục dialogs.json. */
function dialogProblem(dialog: string, tab?: string, control?: string): string | null {
  const info = findDialog(dialog);
  if (!info) return `Hộp thoại ${dialog} chưa có trong danh mục.`;
  if (!tab && !control) return "Thao tác trong hộp thoại cần tab hoặc điều khiển.";
  if (tab && !findDialogTab(info, tab)) return `Hộp thoại ${info.label} không có tab ${tab}.`;
  const found = findDialogControl(info, control);
  if (control && !found) return `Hộp thoại ${info.label} không có điều khiển ${control}.`;
  if (found && tab && found.tab !== undefined && found.tab !== tab) {
    return `${found.label} nằm ở tab ${found.tab}, không phải ${tab}.`;
  }
  return null;
}

/**
 * Các luật tầng 2 của excel_core/script/cross_reference.py mà biểu mẫu chưa kiểm ở trên. Hai bên phải phát hiện
 * cùng lỗi tại cùng chỗ: bộ ca dùng chung ở schemas/tutor-script/v1/conformance/cross-reference.json.
 */
/** Kết quả chỉ có được bằng lệnh trên Ribbon (không gõ vào ô được), cùng danh sách với excel_core. */
const COMMAND_ONLY_CHECKS = new Set(["merged", "alignment", "border", "fill"]);

function stepRuleIssues(script: Script, step: Step, index: number, add: AddIssue) {
  const base = `/steps/${String(index)}`;
  const defaultSheet = script.exercise.sheet;
  // Thông báo chỉ đặt được trên trang tính của bước: trang khác thì học viên không thấy
  const sheets = new Set(
    (step.targets.cells.length ? step.targets.cells : [step.targets]).map(
      (cell) => cell.sheet ?? defaultSheet,
    ),
  );
  const anchors: [string, { sheet?: string } | undefined][] = [
    [`${base}/task_anchor`, step.task_anchor],
    ...(step.notices ?? []).map((notice, i): [string, { sheet?: string } | undefined] => [
      `${base}/notices/${String(i)}/anchor`,
      notice.anchor,
    ]),
  ];
  for (const [path, anchor] of anchors) {
    const sheet = anchor ? (anchor.sheet ?? defaultSheet) : undefined;
    if (sheet !== undefined && !sheets.has(sheet)) {
      add(path, `Thông báo đặt ở trang tính ${sheet}, không thuộc vùng của bước: chọn trang tính của bước.`);
    }
  }
  // Thêm trang tính cần điều kiện Trang tính tồn tại cho đúng trang đó (mẫu tên khớp cả tên, không phân biệt
  // hoa thường): thiếu thì gia sư dẫn thêm trang nhưng không bao giờ xác nhận được bước
  const patterns = step.checks.flatMap((check) => {
    const pattern = (check as { name_pattern?: unknown }).name_pattern;
    if (check.type !== "sheet_exists" || typeof pattern !== "string") return [];
    try {
      // Không dùng cờ u: mẫu Python thoát cả dấu cách, dấu gạch (Bài\ làm\ \-) mà chế độ u không nhận
      return [new RegExp(`^(?:${pattern})$`, "i")];
    } catch {
      return [];
    }
  });
  (step.guide ?? []).forEach((item, i) => {
    if (item.action === "add_sheet" && !patterns.some((pattern) => pattern.test(item.sheet))) {
      add(
        `${base}/guide/${String(i)}`,
        `Thêm trang tính ${item.sheet} cần điều kiện Trang tính tồn tại cho trang đó (khối Kiểm chứng).`,
      );
    }
  });
  // Red Flag chỉ dựa trên điều kiện chấm được của chính bước, đặt đúng chỗ trong chuỗi thao tác
  const byId = new Map(step.checks.filter((check) => check.id).map((check) => [check.id, check]));
  const total = step.guide?.length ?? 0;
  let previous = -1;
  (step.checkpoints ?? []).forEach((checkpoint, c) => {
    const at = `${base}/checkpoints/${String(c)}`;
    if (checkpoint.after > total) {
      add(
        `${at}/after`,
        `Điểm kiểm tra đặt sau thao tác ${String(checkpoint.after)} nhưng bước chỉ có ${String(total)} thao tác.`,
      );
    }
    if (checkpoint.after < previous) add(`${at}/after`, "Các điểm kiểm tra phải theo thứ tự trong luồng.");
    previous = checkpoint.after;
    // Cờ kiểm gộp ô / căn lề / kẻ khung / tô nền ngay sau chọn vùng: luồng thiếu khối Chức năng (ví dụ Trộn)
    const before = step.guide?.[checkpoint.after - 1]?.action;
    if (
      checkpoint.after > 0 &&
      (before === "select" || before === "select_cells") &&
      checkpoint.checks.some((id) => COMMAND_ONLY_CHECKS.has(byId.get(id)?.type ?? "")) &&
      !checkpoint.checks.some((id) => byId.get(id)?.type === "range_selected")
    ) {
      add(
        at,
        "Điểm kiểm tra gộp ô / căn lề / kẻ khung / tô nền nhưng đặt ngay sau khối Chọn vùng: gia sư dẫn tới chọn vùng rồi không còn gì để dẫn. Thêm khối Chức năng (ví dụ Trộn) trước điểm kiểm tra.",
      );
    }
    checkpoint.checks.forEach((id, i) => {
      const check = byId.get(id);
      if (!check) add(`${at}/checks/${String(i)}`, `Không có điều kiện ${id} trong bước.`);
      else if (check.type === "observation_only") {
        add(
          `${at}/checks/${String(i)}`,
          "Điểm kiểm tra không dựa vào xác nhận Đã xong vì không kiểm chứng được.",
        );
      }
    });
  });
  // Mã lỗi trong phản hồi phải là mã mà điều kiện của bước (hoặc toàn bài) trả về được
  const codes = new Set([
    ...(script.global_checks ?? []).flatMap((check) => codesForCheckType(check.type)),
    ...step.checks.flatMap((check) => codesForCheckType(check.type)),
  ]);
  const seen = new Set<string>();
  (step.feedback ?? []).forEach((item, i) => {
    if (seen.has(item.code)) add(`${base}/feedback`, `Mã ${item.code} có hơn một phản hồi.`);
    seen.add(item.code);
    if (!codes.has(item.code)) {
      add(`${base}/feedback/${String(i)}/code`, `Không điều kiện nào của bước trả mã ${item.code}.`);
    }
  });
  for (const code of step.signals?.immediate_codes ?? []) {
    if (!codes.has(code))
      add(`${base}/signals/immediate_codes`, `Không điều kiện nào của bước trả mã ${code}.`);
  }
}

function scriptRuleIssues(script: Script, add: AddIssue) {
  // id điều kiện duy nhất trong cả kịch bản (Red Flag và báo cáo trỏ theo id)
  const ids = [...(script.global_checks ?? []), ...script.steps.flatMap((step) => step.checks)]
    .map((check) => check.id)
    .filter((id): id is string => Boolean(id));
  const duplicated = [...new Set(ids.filter((id, i) => ids.indexOf(id) !== i))].sort();
  for (const id of duplicated) add("/", `Trùng id điều kiện ${id}.`);
  // Nhóm trang tính: mỗi bước đúng một nhóm, giữ thứ tự, trang tính chính của bước khớp nhóm
  const groups = script.sheet_groups;
  if (!groups) return;
  const names = groups.map(({ sheet }) => sheet);
  for (const sheet of [...new Set(names.filter((name, i) => names.indexOf(name) !== i))]) {
    add("/sheet_groups", `Trang tính ${sheet} xuất hiện ở nhiều nhóm.`);
  }
  const order = groups.flatMap(({ step_ids }) => step_ids);
  if (order.join("\n") !== script.steps.map(({ id }) => id).join("\n")) {
    add("/sheet_groups", "Mỗi bước phải thuộc đúng một nhóm và giữ thứ tự các bước.");
    return;
  }
  const sheetOf = groups.flatMap(({ sheet, step_ids }) => step_ids.map(() => sheet));
  script.steps.forEach((step, index) => {
    const cells = step.targets.cells;
    const primary = cells.find((cell) => cell.role === "target") ?? cells[0];
    const actual = primary?.sheet ?? step.targets.sheet ?? script.exercise.sheet;
    if (actual !== sheetOf[index]) {
      add(
        `/steps/${String(index)}/targets/cells`,
        `Trang tính chính ${actual} khác nhóm ${sheetOf[index] ?? ""}: đổi trang tính ở khối Chọn vùng.`,
      );
    }
  });
}

/** Lỗi ở đúng vị trí hoặc bên trong vị trí đó. */
export function issuesUnder(issues: ScriptIssue[], pointer: string): ScriptIssue[] {
  return issues.filter((i) => i.path === pointer || i.path.startsWith(`${pointer}/`));
}
