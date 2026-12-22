/**
 * Nhắc các bước chỉ dựa vào nút Đã xong (GĐ3 bước 3.5): gia sư không biết học viên làm đúng hay chưa. Không
 * chặn lưu hay gửi duyệt, vì bước chỉ quan sát (đọc, nhìn) là hợp lệ.
 */
export function NoAutoCheckNotice({
  steps,
  onOpen,
}: {
  steps: { index: number; title: string }[];
  /** Có thì mỗi bước có nút mở bước đó để thêm khối Kiểm chứng. */
  onOpen?: (index: number) => void;
}) {
  if (steps.length === 0) return null;
  return (
    <div className="alert alert--warning" role="region" aria-label="Bước chưa có kiểm chứng tự động">
      <strong className="alert__title">
        {steps.length} bước chưa có kiểm chứng tự động: học viên chỉ bấm Đã xong.
      </strong>
      <ul>
        {steps.map(({ index, title }) => (
          <li key={index}>
            Bước {index + 1} “{title}”
            {onOpen && (
              <>
                {" "}
                <button type="button" className="btn btn--small" onClick={() => onOpen(index)}>
                  Mở bước
                </button>
              </>
            )}
          </li>
        ))}
      </ul>
      <p className="small">
        Thêm khối Kiểm chứng hoặc Điểm kiểm tra nếu bước có kết quả trên trang tính; bước chỉ để đọc, quan sát
        thì giữ nguyên.
      </p>
    </div>
  );
}
