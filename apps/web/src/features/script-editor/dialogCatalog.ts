/**
 * Danh mục hộp thoại Excel (GĐ6, spike S2) đọc thẳng từ dữ liệu dùng chung với excel_core
 * (`data/dialogs.json`, quyết định D5: chưa cần API `/catalog/dialogs`). Khối "Trong hộp thoại" (6.3) chọn
 * hộp thoại, tab, điều khiển từ đây; lời dẫn mặc định giống `dialog_instruction` của excel_core.
 */
import catalog from "@excel-data/dialogs.json";

export interface DialogTab {
  id: string;
  label: string;
  uia_names: string[];
}

export interface DialogControl {
  id: string;
  type: string;
  label: string;
  uia_names: string[];
  tab?: string;
  match?: "exact" | "prefix";
  within?: string;
  nth?: number;
  after?: string;
}

export interface DialogInfo {
  id: string;
  label: string;
  class_name: string;
  uia_names: string[];
  openers: { control: string; tab: string }[];
  tabs: DialogTab[];
  controls: DialogControl[];
  /** Trang File → Print: nằm trong cửa sổ Excel, không phải cửa sổ riêng. */
  embedded?: boolean;
  /** Cách mở khi không có nút Ribbon mở thẳng. */
  open_hint?: string;
}

export const DIALOGS: DialogInfo[] = catalog.dialogs as DialogInfo[];

const BY_ID = new Map(DIALOGS.map((info) => [info.id, info]));

export function findDialog(id: string | undefined): DialogInfo | undefined {
  return id ? BY_ID.get(id) : undefined;
}

export function findDialogTab(info: DialogInfo | undefined, id: string | undefined): DialogTab | undefined {
  return id ? info?.tabs.find((tab) => tab.id === id) : undefined;
}

export function findDialogControl(
  info: DialogInfo | undefined,
  id: string | undefined,
): DialogControl | undefined {
  return id ? info?.controls.find((control) => control.id === id) : undefined;
}

/** Động từ của lời dẫn theo loại điều khiển (như VERBS của excel_core/dialog_catalog.py). */
const VERBS: Record<string, string> = {
  ListItemControl: "chọn",
  RadioButtonControl: "chọn",
  MenuItemControl: "chọn",
  CheckBoxControl: "đánh dấu",
  ButtonControl: "bấm",
  ListControl: "chọn trong",
  MenuControl: "chọn trong",
};

/** Tên Excel hiện trên màn hình, bỏ dấu ":" cuối ("Category:" → "Category"). */
export function displayName(names: string[]): string {
  return (names[0] ?? "").trim().replace(/:$/, "").trim();
}

/** Lời dẫn mặc định: "Trong hộp thoại Format Cells, tab Number: chọn Currency."; null khi mã sai. */
export function dialogInstruction(
  dialogId: string | undefined,
  tabId: string | undefined,
  controlId: string | undefined,
): string | null {
  const info = findDialog(dialogId);
  if (!info || (!tabId && !controlId)) return null;
  const control = findDialogControl(info, controlId);
  if (controlId && !control) return null;
  if (tabId && !findDialogTab(info, tabId)) return null;
  if (control && tabId && control.tab !== undefined && control.tab !== tabId) return null;
  const tab = findDialogTab(info, tabId ?? control?.tab);
  const where = `Trong ${info.embedded ? "trang" : "hộp thoại"} ${displayName(info.uia_names)}`;
  if (!control) return tab ? `${where}, mở tab ${displayName(tab.uia_names)}.` : `${where}.`;
  const what = `${VERBS[control.type] ?? "đặt"} ${displayName(control.uia_names)}`;
  return tab ? `${where}, tab ${displayName(tab.uia_names)}: ${what}.` : `${where}: ${what}.`;
}
