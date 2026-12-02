import type { EngineVersions } from "./api";
import { useText } from "./context";

export function EngineVersionText({ engine }: { engine: EngineVersions }) {
  const t = useText();
  return (
    <>
      {t("엔진 버전", "Engine version")}:{" "}
      {engine.engine_version || t("미보고", "Unreported")} ·{" "}
      {t("DB 버전", "DB version")}:{" "}
      {engine.database_applicable === false
        ? t("해당 없음", "Not applicable")
        : engine.database_version || t("미보고", "Unreported")}
    </>
  );
}
