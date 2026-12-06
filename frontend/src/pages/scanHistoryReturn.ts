import { historyFilter } from "../returnPaths";

type ScanHistoryContext = {
  accountId: string;
  sourceId: string;
  currentId: string;
  baselineId: string;
  filters: string;
};

export function scanHistoryReturn(
  value: unknown,
  accountId: string,
  currentId: string,
  baselineId: string,
): string | null {
  if (!value || typeof value !== "object") return null;
  const state = value as Partial<ScanHistoryContext>;
  if (
    state.accountId !== accountId ||
    state.currentId !== currentId ||
    state.baselineId !== baselineId ||
    typeof state.sourceId !== "string" ||
    !/^[A-Za-z0-9_-]{1,64}$/.test(state.sourceId) ||
    typeof state.filters !== "string" ||
    state.filters.length > 2048
  )
    return null;

  const query = new URLSearchParams({ tab: "history" });
  for (const [key, val] of new URLSearchParams(state.filters)) {
    if (
      query.has(key) ||
      !historyFilter(key, val) ||
      /[\\\x00-\x1f\x7f]/.test(val)
    )
      return null;
    query.append(key, val);
  }
  const url = `/jobs/${state.sourceId}?${query}`;
  return url.length <= 2048 ? url : null;
}
