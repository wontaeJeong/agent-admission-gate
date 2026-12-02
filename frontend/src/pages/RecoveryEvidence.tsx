import { Link } from "react-router-dom";
import type { ScanRecovery } from "../api";
import { useApp, useText } from "../context";

export function RecoveryEvidence({
  recovery,
  sourceType,
  rerun,
}: {
  recovery?: ScanRecovery;
  sourceType: string;
  rerun?: string;
}) {
  const t = useText();
  const { user } = useApp();
  if (!recovery || (!recovery.requires_rescan && !recovery.risk_count))
    return null;
  return (
    <section
      className="recovery-evidence"
      aria-label={t("위험 검토와 엔진 복구", "Review and recovery")}
    >
      {recovery.risk_count > 0 && (
        <p>
          <strong>
            {t("위험 판단이 필요한 발견", "Risk findings for review")}
          </strong>{" "}
          · {recovery.risk_count}
        </p>
      )}
      {recovery.requires_rescan && (
        <>
          <strong>
            {t("필수 엔진 복구 후 재검사", "Restore required engines")}
          </strong>
          {recovery.failed_engines.length ? (
            <ul>
              {recovery.failed_engines.map((engine) => (
                <li key={engine.name + engine.status}>
                  <code>{engine.name}</code> · {engine.status}{" "}
                  {(user.role === "admin" || user.reviewer) && (
                    <Link
                      to={
                        "/jobs?scope=all&failed_engine=" +
                        encodeURIComponent(engine.name)
                      }
                    >
                      {t("영향받은 검사", "Affected scans")}: {engine.name}
                    </Link>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p>
              {t(
                "미완료 엔진을 식별할 수 없습니다. 원본 실행 기록을 확인하세요.",
                "The incomplete engine could not be identified. Check the original execution record.",
              )}
            </p>
          )}
          <p>
            {sourceType !== "git"
              ? t(
                  "복구 후 ZIP 파일을 다시 선택해 검사하세요.",
                  "Select the ZIP file again after recovery.",
                )
              : t(
                  "복구 후 다시 검사하세요. 비공개 Git 저장소는 인증정보를 다시 입력하세요.",
                  "Run a new scan after recovery. Re-enter credentials for a private Git repository.",
                )}
          </p>
          {rerun && (
            <Link to={rerun}>
              {t("복구 후 재검사", "Rescan after recovery")}
            </Link>
          )}
        </>
      )}
    </section>
  );
}
