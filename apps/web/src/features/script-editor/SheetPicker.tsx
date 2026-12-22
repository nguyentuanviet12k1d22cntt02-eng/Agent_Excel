/**
 * Chọn vùng ô trên lưới xem trước file đề hoặc file đáp án (bước 2.4): kéo chuột từ ô đầu tới ô cuối, hoặc bấm
 * ô đầu rồi ô cuối (dùng được bằng bàn phím: Tab tới ô, Enter). Ô nhập địa chỉ A1 ở biểu mẫu vẫn dùng song song.
 */
import { useEffect, useMemo, useRef, useState } from "react";

import { ErrorAlert } from "@/components/ErrorAlert";
import { HelpTip } from "@/components/HelpTip";
import { Loading } from "@/components/Loading";
import { cellAddress, colLetter, parseRange } from "@/lib/a1";

import { type PreviewFile, useSheetPreview } from "./scriptApi";

import "./sheetPicker.css";

/** Lưới hiện tối đa chừng này dòng, cột (API trả tối đa 200 × 30; lưới cuộn được). */
const GRID_ROWS = 60;
const GRID_COLS = 26;

interface Cell {
  c: number;
  r: number;
}

function toAddress(a: Cell, b: Cell): string {
  const [c1, c2] = [Math.min(a.c, b.c), Math.max(a.c, b.c)];
  const [r1, r2] = [Math.min(a.r, b.r), Math.max(a.r, b.r)];
  return c1 === c2 && r1 === r2 ? cellAddress(c1, r1) : `${cellAddress(c1, r1)}:${cellAddress(c2, r2)}`;
}

export function SheetPicker({
  exerciseId,
  sheet,
  range,
  readOnly,
  onPick,
  onClose,
}: {
  exerciseId: string;
  sheet: string;
  range: string;
  readOnly: boolean;
  onPick: (range: string) => void;
  onClose?: () => void;
}) {
  const [file, setFile] = useState<PreviewFile>("starter");
  const preview = useSheetPreview(exerciseId, file, sheet || undefined);
  // Kéo chuột: ô bắt đầu và ô đang trỏ tới (vùng hiện tạm, chốt khi thả chuột)
  const [drag, setDrag] = useState<{ from: Cell; to: Cell } | null>(null);
  // Bấm ô đầu rồi ô cuối (bàn phím, hoặc không kéo)
  const [anchor, setAnchor] = useState<Cell | null>(null);

  const texts = useMemo(
    () => new Map((preview.data?.cells ?? []).map((cell) => [cell.address, cell.text])),
    [preview.data?.cells],
  );
  const shown = drag ? parseRange(toAddress(drag.from, drag.to)) : parseRange(range.trim());
  // Chừa thêm dòng, cột trống quanh phần có dữ liệu: vùng làm bài thường là ô trống học viên sẽ nhập
  const rows = Math.min(Math.max((preview.data?.rows ?? 0) + 5, 20), GRID_ROWS);
  const cols = Math.min(Math.max((preview.data?.cols ?? 0) + 3, 10), GRID_COLS);
  const sheetNames = preview.data?.sheet_names ?? [];
  const wrongSheet = Boolean(sheet) && preview.data !== undefined && !sheetNames.includes(sheet);
  const box = parseRange(range.trim());
  const outside =
    box !== null && preview.data !== undefined && (box.r2 > preview.data.rows || box.c2 > preview.data.cols);

  // Lưới mở ở dưới ô nhập nên thường nằm dưới mép cột: cuộn tới lưới khi vừa tải xong
  const scrollRef = useRef<HTMLDivElement>(null);
  const gridReady = preview.data !== undefined && !wrongSheet;
  useEffect(() => {
    const grid = scrollRef.current;
    if (gridReady && grid && typeof grid.scrollIntoView === "function") {
      grid.scrollIntoView({ block: "nearest" });
    }
  }, [gridReady]);

  function finish(to: Cell) {
    if (!drag) return;
    onPick(toAddress(drag.from, to));
    setDrag(null);
    setAnchor(null);
  }

  function click(cell: Cell) {
    if (readOnly) return;
    if (!anchor) {
      setAnchor(cell);
      onPick(cellAddress(cell.c, cell.r));
    } else {
      onPick(toAddress(anchor, cell));
      setAnchor(null);
    }
  }

  return (
    <div className="sheet-picker" onMouseLeave={() => setDrag(null)}>
      <div className="sheet-picker__head" role="group" aria-label="File xem trước">
        {(
          [
            ["starter", "File đề"],
            ["solution", "File đáp án"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            className={`btn btn--small${file === value ? " btn--primary" : ""}`}
            aria-pressed={file === value}
            onClick={() => setFile(value)}
          >
            {label}
          </button>
        ))}
        <HelpTip label="Cách chọn vùng trên bảng">
          Kéo chuột từ ô đầu tới ô cuối, giữ Shift rồi bấm để mở rộng vùng, hoặc dùng phím Tab tới ô và bấm
          Enter ở ô đầu rồi ô cuối.
        </HelpTip>
        {onClose && (
          <button type="button" className="btn btn--small btn--ghost spacer" onClick={onClose}>
            Xong
          </button>
        )}
        <span className="muted small sheet-picker__hint" aria-live="polite">
          {drag
            ? `Đang chọn ${toAddress(drag.from, drag.to)} — thả chuột để chốt.`
            : anchor
              ? `Từ ${cellAddress(anchor.c, anchor.r)} — bấm ô cuối để chốt vùng.`
              : "Kéo chuột trên bảng để chọn ô hoặc vùng ô."}
        </span>
      </div>
      {preview.isPending && <Loading />}
      <ErrorAlert error={preview.error} />
      {wrongSheet && (
        <p className="small save-status--error" role="alert">
          Trang tính “{sheet}” không có trong file {file === "starter" ? "đề" : "đáp án"}: chọn lại trang
          tính.
        </p>
      )}
      {!wrongSheet && outside && (
        <p className="small muted" role="status">
          Vùng {range.trim()} vượt ra ngoài phần có dữ liệu của trang tính (vẫn hợp lệ nếu học viên làm ở ô
          trống).
        </p>
      )}
      {preview.data?.truncated && (
        <p className="small muted">
          Trang tính lớn: lưới chỉ hiện phần đầu, vùng xa hơn thì nhập địa chỉ A1.
        </p>
      )}
      {preview.data && !wrongSheet && (
        <div ref={scrollRef} className="sheet-picker__scroll">
          <table
            className="sheet-picker__grid"
            aria-label={`Lưới ${sheet} · ${file === "starter" ? "đề" : "đáp án"}`}
          >
            <thead>
              <tr>
                <th />
                {Array.from({ length: cols }, (_, idx) => (
                  <th key={idx}>{colLetter(idx + 1)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: rows }, (_, rIdx) => {
                const r = rIdx + 1;
                return (
                  <tr key={r}>
                    <th>{r}</th>
                    {Array.from({ length: cols }, (__, cIdx) => {
                      const c = cIdx + 1;
                      const address = cellAddress(c, r);
                      const selected =
                        shown !== null && c >= shown.c1 && c <= shown.c2 && r >= shown.r1 && r <= shown.r2;
                      return (
                        <td key={address} data-selected={selected ? "true" : "false"}>
                          <button
                            type="button"
                            disabled={readOnly}
                            title={address}
                            aria-label={`Ô ${address}${texts.get(address) ? `: ${texts.get(address) ?? ""}` : ""}`}
                            onMouseDown={(event) => {
                              if (readOnly || event.button !== 0) return;
                              event.preventDefault();
                              // Shift + bấm: mở rộng từ góc đầu của vùng đang chọn
                              const from = event.shiftKey && box ? { c: box.c1, r: box.r1 } : { c, r };
                              setDrag({ from, to: { c, r } });
                            }}
                            onMouseEnter={() => {
                              if (drag) setDrag({ ...drag, to: { c, r } });
                            }}
                            onMouseUp={() => finish({ c, r })}
                            onClick={(event) => {
                              // Bấm chuột đã chốt ở mouseup; click từ bàn phím (detail = 0) đi theo cách hai lần bấm
                              if (event.detail === 0) click({ c, r });
                            }}
                          >
                            {texts.get(address) ?? ""}
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
