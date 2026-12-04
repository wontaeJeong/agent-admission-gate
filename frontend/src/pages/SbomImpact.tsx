import { useState, useRef, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { APIError, APIResponseError, timestamp, type Job } from "../api";
import { useAccountLoad } from "../accountRequests";
import { useAccountMutation } from "../accountMutations";
import { Empty, ErrorMessage, Pagination, State } from "../components";
import { useApp, useText } from "../context";
import { useMemorySubmission } from "../useMemorySubmission";
import { snapshotCommit } from "./scanRerun";

type PackageVersion = { package: string; version: string };
type Impact = {
  job_id: string;
  source: string;
  profile: string;
  content_hash: string | null;
  owner_id: string;
  owner_name: string;
  status: "affected" | "unknown";
  requested: boolean;
};
type Page<T> = { items: T[]; page: number; page_size: number; total: number };

export function SbomImpact() {
  const t = useText();
  const [identifier, setIdentifier] = useState("");
  const [version, setVersion] = useState("");
  const [query, setQuery] = useState<PackageVersion | null>(null);
  const [sequence, setSequence] = useState(0);
  function search(e: FormEvent) {
    e.preventDefault();
    if (!identifier.trim() || !version.trim()) return;
    setQuery({ package: identifier.trim(), version: version.trim() });
    setSequence((n) => n + 1);
  }
  return (
    <>
      <h2>{t("SBOM 패키지 영향 조회", "SBOM package impact")}</h2>
      <p className="admin-key-intro">
        {t(
          "이전에 허용된 검사의 SBOM에서 패키지를 찾습니다. SBOM이 없거나 불완전한 검사는 영향 미확인으로 표시됩니다.",
          "Search SBOMs from previously allowed scans. Scans with missing or incomplete package evidence appear as impact unknown.",
        )}
      </p>
      <form className="filters admin-key-filters" onSubmit={search}>
        <label>
          {t("패키지 URL", "Package URL")}
          <input
            required
            maxLength={1024}
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            placeholder="pkg:npm/example"
          />
        </label>
        <label>
          {t("버전", "Version")}
          <input
            required
            maxLength={256}
            value={version}
            onChange={(e) => setVersion(e.target.value)}
            placeholder="1.2.0"
          />
        </label>
        <button type="submit">{t("검색", "Search")}</button>
      </form>
      {query && <ImpactResults key={sequence} query={query} />}
    </>
  );
}

function ImpactResults({ query }: { query: PackageVersion }) {
  const t = useText();
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ ...query, page: String(page) });
  const load = useAccountLoad<Page<Impact>>(`/admin/sbom-impact?${params}`);
  return (
    <section
      className="panel"
      aria-label={t("영향 조회 결과", "Impact results")}
    >
      <div className="panel-heading">
        <h3 className="sbom-identifier">
          {query.package} · {query.version}
        </h3>
      </div>
      <State {...load}>
        {load.data?.items.length ? (
          <div
            className="table-scroll"
            role="region"
            aria-label={t("패키지 영향 표", "Package impact table")}
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th>{t("검사 소스", "Scan source")}</th>
                  <th>{t("소유자", "Owner")}</th>
                  <th>{t("영향", "Impact")}</th>
                  <th>{t("재검사 요청", "Rescan request")}</th>
                </tr>
              </thead>
              <tbody>
                {load.data.items.map((row) => (
                  <ImpactRow key={row.job_id} row={row} query={query} />
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty>
            {t(
              "영향을 받거나 확인이 필요한 검사가 없습니다.",
              "No affected or unverified scans found.",
            )}
          </Empty>
        )}
        {load.data && (
          <Pagination
            page={page}
            total={load.data.total}
            size={load.data.page_size}
            onChange={setPage}
          />
        )}
      </State>
    </section>
  );
}

function ImpactRow({ row, query }: { row: Impact; query: PackageVersion }) {
  const t = useText();
  const { user, reconcileSession } = useApp();
  const [confirm, setConfirm] = useState(false);
  const [stale, setStale] = useState(false);
  const [pending, setPending] = useState(false);
  const [receipt, setReceipt] = useState<{
    created: boolean;
    notified: boolean;
  } | null>(null);
  const [error, setError] = useState("");
  const running = useRef(false);
  const form = useMemorySubmission();
  const send = useAccountMutation();
  async function request() {
    if (running.current || stale || row.requested || receipt || !confirm)
      return;
    const attempt = form.beginSubmission(query);
    running.current = true;
    setPending(true);
    setError("");
    try {
      const result = await send<{ created: boolean; notified: boolean }>(
        `/admin/sbom-impact/${encodeURIComponent(row.job_id)}/request-rescan`,
        query,
      );
      if (!form.isCurrentSubmission(attempt)) return;
      if (
        typeof result?.created !== "boolean" ||
        typeof result?.notified !== "boolean" ||
        (!result.created && result.notified)
      )
        throw new APIResponseError();
      setReceipt(result);
    } catch (e) {
      if (!form.isCurrentSubmission(attempt)) return;
      if (e instanceof APIError && e.status === 409 && !e.code)
        reconcileSession(user.id);
      if (e instanceof APIError && e.code === "impact_changed") {
        setStale(true);
        setError(
          t(
            "검사의 영향 상태가 변경되었습니다. 다시 검색하세요.",
            "This scan's impact changed. Search again for current results.",
          ),
        );
      } else {
        setError((e as Error).message);
      }
    } finally {
      if (form.isCurrentSubmission(attempt)) {
        running.current = false;
        setPending(false);
        setConfirm(false);
      }
    }
  }
  return (
    <tr>
      <td>
        <Link to={`/jobs/${encodeURIComponent(row.job_id)}`}>{row.source}</Link>
        <small className="mono">
          {row.profile} · {row.content_hash?.slice(0, 12) || "—"}
        </small>
      </td>
      <td>
        {row.owner_name}
        <small className="mono">{row.owner_id}</small>
      </td>
      <td>
        {row.status === "affected" ? (
          <span className="badge high">{t("영향 있음", "Affected")}</span>
        ) : (
          <span className="badge unknown">
            {t("영향 미확인", "Impact unknown")}
          </span>
        )}
      </td>
      <td className="sbom-action">
        <ErrorMessage value={error} />
        {stale ? null : row.requested || receipt ? (
          <span role="status">
            {receipt?.created
              ? receipt.notified
                ? t(
                    "재검사를 요청하고 소유자에게 알렸습니다.",
                    "Rescan requested. The owner was notified.",
                  )
                : t(
                    "재검사 요청을 기록했습니다. 알림함에 전달되지는 않았습니다.",
                    "Rescan request recorded. No inbox notification was delivered.",
                  )
              : t("이미 재검사를 요청했습니다.", "Rescan already requested.")}
          </span>
        ) : confirm ? (
          <>
            <p>
              {t(
                "소유자에게 이 패키지의 재검사를 요청합니다.",
                "Request an owner rescan for this package.",
              )}{" "}
              <strong>
                {query.package} · {query.version}
              </strong>
            </p>
            <div className="toolbar">
              <button
                type="button"
                disabled={pending}
                onClick={() => void request()}
              >
                {t("요청 확인", "Confirm request")}
              </button>
              <button
                type="button"
                disabled={pending}
                onClick={() => setConfirm(false)}
              >
                {t("취소", "Cancel")}
              </button>
            </div>
          </>
        ) : (
          <button type="button" onClick={() => setConfirm(true)}>
            {t("재검사 요청", "Request rescan")}
          </button>
        )}
      </td>
    </tr>
  );
}

export function PackageRescanRequests({ job }: { job: Job }) {
  const t = useText();
  const { user } = useApp();
  const [page, setPage] = useState(1);
  const load = useAccountLoad<Page<PackageVersion & { created_at: number }>>(
    `/scans/${encodeURIComponent(job.id)}/sbom-rescan-requests?page=${page}`,
  );
  const mode =
    job.source_type === "git" && snapshotCommit(job) ? "snapshot" : "latest";
  return (
    <section
      className="panel form-panel"
      aria-labelledby="package-rescan-heading"
    >
      <h2 id="package-rescan-heading">
        {t("패키지 재검사 요청", "Package rescan requests")}
      </h2>
      <State {...load}>
        {load.data?.items.length ? (
          <>
            <ul className="sbom-requests">
              {load.data.items.map((item) => (
                <li key={JSON.stringify([item.package, item.version])}>
                  <strong>{item.package}</strong> · {item.version}{" "}
                  <small>{timestamp(item.created_at)}</small>
                </li>
              ))}
            </ul>
            {user.id === job.owner_id && (
              <>
                <p>
                  {job.source_type === "git"
                    ? t(
                        "비공개 저장소는 Git 인증 정보를 다시 입력하세요.",
                        "For a private repository, re-enter your Git credentials.",
                      )
                    : t(
                        "원본 ZIP 파일을 다시 선택하세요.",
                        "Select the original ZIP file again.",
                      )}
                </p>
                <Link
                  className="button"
                  to={`/new?from=${encodeURIComponent(job.id)}&mode=${mode}&profile=full`}
                >
                  {t("Full 재검사 준비", "Prepare Full rescan")}
                </Link>
              </>
            )}
          </>
        ) : (
          <Empty>
            {t("패키지 재검사 요청이 없습니다.", "No package rescan requests.")}
          </Empty>
        )}
        {load.data && load.data.total > load.data.page_size && (
          <Pagination
            page={page}
            total={load.data.total}
            size={load.data.page_size}
            onChange={setPage}
          />
        )}
      </State>
    </section>
  );
}
