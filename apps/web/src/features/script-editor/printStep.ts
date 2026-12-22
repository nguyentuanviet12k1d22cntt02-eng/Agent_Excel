/**
 * Bước in ra PDF từ mẫu có sẵn: file Excel không lưu thao tác in nên phần gợi ý từ đề/đáp án không thấy được,
 * người soạn chỉ cần cho biết in trang nào, mấy bản.
 */
import type { Block, NewStep } from "./authoring";

export interface PrintOptions {
  fromPage?: number;
  toPage?: number;
  copies?: number;
}

type BlockBody = Omit<Block, "id"> & Record<string, unknown>;

const OPEN_PRINT = "Nhấn Ctrl+P (hoặc chọn thẻ File rồi chọn Print).";

function pagesText({ fromPage, toPage }: PrintOptions): string {
  if (fromPage === undefined || toPage === undefined) return "";
  return fromPage === toPage
    ? `trang ${String(fromPage)}`
    : `trang ${String(fromPage)} đến ${String(toPage)}`;
}

/** Nội dung bước in; trang tính, vị trí chèn do hộp thoại quyết định. */
export function printStep(options: PrintOptions): Pick<NewStep, "title" | "task" | "blocks" | "extra"> {
  const pages = pagesText(options);
  const copies = options.copies !== undefined ? `${String(options.copies)} bản` : "";
  const what = [pages, copies].filter(Boolean).join(", ");
  const fields: [string, string, number | undefined][] = [
    ["copies", "Copies", options.copies],
    ["from_page", "Pages", options.fromPage],
    ["to_page", "to", options.toPage],
  ];
  const instructions = fields
    .filter(([, , value]) => value !== undefined)
    .map(([control, name, value]) => ({ control, text: `Ở ô ${name}, nhập ${String(value)}.` }));
  instructions.push({
    control: "ok",
    text: "Chọn máy in Microsoft Print to PDF, bấm Print rồi đặt tên file PDF.",
  });
  const blocks: BlockBody[] = instructions.map(({ control, text }, index) => ({
    kind: "dialog",
    dialog: "Print",
    control,
    instruction: index === 0 ? `${OPEN_PRINT} ${text}` : text,
  }));
  blocks.push({
    kind: "verify",
    criteria: [
      {
        type: "printed_to_pdf",
        ...(options.fromPage !== undefined ? { from_page: options.fromPage } : {}),
        ...(options.toPage !== undefined ? { to_page: options.toPage } : {}),
        ...(options.copies !== undefined ? { copies: options.copies } : {}),
      },
    ],
  });
  return {
    title: pages ? `In ${pages} ra PDF` : "In ra PDF",
    task: `In trang tính ra file PDF${what ? `: ${what}` : ""}.`,
    blocks,
    extra: {
      hints: {
        "1": { text: "Muốn in ra PDF thì chọn máy in Microsoft Print to PDF thay cho máy in thật." },
        "2": {
          text: `Nhấn Ctrl+P để mở trang in${what ? ", nhập số bản ở ô Copies và khoảng trang ở ô Pages, to" : ""}, rồi bấm Print.`,
        },
      },
      feedback: [
        ...(pages
          ? [
              {
                code: "wrong_print_pages",
                message: `Khoảng trang chưa đúng: đề yêu cầu in ${pages}. Nhấn Ctrl+P, sửa ô Pages và ô to rồi in lại.`,
              },
            ]
          : []),
        ...(copies
          ? [
              {
                code: "wrong_copies",
                message: `Số bản chưa đúng: đề yêu cầu ${copies}. Nhấn Ctrl+P, sửa ô Copies rồi in lại.`,
              },
            ]
          : []),
      ],
    },
  };
}
