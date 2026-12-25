import { useState, type SubmitEvent } from "react";

import { errorMessage } from "@/api/errors";
import { Alert } from "@/components/Alert";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { ErrorAlert } from "@/components/ErrorAlert";
import { Field } from "@/components/Field";
import { Loading } from "@/components/Loading";
import { PageHeader } from "@/components/PageHeader";
import { formatDateTime } from "@/lib/format";

import {
  useAiSettings,
  useDeleteAiKey,
  useSaveAiSettings,
  useTestAiSettings,
  type AiSettings,
} from "./aiSettingsApi";

const MIN_LIMIT = 10_000;
const MAX_LIMIT = 1_000_000_000;
const NUMBER = new Intl.NumberFormat("vi-VN");

/** Nhập khóa, địa chỉ, mô hình của dịch vụ AI và giới hạn token mỗi tháng (T5.5). Chỉ quản trị viên. */
export function AiSettingsPage() {
  const settings = useAiSettings();
  return (
    <>
      <PageHeader
        title="Cài đặt AI"
        subtitle="Dịch vụ AI viết lời hướng dẫn khi giảng viên bấm Soạn bằng AI. Học viên không dùng tới phần này."
      />
      {settings.isPending && <Loading />}
      <ErrorAlert error={settings.error} />
      {settings.data && (
        <div className="stack">
          <StatusCard settings={settings.data} />
          <SettingsForm settings={settings.data} />
        </div>
      )}
    </>
  );
}

function statusOf(settings: AiSettings): { badge: string; label: string; detail: string } {
  if (settings.key_state === "unreadable")
    return {
      badge: "badge badge--red",
      label: "Cần nhập lại khóa",
      detail: "Khóa bí mật của máy chủ đã đổi nên không đọc được khóa API đã lưu.",
    };
  if (settings.usage.total_tokens >= settings.monthly_token_limit && settings.available)
    return {
      badge: "badge badge--yellow",
      label: "Hết giới hạn tháng",
      detail: "Tăng giới hạn bên dưới hoặc chờ sang tháng.",
    };
  if (settings.available)
    return { badge: "badge badge--green", label: "Đang bật", detail: "Trang bài tập có nút Soạn bằng AI." };
  if (settings.key_state === "missing")
    return { badge: "badge", label: "Chưa có khóa", detail: "Nhập khóa API bên dưới để dùng." };
  return { badge: "badge", label: "Đang tắt", detail: "Khóa đã lưu, đánh dấu Bật rồi lưu để dùng." };
}

function StatusCard({ settings }: { settings: AiSettings }) {
  const test = useTestAiSettings();
  const { usage } = settings;
  const status = statusOf(settings);
  const [year, month] = usage.month.split("-");
  const percent = Math.round((usage.total_tokens / settings.monthly_token_limit) * 100);
  return (
    <section className="card" aria-label="Tình trạng AI">
      <div className="card__title">
        <h2>Tình trạng</h2>
        <button
          type="button"
          className="btn btn--small"
          disabled={settings.key_state !== "saved" || test.isPending}
          onClick={() => {
            test.mutate();
          }}
        >
          {test.isPending ? "Đang thử…" : "Thử kết nối"}
        </button>
      </div>
      <dl className="details">
        <dt>Trạng thái</dt>
        <dd>
          <span className={status.badge}>{status.label}</span> <span className="muted">{status.detail}</span>
        </dd>
        <dt>
          Đã dùng tháng {month}/{year}
        </dt>
        <dd>
          {NUMBER.format(usage.total_tokens)} / {NUMBER.format(settings.monthly_token_limit)} token ({percent}
          %) · {NUMBER.format(usage.calls)} lần gọi
          {usage.failed_calls > 0 && `, ${NUMBER.format(usage.failed_calls)} lần lỗi`}
        </dd>
        {settings.updated_at && (
          <>
            <dt>Sửa lần cuối</dt>
            <dd>
              {formatDateTime(settings.updated_at)}
              {settings.updated_by_name && ` · ${settings.updated_by_name}`}
            </dd>
          </>
        )}
        {settings.source === "environment" && (
          <>
            <dt>Nguồn</dt>
            <dd>Tệp cấu hình của máy chủ. Lưu ở trang này thì dùng cấu hình mới.</dd>
          </>
        )}
      </dl>
      <div className="section-gap--small">
        <ErrorAlert error={test.error} />
        {test.data && (
          <Alert kind={test.data.ok ? "success" : "error"}>
            {test.data.message}
            {test.data.ok &&
              ` (${test.data.model}, ${(test.data.duration_ms / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} giây)`}
          </Alert>
        )}
      </div>
    </section>
  );
}

function SettingsForm({ settings }: { settings: AiSettings }) {
  const save = useSaveAiSettings();
  const remove = useDeleteAiKey();
  const hasKey = settings.key_state === "saved";
  const [enabled, setEnabled] = useState(settings.enabled || settings.key_state === "missing");
  const [baseUrl, setBaseUrl] = useState(settings.base_url);
  const [model, setModel] = useState(settings.model);
  const [apiKey, setApiKey] = useState("");
  const [limit, setLimit] = useState(NUMBER.format(settings.monthly_token_limit));
  const [confirming, setConfirming] = useState(false);

  const limitValue = Number(limit.replace(/[.\s]/g, ""));
  const limitOk = Number.isInteger(limitValue) && limitValue >= MIN_LIMIT && limitValue <= MAX_LIMIT;
  const keyMissing = enabled && !hasKey && !apiKey.trim();
  const valid = Boolean(baseUrl.trim() && model.trim() && limitOk && !keyMissing);

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!valid) return;
    const key = apiKey.trim();
    save.mutate(
      {
        enabled,
        base_url: baseUrl.trim(),
        model: model.trim(),
        monthly_token_limit: limitValue,
        ...(key ? { api_key: key } : {}),
      },
      { onSuccess: () => setApiKey("") },
    );
  }

  return (
    <section className="card card--narrow">
      <div className="card__title">
        <h2>Dịch vụ AI</h2>
      </div>
      <form
        className="stack"
        onSubmit={handleSubmit}
        noValidate
        autoComplete="off"
        onChange={() => {
          if (save.isSuccess) save.reset();
        }}
      >
        <Field
          label="Khóa API"
          hint="Lưu dạng mã hóa trên máy chủ. Lưu xong không ai xem lại được, chỉ thay được."
        >
          {(p) => (
            <input
              {...p}
              type="password"
              autoComplete="new-password"
              spellCheck={false}
              placeholder={hasKey ? "Đã lưu. Để trống nếu không đổi" : "Dán khóa của nhà cung cấp"}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
          )}
        </Field>
        <Field
          label="Địa chỉ dịch vụ"
          hint="Claude: https://api.anthropic.com. Hãng khác: địa chỉ API tương thích OpenAI, dạng https://…/v1. Đổi hãng thì phải nhập lại khóa."
        >
          {(p) => (
            <input
              {...p}
              type="text"
              inputMode="url"
              maxLength={300}
              spellCheck={false}
              placeholder="https://…/v1"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
            />
          )}
        </Field>
        <Field label="Mô hình" hint="Tên mô hình đúng như nhà cung cấp ghi, ví dụ claude-haiku-5-5.">
          {(p) => (
            <input
              {...p}
              type="text"
              maxLength={100}
              spellCheck={false}
              value={model}
              onChange={(e) => setModel(e.target.value)}
            />
          )}
        </Field>
        <Field
          label="Giới hạn token mỗi tháng"
          hint="Một bài khoảng 35 bước tốn chừng 40.000 token. Dùng hết thì nút Soạn bằng AI báo hết lượt tới đầu tháng sau."
          error={
            limitOk ? undefined : `Nhập số từ ${NUMBER.format(MIN_LIMIT)} đến ${NUMBER.format(MAX_LIMIT)}.`
          }
        >
          {(p) => (
            <input
              {...p}
              type="text"
              inputMode="numeric"
              value={limit}
              onChange={(e) => setLimit(e.target.value)}
            />
          )}
        </Field>
        <label className="checkbox">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          Bật Soạn bằng AI cho giảng viên
        </label>
        <p className="muted small">
          Khi soạn bằng AI, phần khác nhau giữa file đề và file lời giải được gửi tới nhà cung cấp này. Chỉ
          bật khi trung tâm đồng ý.
        </p>
        <ErrorAlert error={save.error} />
        {save.isSuccess && <Alert kind="success">Đã lưu. Bấm Thử kết nối để kiểm khóa.</Alert>}
        <div className="row">
          <button type="submit" className="btn btn--primary" disabled={!valid || save.isPending}>
            {save.isPending ? "Đang lưu…" : "Lưu"}
          </button>
          {settings.key_state !== "missing" && (
            <button type="button" className="btn" onClick={() => setConfirming(true)}>
              Xóa khóa
            </button>
          )}
        </div>
      </form>
      {confirming && (
        <ConfirmDialog
          title="Xóa khóa API?"
          confirmLabel="Xóa khóa"
          danger
          busy={remove.isPending}
          error={remove.error ? errorMessage(remove.error) : null}
          onCancel={() => setConfirming(false)}
          onConfirm={() => {
            remove.mutate(undefined, {
              onSuccess: () => {
                setConfirming(false);
                setEnabled(false);
                save.reset();
              },
            });
          }}
        >
          <p>AI sẽ tắt cho tới khi nhập khóa mới. Các bài đã soạn không bị ảnh hưởng.</p>
        </ConfirmDialog>
      )}
    </section>
  );
}
