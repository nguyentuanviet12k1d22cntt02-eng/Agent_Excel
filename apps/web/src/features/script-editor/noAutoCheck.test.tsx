/** Cảnh báo bước không có kiểm chứng tự động (GĐ3 bước 3.5): khi soạn và khi gửi duyệt. */
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import conformance from "@schemas/authoring/v1/conformance/compile.json";
import type { ScriptVersion } from "@/api/types";
import { ReviewActions } from "@/features/publishing/ReviewActions";
import { installFakeApi } from "@/test/fakeApi";
import { exercise, VERSION_ID, versionSummary } from "@/test/fixtures";
import { signIn } from "@/test/renderApp";

import type { AuthoringDoc } from "./authoring";
import { stepsWithoutAutoCheck } from "./feedback";
import { NoAutoCheckNotice } from "./NoAutoCheckNotice";

interface Case {
  name: string;
  doc: unknown;
  expect: { errors: unknown[]; warnings: [string, string][] };
}

const COMPILABLE = (conformance.cases as Case[]).filter(
  (item) => item.expect.errors.length === 0 && (item.doc as AuthoringDoc | undefined)?.groups,
);

test.each(COMPILABLE)("khớp cảnh báo no_auto_check của bộ biên dịch: $name", (item) => {
  const doc = item.doc as AuthoringDoc;
  const paths = doc.groups.flatMap((group, g) =>
    group.steps.map((_, s) => `/groups/${String(g)}/steps/${String(s)}`),
  );
  const warned = item.expect.warnings.filter(([code]) => code === "no_auto_check").map(([, path]) => path);
  expect(stepsWithoutAutoCheck(doc).map(({ index }) => paths[index])).toEqual(warned);
});

test("khung cảnh báo trên trang soạn liệt kê bước và mở được bước", async () => {
  const user = userEvent.setup();
  const onOpen = vi.fn();
  render(<NoAutoCheckNotice steps={[{ index: 1, title: "Quan sát" }]} onOpen={onOpen} />);
  const region = screen.getByRole("region", { name: "Bước chưa có kiểm chứng tự động" });
  expect(region).toHaveTextContent("1 bước chưa có kiểm chứng tự động");
  expect(region).toHaveTextContent("Bước 2 “Quan sát”");
  await user.click(within(region).getByRole("button", { name: "Mở bước" }));
  expect(onOpen).toHaveBeenCalledWith(1);
});

function renderReview(withoutAutoCheck: { index: number; title: string }[]) {
  const api = installFakeApi();
  signIn();
  api.on("POST", "/scripts/:id/submit", versionSummary({ status: "pending_review" }));
  const version = { ...versionSummary({ status: "draft" }), script: {} } as unknown as ScriptVersion;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <ReviewActions version={version} exercise={exercise()} withoutAutoCheck={withoutAutoCheck} />
    </QueryClientProvider>,
  );
  return api;
}

const submits = (api: ReturnType<typeof installFakeApi>) =>
  api.callsTo("POST", `/scripts/${VERSION_ID}/submit`);

test("gửi duyệt bản còn bước chỉ dựa vào Đã xong: hỏi lại kèm danh sách, đồng ý mới gửi", async () => {
  const user = userEvent.setup();
  const api = renderReview([{ index: 0, title: "Đọc đề" }]);
  await user.click(screen.getByRole("button", { name: "Gửi duyệt" }));
  const dialog = screen.getByRole("dialog", { name: "Gửi duyệt bản 1?" });
  expect(dialog).toHaveTextContent("Bước 1 “Đọc đề”");
  expect(submits(api)).toHaveLength(0);
  await user.click(within(dialog).getByRole("button", { name: "Vẫn gửi duyệt" }));
  await vi.waitFor(() => expect(submits(api)).toHaveLength(1));
});

test("bước nào cũng tự kiểm được thì gửi duyệt ngay", async () => {
  const user = userEvent.setup();
  const api = renderReview([]);
  await user.click(screen.getByRole("button", { name: "Gửi duyệt" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  await vi.waitFor(() => expect(submits(api)).toHaveLength(1));
});
