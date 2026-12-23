/**
 * Danh mục tiêu chí của khối Red Flag: mỗi loại điều kiện chấm trong lược đồ kịch bản v1 (`check_*`) có một
 * mục mô tả tên, nhóm, các ô cần nhập và cách tóm tắt. Form trong CheckpointNodeConfig dựng tự động từ đây,
 * nên thêm loại điều kiện mới chỉ cần: lược đồ + bộ chấm excel_core + một mục trong danh mục này.
 */
import { DIALOGS, displayName } from "./dialogCatalog";
import { colLetter, parseRange } from "@/lib/a1";

import { describeArguments } from "./argumentsText";
import { describePivotValues } from "./pivotValues";
import { formIssues } from "./scriptSchema";

/** Một tiêu chí = một điều kiện chấm của lược đồ, chưa có `id` (id sinh khi lưu sơ đồ). */
export type Criterion = Record<string, unknown> & { type: string };

export type CriterionGroup =
  "data" | "formula" | "format" | "rowcol" | "table" | "sheet" | "print" | "desktop";

export const CRITERION_GROUPS: readonly (readonly [CriterionGroup, string])[] = [
  ["data", "Dữ liệu"],
  ["formula", "Công thức"],
  ["format", "Định dạng ô"],
  ["rowcol", "Dòng / cột"],
  ["table", "Lọc, sắp xếp"],
  ["sheet", "Trang tính, biểu đồ"],
  ["print", "In ấn"],
  ["desktop", "Thao tác trên Desktop"],
];

type Options = readonly (readonly [string, string])[];

export type FieldSpec =
  | { kind: "range"; key: string; label: string; optional?: boolean }
  | { kind: "choice"; key: string; label: string; options: Options; optional?: boolean }
  | { kind: "multi"; key: string; label: string; options: Options }
  | { kind: "tri"; key: string; label: string }
  | { kind: "flag"; key: string; label: string }
  | { kind: "number"; key: string; label: string; min?: number; max?: number; step?: number }
  | { kind: "text"; key: string; label: string; placeholder?: string; multiline?: boolean; upper?: boolean }
  | { kind: "list"; key: string; label: string; placeholder?: string; upper?: boolean }
  | { kind: "color"; key: string; label: string; allowAny?: boolean }
  | { kind: "expected"; key: "expected"; label: string }
  | { kind: "axis"; key: "axis"; label: string }
  | { kind: "margins"; key: "margins_cm"; label: string }
  | { kind: "arguments"; key: "arguments"; label: string }
  | { kind: "pivot_values"; key: "values"; label: string };

export interface CriterionType {
  type: string;
  label: string;
  group: CriterionGroup;
  desc: string;
  fields: readonly FieldSpec[];
  /** Giá trị mặc định khi thêm thủ công (ngoài sheet và vùng). */
  defaults?: Record<string, unknown>;
  /** Chỉ chấm được trong phiên Desktop (không chấm trên file). */
  desktopOnly?: boolean;
  detail?: (c: Criterion) => string;
}

const DIALOG_OPTIONS: Options = DIALOGS.map((info) => [
  info.id,
  `${info.label} — ${displayName(info.uia_names)}`,
]);

const NUMBER_CATEGORY_OPTIONS: Options = [
  ["general", "Chung"],
  ["number", "Số"],
  ["currency", "Tiền tệ"],
  ["accounting", "Kế toán"],
  ["percent", "Phần trăm"],
  ["date", "Ngày"],
  ["time", "Thời gian"],
  ["text", "Văn bản"],
  ["scientific", "Khoa học"],
  ["fraction", "Phân số"],
];
const HORIZONTAL_OPTIONS: Options = [
  ["left", "Trái"],
  ["center", "Giữa"],
  ["right", "Phải"],
  ["justify", "Đều hai bên"],
  ["center_across", "Giữa vùng chọn"],
  ["general", "Chung"],
];
const VERTICAL_OPTIONS: Options = [
  ["top", "Trên"],
  ["center", "Giữa"],
  ["bottom", "Dưới"],
  ["justify", "Đều"],
];
const BORDER_SIDES: Options = [
  ["outline", "Viền ngoài"],
  ["inside", "Viền trong"],
  ["top", "Trên"],
  ["bottom", "Dưới"],
  ["left", "Trái"],
  ["right", "Phải"],
  ["inside_horizontal", "Trong ngang"],
  ["inside_vertical", "Trong dọc"],
];
const BORDER_STYLES: Options = [
  ["any", "Kiểu bất kỳ"],
  ["thin", "Mảnh"],
  ["medium", "Vừa"],
  ["thick", "Đậm"],
  ["double", "Đôi"],
  ["dashed", "Gạch"],
  ["dotted", "Chấm"],
];
const CHART_TYPES: Options = [
  ["column", "Cột đứng"],
  ["bar", "Thanh ngang"],
  ["line", "Đường"],
  ["pie", "Tròn"],
  ["doughnut", "Vành khuyên"],
  ["area", "Vùng"],
  ["scatter", "Phân tán"],
];
const PIVOT_LAYOUTS: Options = [
  ["compact", "Compact Form"],
  ["outline", "Outline Form"],
  ["tabular", "Tabular Form"],
];
const PIVOT_SUBTOTALS: Options = [
  ["none", "Không hiện"],
  ["top", "Ở đầu nhóm"],
  ["bottom", "Ở cuối nhóm"],
];
const POSITIONS: Options = [
  ["header_left", "Đầu trang trái"],
  ["header_center", "Đầu trang giữa"],
  ["header_right", "Đầu trang phải"],
  ["footer_left", "Cuối trang trái"],
  ["footer_center", "Cuối trang giữa"],
  ["footer_right", "Cuối trang phải"],
];

const RANGE: FieldSpec = { kind: "range", key: "range", label: "Vùng ô" };
const EXPECTED: FieldSpec = { kind: "expected", key: "expected", label: "Giá trị phải bằng" };

/** Chuỗi hiển thị của một giá trị chữ / số (giá trị khác → rỗng). */
export function text(value: unknown): string {
  return typeof value === "string"
    ? value
    : typeof value === "number" || typeof value === "boolean"
      ? String(value)
      : "";
}
const labelOf = (options: Options, value: unknown) =>
  options.find(([v]) => v === value)?.[1] ?? String(value);
const labelsOf = (options: Options, values: unknown) =>
  Array.isArray(values) ? values.map((v) => labelOf(options, v)).join(", ") : "";
const yesNo = (value: unknown, yes: string, no: string) => (value === true ? yes : value === false ? no : "");
const join = (...parts: (string | false | undefined)[]) => parts.filter(Boolean).join(" · ");

function expectedText(c: Criterion): string {
  const expected = c.expected as { from?: string; range?: string; value?: unknown } | undefined;
  if (expected?.from === "range") return `bằng vùng ${expected.range ?? "?"}`;
  if (expected?.from === "literal") return `bằng ${String(expected.value)}`;
  return "khớp đáp án";
}

export const CRITERION_TYPES: readonly CriterionType[] = [
  {
    type: "value_equals",
    label: "Giá trị đúng",
    group: "data",
    desc: "Giá trị vùng bằng file đáp án, bằng một vùng khác hoặc bằng giá trị cố định.",
    fields: [RANGE, EXPECTED, { kind: "number", key: "tolerance", label: "Sai số cho phép", min: 0 }],
    defaults: { expected: { from: "solution" } },
    detail: expectedText,
  },
  {
    type: "value_type",
    label: "Kiểu dữ liệu",
    group: "data",
    desc: "Mọi ô là số / ngày / chữ / đúng-sai (bắt lỗi số lưu dạng chữ).",
    fields: [
      RANGE,
      {
        kind: "choice",
        key: "kind",
        label: "Kiểu",
        options: [
          ["number", "Số"],
          ["date", "Ngày"],
          ["text", "Chữ"],
          ["logical", "Đúng/Sai"],
        ],
      },
    ],
    defaults: { kind: "number" },
    detail: (c) =>
      labelOf(
        [
          ["number", "số"],
          ["date", "ngày"],
          ["text", "chữ"],
          ["logical", "đúng/sai"],
        ],
        c.kind,
      ),
  },
  {
    type: "answered",
    label: "Đã trả lời",
    group: "data",
    desc: "Ô trả lời tự do có nội dung, khác chữ sẵn trên đề (dấu ?, Trả lời:). Không so từng chữ với đáp án.",
    fields: [RANGE],
  },
  {
    type: "data_unchanged",
    label: "Dữ liệu gốc không bị sửa",
    group: "data",
    desc: "Giá trị và công thức của vùng giữ nguyên như file đề.",
    fields: [RANGE],
  },
  {
    type: "is_formula",
    label: "Là công thức",
    group: "formula",
    desc: "Mọi ô trong vùng là công thức, không gõ tay kết quả.",
    fields: [RANGE],
  },
  {
    type: "formula_uses_function",
    label: "Dùng hàm",
    group: "formula",
    desc: "Công thức dùng (ít nhất một trong) các hàm yêu cầu.",
    fields: [
      RANGE,
      {
        kind: "list",
        key: "functions",
        label: "Các hàm (cách nhau dấu phẩy)",
        placeholder: "SUM, SUMIF",
        upper: true,
      },
      { kind: "tri", key: "forbid_operator_only", label: "Cấm tính bằng phép cộng từng ô" },
    ],
    detail: (c) => (Array.isArray(c.functions) ? c.functions.join(", ") : ""),
  },
  {
    type: "formula_arguments",
    label: "Đúng hàm và tham số",
    group: "formula",
    desc: "Công thức gọi đúng hàm với đúng từng tham số; vùng ghi theo ô đầu, tự dời theo ô đã sao chép (trừ phần có $).",
    fields: [
      RANGE,
      { kind: "text", key: "function", label: "Hàm", placeholder: "VLOOKUP", upper: true },
      { kind: "arguments", key: "arguments", label: "Tham số" },
    ],
    defaults: { function: "", arguments: [{ position: 1, range: "" }] },
    detail: (c) => describeArguments(c.function, c.arguments),
  },
  {
    type: "formula_consistent",
    label: "Sao chép công thức đúng",
    group: "formula",
    desc: "Mọi ô cùng một công thức (bắt lỗi thiếu/thừa $ khi sao chép).",
    fields: [RANGE],
  },
  {
    type: "formula_matches_r1c1",
    label: "Đúng mẫu công thức",
    group: "formula",
    desc: "Công thức khớp mẫu R1C1 khi chỉ có một cách viết đúng.",
    fields: [RANGE, { kind: "text", key: "r1c1", label: "Mẫu R1C1", placeholder: "=RC[-2]*RC[-1]" }],
    defaults: { r1c1: "=" },
    detail: (c) => text(c.r1c1),
  },
  {
    type: "number_format",
    label: "Định dạng số",
    group: "format",
    desc: "Loại định dạng, số chữ số thập phân, dấu phân cách hàng nghìn, mẫu ngày, ký hiệu tiền và đơn vị.",
    fields: [
      RANGE,
      { kind: "multi", key: "categories", label: "Loại được chấp nhận", options: NUMBER_CATEGORY_OPTIONS },
      { kind: "number", key: "decimals", label: "Số chữ số thập phân", min: 0, max: 10, step: 1 },
      { kind: "tri", key: "thousands_separator", label: "Dấu phân cách hàng nghìn" },
      { kind: "text", key: "date_pattern", label: "Mẫu ngày", placeholder: "dd/mm/yyyy" },
      { kind: "tri", key: "match_solution", label: "So ký hiệu tiền, đơn vị, màu với đáp án" },
    ],
    detail: (c) =>
      join(
        labelsOf(NUMBER_CATEGORY_OPTIONS, c.categories),
        typeof c.decimals === "number" && `${String(c.decimals)} số lẻ`,
        yesNo(c.thousands_separator, "có phân cách nghìn", "không phân cách nghìn"),
        c.match_solution === true && "đúng ký hiệu, đơn vị như đáp án",
      ),
  },
  {
    type: "alignment",
    label: "Căn lề",
    group: "format",
    desc: "Căn ngang, căn dọc, xuống dòng (Wrap Text).",
    fields: [
      RANGE,
      { kind: "multi", key: "horizontal", label: "Căn ngang được chấp nhận", options: HORIZONTAL_OPTIONS },
      { kind: "multi", key: "vertical", label: "Căn dọc được chấp nhận", options: VERTICAL_OPTIONS },
      { kind: "tri", key: "wrap_text", label: "Xuống dòng trong ô" },
    ],
    detail: (c) =>
      join(
        Array.isArray(c.horizontal) && `ngang ${labelsOf(HORIZONTAL_OPTIONS, c.horizontal).toLowerCase()}`,
        Array.isArray(c.vertical) && `dọc ${labelsOf(VERTICAL_OPTIONS, c.vertical).toLowerCase()}`,
        yesNo(c.wrap_text, "xuống dòng", "không xuống dòng"),
      ),
  },
  {
    type: "font",
    label: "Phông chữ",
    group: "format",
    desc: "Đậm, nghiêng, gạch chân, cỡ, tên phông, màu chữ. Chỉ kiểm mục được chọn.",
    fields: [
      RANGE,
      { kind: "tri", key: "bold", label: "Đậm" },
      { kind: "tri", key: "italic", label: "Nghiêng" },
      { kind: "tri", key: "underline", label: "Gạch chân" },
      { kind: "number", key: "size", label: "Cỡ chữ", min: 1, max: 409 },
      { kind: "text", key: "name", label: "Tên phông", placeholder: "Times New Roman" },
      { kind: "color", key: "color", label: "Màu chữ" },
    ],
    detail: (c) =>
      join(
        yesNo(c.bold, "đậm", "không đậm"),
        yesNo(c.italic, "nghiêng", "không nghiêng"),
        yesNo(c.underline, "gạch chân", "không gạch chân"),
        typeof c.size === "number" && `cỡ ${String(c.size)}`,
        typeof c.name === "string" && c.name,
        typeof c.color === "string" && `màu ${c.color}`,
      ),
  },
  {
    type: "fill",
    label: "Màu nền",
    group: "format",
    desc: "Ô được tô nền đúng màu hoặc tô màu bất kỳ.",
    fields: [RANGE, { kind: "color", key: "color", label: "Màu nền", allowAny: true }],
    defaults: { color: "any" },
    detail: (c) => (c.color === "any" ? "màu bất kỳ" : text(c.color)),
  },
  {
    type: "border",
    label: "Kẻ viền",
    group: "format",
    desc: "Các cạnh viền và kiểu nét; có thể so đúng với đáp án.",
    fields: [
      RANGE,
      { kind: "multi", key: "sides", label: "Các cạnh", options: BORDER_SIDES },
      { kind: "choice", key: "style", label: "Kiểu nét", options: BORDER_STYLES, optional: true },
      { kind: "tri", key: "match_solution", label: "So từng cạnh với đáp án" },
    ],
    defaults: { sides: ["outline", "inside"] },
    detail: (c) =>
      join(labelsOf(BORDER_SIDES, c.sides), c.style !== undefined && labelOf(BORDER_STYLES, c.style)),
  },
  {
    type: "merged",
    label: "Gộp ô",
    group: "format",
    desc: "Đúng vùng này được gộp thành một ô (hoặc đã bỏ gộp).",
    fields: [
      RANGE,
      {
        kind: "choice",
        key: "merged",
        label: "Trạng thái",
        options: [
          ["true", "Phải được gộp"],
          ["false", "Phải bỏ gộp"],
        ],
      },
    ],
    defaults: { merged: true },
    detail: (c) => (c.merged === false ? "bỏ gộp" : "gộp thành một ô"),
  },
  {
    type: "row_col_hidden",
    label: "Ẩn / hiện dòng cột",
    group: "rowcol",
    desc: "Các dòng hoặc cột phải đang ẩn (hoặc đang hiện).",
    fields: [
      { kind: "axis", key: "axis", label: "Dòng / cột" },
      {
        kind: "choice",
        key: "hidden",
        label: "Trạng thái",
        options: [
          ["true", "Đang ẩn"],
          ["false", "Đang hiện"],
        ],
      },
    ],
    defaults: { hidden: true },
    detail: (c) => join(axisText(c), c.hidden === false ? "đang hiện" : "đang ẩn"),
  },
  {
    type: "row_col_size",
    label: "Độ rộng / chiều cao",
    group: "rowcol",
    desc: "Bằng một số đo, bằng dòng/cột khác, hoặc vừa khít nội dung (AutoFit). Chọn một cách.",
    fields: [
      { kind: "axis", key: "axis", label: "Dòng / cột" },
      { kind: "flag", key: "autofit", label: "Vừa khít nội dung (AutoFit)" },
      { kind: "number", key: "equals", label: "Bằng số đo (điểm / ký tự)", min: 0 },
      { kind: "text", key: "same_as", label: "Bằng dòng/cột", placeholder: "B hoặc 4" },
      { kind: "number", key: "tolerance", label: "Sai số", min: 0 },
    ],
    defaults: { autofit: true },
    detail: (c) =>
      join(
        axisText(c),
        c.autofit === true && "vừa khít",
        typeof c.equals === "number" && `= ${String(c.equals)}`,
        typeof c.same_as === "string" && `bằng ${c.same_as}`,
      ),
  },
  {
    type: "layout_matches",
    label: "Bố cục bảng sau chèn/xóa",
    group: "rowcol",
    desc: "Bảng khớp bố cục đáp án sau khi chèn/xóa dòng cột (so theo cột khóa).",
    fields: [RANGE, { kind: "text", key: "key_column", label: "Tiêu đề cột khóa" }],
    detail: (c) => `khóa ${text(c.key_column)}`,
  },
  {
    type: "autofilter",
    label: "Bộ lọc",
    group: "table",
    desc: "Bật AutoFilter; có thể yêu cầu đúng cột và đúng tiêu chí lọc.",
    fields: [
      RANGE,
      { kind: "text", key: "column", label: "Tiêu đề cột được lọc" },
      {
        kind: "list",
        key: "criteria",
        label: "Tiêu chí / giá trị được chọn",
        placeholder: ">=5 hoặc Hà Nội, Huế",
      },
    ],
    detail: (c) =>
      join(
        typeof c.column === "string" && `cột ${c.column}`,
        Array.isArray(c.criteria) && c.criteria.join(", "),
      ),
  },
  {
    type: "visible_rows",
    label: "Đúng các dòng còn hiện",
    group: "table",
    desc: "Sau khi lọc, các dòng đang hiện khớp đáp án.",
    fields: [RANGE, EXPECTED],
    defaults: { expected: { from: "solution" } },
    detail: expectedText,
  },
  {
    type: "sorted_by",
    label: "Sắp xếp",
    group: "table",
    desc: "Vùng được sắp theo cột khóa, đúng chiều, dòng không bị xáo.",
    fields: [
      RANGE,
      { kind: "text", key: "key_column", label: "Tiêu đề cột khóa" },
      {
        kind: "choice",
        key: "order",
        label: "Chiều",
        options: [
          ["asc", "Tăng dần (A→Z)"],
          ["desc", "Giảm dần (Z→A)"],
        ],
      },
      { kind: "tri", key: "has_header", label: "Vùng có dòng tiêu đề" },
    ],
    defaults: { order: "asc" },
    detail: (c) =>
      join(typeof c.key_column === "string" && c.key_column, c.order === "desc" ? "giảm dần" : "tăng dần"),
  },
  {
    type: "sheet_exists",
    label: "Có trang tính",
    group: "sheet",
    desc: "Có trang tính có tên khớp mẫu (không phân biệt hoa thường).",
    fields: [
      {
        kind: "text",
        key: "name_pattern",
        label: "Tên trang tính (biểu thức chính quy)",
        placeholder: "Tổng hợp",
      },
    ],
    detail: (c) => text(c.name_pattern),
  },
  {
    type: "freeze_panes",
    label: "Cố định khung",
    group: "sheet",
    desc: "Đã cố định khung (Freeze Panes) đúng số dòng đầu, số cột đầu. Cả hai là 0: đã bỏ cố định.",
    fields: [
      { kind: "number", key: "frozen_rows", label: "Số dòng đầu được cố định", min: 0, step: 1 },
      { kind: "number", key: "frozen_cols", label: "Số cột đầu được cố định", min: 0, step: 1 },
    ],
    defaults: { frozen_rows: 1, frozen_cols: 0 },
    detail: (c) =>
      join(
        typeof c.frozen_rows === "number" && c.frozen_rows > 0 && `${String(c.frozen_rows)} dòng đầu`,
        typeof c.frozen_cols === "number" && c.frozen_cols > 0 && `${String(c.frozen_cols)} cột đầu`,
      ),
  },
  {
    type: "defined_name",
    label: "Tên vùng",
    group: "sheet",
    desc: "Đã đặt tên vùng (Name Manager) trỏ đúng trang tính và vùng, hoặc đã xóa tên đó.",
    fields: [
      { kind: "text", key: "name", label: "Tên vùng", placeholder: "tbData.Gia" },
      {
        kind: "range",
        key: "range",
        label: "Vùng tên phải trỏ tới (bỏ trống: chỉ kiểm có tên)",
        optional: true,
      },
      { kind: "tri", key: "exists", label: "Tên phải có (Không: phải đã xóa)" },
    ],
    detail: (c) => text(c.name),
  },
  {
    type: "excel_table",
    label: "Excel Table",
    group: "sheet",
    desc: "Vùng dữ liệu đã được chuyển thành Table (Ctrl+T), đúng tên, dòng tổng, kiểu bảng. Bỏ trống ô nào thì không kiểm ô đó.",
    fields: [
      {
        kind: "range",
        key: "range",
        label: "Vùng dữ liệu, kể cả dòng tiêu đề, không tính dòng tổng",
        optional: true,
      },
      { kind: "text", key: "name", label: "Tên bảng (ô Table Name)", placeholder: "Bang_ban_hang" },
      { kind: "tri", key: "totals_row", label: "Dòng tổng (Total Row)" },
      { kind: "text", key: "style", label: "Mã kiểu bảng (Table Styles)", placeholder: "TableStyleMedium2" },
      { kind: "tri", key: "exists", label: "Phải là Table (Không: đã chuyển về vùng thường)" },
    ],
    detail: (c) =>
      join(
        text(c.name),
        c.totals_row === true && "có dòng tổng",
        c.totals_row === false && "không dòng tổng",
        text(c.style),
      ),
  },
  {
    type: "pivot_table",
    label: "PivotTable",
    group: "sheet",
    desc: "PivotTable đặt đúng chỗ, lấy đúng dữ liệu, đúng trường ở từng khu vực và đúng cách trình bày. Bỏ trống ô nào thì không kiểm ô đó.",
    fields: [
      { kind: "range", key: "range", label: "Ô đặt PivotTable (góc trên bên trái)", optional: true },
      { kind: "range", key: "source", label: "Vùng dữ liệu nguồn, kể cả dòng tiêu đề", optional: true },
      { kind: "text", key: "source_sheet", label: "Trang của dữ liệu nguồn (nếu khác trang này)" },
      {
        kind: "list",
        key: "row_fields",
        label: "Trường ở ô Rows",
        placeholder: "Loại sản phẩm, Tên sản phẩm",
      },
      {
        kind: "list",
        key: "column_fields",
        label: "Trường ở ô Columns",
        placeholder: "Months (Ngày bán)",
      },
      { kind: "list", key: "filter_fields", label: "Trường ở ô Filters", placeholder: "Khu vực" },
      { kind: "pivot_values", key: "values", label: "Số liệu ở ô Values" },
      { kind: "choice", key: "layout", label: "Report Layout", options: PIVOT_LAYOUTS, optional: true },
      {
        kind: "choice",
        key: "subtotals",
        label: "Dòng tổng từng nhóm",
        options: PIVOT_SUBTOTALS,
        optional: true,
      },
      { kind: "tri", key: "total_row", label: "Dòng Grand Total ở cuối bảng" },
      { kind: "tri", key: "total_col", label: "Cột Grand Total ở bên phải" },
      {
        kind: "text",
        key: "style",
        label: "Mã kiểu bảng (PivotTable Styles)",
        placeholder: "PivotStyleLight16",
      },
      { kind: "tri", key: "banded_rows", label: "Banded Rows (kẻ sọc dòng)" },
      { kind: "text", key: "name", label: "Tên PivotTable", placeholder: "Pivot_DoanhThu" },
      { kind: "tri", key: "exists", label: "Phải có PivotTable (Không: đã xóa)" },
    ],
    detail: (c) =>
      join(
        text(c.name),
        text(c.source) && `nguồn ${text(c.source)}`,
        Array.isArray(c.row_fields) && c.row_fields.length > 0 && `hàng ${c.row_fields.join(", ")}`,
        Array.isArray(c.column_fields) && c.column_fields.length > 0 && `cột ${c.column_fields.join(", ")}`,
        Array.isArray(c.filter_fields) && c.filter_fields.length > 0 && `lọc ${c.filter_fields.join(", ")}`,
        describePivotValues(c.values),
        text(c.layout) && labelOf(PIVOT_LAYOUTS, c.layout),
        text(c.subtotals) && `tổng nhóm: ${labelOf(PIVOT_SUBTOTALS, c.subtotals).toLowerCase()}`,
        yesNo(c.total_row, "có dòng Grand Total", "không dòng Grand Total"),
        yesNo(c.total_col, "có cột Grand Total", "không cột Grand Total"),
        text(c.style),
        yesNo(c.banded_rows, "kẻ sọc dòng", "không kẻ sọc dòng"),
      ),
  },
  {
    type: "chart",
    label: "Biểu đồ",
    group: "sheet",
    desc: "Có biểu đồ đúng loại, đúng vùng dữ liệu, có tiêu đề.",
    fields: [
      { kind: "multi", key: "chart_types", label: "Loại được chấp nhận", options: CHART_TYPES },
      { kind: "range", key: "data_range", label: "Vùng dữ liệu", optional: true },
      { kind: "tri", key: "has_title", label: "Có tiêu đề" },
      { kind: "text", key: "title_contains", label: "Tiêu đề chứa" },
    ],
    detail: (c) =>
      join(labelsOf(CHART_TYPES, c.chart_types), typeof c.data_range === "string" && c.data_range),
  },
  {
    type: "page_setup",
    label: "Thiết lập trang in",
    group: "print",
    desc: "Hướng giấy, khổ giấy, lề, vừa số trang, căn giữa, vùng in, tiêu đề lặp lại.",
    fields: [
      {
        kind: "choice",
        key: "orientation",
        label: "Hướng giấy",
        optional: true,
        options: [
          ["portrait", "Dọc"],
          ["landscape", "Ngang"],
        ],
      },
      {
        kind: "choice",
        key: "paper_size",
        label: "Khổ giấy",
        optional: true,
        options: [
          ["A4", "A4"],
          ["A3", "A3"],
          ["A5", "A5"],
          ["letter", "Letter"],
          ["legal", "Legal"],
        ],
      },
      { kind: "margins", key: "margins_cm", label: "Lề (cm)" },
      { kind: "number", key: "fit_to_pages_wide", label: "Vừa số trang ngang", min: 1, step: 1 },
      { kind: "number", key: "fit_to_pages_tall", label: "Vừa số trang dọc", min: 1, step: 1 },
      { kind: "tri", key: "center_horizontally", label: "Căn giữa trang theo chiều ngang" },
      { kind: "range", key: "print_area", label: "Vùng in (A1:H20 hoặc cả cột B:I)", optional: true },
      { kind: "flag", key: "print_area_cleared", label: "Đã bỏ vùng in (Clear Print Area)" },
      {
        kind: "text",
        key: "title_rows",
        label: "Dòng lặp lại ở đầu mỗi trang",
        placeholder: "11 hoặc 10:11",
      },
      { kind: "text", key: "title_cols", label: "Cột lặp lại bên trái mỗi trang", placeholder: "A:B" },
    ],
    detail: (c) =>
      join(
        c.orientation === "landscape" ? "ngang" : c.orientation === "portrait" ? "dọc" : "",
        typeof c.paper_size === "string" && c.paper_size,
        typeof c.print_area === "string" && `vùng in ${c.print_area}`,
        c.print_area_cleared === true && "đã bỏ vùng in",
        typeof c.title_rows === "string" && `lặp dòng ${c.title_rows}`,
        typeof c.title_cols === "string" && `lặp cột ${c.title_cols}`,
      ),
  },
  {
    type: "header_footer",
    label: "Đầu / cuối trang",
    group: "print",
    desc: "Đầu trang hoặc cuối trang có nội dung yêu cầu (ví dụ số trang &P).",
    fields: [
      { kind: "choice", key: "position", label: "Vị trí", options: POSITIONS },
      { kind: "text", key: "contains", label: "Phải chứa", placeholder: "&P" },
    ],
    defaults: { position: "footer_center", contains: "&P" },
    detail: (c) =>
      join(labelOf(POSITIONS, c.position).toLowerCase(), typeof c.contains === "string" && c.contains),
  },
  {
    type: "header_footer_empty",
    label: "Đầu / cuối trang phải trống",
    group: "print",
    desc: "Vị trí này ở đầu hoặc cuối trang không còn nội dung, ví dụ đã xóa số trang cũ.",
    fields: [{ kind: "choice", key: "position", label: "Vị trí", options: POSITIONS }],
    defaults: { position: "footer_right" },
    detail: (c) => labelOf(POSITIONS, c.position).toLowerCase(),
  },
  {
    type: "printed_to_pdf",
    label: "Đã in ra PDF",
    group: "print",
    desc: "Học viên đã in ra PDF trong phiên làm bài, đúng khoảng trang và số bản nếu có ghi.",
    fields: [
      { kind: "number", key: "from_page", label: "Từ trang (ô Pages)", min: 1, max: 1000, step: 1 },
      { kind: "number", key: "to_page", label: "Đến trang (ô to)", min: 1, max: 1000, step: 1 },
      { kind: "number", key: "copies", label: "Số bản (ô Copies)", min: 1, max: 100, step: 1 },
    ],
    desktopOnly: true,
    detail: (c) =>
      join(
        typeof c.from_page === "number" && `từ trang ${String(c.from_page)}`,
        typeof c.to_page === "number" && `đến trang ${String(c.to_page)}`,
        typeof c.copies === "number" && `${String(c.copies)} bản`,
      ),
  },
  {
    type: "range_selected",
    label: "Đã chọn đúng vùng",
    group: "desktop",
    desc: "Học viên đã chọn đúng toàn bộ vùng ô trong bước này.",
    fields: [RANGE],
    desktopOnly: true,
  },
  {
    type: "dialog_opened",
    label: "Đã mở hộp thoại",
    group: "desktop",
    desc:
      "Học viên đã mở hộp thoại này trong bước, ví dụ chèn hàm bằng hộp Insert Function thay vì gõ tay." +
      " Nên đi kèm điều kiện kiểm kết quả.",
    fields: [{ kind: "choice", key: "dialog", label: "Hộp thoại", options: DIALOG_OPTIONS }],
    defaults: { dialog: "InsertFunction" },
    desktopOnly: true,
    detail: (c) => labelOf(DIALOG_OPTIONS, c.dialog),
  },
  {
    type: "actions_done",
    label: "Đã làm đủ chuỗi thao tác",
    group: "desktop",
    desc:
      "Học viên chọn đúng vùng, bấm đúng công cụ theo đúng thứ tự các thao tác đứng trước (bước ghi bằng" +
      " cách làm mẫu trên Excel). Bộ biên dịch tự đếm số thao tác.",
    fields: [],
    desktopOnly: true,
  },
  {
    type: "learner_answer",
    label: "Trả lời câu hỏi",
    group: "desktop",
    desc: "Học viên nhập câu trả lời trên cửa sổ gia sư (mỗi bước tối đa một câu hỏi).",
    fields: [
      { kind: "text", key: "prompt", label: "Câu hỏi", multiline: true },
      { kind: "text", key: "answer", label: "Đáp án đúng" },
      { kind: "text", key: "correct_message", label: "Câu báo khi đúng", multiline: true },
      { kind: "text", key: "wrong_message", label: "Câu giải thích khi sai", multiline: true },
    ],
    desktopOnly: true,
    detail: (c) => text(c.answer),
  },
];

const BY_TYPE = new Map(CRITERION_TYPES.map((entry) => [entry.type, entry]));

export function criterionType(type: string): CriterionType | undefined {
  return BY_TYPE.get(type);
}

/** Dải dòng / cột của điều kiện dòng-cột, ví dụ "cột C:D". */
function axisText(c: Criterion): string {
  if (typeof c.cols === "string") return `cột ${c.cols}`;
  if (typeof c.rows === "string") return `dòng ${c.rows}`;
  return "";
}

/** Dải dòng / cột của một vùng A1: "C5:D9" → cols "C:D", rows "5:9". */
export function axisOf(range: string, axis: "rows" | "cols"): string {
  const box = parseRange(range.trim().toUpperCase());
  if (!box) return "";
  const [a, b] = axis === "cols" ? [colLetter(box.c1), colLetter(box.c2)] : [String(box.r1), String(box.r2)];
  return a === b ? a : `${a}:${b}`;
}

/** Tạo tiêu chí mới theo loại, điền sẵn trang tính và vùng mặc định của cờ. */
export function newCriterion(
  type: string,
  scope: { sheet: string; range: string },
  extra: Record<string, unknown> = {},
): Criterion {
  const entry = criterionType(type);
  const range = scope.range.trim().toUpperCase();
  const fields = entry?.fields ?? [];
  const where: Record<string, unknown> = scope.sheet ? { sheet: scope.sheet } : {};
  if (fields.some((f) => f.kind === "range" && f.key === "range" && !f.optional) && range)
    where.range = range;
  if (fields.some((f) => f.kind === "axis")) {
    const axis = "rows" in extra ? "rows" : "cols";
    if (!(axis in extra)) where[axis] = axisOf(range, axis);
  }
  return { ...where, ...(entry?.defaults ?? {}), ...extra, type };
}

/** Lỗi lược đồ của một tiêu chí (rỗng là hợp lệ). */
export function criterionIssues(criterion: Criterion): { path: string; message: string }[] {
  if (!criterionType(criterion.type))
    return [{ path: "/type", message: "Loại tiêu chí không hỗ trợ trong Điểm kiểm tra." }];
  // Số thao tác của "đã làm đủ chuỗi" do bộ biên dịch điền theo vị trí khối, tài liệu soạn không ghi
  const checked =
    criterion.type === "actions_done" && !("through" in criterion) ? { ...criterion, through: 1 } : criterion;
  return formIssues("check", checked, criterion.type);
}

function canonical(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value as Record<string, unknown>)
        .filter(([key]) => key !== "id" && key !== "description")
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([key, v]) => [key, canonical(v)]),
    );
  }
  return value;
}

/** Hai tiêu chí trùng nhau (bỏ qua thứ tự khóa, id, mô tả). */
export function sameCriterion(a: Criterion, b: Criterion): boolean {
  return JSON.stringify(canonical(a)) === JSON.stringify(canonical(b));
}

/** Tóm tắt một dòng, ví dụ "Gộp ô · A1:E1 · gộp thành một ô". */
export function summarizeCriterion(c: Criterion): string {
  const entry = criterionType(c.type);
  const range = typeof c.range === "string" ? c.range : "";
  return join(entry?.label ?? c.type, range, entry?.detail?.(c)) || c.type;
}

/** Gợi ý tiêu chí theo nút Ribbon đã bấm (khối Chức năng đứng trước cờ). */
type Template = Record<string, unknown> & { type: string };

const AUTOSUM: Record<string, string> = { Average: "AVERAGE", Count: "COUNT", Max: "MAX", Min: "MIN" };
const NUMBER_FORMAT_BUTTONS: Record<string, string> = {
  NumberFormatGeneral: "general",
  NumberFormatNumber: "number",
  NumberFormatCurrency: "currency",
  NumberFormatAccounting: "accounting",
  AccountingFormat: "accounting",
  AccountingFormatExcel: "accounting",
  NumberFormatPercentage: "percent",
  PercentStyle: "percent",
  NumberFormatShortDate: "date",
  NumberFormatLongDate: "date",
  NumberFormatTime: "time",
  NumberFormatText: "text",
  NumberFormatScientific: "scientific",
  NumberFormatFraction: "fraction",
};
const BORDER_BUTTONS: Record<string, string[]> = {
  BordersAll: ["outline", "inside"],
  BorderOutside: ["outline"],
  BorderThickOutside: ["outline"],
  BorderInside: ["inside"],
  BorderInsideHorizontal: ["inside_horizontal"],
  BorderInsideVertical: ["inside_vertical"],
  BorderTop: ["top"],
  BorderBottom: ["bottom"],
  BorderDoubleBottom: ["bottom"],
  BorderThickBottom: ["bottom"],
  BorderLeft: ["left"],
  BorderRight: ["right"],
  BorderTopAndBottom: ["top", "bottom"],
  BorderTopAndDoubleBottom: ["top", "bottom"],
  BorderTopAndThickBottom: ["top", "bottom"],
};
const ALIGN_BUTTONS: Record<string, Template> = {
  AlignLeft: { type: "alignment", horizontal: ["left"] },
  AlignCenter: { type: "alignment", horizontal: ["center"] },
  AlignRight: { type: "alignment", horizontal: ["right"] },
  AlignJustify: { type: "alignment", horizontal: ["justify"] },
  AlignTopExcel: { type: "alignment", vertical: ["top"] },
  AlignMiddleExcel: { type: "alignment", vertical: ["center"] },
  AlignBottomExcel: { type: "alignment", vertical: ["bottom"] },
  WrapText: { type: "alignment", wrap_text: true },
  CenterAcrossSelection: { type: "alignment", horizontal: ["center_across"] },
};
const CHART_BUTTONS: Record<string, string> = {
  Column: "column",
  Line: "line",
  Pie: "pie",
  XYScatter: "scatter",
  Scatter: "scatter",
};
const SOLUTION_VALUE: Template = { type: "value_equals", expected: { from: "solution" } };

function templatesFor(control: string): Template[] {
  if (/^MergeCenter/.test(control)) {
    return [{ type: "merged", merged: true }, { type: "alignment", horizontal: ["center"] }, SOLUTION_VALUE];
  }
  if (/^(MergeCells|MergeAcross|MergeCellsAcross)$/.test(control)) return [{ type: "merged", merged: true }];
  if (control === "UnmergeCells") return [{ type: "merged", merged: false }];
  const align = ALIGN_BUTTONS[control];
  if (align) return [align];
  if (control === "Bold") return [{ type: "font", bold: true }];
  if (control === "Italic") return [{ type: "font", italic: true }];
  if (/^Underline/.test(control)) return [{ type: "font", underline: true }];
  if (/^(Font|FontSize|FontDialog|FontColor)/.test(control)) return [{ type: "font" }];
  const category = NUMBER_FORMAT_BUTTONS[control];
  if (category) return [{ type: "number_format", categories: [category] }];
  if (control === "CommaStyle") return [{ type: "number_format", thousands_separator: true }];
  if (/^(Decimals|NumberFormat|AccountingFormat)/.test(control)) return [{ type: "number_format" }];
  if (/^CellFillColor/.test(control)) return [{ type: "fill", color: "any" }];
  const sides = BORDER_BUTTONS[control];
  if (sides) return [{ type: "border", sides }];
  if (/^Border/.test(control)) return [{ type: "border", sides: ["outline", "inside"] }];
  if (/^(Columns|Rows)(Hide|Unhide)$/.test(control)) {
    const axis = control.startsWith("Columns") ? "cols" : "rows";
    return [
      { type: "row_col_hidden", axis, hidden: control.endsWith("Hide") && !control.endsWith("Unhide") },
    ];
  }
  if (/^(ColumnWidth|RowHeight)/.test(control)) {
    const axis = control.startsWith("Column") ? "cols" : "rows";
    return [{ type: "row_col_size", axis, ...(control.endsWith("AutoFit") ? { autofit: true } : {}) }];
  }
  if (control === "SortAscendingExcel") return [{ type: "sorted_by", order: "asc" }];
  if (control === "SortDescendingExcel") return [{ type: "sorted_by", order: "desc" }];
  if (/^Sort(Custom|Dialog)/.test(control)) return [{ type: "sorted_by" }];
  if (control === "Filter")
    return [{ type: "autofilter" }, { type: "visible_rows", expected: { from: "solution" } }];
  const autosum = /^AutoSum(Average|Count|Max|Min)?$/.exec(control);
  if (autosum) {
    const fn = autosum[1] ? (AUTOSUM[autosum[1]] ?? "SUM") : "SUM";
    return [{ type: "formula_uses_function", functions: [fn] }, SOLUTION_VALUE];
  }
  if (control === "FunctionWizard") {
    return [
      { type: "formula_uses_function" },
      SOLUTION_VALUE,
      { type: "dialog_opened", dialog: "InsertFunction" },
    ];
  }
  if (/^Functions\w*InsertGallery$|^AutoSumMoreFunctions$/.test(control)) {
    return [{ type: "formula_uses_function" }, SOLUTION_VALUE];
  }
  if (/^Fill(Down|Right|Up|Left|Series)$/.test(control)) {
    return [{ type: "formula_consistent" }, SOLUTION_VALUE];
  }
  const chart = /^ChartType(\w+?)Insert/.exec(control);
  if (chart || control === "ChartTypeAllInsertDialog") {
    const kind = chart?.[1] ? CHART_BUTTONS[chart[1]] : undefined;
    return [{ type: "chart", ...(kind ? { chart_types: [kind] } : {}) }];
  }
  if (control === "PageOrientationGallery") return [{ type: "page_setup", orientation: "landscape" }];
  if (/^PageSize/.test(control)) return [{ type: "page_setup", paper_size: "A4" }];
  if (control === "PageMarginsGallery") return [{ type: "page_setup" }];
  if (control === "PrintAreaClearPrintArea") return [{ type: "page_setup", print_area_cleared: true }];
  if (control === "PrintTitles") return [{ type: "page_setup" }];
  if (control === "PrintAreaSetPrintArea") return [{ type: "page_setup", print_area: "" }];
  if (control === "FreezeTopRow") return [{ type: "freeze_panes", frozen_rows: 1, frozen_cols: 0 }];
  if (control === "FreezeFirstColumn") return [{ type: "freeze_panes", frozen_rows: 0, frozen_cols: 1 }];
  if (/FreezePanes/.test(control)) return [{ type: "freeze_panes" }];
  if (/^(NameBox|NameDefine|NameDefineMenu|NameManager)$/.test(control)) return [{ type: "defined_name" }];
  if (control === "TableConvertToRange") return [{ type: "excel_table", exists: false }];
  if (control === "TableStyleTotalsRow") return [{ type: "excel_table", totals_row: true }];
  if (/^(TableInsertExcel|FormatAsTableGallery|TableName|TableResize|TableStylesGalleryExcel)$/.test(control))
    return [{ type: "excel_table" }];
  if (control === "PivotTableLayoutShowInCompactForm") return [{ type: "pivot_table", layout: "compact" }];
  if (control === "PivotTableLayoutShowInOutlineForm") return [{ type: "pivot_table", layout: "outline" }];
  if (control === "PivotTableLayoutShowInTabularForm") return [{ type: "pivot_table", layout: "tabular" }];
  if (control === "PivotTableSubtotalsDoNotShow") return [{ type: "pivot_table", subtotals: "none" }];
  if (control === "PivotTableSubtotalsOnBottom") return [{ type: "pivot_table", subtotals: "bottom" }];
  if (control === "PivotTableSubtotalsOnTop") return [{ type: "pivot_table", subtotals: "top" }];
  if (/^(PivotTable|InsertPivotTable|CreatePivotTable|NewPivotTable)/.test(control))
    return [{ type: "pivot_table" }];
  if (/^HeaderFooter/.test(control)) return [{ type: "header_footer" }];
  if (/^SheetInsert/.test(control)) return [{ type: "sheet_exists" }];
  return [];
}

/** Tiêu chí gợi ý cho một nút Ribbon, điền sẵn trang tính và vùng của cờ. */
export function criteriaForControl(control: string, scope: { sheet: string; range: string }): Criterion[] {
  return templatesFor(control).map(({ type, axis, ...rest }) => {
    const extra: Record<string, unknown> = { ...rest };
    if (axis === "rows" || axis === "cols") extra[axis] = axisOf(scope.range, axis);
    if (type === "page_setup" && extra.print_area === "") extra.print_area = scope.range.trim().toUpperCase();
    return newCriterion(type, scope, extra);
  });
}
