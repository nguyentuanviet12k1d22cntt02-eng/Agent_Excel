/**
 * Đồng bộ tài liệu soạn với Backend (docs/thiet-ke/soan-thu-cong.md mục 7): tự lưu sau mỗi lần sửa, một yêu
 * cầu một lúc; mất mạng thì tự thử lại; tab khác đã lưu thì báo xung đột để giảng viên chọn. Không lưu gì trên
 * trình duyệt: tải lại trang là mở đúng bản trên máy chủ.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/api/errors";

import type { AuthoringDoc, AuthoringIssue } from "./authoring";
import { type AuthoringDraft, fetchDraft, putDraft } from "./scriptApi";

export const AUTOSAVE_DELAY_MS = 800;
export const RETRY_DELAY_MS = 3000;

/** saved: máy chủ đã có đúng nội dung đang thấy; dirty: có sửa chưa gửi; error: lần gửi lỗi, sẽ thử lại. */
export type SaveStatus = "saved" | "dirty" | "saving" | "error" | "conflict";

export interface DraftSync {
  doc: AuthoringDoc;
  status: SaveStatus;
  issues: AuthoringIssue[];
  compiledOk: boolean;
  savedAt: string | null;
  saveError: unknown;
  /** Sửa tài liệu (tự lưu sau AUTOSAVE_DELAY_MS). */
  update: (change: (doc: AuthoringDoc) => AuthoringDoc) => void;
  /** Gửi ngay phần chưa lưu; trả mã lần lưu hiện tại (null khi chưa lưu được). */
  flush: () => Promise<string | null>;
  /** Xung đột: lấy bản mới nhất trên máy chủ, bỏ phần đang sửa ở tab này. */
  reloadLatest: () => Promise<void>;
  /** Xung đột: ghi đè bản trên máy chủ bằng nội dung đang sửa ở tab này. */
  overwrite: () => Promise<void>;
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export function useDraftSync(
  exerciseId: string,
  initial: AuthoringDraft | null,
  emptyDoc: AuthoringDoc,
): DraftSync {
  const [doc, setDoc] = useState<AuthoringDoc>(initial?.content ?? emptyDoc);
  const [status, setStatus] = useState<SaveStatus>("saved");
  const [issues, setIssues] = useState<AuthoringIssue[]>(initial?.issues ?? []);
  const [compiledOk, setCompiledOk] = useState(initial?.compiled_ok ?? false);
  const [savedAt, setSavedAt] = useState<string | null>(initial?.updated_at ?? null);
  const [saveError, setSaveError] = useState<unknown>(null);
  // Giá trị mới nhất cho các hàm bất đồng bộ (không phụ thuộc lần vẽ)
  const docRef = useRef(doc);
  const tokenRef = useRef<string | null>(initial?.edit_token ?? null);
  const savedRef = useRef<AuthoringDoc | null>(initial?.content ?? null);
  const inflight = useRef<Promise<string | null> | null>(null);
  const statusRef = useRef(status);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);

  const applySaved = useCallback((saved: AuthoringDraft) => {
    tokenRef.current = saved.edit_token;
    savedRef.current = saved.content;
    setIssues(saved.issues);
    setCompiledOk(saved.compiled_ok);
    setSavedAt(saved.updated_at);
    setSaveError(null);
    setStatus(same(docRef.current, saved.content) ? "saved" : "dirty");
  }, []);

  const send = useCallback((): Promise<string | null> => {
    if (inflight.current) return inflight.current;
    const content = docRef.current;
    if (savedRef.current !== null && same(content, savedRef.current)) {
      // Sửa xong lại về đúng bản đã lưu (hoặc lần sửa không đổi nội dung): không cần gửi, chỉ cập nhật trạng thái
      setStatus("saved");
      return Promise.resolve(tokenRef.current);
    }
    setStatus("saving");
    const run = putDraft(exerciseId, content, tokenRef.current)
      .then((saved) => {
        applySaved(saved);
        return saved.edit_token;
      })
      .catch((error: unknown) => {
        setSaveError(error);
        setStatus(error instanceof ApiError && error.code === "script_draft_conflict" ? "conflict" : "error");
        return null;
      })
      .finally(() => {
        inflight.current = null;
      });
    inflight.current = run;
    return run;
  }, [exerciseId, applySaved]);

  const update = useCallback((change: (doc: AuthoringDoc) => AuthoringDoc) => {
    setDoc((current) => {
      const next = change(current);
      docRef.current = next;
      return next;
    });
    if (statusRef.current !== "conflict" && statusRef.current !== "saving") setStatus("dirty");
  }, []);

  // Tự lưu: sửa xong chờ một chút rồi gửi; lỗi mạng thì thử lại sau RETRY_DELAY_MS
  useEffect(() => {
    if (status !== "dirty" && status !== "error") return;
    const timer = window.setTimeout(
      () => void send(),
      status === "dirty" ? AUTOSAVE_DELAY_MS : RETRY_DELAY_MS,
    );
    return () => window.clearTimeout(timer);
  }, [status, doc, send]);

  // Lần gửi trước xong mà trong lúc đó đã sửa tiếp: gửi tiếp phần còn lại
  useEffect(() => {
    if (status === "saved" && savedRef.current !== null && !same(doc, savedRef.current)) setStatus("dirty");
  }, [status, doc]);

  const flush = useCallback(async () => {
    if (inflight.current) await inflight.current;
    if (statusRef.current === "conflict") return null;
    return send();
  }, [send]);

  const reloadLatest = useCallback(async () => {
    const latest = await fetchDraft(exerciseId);
    if (!latest) {
      tokenRef.current = null;
      savedRef.current = null;
      setStatus("dirty");
      return;
    }
    docRef.current = latest.content;
    setDoc(latest.content);
    applySaved(latest);
  }, [exerciseId, applySaved]);

  const overwrite = useCallback(async () => {
    const latest = await fetchDraft(exerciseId);
    tokenRef.current = latest?.edit_token ?? null;
    savedRef.current = latest?.content ?? null;
    setStatus("dirty");
    await send();
  }, [exerciseId, send]);

  return { doc, status, issues, compiledOk, savedAt, saveError, update, flush, reloadLatest, overwrite };
}
