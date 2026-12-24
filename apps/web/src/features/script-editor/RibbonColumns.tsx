import { useEffect, useRef } from "react";

import {
  type CatalogLanguage,
  findRibbonTab,
  sameRibbonCommand,
  type RibbonGroup,
  type RibbonNode,
  RIBBON_TABS,
  ribbonLabel,
  TAB_CATEGORY_LABELS,
} from "./ribbonCatalog";

import "./ribbonPicker.css";

/** Vị trí đang duyệt: thẻ › nhóm › chuỗi chức năng đã mở (theo khóa mục). */
export interface RibbonBrowse {
  tabId: string | null;
  groupId: string | null;
  path: string[];
}

interface ColumnItem {
  key: string;
  labelVi: string;
  labelEn: string;
  /** Có cột con mở ra bên phải khi bấm. */
  opens: boolean;
  count?: number;
  verified?: boolean;
  /** Tiêu đề nhỏ phía trên mục (dùng để chia loại thẻ). */
  section?: string;
}

function resolvePath(group: RibbonGroup | undefined, keys: string[]): RibbonNode[] {
  const result: RibbonNode[] = [];
  let level = group?.nodes ?? [];
  for (const key of keys) {
    const found = level.find((n) => n.key === key);
    if (!found) break;
    result.push(found);
    level = found.children;
  }
  return result;
}

function Column({
  title,
  items,
  activeKey,
  selectedKey,
  lang,
  disabled,
  onPick,
}: {
  title: string;
  items: ColumnItem[];
  activeKey: string | null;
  selectedKey?: string | null;
  lang: CatalogLanguage;
  disabled?: boolean;
  onPick: (key: string) => void;
}) {
  return (
    <section className="ribbon-cols__col">
      <h4 className="ribbon-cols__title">{title}</h4>
      <div className="ribbon-cols__list" role="listbox" aria-label={title}>
        {items.map((item) => {
          const active = item.key === activeKey;
          const selected = item.key === selectedKey;
          const secondary = lang === "both" && item.labelEn !== item.labelVi ? item.labelEn : null;
          return (
            <div key={item.key} className="ribbon-cols__entry">
              {item.section && <p className="ribbon-cols__section">{item.section}</p>}
              <button
                type="button"
                role="option"
                aria-selected={active || selected}
                className="ribbon-cols__item"
                data-active={active ? "true" : "false"}
                data-selected={selected ? "true" : "false"}
                disabled={disabled}
                onClick={() => onPick(item.key)}
              >
                <span className="ribbon-cols__text">
                  <span className="ribbon-cols__name">{ribbonLabel(item, lang)}</span>
                  {secondary && <span className="ribbon-cols__en">{secondary}</span>}
                </span>
                {item.verified && (
                  <span className="ribbon-cols__verified" title="Đã kiểm trên Excel thật">
                    ✓
                  </span>
                )}
                {item.count !== undefined && <span className="ribbon-cols__count">{item.count}</span>}
                {item.opens && (
                  <span className="ribbon-cols__arrow" aria-hidden="true">
                    ›
                  </span>
                )}
              </button>
            </div>
          );
        })}
      </div>
    </section>
  );
}

/**
 * Bộ chọn nút lệnh dạng cột nối tiếp: Thẻ › Nhóm › Chức năng › Chức năng con...
 * Bấm một mục để mở cột kế tiếp; bấm chức năng để chọn nó cho khối.
 */
export function RibbonColumns({
  browse,
  lang,
  selectedControl,
  selectedTab,
  readOnly = false,
  onBrowse,
  onPick,
}: {
  browse: RibbonBrowse;
  lang: CatalogLanguage;
  selectedControl: string;
  selectedTab?: string;
  readOnly?: boolean;
  onBrowse: (next: RibbonBrowse) => void;
  onPick: (node: RibbonNode) => void;
}) {
  const scrollerRef = useRef<HTMLDivElement | null>(null);
  const tab = browse.tabId ? findRibbonTab(browse.tabId) : undefined;
  const group = tab?.groups.find((g) => g.id === browse.groupId);
  const opened = resolvePath(group, browse.path);
  const depth = (tab ? 1 : 0) + (group ? 1 : 0) + opened.filter((n) => n.children.length > 0).length;

  // Luôn kéo tới cột mới nhất ở bên phải.
  useEffect(() => {
    const el = scrollerRef.current;
    if (el) el.scrollLeft = el.scrollWidth;
  }, [depth]);

  const isPicked = (n: RibbonNode) =>
    sameRibbonCommand(n.id, selectedControl) && (!selectedTab || !n.tab || n.tab === selectedTab);

  const tabItems: ColumnItem[] = RIBBON_TABS.map((t, index) => {
    const startsSection = RIBBON_TABS[index - 1]?.category !== t.category;
    const [vi, en] = TAB_CATEGORY_LABELS[t.category];
    const section = startsSection ? ribbonLabel({ labelVi: vi, labelEn: en }, lang) : undefined;
    return { key: t.id, labelVi: t.labelVi, labelEn: t.labelEn, opens: true, section };
  });

  const nodeItems = (list: RibbonNode[]): ColumnItem[] =>
    list.map((n) => ({
      key: n.key,
      labelVi: n.labelVi,
      labelEn: n.labelEn,
      opens: n.children.length > 0,
      count: n.children.length > 0 ? n.children.length : undefined,
      verified: n.verified,
    }));

  const levels: { parent: RibbonNode | null; list: RibbonNode[] }[] = [];
  if (group) {
    levels.push({ parent: null, list: group.nodes });
    for (const n of opened) {
      if (n.children.length > 0) levels.push({ parent: n, list: n.children });
    }
  }

  function pickNode(level: number, list: RibbonNode[], key: string) {
    const found = list.find((n) => n.key === key);
    if (!found) return;
    onBrowse({ ...browse, path: [...browse.path.slice(0, level), key] });
    if (!readOnly) onPick(found);
  }

  return (
    <div className="ribbon-cols" ref={scrollerRef}>
      <Column
        title={lang === "en" ? "Tab" : "Thẻ"}
        items={tabItems}
        activeKey={browse.tabId}
        lang={lang}
        onPick={(key) => onBrowse({ tabId: key, groupId: null, path: [] })}
      />
      {tab && (
        <Column
          title={`${lang === "en" ? "Group" : "Nhóm"} · ${ribbonLabel(tab, lang)}`}
          items={tab.groups.map((g) => ({
            key: g.id,
            labelVi: g.labelVi,
            labelEn: g.labelEn,
            opens: true,
            count: g.total,
          }))}
          activeKey={browse.groupId}
          lang={lang}
          onPick={(key) => onBrowse({ ...browse, groupId: key, path: [] })}
        />
      )}
      {levels.map(({ parent, list }, level) => {
        const active = opened[level]?.key ?? null;
        const picked = list.find(isPicked)?.key ?? null;
        const title = parent
          ? `${lang === "en" ? "Inside" : "Bên trong"} · ${ribbonLabel(parent, lang)}`
          : `${lang === "en" ? "Command" : "Chức năng"} · ${group ? ribbonLabel(group, lang) : ""}`;
        return (
          <Column
            key={parent?.key ?? "root"}
            title={title}
            items={nodeItems(list)}
            activeKey={active}
            selectedKey={picked}
            lang={lang}
            disabled={readOnly}
            onPick={(key) => pickNode(level, list, key)}
          />
        );
      })}
      {!tab && <p className="ribbon-cols__hint muted small">Chọn một thẻ để xem các nhóm lệnh.</p>}
      {tab && !group && <p className="ribbon-cols__hint muted small">Chọn một nhóm để xem chức năng.</p>}
    </div>
  );
}
