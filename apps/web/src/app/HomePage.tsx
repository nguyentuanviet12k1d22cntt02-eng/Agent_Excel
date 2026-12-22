import { Link } from "react-router";

import { PageHeader } from "@/components/PageHeader";
import { ProgressSteps, type ProgressStepItem } from "@/components/ProgressSteps";
import { useCurrentUser } from "@/features/auth/authContext";

const PROGRESS_STEPS: readonly ProgressStepItem[] = [
  { id: "materials", label: "Chuẩn bị bài", state: "upcoming" },
  { id: "compose", label: "Soạn kịch bản", state: "upcoming" },
  { id: "preview", label: "Chạy thử", state: "upcoming" },
  { id: "publish", label: "Phát hành", state: "upcoming" },
  { id: "assign", label: "Giao cho lớp", state: "upcoming" },
];

const WORKFLOW = [
  {
    title: "Tải giáo trình",
    detail: "Tải giáo trình (PDF, DOCX) để tra cứu và trích dẫn khi soạn gợi ý cho từng bước.",
    to: "/textbooks",
    action: "Mở Giáo trình",
  },
  {
    title: "Tạo bài tập",
    detail: "Tải lên file đề, file đáp án đã lưu từ Excel và chọn trang tính mở đầu.",
    to: "/exercises/new",
    action: "Tạo bài tập",
  },
  {
    title: "Soạn kịch bản và kiểm tra",
    detail: "Soạn từng bước hướng dẫn, chạy kiểm trên file đề/đáp án, chạy thử trên Desktop rồi gửi duyệt.",
    to: "/exercises",
    action: "Xem danh sách bài tập",
  },
  {
    title: "Phát hành cho học viên",
    detail:
      "Bài đã phát hành hiện ngay trong ứng dụng Gia sư Excel; ai cài ứng dụng cũng thấy, không cần đăng nhập.",
    to: "/exercises",
    action: "Mở Bài tập",
  },
  {
    title: "Giao bài cho lớp",
    detail: "Giao bài và hạn nộp ở trang Lớp học cho học viên đăng nhập bằng tài khoản của lớp.",
    to: "/classes",
    action: "Mở Lớp học",
  },
] as const;

export function HomePage() {
  const user = useCurrentUser();
  return (
    <>
      <PageHeader
        title={`Xin chào, ${user.full_name}`}
        subtitle="Quy trình chuẩn bị một bài thực hành Excel có gia sư hướng dẫn."
        actions={
          <Link to="/exercises" className="btn btn--primary">
            Mở danh sách bài tập
          </Link>
        }
      />

      <section className="card card--narrow stack">
        <ProgressSteps steps={PROGRESS_STEPS} />
        <ol className="workflow">
          {WORKFLOW.map((step) => (
            <li key={step.title} className="workflow__item">
              <div className="workflow__copy">
                <strong>{step.title}</strong>
                <p className="muted small">{step.detail}</p>
              </div>
              <Link to={step.to} className="btn btn--small">
                {step.action}
              </Link>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}
