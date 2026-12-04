import { useCallback, useEffect, useState } from "react";
import { api, APIError } from "./api";
import { useApp } from "./context";
import { sessionCoordinator } from "./session";

export type AccountAPI = <T = any>(
  path: string,
  init?: RequestInit,
) => Promise<T>;
export function useAccountApi(): AccountAPI {
  const { user, reconcileSession } = useApp();
  return useCallback(
    async <T>(path: string, init: RequestInit = {}) => {
      const capture = sessionCoordinator.capture();
      try {
        return await api<T>(path, {
          ...init,
          headers: { ...init.headers, "X-AAG-Account": user.id },
        });
      } catch (e) {
        if (
          sessionCoordinator.isCurrent(capture) &&
          e instanceof APIError &&
          e.status === 409
        )
          reconcileSession(user.id);
        throw e;
      }
    },
    [user.id, reconcileSession],
  );
}

export function useAccountLoad<T>(path: string, revision = 0) {
  const request = useAccountApi();
  const [state, setState] = useState<{
    path: string;
    data: T | null;
    error: string;
    loading: boolean;
  }>({ path, data: null, error: "", loading: true });
  useEffect(() => {
    let live = true;
    const abort = new AbortController();
    setState((previous) =>
      previous.path === path && previous.data
        ? { ...previous, error: "" }
        : { path, data: null, error: "", loading: true },
    );
    request<T>(path, { signal: abort.signal })
      .then((data) => {
        if (live) setState({ path, data, error: "", loading: false });
      })
      .catch((e) => {
        if (!live || (e instanceof DOMException && e.name === "AbortError"))
          return;
        const denied =
          e instanceof APIError && [401, 403, 404, 409].includes(e.status);
        setState((previous) => ({
          path,
          data: denied || previous.path !== path ? null : previous.data,
          error: (e as Error).message,
          loading: false,
        }));
      });
    return () => {
      live = false;
      abort.abort();
    };
  }, [path, revision, request]);
  return state.path === path
    ? state
    : { path, data: null, error: "", loading: true };
}
