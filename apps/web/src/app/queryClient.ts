import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "@/api/errors";

/** Lỗi do dữ liệu/quyền (4xx) thì gọi lại cũng vậy: không thử lại. Lỗi mạng, 502, 503 (máy chủ
 * đang khởi động lại) thử lại vài lần trong khoảng nửa phút; lỗi 5xx khác thử lại một lần. */
function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.status < 500) return false;
  return failureCount < (serverStarting(error) ? RESTART_RETRIES : 1);
}

const RESTART_RETRIES = 4;

function serverStarting(error: unknown): boolean {
  return error instanceof TypeError || (error instanceof ApiError && [502, 503, 504].includes(error.status));
}

/** 1, 2 rồi 4, 8, 15 giây. */
const retryDelay = (attempt: number) => Math.min(1000 * 2 ** attempt, 15_000);

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: shouldRetry, retryDelay, staleTime: 10_000, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  });
}
