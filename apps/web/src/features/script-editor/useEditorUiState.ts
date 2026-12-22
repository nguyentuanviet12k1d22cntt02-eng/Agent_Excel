/**
 * Giữ state tạm thời của các hộp cấu hình trong phiên soạn (chữ đang gõ dở, từ khóa tìm kiếm,
 * công cụ mở rộng đang dùng, file chấm thử) để khi đổi thẻ, đổi khối hoặc mở rộng ngăn kéo không mất dữ liệu.
 */
import { useCallback, useState } from "react";

import type { CatalogLanguage } from "./ribbonCatalog";
import type { RibbonBrowse } from "./RibbonColumns";

export interface RibbonUiDraft {
  query: string;
  lang: CatalogLanguage;
  browse: RibbonBrowse;
}

export interface PassageSearchDraft {
  input: string;
  query: string;
}

export type CriteriaAddMode = "solution" | "function" | "manual";

/** Công cụ cần nhiều không gian (lưới Excel, duyệt nút lệnh, lấy tiêu chí từ đáp án) giữ qua lần mở rộng ngăn kéo. */
export type BlockToolState =
  | { kind: "sheet"; blockId: string; target: string }
  | { kind: "ribbon"; blockId: string }
  | { kind: "criteria"; blockId: string; mode: CriteriaAddMode; autoFetch?: boolean };

export interface EditorUiState {
  /** File bài làm đã chọn trong mục Chấm thử. */
  tryOutFile: File | null;
  setTryOutFile: (file: File | null) => void;
  /** Từ khóa tìm đoạn giáo trình trong Nguồn trích dẫn. */
  passageSearch: PassageSearchDraft;
  setPassageSearch: (next: PassageSearchDraft) => void;
  /** Bộ đệm chữ đang gõ dở theo khóa (ví dụ `lines:<blockId>:<axis>`, `formula:<blockId>`, `list:<key>`). */
  getTextDraft: (key: string) => string | undefined;
  setTextDraft: (key: string, value: string | undefined) => void;
  /** Trạng thái duyệt Ribbon theo mã khối. */
  getRibbonDraft: (blockId: string) => RibbonUiDraft | undefined;
  setRibbonDraft: (blockId: string, value: RibbonUiDraft) => void;
  /** Công cụ đang mở ở khối hiện tại (để bật ngay trong ngăn kéo 720px khi tự mở rộng). */
  blockTool: BlockToolState | null;
  setBlockTool: (tool: BlockToolState | null) => void;
  /** Các checkbox đã chọn ở "Lấy từ đáp án" theo mã khối. */
  getSolutionPicked: (blockId: string) => readonly string[];
  setSolutionPicked: (blockId: string, ids: readonly string[]) => void;
}

export function useEditorUiState(): EditorUiState {
  const [tryOutFile, setTryOutFile] = useState<File | null>(null);
  const [passageSearch, setPassageSearch] = useState<PassageSearchDraft>({ input: "", query: "" });
  const [textDrafts, setTextDrafts] = useState<Record<string, string>>({});
  const [ribbonDrafts, setRibbonDrafts] = useState<Record<string, RibbonUiDraft>>({});
  const [blockTool, setBlockTool] = useState<BlockToolState | null>(null);
  const [solutionPicked, setSolutionPickedState] = useState<Record<string, readonly string[]>>({});

  const getTextDraft = useCallback((key: string) => textDrafts[key], [textDrafts]);

  const setTextDraft = useCallback((key: string, value: string | undefined) => {
    setTextDrafts((previous) => {
      if (value === undefined) {
        if (!(key in previous)) return previous;
        return Object.fromEntries(Object.entries(previous).filter(([entryKey]) => entryKey !== key));
      }
      if (previous[key] === value) return previous;
      return { ...previous, [key]: value };
    });
  }, []);

  const getRibbonDraft = useCallback((blockId: string) => ribbonDrafts[blockId], [ribbonDrafts]);

  const setRibbonDraft = useCallback((blockId: string, value: RibbonUiDraft) => {
    setRibbonDrafts((previous) => ({ ...previous, [blockId]: value }));
  }, []);

  const getSolutionPicked = useCallback((blockId: string) => solutionPicked[blockId] ?? [], [solutionPicked]);

  const setSolutionPicked = useCallback((blockId: string, ids: readonly string[]) => {
    setSolutionPickedState((previous) => ({ ...previous, [blockId]: ids }));
  }, []);

  return {
    tryOutFile,
    setTryOutFile,
    passageSearch,
    setPassageSearch,
    getTextDraft,
    setTextDraft,
    getRibbonDraft,
    setRibbonDraft,
    blockTool,
    setBlockTool,
    getSolutionPicked,
    setSolutionPicked,
  };
}
