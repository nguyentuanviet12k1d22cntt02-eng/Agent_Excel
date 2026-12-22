import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import b22 from "@schemas/tutor-script/v1/examples/b22-ham-tinh-tong.json";
import type { Script } from "@/api/types";
import { installFakeApi } from "@/test/fakeApi";
import { exercise, EXERCISE_ID, VERSION_ID, versionSummary } from "@/test/fixtures";
import { renderApp, signIn } from "@/test/renderApp";

import { changedSteps, diffScripts } from "./diffScripts";

const SCRIPT = b22 as unknown as Script;
const EDITED_ID = "99999999-9999-4999-8999-999999999999";

function editedScript(): Script {
  const script = structuredClone(SCRIPT);
  script.revision = 2;
  script.steps[0]!.title = "Tổng tiền ngày 1";
  script.steps[1]!.hints[0].text = "Câu định hướng mới.";
  return script;
}

test("lịch sử bản trên trang bài: người tạo, người duyệt, so sánh bản AI với bản giảng viên sửa", async () => {
  const api = installFakeApi();
  const ai = versionSummary({
    status: "archived",
    created_by_name: "Giảng Viên A",
    reviewed_by_name: "Trưởng Bộ Môn",
    reviewed_at: "2026-11-08T04:00:00Z",
  });
  const edited = versionSummary({
    id: EDITED_ID,
    revision: 2,
    status: "published",
    origin: "ai_edited",
    parent_version_id: VERSION_ID,
    created_by_name: "Giảng Viên A",
    published_at: "2026-11-08T05:00:00Z",
  });
  api.on("GET", "/textbooks", []);
  api.on("GET", "/exercises/:id", exercise({ latest_version: edited, published_version: edited }));
  api.on("GET", "/exercises/:id/scripts", [edited, ai]);
  api.on("GET", "/scripts/:id", (_req, params) =>
    params.id === EDITED_ID ? { ...edited, content: editedScript() } : { ...ai, content: SCRIPT },
  );
  signIn();
  renderApp(`/exercises/${EXERCISE_ID}`);
  const user = userEvent.setup();

  expect(await screen.findByText(/Học viên đang dùng bản 2/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Sinh kịch bản" })).not.toBeInTheDocument();
  expect(await screen.findByText("Trưởng Bộ Môn")).toBeInTheDocument();
  expect(screen.getByText("AI sinh, giảng viên sửa")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Thao tác bản 2" }));
  await user.click(screen.getByRole("menuitem", { name: "So với bản 1" }));

  const dialog = await screen.findByRole("dialog", { name: "So sánh bản 1 → bản 2" });
  expect(await within(dialog).findByText("2 chỗ khác, ở 2/3 bước.")).toBeInTheDocument();
  expect(within(dialog).getByText("Tổng tiền ngày 1")).toBeInTheDocument();
});

test("so sánh theo trường, bỏ qua số revision và nguồn gốc", () => {
  const changes = diffScripts(SCRIPT, editedScript());
  expect(changes.map((c) => [c.kind, c.where])).toEqual([
    ["changed", "Bước 1 “Tổng tiền ngày 1” › Tên"],
    ["changed", "Bước 2 “Sao chép công thức xuống các ngày còn lại” › Gợi ý cấp 1 › Lời gợi ý"],
  ]);
  expect(changedSteps(changes)).toBe(2);

  const removed = structuredClone(SCRIPT);
  removed.steps[2]!.feedback = undefined;
  const kinds = new Set(diffScripts(SCRIPT, removed).map((c) => c.kind));
  expect(kinds).toEqual(new Set(["removed"]));
});

test("xóa bản kịch bản nháp trong danh sách các bản kịch bản và khóa xóa bản đang phát hành", async () => {
  const api = installFakeApi();
  let list = [
    versionSummary({ id: EDITED_ID, revision: 2, status: "published" }),
    versionSummary({ id: VERSION_ID, revision: 1, status: "draft" }),
  ];
  api.on("GET", "/textbooks", []);
  api.on("GET", "/exercises/:id", () =>
    exercise({
      latest_version: list[0],
      published_version: list[0]?.status === "published" ? list[0] : undefined,
    }),
  );
  api.on("GET", "/exercises/:id/scripts", () => list);
  api.on("DELETE", "/scripts/:id", (_req, params) => {
    list = list.filter((item) => item.id !== params.id);
    return undefined;
  });
  signIn();
  renderApp(`/exercises/${EXERCISE_ID}`);
  const user = userEvent.setup();

  await user.click(await screen.findByRole("button", { name: "Thao tác bản 2" }));
  expect(screen.getByRole("menuitem", { name: /Xóa bản 2/ })).toBeDisabled();
  await user.keyboard("{Escape}");
  await user.click(screen.getByRole("button", { name: "Thao tác bản 1" }));
  await user.click(screen.getByRole("menuitem", { name: "Xóa bản 1" }));

  const dialog = within(screen.getByRole("dialog", { name: "Xóa bản kịch bản" }));
  expect(dialog.getByText(/Bản 1/)).toBeInTheDocument();
  await user.click(dialog.getByRole("button", { name: "Xóa bản" }));

  expect(api.callsTo("DELETE", `/scripts/${VERSION_ID}`)).toHaveLength(1);
  expect(screen.queryByRole("link", { name: "Bản 1" })).not.toBeInTheDocument();
});
