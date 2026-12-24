/**
 * Diễn đạt một tiêu chí chấm thành câu tiếng Việt tự nhiên cho tiêu đề dòng Accordion
 * trong khối Điểm kiểm tra và Kiểm chứng kết quả (ví dụ: "Ô F9 dùng hàm SUM", "Vùng B2:F2 được gộp ô").
 */
import { describeArguments } from "./argumentsText";
import { type Criterion, criterionType, summarizeCriterion, text } from "./criteriaCatalog";

function subjectOf(range: unknown, fallback = "Vùng"): string {
  const raw = typeof range === "string" ? range.trim().toUpperCase() : "";
  if (!raw) return fallback;
  return raw.includes(":") ? `Vùng ${raw}` : `Ô ${raw}`;
}

function axisSubject(criterion: Criterion): string {
  if (typeof criterion.cols === "string" && criterion.cols.trim()) {
    return `Cột ${criterion.cols.trim().toUpperCase()}`;
  }
  if (typeof criterion.rows === "string" && criterion.rows.trim()) {
    return `Dòng ${criterion.rows.trim()}`;
  }
  return "Dòng/cột";
}

function expectedSentence(criterion: Criterion): string {
  const expected = criterion.expected as
    { from?: string; range?: string; value?: unknown; row_key?: string } | undefined;
  if (expected?.from === "range") return `bằng vùng ${expected.range?.trim() || "?"}`;
  if (expected?.from === "literal") return `bằng ${text(expected.value) || "?"}`;
  if (expected?.row_key) return `như dòng có cùng giá trị cột ${expected.row_key} trong file đáp án`;
  return "khớp đáp án";
}

/** Câu tiếng Việt tóm tắt tiêu chí để giảng viên đọc lướt trên danh sách thu gọn. */
export function describeCriterionSentence(criterion: Criterion): string {
  const entry = criterionType(criterion.type);
  const subject = subjectOf(criterion.range);
  const detail = entry?.detail?.(criterion) ?? "";

  switch (criterion.type) {
    case "value_equals":
      return `${subject} có giá trị ${expectedSentence(criterion)}`;
    case "value_type":
      return `${subject} có kiểu dữ liệu ${detail || "đúng yêu cầu"}`;
    case "answered":
      return `${subject} đã có câu trả lời`;
    case "data_unchanged":
      return `${subject} giữ nguyên dữ liệu gốc`;
    case "is_formula":
      return `${subject} chứa công thức`;
    case "formula_uses_function": {
      const fns = Array.isArray(criterion.functions) ? (criterion.functions as string[]).filter(Boolean) : [];
      return fns.length > 0 ? `${subject} dùng hàm ${fns.join(", ")}` : `${subject} dùng hàm yêu cầu`;
    }
    case "formula_arguments": {
      const call = describeArguments(criterion.function, criterion.arguments);
      return call ? `${subject} dùng công thức ${call}` : `${subject} đúng hàm và tham số`;
    }
    case "formula_consistent":
      return `${subject} sao chép công thức đồng nhất`;
    case "formula_matches_r1c1":
      return `${subject} khớp mẫu công thức${detail ? ` ${detail}` : ""}`;
    case "number_format":
      return `${subject} định dạng số${detail ? ` (${detail})` : ""}`;
    case "alignment":
      return `${subject} căn lề${detail ? ` (${detail})` : ""}`;
    case "font":
      return `${subject} định dạng phông chữ${detail ? ` (${detail})` : ""}`;
    case "fill":
      return `${subject} tô màu nền${detail ? ` (${detail})` : ""}`;
    case "border":
      return `${subject} kẻ viền${detail ? ` (${detail})` : ""}`;
    case "merged":
      return criterion.merged === false ? `${subject} đã bỏ gộp ô` : `${subject} được gộp thành một ô`;
    case "row_col_hidden":
      return `${axisSubject(criterion)} ${criterion.hidden === false ? "đang hiện" : "đang ẩn"}`;
    case "row_col_size": {
      const axis = axisSubject(criterion);
      if (criterion.autofit === true) return `${axis} vừa khít nội dung`;
      if (typeof criterion.equals === "number") return `${axis} có kích thước ${String(criterion.equals)}`;
      if (typeof criterion.same_as === "string" && criterion.same_as.trim()) {
        return `${axis} cùng kích thước với ${criterion.same_as.trim()}`;
      }
      return `${axis} đúng kích thước`;
    }
    case "layout_matches":
      return `${subjectOf(criterion.range, "Bảng")} khớp bố cục đáp án${detail ? ` (${detail})` : ""}`;
    case "freeze_panes":
      return criterion.frozen_rows === 0 && criterion.frozen_cols === 0
        ? "Đã bỏ cố định khung"
        : `Cố định khung${detail ? ` (${detail})` : ""}`;
    case "defined_name":
      return criterion.exists === false
        ? `Tên vùng ${detail || "…"} đã xóa`
        : `Có tên vùng ${detail || "…"}${text(criterion.range) ? ` trỏ tới ${text(criterion.range)}` : ""}`;
    case "excel_table":
      return criterion.exists === false
        ? `${subjectOf(criterion.range, "Bảng")} không còn là Table`
        : `${subjectOf(criterion.range, "Bảng")} là Table${detail ? ` (${detail})` : ""}`;
    case "pivot_table":
      return criterion.exists === false
        ? `Không còn PivotTable${text(criterion.range) ? ` ở ${text(criterion.range)}` : ""}`
        : `PivotTable${text(criterion.range) ? ` ở ${text(criterion.range)}` : ""}${detail ? ` (${detail})` : ""}`;
    case "autofilter":
      return `${subjectOf(criterion.range, "Bảng")} bật bộ lọc${detail ? ` (${detail})` : ""}`;
    case "visible_rows":
      return `${subjectOf(criterion.range, "Bảng")} hiện đúng các dòng sau lọc`;
    case "sorted_by":
      return `${subjectOf(criterion.range, "Bảng")} sắp xếp${detail ? ` ${detail}` : ""}`;
    case "sheet_exists":
      return `Có trang tính khớp “${text(criterion.name_pattern) || "…"}”`;
    case "chart":
      return `Có biểu đồ${detail ? ` (${detail})` : ""}`;
    case "page_setup":
      return `Thiết lập trang in${detail ? ` (${detail})` : ""}`;
    case "header_footer":
      return `Đầu/cuối trang${detail ? ` (${detail})` : ""}`;
    case "header_footer_empty":
      return `Đã xóa nội dung ở ${detail || "đầu/cuối trang"}`;
    case "printed_to_pdf":
      return `Học viên đã in ra PDF${detail ? ` (${detail})` : ""}`;
    case "range_selected":
      return `Đã chọn đúng ${subject.toLowerCase()}`;
    case "dialog_opened":
      return `Đã mở hộp thoại ${detail}`;
    case "actions_done":
      return "Đã làm đủ chuỗi thao tác";
    case "learner_answer":
      return detail ? `Trả lời câu hỏi (đáp án: ${detail})` : "Trả lời câu hỏi trên Desktop";
    default:
      return summarizeCriterion(criterion);
  }
}
