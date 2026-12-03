import { useEffect, useState } from "react";
import { useNavigate } from "react-router";

import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Field } from "@/components/Field";
import { Modal } from "@/components/Modal";
import { useExercises } from "@/features/materials/materialsApi";

import type { AuthoringDoc } from "./authoring";
import { useAuthoringTransferPreview } from "./scriptApi";
import { describeLocation, editable, type TransferPreview, type TransferSource } from "./transfer";

type Maps = { sheet_map: Record<string, string>; range_map: Record<string, string> };
const NO_CHANGES: Maps = { sheet_map: {}, range_map: {} };

/** Bỏ các chỗ để trống (ô đang xóa dở, "Giữ nguyên") trước khi gửi. */
const filled = (map: Record<string, string>) => Object.fromEntries(Object.entries(map).filter(([, v]) => v));
const cleaned = (maps: Maps): Maps => ({
  sheet_map: filled(maps.sheet_map),
  range_map: filled(maps.range_map),
});

const LEVEL_LABEL = { error: "Lỗi", warning: "Cảnh báo" } as const;

/**
 * Đưa tài liệu soạn của bài khác vào bài này (GĐ9 bước 9.2): Backend rà trên file đề, đáp án của bài này và báo
 * từng chỗ lệch (trang tính không có, vùng ngoài vùng dữ liệu). Giảng viên đổi trang tính, sửa từng địa chỉ rồi
 * "Kiểm lại"; hết lỗi mới áp dụng được. Áp dụng thay bản đang soạn (hoàn tác được).
 */
export function TransferDialog({
  exerciseId,
  source,
  hasSteps,
  onApply,
  onClose,
}: {
  exerciseId: string;
  source: TransferSource;
  hasSteps: boolean;
  onApply: (doc: AuthoringDoc) => void;
  onClose: () => void;
}) {
  const check = useAuthoringTransferPreview(exerciseId);
  const [maps, setMaps] = useState<Maps>(NO_CHANGES);
  // Các chỗ sửa của lần rà gần nhất (khác `maps` thì kết quả đang hiện đã cũ)
  const [checked, setChecked] = useState(JSON.stringify(NO_CHANGES));
  const [confirm, setConfirm] = useState(false);
  // Giữ kết quả lần rà trước trong lúc rà lại (dữ liệu của useMutation về rỗng khi gọi lại)
  const [result, setResult] = useState<TransferPreview | null>(null);
  const { mutate } = check;

  function run(next: Maps) {
    setChecked(JSON.stringify(cleaned(next)));
    mutate({ content: source.doc, ...cleaned(next) }, { onSuccess: setResult });
  }

  // Rà ngay khi mở (chưa đổi gì)
  useEffect(() => {
    mutate({ content: source.doc, ...NO_CHANGES }, { onSuccess: setResult });
  }, [mutate, source.doc]);

  const edited = checked !== JSON.stringify(cleaned(maps));
  const stale = edited || check.isPending;
  const errors = result?.locations.filter((loc) => loc.level === "error") ?? [];
  const warnings = (result?.locations.length ?? 0) - errors.length;
  const compileErrors = result?.issues.filter((issue) => issue.level === "error") ?? [];
  const targetSheets = result ? [...new Set([...result.starter_sheets, ...result.solution_sheets])] : [];
  const canApply = !!result && !stale && errors.length === 0;

  function setSheet(from: string, to: string) {
    const next = { ...maps, sheet_map: { ...maps.sheet_map, [from]: to } };
    setMaps(next);
    run(next); // đổi trang tính thì rà lại ngay
  }

  function setRange(path: string, value: string) {
    setMaps((current) => ({ ...current, range_map: { ...current.range_map, [path]: value } }));
  }

  function apply() {
    if (!result) return;
    if (hasSteps && !confirm) {
      setConfirm(true);
      return;
    }
    onApply(result.content);
  }

  if (confirm) {
    return (
      <ConfirmDialog
        title="Thay bản đang soạn?"
        confirmLabel="Thay bản đang soạn"
        danger
        onCancel={() => setConfirm(false)}
        onConfirm={apply}
      >
        <p>Bản đang soạn sẽ thành tài liệu soạn từ {source.label}. Có thể hoàn tác bằng ↶ Hoàn tác.</p>
      </ConfirmDialog>
    );
  }

  const edits = Object.keys(cleaned(maps).range_map).length;
  return (
    <Modal
      title="Rà trước khi đưa vào bài này"
      onClose={onClose}
      wide
      footer={
        <>
          <button type="button" className="btn" onClick={onClose}>
            Hủy
          </button>
          <button
            type="button"
            className="btn"
            disabled={check.isPending || (!edited && !check.isError)}
            onClick={() => run(maps)}
          >
            {check.isPending ? "Đang rà…" : "Kiểm lại"}
          </button>
          <button type="button" className="btn btn--primary" disabled={!canApply} onClick={apply}>
            Áp dụng vào bản đang soạn
          </button>
        </>
      }
    >
      <p className="small muted">
        Nguồn: {source.label}. Tên bài lấy theo bài này; các bước, khối, điều kiện giữ nguyên, chỉ đổi trang
        tính và địa chỉ theo chỗ sửa dưới đây.
      </p>
      <ErrorAlert error={check.error} title="Chưa rà được tài liệu soạn" />
      {result && (
        <>
          <fieldset className="transfer-sheets">
            <legend>Trang tính</legend>
            {result.source_sheets.map((sheet) => (
              <Field key={sheet} label={`“${sheet}” của nguồn thành`}>
                {(p) => (
                  <select
                    {...p}
                    value={maps.sheet_map[sheet] ?? ""}
                    disabled={check.isPending}
                    onChange={(e) => setSheet(sheet, e.target.value)}
                  >
                    <option value="">
                      Giữ nguyên{targetSheets.includes(sheet) ? "" : " (bài này không có)"}
                    </option>
                    {targetSheets
                      .filter((name) => name !== sheet)
                      .map((name) => (
                        <option key={name} value={name}>
                          {name}
                        </option>
                      ))}
                  </select>
                )}
              </Field>
            ))}
          </fieldset>
          <p className="small" aria-live="polite">
            {result.locations.length === 0
              ? "Không còn chỗ lệch với file đề, đáp án của bài này."
              : `${String(errors.length)} lỗi, ${String(warnings)} cảnh báo về trang tính và địa chỉ.`}
            {edits > 0 && ` Đã sửa ${String(edits)} địa chỉ.`}
            {edited && " Bấm “Kiểm lại” để rà các địa chỉ vừa sửa."}
          </p>
          {result.locations.length > 0 && (
            <ul className="transfer-list" aria-label="Chỗ lệch">
              {result.locations.map((loc) => (
                <li key={loc.path} className={`transfer-item transfer-item--${loc.level}`}>
                  <div>
                    <strong>{describeLocation(loc, result.content)}</strong>{" "}
                    <span className="node-config__badge">{LEVEL_LABEL[loc.level]}</span>
                    <p className="small">{loc.message}</p>
                  </div>
                  {editable(loc) && (
                    <Field label={`Địa chỉ mới (trang “${loc.sheet}”)`}>
                      {(p) => (
                        <input
                          {...p}
                          value={loc.path in maps.range_map ? maps.range_map[loc.path] : (loc.range ?? "")}
                          onChange={(e) => setRange(loc.path, e.target.value.trim())}
                        />
                      )}
                    </Field>
                  )}
                </li>
              ))}
            </ul>
          )}
          {compileErrors.length > 0 && (
            <div className="small">
              <p>
                Sau khi đưa vào, bản đang soạn còn {compileErrors.length} lỗi cần sửa trước khi lưu thành bản
                kịch bản:
              </p>
              <ul>
                {compileErrors.slice(0, 5).map((issue) => (
                  <li key={`${issue.path}:${issue.code}`}>{issue.message}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </Modal>
  );
}

/**
 * Chọn bài nhận khi sao chép một phiên bản sang bài khác (GĐ9 bước 9.2): mở trang soạn của bài đó với tài liệu
 * soạn của phiên bản; trang soạn rà trên workbook của bài nhận rồi mới áp dụng.
 */
export function CopyToExerciseDialog({
  source,
  currentExerciseId,
  onClose,
}: {
  source: TransferSource;
  currentExerciseId: string;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const exercises = useExercises(q);
  const others = exercises.data?.filter((item) => item.id !== currentExerciseId) ?? [];
  return (
    <Modal title="Sao chép sang bài khác" onClose={onClose} wide>
      <Field label="Tìm bài">
        {(p) => (
          <input
            {...p}
            type="search"
            value={q}
            placeholder="Mã hoặc tên bài"
            onChange={(e) => setQ(e.target.value)}
          />
        )}
      </Field>
      <p className="small muted">
        Trang soạn của bài nhận sẽ rà {source.label} trên file đề, đáp án của bài đó trước khi thay bản đang
        soạn.
      </p>
      <ErrorAlert error={exercises.error} />
      {exercises.isLoading && <p className="small muted">Đang tải bài…</p>}
      {exercises.data && others.length === 0 && <p className="small muted">Không có bài khác khớp.</p>}
      {others.length > 0 && (
        <ul className="template-list" aria-label="Các bài">
          {others.map((item) => (
            <li key={item.id} className="template-item">
              <div>
                <strong>{item.title}</strong>
                <p className="small muted">
                  {item.code} · trang “{item.sheet_name}”
                </p>
              </div>
              <div className="template-item__actions">
                <button
                  type="button"
                  className="btn btn--small btn--primary"
                  aria-label={`Sao chép sang ${item.title}`}
                  onClick={() =>
                    void navigate(`/exercises/${item.id}/compose`, { state: { transfer: source } })
                  }
                >
                  Chọn
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}
