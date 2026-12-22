/**
 * Độ phủ biểu mẫu (GĐ7 bước 7.4): mỗi trường và loại của lược đồ kịch bản v1 soạn ở đâu trên trang soạn, hoặc do
 * hệ thống sinh ra. `formCoverage.test.ts` liệt kê lược đồ (`schemaFields`) và đối chiếu với bảng này: thêm trường
 * hay loại mới vào lược đồ mà chưa khai báo ở đây (chưa có biểu mẫu) thì CI đỏ; khai báo thừa (lược đồ đã bỏ) cũng
 * đỏ. Tham số của từng loại điều kiện chấm đối chiếu thẳng với danh mục tiêu chí (`criteriaCatalog.ts`).
 */
import type { StepNodeKind } from "./stepContentNodes";

export type Coverage =
  /** Giảng viên nhập trên phần này của trang soạn; `block` là khối trên sơ đồ nội dung của bước. */
  | { form: string; block?: StepNodeKind }
  /** Hệ thống gắn hoặc bộ biên dịch sinh ra từ phần giảng viên nhập; không nhập tay. */
  | { system: string };

/** Mẫu đường dẫn như `schemaFields`: khớp đúng, hoặc kết thúc bằng `*` để gồm mọi trường con. */
export const FORM_COVERAGE: Record<string, Coverage> = {
  // ------------------------------------------------------------ cả bài
  schema_version: { system: "Bộ biên dịch ghi phiên bản lược đồ." },
  revision: { system: "Backend đánh số lần lưu phiên bản." },
  exercise: { form: "Tổng quan bài" },
  "exercise.id": { system: "Backend gắn mã của bài khi biên dịch." },
  "exercise.title": { form: "Tổng quan bài: Tên bài" },
  "exercise.summary": { form: "Tổng quan bài: Tóm tắt cho học viên" },
  "exercise.skills": { form: "Tổng quan bài: Kỹ năng của bài" },
  "exercise.sheet": {
    system:
      "Trang tính chọn khi tạo bài; hiện chỉ đọc ở Tổng quan bài (trang của bước theo nhóm trang tính).",
  },
  meta: { system: "Nguồn gốc kịch bản, giữ nguyên khi chuyển ngược." },
  "meta.origin": { system: "Backend ghi nguồn tạo (giảng viên, AI)." },
  "meta.model": { system: "Mô hình LLM đã sinh kịch bản (luồng AI)." },
  "meta.generated_at": { system: "Thời điểm sinh kịch bản (luồng AI)." },
  "meta.notes": { form: "Tổng quan bài: Ghi chú cho người duyệt" },
  references: { form: "Nguồn trích dẫn" },
  "references[].id": { system: "Trình soạn đặt mã ref_<n> khi thêm nguồn." },
  "references[].kind": { form: "Nguồn trích dẫn: Loại nguồn" },
  "references[].title": { form: "Nguồn trích dẫn: Tên nguồn" },
  "references[].location": { form: "Nguồn trích dẫn: Vị trí" },
  "references[].quote": { form: "Nguồn trích dẫn: Đoạn trích" },
  "global_checks*": { form: "Điều kiện toàn bài (loại đối chiếu với GLOBAL_CHECK_TYPES)" },
  "completion*": { form: "Màn hình hoàn thành: lời chúc, tiêu chí chọn bước theo tên" },
  "sheet_groups*": { form: "Danh sách bước: nhóm trang tính, thứ tự bước trong nhóm" },

  // ------------------------------------------------------------ bước
  steps: { form: "Danh sách bước: Thêm bước, đổi thứ tự, xóa bước" },
  "steps[].id": { system: "Trình soạn đặt mã bước khi thêm." },
  "steps[].title": { form: "Thêm bước / Sửa bước: Tên bước" },
  "steps[].task": { form: "Khối Lời nhắn cho học viên (yêu cầu chính của bước)", block: "notice" },
  "steps[].task_anchor*": { form: "Khối Lời nhắn cho học viên: vị trí hiển thị", block: "notice" },
  "steps[].notices*": { form: "Khối Lời nhắn cho học viên: nội dung, vị trí hiển thị", block: "notice" },
  "steps[].skills": { form: "Kỹ năng của bước" },
  "steps[].reference_ids": { form: "Gợi ý 4 cấp: Nguồn trích dẫn của bước" },
  "steps[].targets": { system: "Bộ biên dịch gom vùng mục tiêu từ khối Chọn vùng, công thức, chức năng." },
  "steps[].targets.sheet": { system: "Trang tính của nhóm, ghi khi bước không có vùng ô." },
  "steps[].targets.cells*": { form: "Khối Chọn vùng: vùng, vai trò, tên gọi", block: "range" },
  "steps[].targets.ui*": { form: "Khối Chọn chức năng: nút lệnh Excel, tên gọi", block: "function" },
  "steps[].checks*": {
    form: "Khối Kiểm chứng kết quả và Điểm kiểm tra (loại và tham số đối chiếu với danh mục tiêu chí)",
    block: "verify",
  },
  "steps[].checkpoints": { form: "Khối Điểm kiểm tra", block: "checkpoint" },
  "steps[].checkpoints[].after": { system: "Bộ biên dịch tính theo vị trí khối Điểm kiểm tra trong luồng." },
  "steps[].checkpoints[].checks": {
    form: "Khối Điểm kiểm tra: tiêu chí, điều kiện dùng thêm",
    block: "checkpoint",
  },
  "steps[].checkpoints[].pass_message": { form: "Khối Điểm kiểm tra: câu báo khi đạt", block: "checkpoint" },
  "steps[].checkpoints[].fail_message": {
    form: "Khối Điểm kiểm tra: câu dẫn sửa khi chưa đạt",
    block: "checkpoint",
  },
  "steps[].operation*": { form: "Khối Thao tác cấu trúc", block: "operation" },
  "steps[].feedback*": { form: "Phản hồi khi sai" },
  "steps[].signals*": { form: "Khi nào gia sư tự lên tiếng" },

  // Luồng thao tác: mỗi loại thao tác do một khối sinh ra; câu dẫn `text` là ô Lời dẫn của khối
  "steps[].guide": { system: "Bộ biên dịch dựng luồng thao tác theo thứ tự khối." },
  "steps[].guide[]{action=select_sheet}*": { form: "Khối Chọn trang tính", block: "sheet" },
  "steps[].guide[]{action=add_sheet}*": {
    form: "Khối Chọn trang tính, tùy chọn Thêm trang tính mới",
    block: "sheet",
  },
  "steps[].guide[]{action=select_cells}*": { form: "Khối Chọn vùng", block: "range" },
  "steps[].guide[]{action=select}*": { form: "Khối Chọn cột/dòng", block: "lines" },
  "steps[].guide[]{action=click|observe}*": {
    form: "Khối Chọn chức năng (bấm hoặc quan sát)",
    block: "function",
  },
  "steps[].guide[]{action=enter_formula}*": { form: "Khối Nhập công thức", block: "formula" },
  "steps[].guide[]{action=fill}*": { form: "Khối Sao chép công thức", block: "fill" },
  "steps[].guide[]{action=dialog}*": { form: "Khối Trong hộp thoại", block: "dialog" },

  // Gợi ý 4 cấp
  "steps[].hints": { form: "Gợi ý 4 cấp" },
  "steps[].hints[0].level": { system: "Cấp theo vị trí." },
  "steps[].hints[1].level": { system: "Cấp theo vị trí." },
  "steps[].hints[2].level": { system: "Cấp theo vị trí." },
  "steps[].hints[3].level": { system: "Cấp theo vị trí." },
  "steps[].hints[0].text": { form: "Gợi ý 4 cấp: lời gợi ý cấp 1" },
  "steps[].hints[1].text": { form: "Gợi ý 4 cấp: lời gợi ý cấp 2" },
  "steps[].hints[2].text": { form: "Gợi ý 4 cấp: lời gợi ý cấp 3" },
  "steps[].hints[3].text": { form: "Gợi ý 4 cấp: lời gợi ý cấp 4" },
  "steps[].hints[0].reference_ids": { form: "Gợi ý 4 cấp: nguồn trích dẫn của cấp 1" },
  "steps[].hints[1].reference_ids": { form: "Gợi ý 4 cấp: nguồn trích dẫn của cấp 2" },
  "steps[].hints[2].reference_ids": { form: "Gợi ý 4 cấp: nguồn trích dẫn của cấp 3" },
  "steps[].hints[3].reference_ids": { form: "Gợi ý 4 cấp: nguồn trích dẫn của cấp 4" },
  "steps[].hints[2].highlight*": { form: "Gợi ý cấp 3: vị trí cần khoanh (tự sinh hoặc tự chọn)" },
  "steps[].hints[3].actions": { form: "Gợi ý cấp 4: các thao tác (tự sinh hoặc tự soạn)" },
  "steps[].hints[3].alternative": { form: "Gợi ý cấp 4: cách làm khác" },
  "steps[].hints[3].guide*": { system: "Bộ biên dịch dựng từ khối của bước như steps[].guide." },
};

/** Loại điều kiện do khối sinh ra, không chọn trong danh mục tiêu chí: tham số → khối nhập nó. */
export const CHECKS_FROM_BLOCKS: Record<string, { block: StepNodeKind; params: Record<string, string> }> = {
  observation_only: {
    block: "confirm",
    params: { confirm_text: "Khối Học viên bấm Đã xong: câu nhắc cạnh nút Đã xong" },
  },
};

/** Một ô của biểu mẫu tiêu chí thay cho nhiều tham số của lược đồ (ô Dòng/cột ghi `rows` hoặc `cols`). */
export const FIELD_KIND_PARAMS: Record<string, string[]> = { axis: ["rows", "cols"] };

/** Mẫu khớp đường dẫn: đúng, hoặc tiền tố khi mẫu kết thúc bằng `*`. */
export function matches(pattern: string, path: string): boolean {
  return pattern.endsWith("*") ? path.startsWith(pattern.slice(0, -1)) : pattern === path;
}
