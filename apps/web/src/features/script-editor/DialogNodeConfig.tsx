import { Field } from "@/components/Field";

import {
  DIALOGS,
  type DialogControl,
  dialogInstruction,
  displayName,
  findDialog,
  findDialogControl,
  findDialogTab,
} from "./dialogCatalog";
import type { NodeField } from "./saveReadiness";
import type { DialogNode } from "./stepContentNodes";

/** Một dòng trong ô chọn điều khiển: nhãn tiếng Việt — tên Excel hiện (đổi theo ngôn ngữ giao diện Office). */
function controlOption(control: DialogControl, info: { controls: DialogControl[] }): string {
  const after = control.after ? info.controls.find((c) => c.id === control.after) : undefined;
  const shown = after ? ` (hiện sau khi ${after.label.toLowerCase()})` : "";
  return `${control.label} — ${displayName(control.uia_names)}${shown}`;
}

/**
 * Khối Trong hộp thoại (GĐ6 bước 6.3): chọn hộp thoại, tab và điều khiển từ danh mục dùng chung với excel_core
 * (`data/dialogs.json`). Desktop khoanh điều khiển khi hộp thoại đang mở; chưa mở thì chỉ về nút mở trên Ribbon.
 */
export function DialogNodeConfig({
  node,
  errors,
  readOnly,
  onChange,
}: {
  node: DialogNode;
  errors: Partial<Record<NodeField, string>>;
  readOnly: boolean;
  onChange: (updated: DialogNode) => void;
}) {
  const info = findDialog(node.dialog);
  const control = findDialogControl(info, node.control);
  const tab = findDialogTab(info, node.tab || control?.tab);
  // Điều khiển của tab đang chọn (và các nút chung như OK, Cancel); chưa chọn tab thì mọi điều khiển theo tab
  const groups = (info?.tabs.length ? [...info.tabs, undefined] : [undefined])
    .filter((t) => !node.tab || t === undefined || t.id === node.tab)
    .map((t) => ({
      tab: t,
      controls: (info?.controls ?? []).filter((c) => (c.tab ?? undefined) === t?.id),
    }))
    .filter((group) => group.controls.length > 0);
  const fallback = dialogInstruction(node.dialog, node.tab || undefined, node.control || undefined);
  const opener = info?.openers[0];

  return (
    <div className="node-config">
      <header className="node-config__header">
        <div>
          <span className="node-config__badge">Trong hộp thoại</span>
          <h3>{control?.label ?? (tab ? `Mở tab ${tab.label}` : "Chọn điều khiển trong hộp thoại")}</h3>
          <p className="muted small">
            Gia sư khoanh điều khiển ngay trong hộp thoại {info ? displayName(info.uia_names) : ""}; hộp thoại
            chưa mở hoặc đã đóng thì chỉ về nút mở
            {opener ? ` (${opener.control} trên thẻ ${opener.tab.replace(/^Tab/, "")})` : ""}. Nên đặt khối
            Chọn chức năng mở hộp thoại ngay trước.
          </p>
        </div>
      </header>
      <div className="node-config__grid">
        <div className="node-config__col">
          <Field label="Hộp thoại" error={node.dialog && !info ? errors.control : undefined}>
            {(props) => (
              <select
                {...props}
                className="input"
                disabled={readOnly}
                value={node.dialog}
                onChange={(event) => onChange({ ...node, dialog: event.target.value, tab: "", control: "" })}
              >
                {!info && <option value={node.dialog}>(Chưa chọn)</option>}
                {DIALOGS.map((dialog) => (
                  <option key={dialog.id} value={dialog.id}>
                    {dialog.label} — {displayName(dialog.uia_names)}
                  </option>
                ))}
              </select>
            )}
          </Field>
          {info && info.tabs.length > 0 && (
            <Field label="Tab" hint="Để trống: lấy tab của điều khiển.">
              {(props) => (
                <select
                  {...props}
                  className="input"
                  disabled={readOnly}
                  value={node.tab}
                  onChange={(event) => {
                    const next = event.target.value;
                    const keep = control && (!next || control.tab === undefined || control.tab === next);
                    onChange({ ...node, tab: next, control: keep ? node.control : "" });
                  }}
                >
                  <option value="">(Theo điều khiển)</option>
                  {info.tabs.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.label} — {displayName(t.uia_names)}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          )}
          <Field label="Điều khiển" error={errors.control}>
            {(props) => (
              <select
                {...props}
                className="input"
                disabled={readOnly || !info}
                value={node.control}
                onChange={(event) => onChange({ ...node, control: event.target.value })}
              >
                <option value="">{info?.tabs.length ? "(Chỉ mở tab)" : "(Chưa chọn)"}</option>
                {groups.map((group) => (
                  <optgroup
                    key={group.tab?.id ?? "-"}
                    label={group.tab ? `Tab ${group.tab.label}` : "Mọi tab"}
                  >
                    {group.controls.map((c) => (
                      <option key={c.id} value={c.id}>
                        {info ? controlOption(c, info) : c.label}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            )}
          </Field>
        </div>
        <div className="node-config__col">
          <Field
            label="Lời dẫn"
            hint={fallback ? `Để trống: “${fallback}”` : undefined}
            error={errors.message}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(event) => onChange({ ...node, instruction: event.target.value })}
                placeholder="Ví dụ: Đặt Decimal places là 2."
              />
            )}
          </Field>
        </div>
      </div>
    </div>
  );
}
