import {
  useAccountApi as useNotificationApi,
  type AccountAPI,
  useAccountLoad as useNotificationLoad,
} from "./accountRequests";
export { useNotificationApi, useNotificationLoad };
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import {
  Bell,
  RotateCw,
  CheckCheck,
  CircleCheck,
  CircleX,
  MessageSquare,
  KeyRound,
  ShieldCheck,
} from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { timestamp } from "./api";
import { ErrorMessage, State } from "./components";
import { useApp, useText } from "./context";

export type Notification = {
  id: string;
  kind: string;
  source: string;
  href: string;
  resource_type: "scan" | "review" | "api_key" | "exception";
  resource_id: string;
  target_state: string;
  verdict: string | null;
  created_at: number;
  read_at: number | null;
  archived_at: number | null;
};
export type NotificationList = {
  items: Notification[];
  total: number;
  unread_count: number;
  snapshot_at: number;
  snapshot_sequence: number;
  filtered_unread_count: number;
};

const NotificationContext = createContext({
  unread: null as number | null,
  revision: 0,
  error: "",
  refresh: () => {},
});
export const useNotifications = () => useContext(NotificationContext);

export function NotificationProvider({ children }: { children: ReactNode }) {
  const { user } = useApp();
  const request = useNotificationApi();
  const [unread, setUnread] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const runRef = useRef<() => void>(() => {});
  const refresh = useCallback(() => runRef.current(), []);
  useEffect(() => {
    let live = true,
      sequence = 0;
    let abort: AbortController | undefined;
    let timer: ReturnType<typeof setTimeout>;
    setUnread(null);
    const run = async () => {
      clearTimeout(timer);
      abort?.abort();
      if (document.visibilityState === "hidden" || !navigator.onLine) return;
      setRevision((v) => v + 1);
      const current = ++sequence;
      abort = new AbortController();
      try {
        const data = await request<{ unread_count: number }>(
          "/notifications/unread-count",
          { signal: abort.signal },
        );
        if (live && current === sequence) {
          setUnread(data.unread_count);
          setError("");
        }
      } catch (e) {
        if (
          live &&
          current === sequence &&
          !(e instanceof DOMException && e.name === "AbortError")
        ) {
          setUnread(null);
          setError((e as Error).message);
        }
      } finally {
        if (live && current === sequence) timer = setTimeout(run, 30000);
      }
    };
    const trigger = () => {
      void run();
    };
    runRef.current = trigger;
    trigger();
    window.addEventListener("focus", trigger);
    window.addEventListener("online", trigger);
    document.addEventListener("visibilitychange", trigger);
    return () => {
      live = false;
      sequence++;
      abort?.abort();
      clearTimeout(timer);
      runRef.current = () => {};
      window.removeEventListener("focus", trigger);
      window.removeEventListener("online", trigger);
      document.removeEventListener("visibilitychange", trigger);
    };
  }, [user.id, user.role, user.reviewer, request]);
  return (
    <NotificationContext.Provider value={{ unread, revision, error, refresh }}>
      {children}
    </NotificationContext.Provider>
  );
}

export function notificationLabel(
  kind: string,
  t: (ko: string, en: string) => string,
) {
  const labels: Record<string, string> = {
    "scan.rescan_requested": t(
      "패키지 재검사 요청",
      "Package rescan requested",
    ),
    "scan.completed": t("검사가 완료되었습니다", "Scan completed"),
    "scan.failed": t("검사를 완료하지 못했습니다", "Scan failed"),
    "scan.cancelled": t("검사가 취소되었습니다", "Scan cancelled"),
    "review.requested": t("새 검토 요청이 있습니다", "Review requested"),
    "review.approved": t("검토가 승인되었습니다", "Review approved"),
    "review.rejected": t("검토가 반려되었습니다", "Review rejected"),
    "review.claimed": t("검토 담당자가 지정되었습니다", "Review assigned"),
    "review.released": t(
      "검토 담당자가 해제되었습니다",
      "Review assignment released",
    ),
    "review.changes_requested": t(
      "보완 요청이 있습니다",
      "Supplement requested",
    ),
    "review.responded": t("설명이 보충되었습니다", "Explanation added"),
    "review.withdrawn": t("검토 요청이 철회되었습니다", "Review withdrawn"),
    "comment.created": t("새 코멘트가 등록되었습니다", "New comment"),
    "key.expiring_7d": t(
      "API 키가 7일 이내에 만료됩니다",
      "API key expires within 7 days",
    ),
    "key.expiring_1d": t(
      "API 키가 1일 이내에 만료됩니다",
      "API key expires within 1 day",
    ),
    "key.expired": t("API 키가 만료되었습니다", "API key expired"),
    "exception.expiring_7d": t(
      "예외가 7일 이내에 만료됩니다",
      "Exception expires within 7 days",
    ),
    "exception.expiring_1d": t(
      "예외가 1일 이내에 만료됩니다",
      "Exception expires within 1 day",
    ),
    "exception.expired": t("예외가 만료되었습니다", "Exception expired"),
  };
  return labels[kind] || t("새 알림", "New notification");
}

export function NotificationIcon({ kind }: { kind: string }) {
  const Icon =
    kind === "scan.rescan_requested"
      ? RotateCw
      : kind.startsWith("key.")
        ? KeyRound
        : kind.startsWith("exception.")
          ? ShieldCheck
          : kind.startsWith("review.")
            ? ShieldCheck
            : kind.startsWith("comment.")
              ? MessageSquare
              : kind === "scan.completed"
                ? CircleCheck
                : CircleX;
  return (
    <span
      className={
        "notification-icon " +
        (kind === "scan.failed" ? "notification-failed" : "")
      }
    >
      <Icon size={19} aria-hidden="true" />
    </span>
  );
}

export function NotificationText({ item }: { item: Notification }) {
  const t = useText();
  return (
    <span className="notification-copy">
      <strong>{notificationLabel(item.kind, t)}</strong>
      <span className="notification-source">{item.source}</span>
      {(item.resource_type === "api_key" ||
        item.resource_type === "exception") && (
        <small>
          {item.resource_type === "api_key"
            ? t("API 키", "API key")
            : t("예외", "Exception")}
          {" · "}
          {item.target_state === "revoked"
            ? t("폐기됨", "Revoked")
            : item.target_state === "expired"
              ? t("만료됨", "Expired")
              : t("활성", "Active")}
        </small>
      )}
      <small>
        <time dateTime={new Date(item.created_at * 1000).toISOString()}>
          {timestamp(item.created_at)}
        </time>
        {item.verdict && <> · {item.verdict}</>}
      </small>
    </span>
  );
}

export const changeNotification = (
  request: AccountAPI,
  id: string,
  changes: { read?: boolean; archived?: boolean },
) =>
  request<Notification>("/notifications/" + id, {
    method: "PATCH",
    body: JSON.stringify(changes),
  });

export function NotificationBell() {
  const t = useText(),
    { unread, error, refresh } = useNotifications();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => {
    setOpen(false);
  }, [location.pathname, location.search]);
  const label =
    unread === null
      ? t("알림함", "Notifications")
      : t(
          `알림함, 안 읽은 알림 ${unread}개`,
          `Notifications, ${unread} unread`,
        );
  return (
    <DropdownMenu.Root open={open} onOpenChange={setOpen}>
      <DropdownMenu.Trigger
        className="icon-button notification-bell"
        aria-label={label}
        title={
          error
            ? t(
                "알림 개수를 갱신하지 못했습니다. 알림함에서 다시 시도하세요.",
                "Could not refresh the count. Open notifications to retry.",
              )
            : label
        }
      >
        <Bell size={19} aria-hidden="true" />
        {unread !== null && unread > 0 && (
          <span className="notification-count" aria-hidden="true">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
        {error && (
          <span className="notification-count" aria-hidden="true">
            !
          </span>
        )}
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          className="notification-menu"
          align="end"
          sideOffset={12}
          collisionPadding={12}
          aria-label={t("최근 알림", "Recent notifications")}
          aria-labelledby={undefined}
        >
          <div className="notification-menu-heading">
            <b>{t("알림함", "Notifications")}</b>
            <span>{t("최근 90일", "Last 90 days")}</span>
          </div>
          <NotificationPreview onClose={() => setOpen(false)} />
          <DropdownMenu.Separator className="account-separator" />
          <DropdownMenu.Item className="notification-menu-footer" asChild>
            <Link to="/notifications" onClick={refresh}>
              {t("전체 알림 보기", "View all notifications")} →
            </Link>
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}

function NotificationPreview({ onClose }: { onClose: () => void }) {
  const t = useText(),
    navigate = useNavigate(),
    { revision, refresh } = useNotifications();
  const [reload, setReload] = useState(0);
  const request = useNotificationApi();
  const load = useNotificationLoad<NotificationList>(
    "/notifications?page_size=5",
    revision + reload,
  );
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
    };
  }, []);
  async function openItem(item: Notification) {
    setBusy(item.id);
    setError("");
    try {
      if (!item.read_at)
        await changeNotification(request, item.id, { read: true });
      refresh();
      if (!active.current) return;
      onClose();
      navigate(item.href);
    } catch (e) {
      if (active.current) setError((e as Error).message);
    } finally {
      if (active.current) setBusy("");
    }
  }
  return (
    <>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <ErrorMessage value={load.error} />
      <State loading={load.loading}>
        {load.data?.items.length === 0 && (
          <div className="notification-preview-empty">
            <CheckCheck size={22} />
            <p>{t("아직 받은 알림이 없습니다", "No notifications yet")}</p>
          </div>
        )}
        {load.data?.items.map((item) => (
          <DropdownMenu.Item
            key={item.id}
            className={
              "notification-preview-item " + (!item.read_at ? "is-unread" : "")
            }
            disabled={!!busy}
            onSelect={(e) => {
              e.preventDefault();
              void openItem(item);
            }}
          >
            <NotificationIcon kind={item.kind} />
            <NotificationText item={item} />
            {!item.read_at && (
              <span
                className="unread-dot"
                aria-label={t("안 읽음", "Unread")}
              />
            )}
          </DropdownMenu.Item>
        ))}
      </State>
      {load.error && (
        <DropdownMenu.Item
          className="notification-menu-footer"
          onSelect={(e) => {
            e.preventDefault();
            setReload((v) => v + 1);
            refresh();
          }}
        >
          {t("다시 시도", "Retry")}
        </DropdownMenu.Item>
      )}
    </>
  );
}
