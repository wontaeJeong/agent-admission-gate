import { useState, type FormEvent } from "react";
import { useAccountMutation } from "../accountMutations";
import { APIError, timestamp } from "../api";
import { Badge, CopyButton } from "../components";
import { useApp, useText } from "../context";

type Client = {
  id: string;
  name: string;
  active: boolean;
  active_key_count?: number;
  last_key_used_at?: number | null;
  key_preview_token?: string;
};
export function DeviceRegistration({
  client,
  refresh,
  onMessage,
  onError,
}: {
  client: Client;
  refresh: () => void;
  onMessage: (message: string) => void;
  onError: (message: string) => void;
}) {
  const t = useText();
  const { user, reconcileSession } = useApp();
  const send = useAccountMutation();
  const [preview, setPreview] = useState<{
    count: number;
    token: string;
  } | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  async function disable() {
    if (
      !confirm(
        t(
          "새 코드 발급을 중단하고 진행 중인 연결을 취소할까요? 기존 키는 계속 사용할 수 있습니다.",
          "Disable this registration and cancel pending connections? Existing keys will stay active.",
        ),
      )
    )
      return;
    setBusy(true);
    try {
      await send(
        "/device-clients/" + encodeURIComponent(client.id),
        undefined,
        "DELETE",
      );
      onError("");
      refresh();
    } catch (error) {
      if (error instanceof APIError && error.status === 409) {
        reconcileSession(user.id);
        return;
      }
      onError((error as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function revoke(event: FormEvent) {
    event.preventDefault();
    if (busy || !preview || reason.trim().length < 5) return;
    setBusy(true);
    onError("");
    onMessage("");
    try {
      const result = await send(
        "/device-clients/" + encodeURIComponent(client.id) + "/revoke-keys",
        { preview_token: preview.token, reason: reason.trim() },
      );
      if (result?.revoked_count !== preview.count) throw new Error();
      onMessage(
        t(
          `활성 키 ${result.revoked_count}개를 회수했습니다.`,
          `Revoked ${result.revoked_count} active keys.`,
        ),
      );
      refresh();
    } catch (error) {
      const changed =
        error instanceof APIError && error.code === "device_key_set_changed";
      if (error instanceof APIError && error.status === 409 && !changed) {
        reconcileSession(user.id);
        return;
      }
      if (changed) refresh();
      onError(
        changed
          ? t(
              "활성 키가 변경되었습니다. 최신 범위를 확인한 뒤 다시 선택하세요.",
              "The active keys changed. Review the refreshed scope before confirming.",
            )
          : error instanceof APIError && error.status < 500
            ? error.message
            : t(
                "회수 결과를 확인할 수 없습니다. 페이지를 새로고침해 최신 키 수를 확인하세요.",
                "The revocation outcome is unknown. Reload the page to check the latest key count.",
              ),
      );
    } finally {
      setPreview(null);
      setBusy(false);
    }
  }
  return (
    <article aria-label={client.name} className="device-registration">
      <div className="device-row">
        <div>
          <h3>{client.name}</h3>
          <code>{client.id}</code> <CopyButton value={client.id} />
          <p>
            {t("활성 키", "Active keys")} · {client.active_key_count ?? "—"}
          </p>
          <p>
            {t("마지막 키 사용", "Last key use")} ·{" "}
            {timestamp(client.last_key_used_at)}
          </p>
        </div>
        <Badge value={client.active ? "active" : "disabled"} />
        <div className="toolbar">
          {client.active && (
            <button disabled={busy} onClick={disable}>
              {t("비활성화", "Disable")}
            </button>
          )}
          {!!client.active_key_count &&
            client.key_preview_token &&
            !preview && (
              <button
                disabled={busy}
                onClick={() => {
                  setReason("");
                  onError("");
                  onMessage("");
                  setPreview({
                    count: client.active_key_count!,
                    token: client.key_preview_token!,
                  });
                }}
              >
                {t("키 회수 범위 확인", "Review key revocation")}
              </button>
            )}
        </div>
      </div>
      {preview && (
        <form className="form-panel device-revoke" onSubmit={revoke}>
          <h3>{t("활성 키 일괄 회수", "Revoke active keys")}</h3>
          <p>
            {t(
              `이 앱으로 발급된 활성 키 ${preview.count}개를 회수합니다. 다른 사용자가 승인한 키도 포함되며 연결된 도구에는 새 키가 필요합니다.`,
              `Revoke ${preview.count} active key${preview.count === 1 ? "" : "s"} issued through this registration, including keys approved by other users. Tools using these keys will need new credentials.`,
            )}
          </p>
          <label>
            {t("회수 사유", "Reason for revocation")}
            <textarea
              required
              minLength={5}
              maxLength={4000}
              disabled={busy}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <div className="toolbar">
            <button
              type="button"
              disabled={busy}
              onClick={() => setPreview(null)}
            >
              {t("취소", "Cancel")}
            </button>
            <button
              className="danger-button"
              disabled={busy || reason.trim().length < 5}
            >
              {t("회수 확정", "Confirm revocation")}
            </button>
          </div>
        </form>
      )}
    </article>
  );
}
