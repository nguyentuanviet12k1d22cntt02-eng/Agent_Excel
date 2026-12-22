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
import { AdvancedSection, NodeFormHeader } from "./NodeFormParts";
import type { NodeField } from "./saveReadiness";
import type { DialogNode } from "./stepContentNodes";
import { hintWithRequired, useFieldReveal } from "./useFieldReveal";

/** Nhãn gọn trong ô chọn điều khiển để không bị cắt chữ ở cột 400px. */
function controlOption(control: DialogControl): string {
  return `${control.label} — ${displayName(control.uia_names)}`;
}

/**
 * Khối Trong hộp thoại (GĐ6 bước 6.3): chọn hộp thoại, tab và điều khiển từ danh mục dùng chung với excel_core
 * (`data/dialogs.json`). Desktop khoanh điều khiển khi hộp thoại đang mở; chưa mở thì chỉ về nút mở trên Ribbon.
 */
export function DialogNodeConfig({
  node,
  errors,
  readOnly,
  pristine = false,
  revealSignal = 0,
  onChange,
}: {
  node: DialogNode;
  errors: Partial<Record<NodeField, string>>;
  readOnly: boolean;
  pristine?: boolean;
  revealSignal?: number;
  onChange: (updated: DialogNode) => void;
}) {
  const { fieldState } = useFieldReveal(pristine, revealSignal);
  const controlField = fieldState("control", errors.control, !node.control && !node.tab);
  const info = findDialog(node.dialog);
  const control = findDialogControl(info, node.control);
  const tab = findDialogTab(info, node.tab || control?.tab);
  const afterControl = control?.after && info ? info.controls.find((c) => c.id === control.after) : undefined;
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
    <div className="node-form" data-readonly={readOnly ? "true" : undefined}>
      <NodeFormHeader
        kindLabel="Trong hộp thoại"
        title={control?.label ?? (tab ? `Mở tab ${tab.label}` : "Chọn điều khiển trong hộp thoại")}
        summary={`Gia sư khoanh điều khiển trong hộp thoại ${info ? displayName(info.uia_names) : "Excel"}.`}
        help={{
          label: "Cách hoạt động của khối Trong hộp thoại",
          content: info?.open_hint
            ? `Hộp thoại này không có nút Ribbon mở thẳng. Ghi cách mở vào lời dẫn: ${info.open_hint}`
            : `Nếu hộp thoại chưa mở hoặc đã đóng, gia sư sẽ chỉ về nút mở hộp thoại${
                opener ? ` (${opener.control} trên thẻ ${opener.tab.replace(/^Tab/, "")})` : ""
              }. Nên đặt khối Chọn chức năng mở hộp thoại ngay trước khối này.`,
        }}
      />

      <div className="node-form__body">
        <Field label="Hộp thoại" error={node.dialog && !info ? errors.control : undefined}>
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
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
          <Field label="Tab" hint="Để trống để lấy theo điều khiển.">
            {(props) => (
              <select
                {...props}
                className="input node-form__input--select"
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

        <Field
          label="Điều khiển"
          hint={hintWithRequired(
            controlField.needsFill,
            afterControl ? `Chỉ hiện sau khi ${afterControl.label.toLowerCase()}.` : undefined,
          )}
          error={controlField.error}
        >
          {(props) => (
            <select
              {...props}
              className="input node-form__input--select"
              disabled={readOnly || !info}
              value={node.control}
              onBlur={controlField.onBlur}
              onChange={(event) => onChange({ ...node, control: event.target.value })}
            >
              <option value="">{info?.tabs.length ? "(Chỉ mở tab)" : "(Chưa chọn)"}</option>
              {groups.map((group) => (
                <optgroup key={group.tab?.id ?? "-"} label={group.tab ? `Tab ${group.tab.label}` : "Mọi tab"}>
                  {group.controls.map((c) => (
                    <option key={c.id} value={c.id}>
                      {controlOption(c)}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          )}
        </Field>

        <AdvancedSection
          hasNonDefault={Boolean(node.instruction.trim())}
          hasError={Boolean(errors.message)}
          revealSignal={revealSignal}
        >
          <Field
            label="Lời dẫn"
            hint={fallback ? `Để trống: “${fallback}”` : undefined}
            error={errors.message}
          >
            {(props) => (
              <textarea
                {...props}
                className="input textarea node-form__input--text"
                rows={2}
                disabled={readOnly}
                value={node.instruction}
                onChange={(event) => onChange({ ...node, instruction: event.target.value })}
                placeholder="Ví dụ: Đặt Decimal places là 2."
              />
            )}
          </Field>
        </AdvancedSection>
      </div>
    </div>
  );
}
