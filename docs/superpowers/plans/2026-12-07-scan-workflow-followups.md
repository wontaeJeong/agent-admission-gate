# Scan workflow follow-up implementation plan

**Goal** Close M1–M6 of the existing delivery record through reviewable PRs.
**Architecture** Reuse the current APIError, history/location state and draft recovery. Isolate tooling maintenance from product behavior.
**Spec** [검사 워크플로 후속 설계](../specs/2026-12-07-scan-workflow-followups-design.md)

| Change | Files and contract | Proof |
| --- | --- | --- |
| M2/M3 | useLoad carries APIError.code and ScanCompare only asks to compare unlinked ZIP for code=unlinked_zip with 422. ComparisonFinding accurately represents stored primitive/null values and display remains safe. | Browser distinguishes real unlinked ZIP and unrelated 422, legacy findings render. |
| M1/M6 | Test useDraft through lifecycle with controlled Date and storage. Review confirmation checks only null or valid review ID before unlocking. | Repeated lifecycle writes leave timestamp stable, edit updates it, false/0/empty review remains uncertain, valid null allows manual retry. |
| M5 | SavedViews carries valid account-specific listing state between detail routes. ScanHistory and ScanCompare hand off a separately checked history query for the exact owner/current comparison source. | Browser search→detail→summary→search and paginated history→compare→history, reject foreign or invalid state. |
| M4 | Investigate documented tool warnings in current Bun-based CI. Make small supported corrections where demonstrated, retain intentional negative controls. | Baseline CLI exit status/stderr, repeat builds, backend and web suites, document distinctions. |

- [ ] Capture baseline and write behavior regressions before each implementation.
- [ ] Run focused regressions plus required web/backend/build/document checks, and capture changed representative UI states.
- [ ] Update delivery evidence and requirement traceability, request independent reviews, and merge only after exact-final-head CI passes.
