import { PageHeader } from "@/components/PageHeader";
import { useCurrentUser } from "@/features/auth/authContext";

const WORKFLOW = [
  "Tải giáo trình (PDF, DOCX) để tra cứu khi chuẩn bị bài.",
  "Tạo bài tập với file đề, file đáp án và trang tính mở đầu.",
  "Mở kịch bản đã lưu, kiểm từng bước trên file đề và đáp án rồi gửi duyệt.",
  "Phát hành và tải file đề đã nhúng mã bài để phát cho học viên.",
  "Giao bài cho lớp (trang Lớp học): học viên được giao mới thấy bài trong ứng dụng gia sư.",
];

export function HomePage() {
  const user = useCurrentUser();
  return (
    <>
      <PageHeader
        title={`Xin chào, ${user.full_name}`}
        subtitle="Quy trình chuẩn bị một bài thực hành có gia sư"
      />
      <ol className="workflow">
        {WORKFLOW.map((text) => (
          <li key={text}>{text}</li>
        ))}
      </ol>
    </>
  );
}
