import rawCatalog from "@excel-data/ribbon_catalog.json";
import { describe, expect, test } from "vitest";

import {
  findRibbonTab,
  locateRibbonCommand,
  type RibbonNode,
  RIBBON_TABS,
  searchRibbonCommands,
} from "./ribbonCatalog";

function group(tabId: string, groupId: string) {
  const found = findRibbonTab(tabId)?.groups.find((g) => g.id === groupId);
  if (!found) throw new Error(`Thiếu nhóm ${tabId}/${groupId}`);
  return found;
}

function child(list: RibbonNode[], id: string): RibbonNode {
  const found = list.find((n) => n.id === id);
  if (!found) throw new Error(`Thiếu ${id} trong [${list.map((n) => n.id).join(", ")}]`);
  return found;
}

describe("danh mục Ribbon phân cấp", () => {
  test("thẻ chính đủ và đúng thứ tự như Excel", () => {
    expect(RIBBON_TABS.filter((t) => t.category === "main").map((t) => t.labelEn)).toEqual([
      "File",
      "Home",
      "Insert",
      "Draw",
      "Page Layout",
      "Formulas",
      "Data",
      "Review",
      "View",
      "Automate",
      "Developer",
      "Help",
    ]);
  });

  test("có thẻ ngữ cảnh, menu chuột phải và lệnh ngoài Ribbon", () => {
    const ids = RIBBON_TABS.map((t) => t.id);
    expect(ids).toEqual(
      expect.arrayContaining([
        "TabTableToolsDesignExcel",
        "TabPivotTableToolsOptions",
        "TabChartToolsDesignNew",
        "TabPictureToolsFormat",
        "ContextMenus",
        "OffRibbon",
      ]),
    );
  });

  test("không sót mã lệnh nào của danh mục Excel", () => {
    const shown = new Set<string>();
    const visit = (list: RibbonNode[]) => {
      for (const n of list) {
        shown.add(n.id);
        visit(n.children);
      }
    };
    for (const tab of RIBBON_TABS) for (const g of tab.groups) visit(g.nodes);
    const controls = (rawCatalog as { controls: { id: string; kind?: string }[] }).controls;
    const missing = controls
      .filter((c) => !["tab", "group", "dialog"].includes(c.kind ?? ""))
      .filter((c) => !/^(TabSet|ContextMenu)/.test(c.id))
      .filter((c) => !(c.id.endsWith("_Dropdown") && shown.has(c.id.replace(/_Dropdown$/, ""))))
      .map((c) => c.id)
      .filter((id) => !shown.has(id));
    expect([...new Set(missing)]).toEqual([]);
  });

  test("gộp nhóm biến thể (Python, Power Query) thành một nhóm", () => {
    const formulas = findRibbonTab("TabFormulas")?.groups.map((g) => g.labelEn) ?? [];
    expect(formulas.filter((l) => l === "Python")).toHaveLength(1);
    const data = findRibbonTab("TabData")?.groups.map((g) => g.labelEn) ?? [];
    expect(data.filter((l) => l === "Get & Transform Data")).toHaveLength(1);
  });

  test("thẻ Trang đầu có đúng các nhóm theo thứ tự Ribbon", () => {
    const groups = findRibbonTab("TabHome")?.groups.map((g) => g.labelEn) ?? [];
    expect(groups).toEqual(expect.arrayContaining(["Sensitivity", "Add-ins", "Analysis"]));
    expect(groups.slice(0, 7)).toEqual([
      "Clipboard",
      "Font",
      "Alignment",
      "Number",
      "Styles",
      "Cells",
      "Editing",
    ]);
  });

  test("Định dạng › Ẩn và hiện › Ẩn cột lồng đúng 3 cấp trong nhóm Ô", () => {
    const format = child(group("TabHome", "GroupCells").nodes, "FormatCellsMenu");
    const hideUnhide = child(format.children, "HideUnhideMenu");
    expect(hideUnhide.children.map((n) => n.id)).toEqual(
      expect.arrayContaining(["ColumnsHide", "RowsHide", "ColumnsUnhide", "RowsUnhide"]),
    );
  });

  test("nút Dán vừa ở cấp nhóm vừa có menu chức năng con", () => {
    const clipboard = group("TabHome", "GroupClipboard").nodes;
    child(clipboard, "Paste");
    expect(child(clipboard, "PasteMenu").children.length).toBeGreaterThan(0);
  });

  test("menu mũi tên _Dropdown gộp vào menu gốc, không hiện riêng", () => {
    const cells = group("TabHome", "GroupCells").nodes;
    expect(cells.some((n) => n.id.endsWith("_Dropdown"))).toBe(false);
    expect(child(cells, "InsertCellstMenu").children.map((n) => n.id)).toContain("SheetRowsInsert");
  });

  test("nút mũi tên ghi được từ Excel vẫn mở đúng chỗ trong bộ chọn", () => {
    const hit = locateRibbonCommand("InsertCellstMenu_Dropdown", "TabHome");
    expect(hit?.node.id).toBe("InsertCellstMenu");
    expect(locateRibbonCommand("RefreshAllMenu_Dropdown", "TabData")?.node.id).toBe("RefreshAllMenu");
  });

  test("cùng một mã ở hai thẻ được giữ đúng thẻ khi tìm", () => {
    const tabs = searchRibbonCommands("Filter", "ALL", "ALL", "en", 200)
      .filter((h) => h.node.id === "Filter")
      .map((h) => h.tab.id);
    expect(tabs).toEqual(expect.arrayContaining(["TabHome", "TabData"]));
  });

  test("tìm kiếm trả về đường đi Thẻ › Nhóm › Chức năng cha", () => {
    const hit = searchRibbonCommands("Ẩn cột", "TabHome", "ALL", "vi").find(
      (h) => h.node.id === "ColumnsHide",
    );
    expect(hit?.group.id).toBe("GroupCells");
    expect(hit?.ancestors.map((n) => n.id)).toEqual(["FormatCellsMenu", "HideUnhideMenu"]);
  });
});

describe("mục menu con ghi nhận bằng chế độ ghi nhận UIA (GĐ6 bước 6.4)", () => {
  test("SUM nằm trong menu Math & Trig của nhóm thư viện hàm, đã kiểm trên Excel thật", () => {
    const hit = searchRibbonCommands("SUM", "TabFormulas", "ALL").find(
      (h) => h.node.id === "FunctionsMathTrigInsertGallery_SUM",
    );
    expect(hit?.group.id).toBe("GroupFunctionLibrary");
    expect(hit?.ancestors.map((a) => a.id)).toEqual(["FunctionsMathTrigInsertGallery"]);
    expect(hit?.node).toMatchObject({ kind: "menu_item", verified: true, labelEn: "SUM" });
  });

  test("mục menu chuột phải của ô nằm ở nhóm Ô của thẻ menu chuột phải", () => {
    const hit = locateRibbonCommand("CellMenu_FormatCells", undefined);
    expect(hit?.tab.category).toBe("context_menu");
    expect(hit?.group.id).toBe("ContextMenuCell");
    expect(hit?.node).toMatchObject({ verified: true, labelEn: "Format Cells..." });
  });
});
