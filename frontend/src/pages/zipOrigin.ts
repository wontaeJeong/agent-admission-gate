type Text = (ko: string, en: string) => string;

export function zipOriginRows(value: unknown, t: Text): Record<string, string> {
  const title = t("ZIP 출처", "ZIP origin");
  if (value == null)
    return { [title]: t("출처 기록 없음", "No origin record") };
  const incomplete = {
    [title]: t("출처 기록 불완전", "Origin record incomplete"),
  };
  if (typeof value !== "object" || Array.isArray(value)) return incomplete;
  const {
    status,
    repository,
    commit_sha,
    provider,
    key_id,
    artifact_sha256,
    attestation_sha256,
  } = value as Record<string, unknown>;
  if (
    typeof artifact_sha256 !== "string" ||
    !/^[0-9a-f]{64}$/.test(artifact_sha256)
  )
    return incomplete;
  const archive = {
    [t("ZIP 파일 SHA256", "ZIP artifact SHA256")]: artifact_sha256,
  };
  if (status === "unverified")
    return {
      [title]: t("검증되지 않은 출처", "Unverified origin"),
      ...archive,
    };
  if (
    typeof repository !== "string" ||
    !repository.startsWith("https://") ||
    typeof commit_sha !== "string" ||
    !/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/.test(commit_sha)
  )
    return incomplete;
  const source = {
    [t("원본 저장소", "Origin repository")]: repository,
    [t("원본 커밋", "Origin commit")]: commit_sha,
  };
  if (status === "declared")
    return {
      [title]: t("제출자 직접 입력", "Declared by submitter"),
      ...source,
      ...archive,
    };
  if (
    status !== "verified" ||
    (provider !== "gitlab" && provider !== "ghes") ||
    typeof key_id !== "string" ||
    !key_id ||
    typeof attestation_sha256 !== "string" ||
    !/^[0-9a-f]{64}$/.test(attestation_sha256)
  )
    return incomplete;
  return {
    [title]: t("신뢰된 CI 서명 검증 완료", "Verified by trusted CI"),
    [t("CI 제공자", "CI provider")]:
      provider === "gitlab" ? "GitLab" : "GitHub Enterprise Server",
    ...source,
    ...archive,
    [t("서명 키 ID", "Signing key ID")]: key_id,
    [t("서명 증명 SHA256", "Attestation SHA256")]: attestation_sha256,
  };
}
