import { Link } from "react-router";

import { EmptyState } from "@/components/EmptyState";

export function NotFoundPage() {
  return (
    <EmptyState
      title="Không có trang này"
      description="Đường dẫn có thể đã cũ hoặc gõ sai."
      action={
        <Link to="/" className="btn btn--primary">
          Về trang chính
        </Link>
      }
    />
  );
}
