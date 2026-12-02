import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useAccountMutation } from "../accountMutations";
import { APIError, timestamp, type Job } from "../api";
import {
  Badge,
  Empty,
  ErrorMessage,
  Pagination,
  State,
  useLoad,
} from "../components";
import { useApp, useText } from "../context";
import { findingHref } from "../findingSelection";
import { useMemorySubmission } from "../useMemorySubmission";

type RequestRecord = {
  id: string;
  owner_id: string;
  origin_job_id: string;
  source: string;
  content_hash: string;
  fingerprint: string;
  occurrence: number;
  reason: string;
  expires_at: number;
  status: "pending" | "approved" | "rejected";
  created_at: number;
  decided_by: string | null;
  decision_reason: string | null;
  decided_at: number | null;
  exception_id: string | null;
  applied_scan_ids: string[];
  applied_truncated: boolean;
};
type Applied = {
  request_id: string | null;
  origin_job_id: string | null;
  occurrence: number | null;
  exception_id: string;
  fingerprint: string;
};
type Trace = { requests: RequestRecord[]; applied: Applied[] };

function DecisionHistory({ record }: { record: RequestRecord }) {
  const t = useText();
  return (
    <div>
      <Badge value={record.status} />{" "}
      <span>{timestamp(record.created_at)}</span>
      <p>{record.reason}</p>
      <p>
        {t("희망 만료", "Requested expiry")} · {timestamp(record.expires_at)}
      </p>
      {record.decided_at && (
        <p>
          {t("결정 사유", "Decision reason")} · {record.decision_reason} ·{" "}
          {record.decided_by} · {timestamp(record.decided_at)}
        </p>
      )}
      {record.applied_truncated && (
        <p>
          {t(
            "최근 적용 검사 100건을 표시합니다.",
            "Showing the latest 100 applied scans.",
          )}
        </p>
      )}
      {record.applied_scan_ids.map((id) => (
        <p key={id}>
          <Link to={"/jobs/" + encodeURIComponent(id) + "?tab=findings"}>
            {t("적용 검사", "Applied scan")} · {id}
          </Link>
        </p>
      ))}
    </div>
  );
}

export function FindingException({
  job,
  fingerprint,
  occurrence,
  suppressed,
}: {
  job: Job;
  fingerprint: string;
  occurrence: number;
  suppressed: boolean;
}) {
  const t = useText(),
    { user, reconcileSession } = useApp(),
    send = useAccountMutation(),
    receipt = useMemorySubmission();
  const [refresh, setRefresh] = useState(0),
    [open, setOpen] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const endpoint =
    "/scans/" + encodeURIComponent(job.id) + "/exception-requests";
  const [routeParams] = useSearchParams();
  const selectedRequest = routeParams.get("request");
  const query = new URLSearchParams({
    fingerprint,
    occurrence: String(occurrence),
  });
  if (selectedRequest) query.set("request_id", selectedRequest);
  const trace = useLoad<Trace>(endpoint + "?" + query, refresh);
  const [reason, setReason] = useState(""),
    [expiry, setExpiry] = useState("");
  const requests = (trace.data?.requests || []).filter(
    (r) => r.fingerprint === fingerprint && r.occurrence === occurrence,
  );
  const applied = (trace.data?.applied || []).filter(
    (r) => r.fingerprint === fingerprint,
  );
  const eligible =
    user.id === job.owner_id &&
    job.status === "COMPLETED" &&
    !selectedRequest &&
    !suppressed &&
    !requests.some((r) => r.status === "pending");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!eligible || busy) return;
    const body = {
      fingerprint,
      occurrence,
      reason: reason.trim(),
      expires_at: new Date(expiry).getTime() / 1000,
    };
    const submission = receipt.beginSubmission(body);
    setBusy(true);
    setError("");
    try {
      await send(endpoint, body);
      if (!receipt.markSubmitted(submission)) return;
      setOpen(false);
      setReason("");
      setExpiry("");
      setRefresh((x) => x + 1);
    } catch (err) {
      if (!receipt.isCurrentSubmission(submission)) return;
      if (
        err instanceof APIError &&
        err.status === 409 &&
        err.message.startsWith("Account changed")
      ) {
        reconcileSession(user.id);
        return;
      }
      setError((err as Error).message);
      setRefresh((x) => x + 1);
    } finally {
      if (receipt.isCurrentSubmission(submission)) setBusy(false);
    }
  }
  return (
    <section
      className="finding-exception"
      aria-label={t("발견 항목 예외", "Finding exception")}
    >
      <State {...trace}>
        {trace.data && (
          <>
            {selectedRequest && (
              <p>
                <Link to={findingHref(job.id, fingerprint, occurrence)}>
                  {t("이 발견의 전체 신청", "All requests for this finding")}
                </Link>
              </p>
            )}
            {selectedRequest && requests.length === 0 && (
              <p>
                {t(
                  "이 발견의 신청을 찾을 수 없습니다.",
                  "This request was not found for the selected finding.",
                )}
              </p>
            )}
            {requests.map((r) => (
              <DecisionHistory key={r.id} record={r} />
            ))}
            {applied.map((a) => (
              <div key={a.exception_id}>
                <p>
                  {t("적용한 예외", "Applied exception")} ·{" "}
                  <code>{a.exception_id}</code>
                </p>
                {a.origin_job_id && a.occurrence != null && (
                  <Link
                    to={
                      findingHref(a.origin_job_id, fingerprint, a.occurrence) +
                      (a.request_id
                        ? "&request=" + encodeURIComponent(a.request_id)
                        : "")
                    }
                  >
                    {t("원본 발견", "Origin finding")}
                  </Link>
                )}
              </div>
            ))}
            {eligible &&
              (!open ? (
                <button onClick={() => setOpen(true)}>
                  {t("예외 신청", "Request an exception")}
                </button>
              ) : (
                <form className="form-panel" onSubmit={submit}>
                  <fieldset disabled={busy}>
                    <label>
                      {t("신청 사유", "Request reason")}
                      <textarea
                        aria-label={t("신청 사유", "Request reason")}
                        name="reason"
                        value={reason}
                        onChange={(e) => setReason(e.target.value)}
                        required
                        minLength={5}
                        maxLength={4000}
                      />
                    </label>
                    <label>
                      {t("희망 만료일", "Requested expiry")}
                      <input
                        name="expiry"
                        value={expiry}
                        onChange={(e) => setExpiry(e.target.value)}
                        type="datetime-local"
                        required
                      />
                    </label>
                    <small>
                      {t(
                        "최대 90일입니다. 관리자가 승인하면 이후 같은 소스·내용·발견을 검사할 때 적용합니다.",
                        "Choose an expiry within 90 days. Approval applies to subsequent scans of the same source, content and finding.",
                      )}
                    </small>
                    <div className="toolbar">
                      <button type="button" onClick={() => setOpen(false)}>
                        {t("취소", "Cancel")}
                      </button>
                      <button className="primary">
                        {t("신청 제출", "Submit exception request")}
                      </button>
                    </div>
                  </fieldset>
                </form>
              ))}
          </>
        )}
      </State>
      <ErrorMessage value={error} />
    </section>
  );
}

function AdminRequest({
  record,
  onChange,
}: {
  record: RequestRecord;
  onChange: () => void;
}) {
  const t = useText(),
    { user, reconcileSession } = useApp(),
    send = useAccountMutation(),
    receipt = useMemorySubmission();
  const [reason, setReason] = useState(""),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  async function decide(decision: "approved" | "rejected") {
    if (busy || reason.trim().length < 5) return;
    const submission = receipt.beginSubmission({
      decision,
      reason: reason.trim(),
    });
    setBusy(true);
    setError("");
    try {
      await send(
        "/admin/exception-requests/" +
          encodeURIComponent(record.id) +
          "/decision",
        submission.fields,
      );
      if (receipt.markSubmitted(submission)) onChange();
    } catch (err) {
      if (!receipt.isCurrentSubmission(submission)) return;
      if (
        err instanceof APIError &&
        err.status === 409 &&
        err.message.startsWith("Account changed")
      ) {
        reconcileSession(user.id);
        return;
      }
      setError((err as Error).message);
    } finally {
      if (receipt.isCurrentSubmission(submission)) setBusy(false);
    }
  }
  return (
    <article className="exception-decision">
      <h3>{record.source}</h3>
      <p>
        <Link
          to={
            findingHref(
              record.origin_job_id,
              record.fingerprint,
              record.occurrence,
            ) +
            "&request=" +
            encodeURIComponent(record.id)
          }
        >
          {t("원본 발견", "Origin finding")}
        </Link>{" "}
        · {t("신청자", "Requester")} {record.owner_id}
      </p>
      <p>
        {t("내용 SHA256", "Content SHA256")} ·{" "}
        <code>{record.content_hash}</code>
      </p>
      <p>
        {t("발견 지문", "Finding fingerprint")} ·{" "}
        <code>{record.fingerprint}</code> · #{record.occurrence + 1}
      </p>
      <DecisionHistory record={record} />
      {record.exception_id && (
        <p>
          <Link
            to={
              "/admin?tab=allowlist&exception=" +
              encodeURIComponent(record.exception_id)
            }
          >
            {t("등록된 예외", "Exception rule")}
          </Link>
        </p>
      )}
      {record.status === "pending" && record.owner_id !== user.id && (
        <div className="form-panel">
          <label>
            {t("결정 사유", "Decision reason")}
            <textarea
              disabled={busy}
              value={reason}
              maxLength={4000}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          <div className="toolbar">
            <button
              disabled={busy || reason.trim().length < 5}
              onClick={() => void decide("rejected")}
            >
              {t("신청 반려", "Reject request")}
            </button>
            <button
              className="primary"
              disabled={
                busy ||
                reason.trim().length < 5 ||
                record.expires_at <= Date.now() / 1000
              }
              onClick={() => void decide("approved")}
            >
              {t("신청 승인", "Approve request")}
            </button>
          </div>
        </div>
      )}
      <ErrorMessage value={error} />
      {error && (
        <button onClick={onChange}>
          {t("최신 신청 확인", "Check latest request")}
        </button>
      )}
    </article>
  );
}

export function AdminExceptionRequests({
  onDecision,
}: {
  onDecision: () => void;
}) {
  const t = useText(),
    [params] = useSearchParams(),
    [page, setPage] = useState(1),
    [revision, setRevision] = useState(0);
  const request = params.get("request");
  const query = new URLSearchParams(
    request ? { request_id: request } : { page: String(page) },
  );
  const load = useLoad<{ items: RequestRecord[]; total: number }>(
    "/admin/exception-requests?" + query,
    revision,
  );
  return (
    <section
      className="panel"
      aria-label={t("예외 신청", "Exception requests")}
    >
      <h2>{t("예외 신청", "Exception requests")}</h2>
      {request && (
        <Link to="/admin?tab=allowlist">{t("전체 신청", "All requests")}</Link>
      )}
      <State {...load}>
        {load.data && (
          <>
            {load.data.items?.length ? (
              load.data.items.map((r) => (
                <AdminRequest
                  key={r.id}
                  record={r}
                  onChange={() => {
                    setRevision((x) => x + 1);
                    onDecision();
                  }}
                />
              ))
            ) : (
              <Empty>
                {t("표시할 신청이 없습니다.", "No exception requests.")}
              </Empty>
            )}
            {load.data.total > 25 && !request && (
              <Pagination
                page={page}
                total={load.data.total}
                onChange={setPage}
              />
            )}
          </>
        )}
      </State>
    </section>
  );
}
