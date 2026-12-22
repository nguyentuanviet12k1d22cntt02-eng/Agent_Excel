import { useEffect, useState, type ReactNode } from "react";

import { Drawer } from "@/components/Drawer";

import { ExpandIcon } from "./components/EditorIcons";

import "./studio.css";

function useMediaMatch(query: string): boolean {
  const [matches, setMatches] = useState(() =>
    typeof window.matchMedia === "function" ? window.matchMedia(query).matches : false,
  );

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const media = window.matchMedia(query);
    const onChange = (event: MediaQueryListEvent) => setMatches(event.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, [query]);

  return matches;
}

export interface StudioLayoutProps {
  /** Thanh trên cố định (hàng thao tác + dải tiến trình). */
  topbar: (controls: { showLeftToggle: boolean; onOpenLeft: () => void }) => ReactNode;
  /** Cột trái: danh sách bước, Cả bài, Chấm thử. */
  left: ReactNode;
  /** Cột giữa: thẻ của bước đang chọn, Cả bài hoặc Chấm thử. */
  center: ReactNode;
  /** Cột phải: cấu hình khối đang chọn (chỉ truyền khi đang ở thẻ Nội dung). */
  right?: ReactNode;
  rightTitle?: string;
  /** Cho phép mở rộng cột phải thành ngăn kéo 720px. */
  rightExpandable?: boolean;
  /** Mở ngăn kéo cột phải trên màn hình <1280px (kiểm soát từ cha để "Đến chỗ sửa" tự mở được). */
  rightDrawerOpen: boolean;
  onRightDrawerOpenChange: (open: boolean) => void;
  /** Mở rộng cột phải thành ngăn kéo 720px. */
  rightExpanded: boolean;
  onRightExpandedChange: (expanded: boolean) => void;
  /** Đóng ngăn kéo cột trái khi người dùng chọn một mục trên màn hình <900px. */
  leftDrawerOpen: boolean;
  onLeftDrawerOpenChange: (open: boolean) => void;
}

/**
 * Khung 3 cột vừa khít 100vh: trang không cuộn, từng cột tự cuộn.
 * Dưới 1280px cột phải thành Drawer; dưới 900px cột trái cũng thành Drawer.
 */
export function StudioLayout({
  topbar,
  left,
  center,
  right,
  rightTitle = "Khối đang chọn",
  rightExpandable = true,
  rightDrawerOpen,
  onRightDrawerOpenChange,
  rightExpanded,
  onRightExpandedChange,
  leftDrawerOpen,
  onLeftDrawerOpenChange,
}: StudioLayoutProps) {
  const isCompactRight = useMediaMatch("(max-width: 1279px)");
  const isCompactLeft = useMediaMatch("(max-width: 899px)");
  const hasRight = right !== undefined && right !== null;

  return (
    <div className="studio">
      <div className="studio__top">
        {topbar({
          showLeftToggle: isCompactLeft,
          onOpenLeft: () => onLeftDrawerOpenChange(true),
        })}
      </div>

      <div className="studio__body">
        {!isCompactLeft && <div className="studio__left">{left}</div>}

        <div className="studio__center">
          <div className="studio__center-inner">{center}</div>
        </div>

        {hasRight && !isCompactRight && !rightExpanded && (
          <aside className="studio__right" aria-label={rightTitle}>
            <div className="studio__right-head">
              <span className="studio__right-title">{rightTitle}</span>
              {rightExpandable && (
                <button
                  type="button"
                  className="btn btn--ghost btn--small"
                  onClick={() => onRightExpandedChange(true)}
                  title="Mở rộng khung cấu hình ra ngăn kéo 720px"
                >
                  <ExpandIcon /> Mở rộng
                </button>
              )}
            </div>
            <div className="studio__right-body">{right}</div>
          </aside>
        )}
      </div>

      {isCompactLeft && (
        <Drawer
          open={leftDrawerOpen}
          side="left"
          size="narrow"
          title="Các bước"
          onClose={() => onLeftDrawerOpenChange(false)}
        >
          {left}
        </Drawer>
      )}

      {hasRight && rightExpanded && (
        <Drawer open side="right" size="wide" title={rightTitle} onClose={() => onRightExpandedChange(false)}>
          {right}
        </Drawer>
      )}

      {hasRight && isCompactRight && !rightExpanded && (
        <Drawer
          open={rightDrawerOpen}
          side="right"
          size="default"
          title={rightTitle}
          headerActions={
            rightExpandable ? (
              <button
                type="button"
                className="btn btn--ghost btn--small"
                onClick={() => onRightExpandedChange(true)}
              >
                <ExpandIcon /> Mở rộng
              </button>
            ) : undefined
          }
          onClose={() => onRightDrawerOpenChange(false)}
        >
          {right}
        </Drawer>
      )}
    </div>
  );
}
