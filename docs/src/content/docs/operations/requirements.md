---
title: 요구사항 추적과 검증 범위
---

2026-11-17까지 확인된 제품 요구사항을 독립 저장소에 반영했습니다. 이 문서는 사내 코드와 동작이 완전히 같다는 주장이 아니라 구현 지점·검증 방식·외부 전제조건을 연결하는 기준입니다.

편의기능 PR #16–#29는 독립 검토와 최종 head 필수 CI 5개 성공 후 병합됐습니다. [편의기능 전달 기록](https://github.com/wontaeJeong/agent-admission-gate/blob/main/docs/engineering/2026-11-17-convenience-roadmap-delivery.md)에 실제 PR/head/CI·검증 범위·원래 판단 22건과 최종 판단 2건(총 24건)의 비용·6개 Minor를 남깁니다. 전체 검토 I1/I2의 최종 수정 PR은 범위 재검토·정확한 head CI가 병합 조건이며 실제 결과는 해당 PR에 기록합니다. 운영 활성화·배포나 성능 SLA를 뜻하지 않습니다.

| 요구사항 | 구현 지점 | 검증/운영 전제 |
| --- | --- | --- |
| Git/ZIP, static/full, async/sync | service.py, routes_scans.py | source 경계/상태 전이 테스트; 실 Git 네트워크는 배포 검증 |
| 취소, 시간/용량/동시성, 재시작 | sources.py, service.py | subprocess timeout/cancel/복구 테스트 |
| 캐시·강제 재검사 | content hash + profile/policy/config | 소유자 격리, 캐시 재사용, 예외 재평가 |
| 캐시 유효기간 | service.run/scan, result.engine_started_at | test_cache_expiry에서 반복 적중, 원본 시작 기준 만료 경계, 원본 시각 없는 과거 기록의 재실행 확인 |
| 엔진·DB 버전 비교 | scanners.py, service.py, scan_comparison.py, EngineVersionText | test_engine_versions의 Grype 보고서→저장→상세·비교 API, DB 비적용·구버전 결측·버전 변경 및 브라우저 증거 |
| Cisco MCP/Skill | scanners.py, tools.json/SKILL.md 감지 | 실제 고정 버전 바이너리 smoke + 정상/집계 위험도/실패 계약 테스트 |
| Syft/Grype/Grant/OSV | native adapters, SBOM 전달/수 대조 | Syft/Grant 고정 바이너리 허용/거부 smoke; Grype DB·OSV 운영 확인 별도 |
| ALLOW/REVIEW/BLOCK + Action | policy.py, findings/action UI | critical block, incomplete review, model downgrade 금지 |
| 온프렘·Bedrock·SystemOne | llm.py | provider contract fixture, usage 결측/실패; 실 계정 별도 |
| 연결 앱별 발급 키 | Device Code 발급 시 client_id 기록, 등록자별 활성 키 수·마지막 사용 조회·일괄 회수 | 실 발급·인증과 감사 이력, 미연결 과거 키·다른 앱 격리, 대상 변경 시 재확인, 비활성화 후 기존 키 회수 및 브라우저 검증 |
| Keycloak/SSO | routes_identity.py + identity_lifecycle.py | PKCE·서명·nonce/issuer/audience·만료·재사용 및 비활성/그룹 제거·장애 시 차단 테스트(모의 계약); 실제 Keycloak/상위 IdP 동기화·verifier 연결은 배포자 검증 필수 |
| 로그인 복귀·세션 만료·계정 바인딩 (A1) | return_paths.py, OIDCState.return_to, App.tsx, session.tsx, api.ts | test_return_paths/test_session_return: SSO·로컬 로그인 뒤 검증된 pathname/query 복귀, callback 목적지는 저장 state만 참조; test_account_bound_mutations: 이전 폼 계정과 새 쿠키 계정 불일치 409·쓰기 없음; session 단위/session-return E2E: 만료 전 flush·중복 401 병합·늦은 응답 폐기·403 권한 변경 안내·대시보드 복귀, GET 503/연결 오류의 명시적 재시도·mutation 미재전송·로그인 유지·두 탭 격리. 임의 발견 선택 연결은 E1/F09에서 검증하며 실제 IdP 연결 검증은 별도 |
| 계정별 초안·이탈 보호 (A2/F02) | drafts.ts, useDraft.ts, DirtyForms.tsx, DraftRecovery.tsx, main.tsx와 검사·검토·게시판 폼 | drafts 단위: 24시간 경계, 20개·합계 256KiB, schema와 account/target 격리, 원시 필드 allowlist·URL 인증 정보 제외. drafts E2E: 두 폼 단일 경고, 새로고침·SSO 뒤 명시적 복구, 탭 변경·visibility/pagehide 동기 flush, 저장 실패 표시와 폼 유지, 같은 target GET5xx/network·재시도 중 입력/초점 유지와 오류 표시(401/403/404는 캐시 제거), 로그아웃/계정 전환 정리와 stale cleanup 차단, 권한 재확인·내부 코멘트 자격 상실 제거, 결정 완료·mutation409·게시글 revision 변경의 읽기 전용 초안 및 새 revision 확인 뒤 명시적 재편집, 현재 admin만 공지 수정, 폼 수명/tuple 소유권/제출 버전 확인으로 늦은 응답의 새 초안 삭제·이동 차단, 게시판 flag. PAT·ZIP 본문/핸들·API 키 원문은 저장하지 않으며 같은 탭에서만 복구. C2 신규 검토 상태도 독립 사유 초안과 종료 후 읽기 전용 복구로 연결. 최종 생성 응답 회귀는 empty/truncated/ID 누락의 실제 commit 뒤 입력 보존·명시 GET·재전송 차단을 검증. unchanged-flush hook 회귀는 전달 기록 M1 후속 |
| 목록 복귀·저장된 보기 (A3/F03) | saved_views.py, routes_saved_views.py, SavedView migration, listNavigation.ts, SavedViews.tsx와 검사·검토 목록/상세 | test_saved_views: 본인/account-bound/interactive 제한, 20개·이름/필터 allowlist, revision CAS, 기본 보기 교체 시 이전 revision 증가, SQLite/PostgreSQL 실제 동시성·migration 왕복. listNavigation 단위와 saved-views E2E: query/페이지/행/스크롤 복귀·직접 진입·history·범위 밖 페이지 조정, 검색 debounce, 명시 URL 우선·재로그인 기본 보기, 권한 상실 안내·수정, 두 탭 충돌·명시적 재편집, 늦은 저장/조회 완료 보호. C1/E2 필터 확장 시 versioned allowlist도 함께 갱신. [PR #18](https://github.com/wontaeJeong/agent-admission-gate/pull/18): 동일 화면 쿼리 변경 시 요청 경로에 맞는 결과 이후에만 페이지·스크롤 복원; E1 검증 중 확인한 즉시 스크롤→필터/페이지/보기 적용 경계는 현재 계정·URL·결과를 확인한 rememberPosition을 탐색 직전에 호출해 보존; BFCache 없는 문서 간 실제 뒤로가기와 새 빈 쿼리 진입·재로그인·새로고침 구분. 중첩 detail/summary 및 history/compare 복귀 문맥 제한은 전달 기록 M5 |
| 현재 반입 가능 여부 | GET /api/admission, 소스·내용 SHA256·요구 프로필별 읽기 전용 조회 | test_admission에서 실제 엔진 시각·실행 횟수, Full SBOM·모델 증거, 정책·revision, 적용 예외 만료·철회, SSO 검토자 자격, 이력 충돌과 소유자·scan:read 범위 검증 |
| SBOM 패키지 영향 조회 | 관리자 패키지·정확한 버전 조회, 소유자 재검사 요청 및 검사 상세 | 과거 Full SBOM 및 Static·누락 데이터, 생태계·버전 구분, 권한·동시 요청 중복 방지, 실제 소유자 알림과 Full 재검사 경로 검증 |
| 사내 CI ZIP 출처 검증 | ZIP 업로드·검사 메타데이터, 보호된 GitLab·GHES 서명 도구 | 저장소·커밋·실제 ZIP 해시·제출 API 키와 서명 검증, 직접 입력·과거 ZIP·캐시 격리 및 실제 사내 러너 설정 확인 |
| 발견별 예외 신청·추적 | 검사 상세의 선택된 지문/발생 순번, 원본 소스·SHA256 검증, 관리자 결정과 실제 적용 검사 연결 | test_exception_requests와 finding-exceptions E2E로 권한·만료·불변 원본·재검사 적용·양방향 추적 검증 |
| 필수 엔진 복구 | scan_recovery.py, job_query.py, RecoveryEvidence | test_scan_recovery와 engine-recovery E2E로 위험과 미완료 동시 표시, 엔진별 조회, 재검사, 승인 차단 검증 |
| 이전 조건으로 재검사 (B1/F01) | ScanRequest·Job lineage, scan_lineage migration, sources.clone, Scans.tsx·scanRerun.ts | 소유자/동일 소스 유형/정규 Git URL 확인, ZIP은 명시적 원본만 연결; checkout 전 snapshot 의도 저장, SHA-1/SHA-256 임시 Git fixture와 fetch 실패·timeout·HEAD 불일치의 latest 대체 금지; 기존 승인 복제 없음·캐시의 현재 예외 재평가; SQLite/PostgreSQL backfill·왕복; rerun E2E의 명시 제출·PAT/ZIP 재입력·초안 선택·불명확한 POST 후 최신 목록 확인·늦은 GET/POST 폐기. 신규 메타데이터 라벨 한·영 제공. 실 원격 서버의 임의 commit fetch 허용 여부는 배포 환경에 따름. [PR #19](https://github.com/wontaeJeong/agent-admission-gate/pull/19) 병합 |
| 동일 대상 검사 이력 (B2/F05) | scan_history.py, routes_scans.py, ScanHistory.tsx, Scans/App, history 전용 로그인 복귀 allowlist | Git 정규 source+기준 owner, ZIP 명시 root+owner 및 기존 단독 이력. staff의 타 소유자 이력 혼합 금지, API 키 scan:read/본인 ceiling·검토 섹션 전체 생략, 현재 조회 가능한 세션에만 명시 검토 상태 projection. ref/profile/status count/rows 동일 필터, 기본25/최대100·created_at/id 내림차순, 원래/최종 판정·엔진 범위·캐시·요청/확정 commit 표시. 두 행 baseline/current 선택·교환, 원래 목록 복귀, empty 재검사·오류 읽기 재시도, desktop dark/light·mobile·한국어 증거. 실제 SQLite/PostgreSQL 및 Playwright 검증. 선택한 두 검사의 진입은 B3 결과 비교로 연결. [PR24](https://github.com/wontaeJeong/agent-admission-gate/pull/24) 병합 |
| 저장된 검사 결과 비교 (B3/F05) | scan_comparison.py, routes_scans.py, ScanCompare.tsx, App/api, B2 이력 진입 | 양쪽 scan:read/소유권을 먼저 확인하고 다른 owner·source type·Git 정규 identity를 거부. 미연결 ZIP은 명시 확인 후 대상 동일성 경고 유지. 중복 fingerprint 배열 보존, 유일한 잔여 후보만 이동 후보, 모호함·신규 관측·미검출과 심각도/예외 변경 분리. profile/policy/revision/coverage/미보고 provenance의 비교 한계를 요약 위에 표시하고 상세 메타데이터를 제공한다. 실패·취소는 메타데이터만, 새 판정·승인·해소 수 및 도메인 변경 없음. 각 1,000건 유한 처리, 실제 SQLite/PostgreSQL 권한·Playwright/모바일 키보드 스크롤·한국어 검증. [PR #25](https://github.com/wontaeJeong/agent-admission-gate/pull/25) 병합. 모든 422의 ZIP 확인 안내와 nullable DTO 타입 정밀도는 전달 기록 M2/M3 후속. 분류 필터는 전체 저장 결과에서 선택한 범주를 추린 뒤 페이지를 나누며 선택 시 첫 페이지로 이동한다. 비교 한계 뒤 변경 요약과 일치·예외 용어 설명을 제공하고, 모바일의 메타데이터·요약 순서는 유지한다. |
| 비교·요약 탐색과 검토 제출 복구 | ScanCompare, ScanHistory, ScanSummary, SavedViews, 검사 상세의 최신 검토 확인 | 미연결 ZIP만 확인, 과거 발견 투영, 필터를 보존하는 복귀, 손상된 확인 응답에서 재제출 차단, 초안 수명 주기 회귀 |
| 특정 발견 공유·읽기용 요약 (E1/F09) | findingSelection.ts, Scans.tsx, ScanSummary.tsx, scan_summary.py, routes_scans.py | 전체 저장 배열 기준 fingerprint/0-based occurrence, 중복·누락·잘못된 선택의 대체 금지, severity/engine/q와 로그인·polling·탭 이동 유지. owned_job/scan:read 요약은 명시 필드만 사용하며 API 키에는 검토 섹션 전체 제외; 현재 조회 가능한 세션에만 공개 검토 상태/결정 사유 포함. 심각도→engine/rule/path/line 상위20개·전체/생략 수·UTC·coverage/한계·원래/최종 판정, 사용자 Markdown escape·자격증명/오류/내부 코멘트/Raw JSON 제외. 인증된 요약 화면·복사 실패·Markdown 다운로드·모바일·print CSS와 한/영 문구를 검증. literal q=`all`/`allow`의 실제 순차 입력·URL 유지·필터 초기화 회귀 포함. [PR #20](https://github.com/wontaeJeong/agent-admission-gate/pull/20) 병합 |
| 권한 범위 통합 검색 (E2/F08) | search_index.py, routes_search.py, finding_search_index migration, SearchEntry/Search | interactive 전용·API 키 금지, 원본 scope predicate 이후 count/limit/cursor, literal token AND와 2–200자/8토큰, 최신 Job/Review 판정. 전체 저장 순서 기반 발견 occurrence, 안전 필드만 색인, 완료/캐시와 원자 저장. 구버전·미완료 색인의 total=null 및 준비 안내, 100개 ID keyset/작업별 transaction backfill·중단/재개. SQLite/PostgreSQL 실제 migration·10만 발견 첫/다음 페이지·query plan 측정. URL 유형/범위/검색어, 입력·IME 제외 단축키, AbortController/generation, 계정별 목록 복귀, desktop dark/light/mobile 및 오류/권한/빈 결과 캡처. 기본 flag false, [PR #26](https://github.com/wontaeJeong/agent-admission-gate/pull/26) 병합 |
| user/admin + reviewer 직교 | auth.py + 모든 router | owner isolation, reviewer/admin, 비활성 사용자, last admin |
| 1회 노출·90일 API 키 | APIKey, 개인/관리자 화면 | 해시 보관·만료·폐기·scope ceiling |
| 8자리/10분 Device Code | DeviceClient/Grant | 승인/거절·poll interval·한 번 교환·만료·교환 시 사용자 확인; API 키 기본 비활성 |
| 담당자·업무 이력 (C1/F06) | review_workflow.py, review_query.py, Review/ReviewEvent, review_claims migration, Reviews/ReviewActivity | revision CAS claim/release·독립 reviewer·자기 claim/승인 차단·현재 자격 재검사·기존 decision 배정 검사, stale release 사유 및 changes_requested 보존. 실제 SQLite/PostgreSQL 동시 HTTP 요청·backfill/왕복·이력 보호, 공개 업무 이력 owner/staff 조회. pending 전체 의미 유지, actionable/assignee/stage/q/sort 및 저장 보기/로그인 복귀/대시보드 predicate 일치. UI 사유 초안409·권한 상실·불명확한 저장 후 명시적 조회/재시도, dark/light/mobile 증거. flag 기본 false, off는 새 전이만 차단하고 확장 상태 읽기/배정 결정 권한 유지. C2 알림 확장·철회/보완, C3 후속 검토로 연결. [PR #21](https://github.com/wontaeJeong/agent-admission-gate/pull/21) 병합 |
| 철회·보완 및 변경 알림 (C2/F10·F06) | review_workflow.py, review_changes migration, review_updates, ReviewActivity 및 독립 초안 | 요청자 pending 철회, 현재 담당자 보완 요청, 요청자 설명 보충과 유효 담당 복귀. 검사 verdict/effective_verdict/result/hash 불변. SQLite/PostgreSQL CAS 경합·migration 왕복·보존 guard·업무/이력/감사/알림 원자성. 수신 opt-out·현재 권한·본인/중복 제외·안정적 읽음 경계. UI409·불명확한 저장·권한 상실 시 초안 보존, 명시적 재편집, dark/light/mobile 및 한국어 증거. flag 기본 false. [PR #22](https://github.com/wontaeJeong/agent-admission-gate/pull/22) 병합 |
| 수정본 후속 검토 (C3/F10) | Review.previous_review_id, review_followups migration, review_workflow, Reviews/Scans/ReviewActivity | 요청자·완료 시각·동일 정규 Git URL/명시적 ZIP 계보 검증. rejected 기록 보존, changes_requested의 withdrawn/superseded 종료 및 새 pending/waiting 원자 생성. source/job unique와 revision CAS, 실제 SQLite/PostgreSQL 동시 HTTP·migration·업무/감사/알림 롤백. 승인·담당·예외 미복제, 불완전 coverage 승인 차단. B1 재검사에서 후속 요청, 권한 있는 양방향 링크와 각 content_hash,409 기존 후속 안내와 읽기 전용 초안. desktop dark/light·mobile·한국어 화면 증거. flag 기본 false. [PR #23](https://github.com/wontaeJeong/agent-admission-gate/pull/23) 병합 |
| 검토·코멘트·감사 | Review/Comment/Audit | 자기 승인 금지, 중복 결정, 내부 코멘트 비노출 |
| 개인 알림함·벨·수신 설정 | notifications.py, routes_notifications.py, Notifications.tsx | 실제 검사/검토/공개 코멘트 연결, 읽음·보관·복원·필터·페이지, 트랜잭션 중복 방지, 세션/권한/내부본문 격리, 90일 보존, 브라우저·모바일·계정 전환 |
| 키·예외 만료 감지 (D1/D2, F07) | notification_targets.py, expiration_reminders.py, MaintenanceRun/expiry_snapshot, CLI/CronJob, 관리자 운영 상태 | D2 [PR #28](https://github.com/wontaeJeong/agent-admission-gate/pull/28)과 D1 [PR #27](https://github.com/wontaeJeong/agent-admission-gate/pull/27) typed 권한·기존 알림 호환. SQLite/PostgreSQL 실제 1만 건 초과 후보·anti-join/keyset·중복 경합·옵트아웃·정확한 단계·시각 변경·부분 실패/재실행·읽기 전용 무쓰기·migration 보존. 앱 내 저장 집계와 사용자 읽음 구분, 2시간 지연/재활성화/설정 누락 표시, actual-app desktop/mobile/Korean 증거. default/stg/prod flag false 및 Cron suspend, 실제 활성화·배포는 별도 |
| 키 교체 준비·예외 재검토 (D3, F07) | Integrations.Keys, Admin.Exceptions, useMemorySubmission, 기존 발급·폐기·예외 API | 실제 OIDC/API 브라우저에서 이름·권한만 복사, 기존/신규 키 read 동시 성공, read-only scope ceiling, 원문 일회 표시·저장소/URL/감사 미저장, 현재 발급 비활성·DOM 우회 차단, 별도 사유 필수 폐기, 지연 응답 중 새 입력·계정 전환·unmount 보호, 불명확 쓰기 후 명시적 GET, 원래 해시/지문 보존·새 해시의 별도 예외·수동 재검사 진입. 자동 폐기/연장 없음. [PR #29](https://github.com/wontaeJeong/agent-admission-gate/pull/29) 최종 수정 head 재검토·CI 확인 후 병합 |
| 예외 allowlist | source/hash/fingerprint/expiry | 다른 소스/내용에 적용 금지, 다음 검사 적용 |
| 사이드바/라우트/9개 상세 탭 | App.tsx, Scans.tsx | 브라우저 탐색·모바일 overflow·실 데이터 |
| 사용자 설정·표시 이름 | routes_profile.py, AccountSettings.tsx | 본인 세션 전용·계정/감사 식별자와 분리, 이름 저장/초기화·이름 소유자 격리, 브라우저 로컬 화면 설정 구분 |
| 역할별 대시보드/Recharts | Dashboard.tsx, routes_metrics.py | UTC zero-fill, 7/14/30/90, role scope |
| Git·ZIP 접수 중복 방지 | ScanSubmission, ScanService.submit, CLI 및 웹 복구 | 소유자+키 원자 예약, 요청 해시 충돌 409, SQLite/PostgreSQL 동시 제출, 응답 유실과 CLI·웹 재전송 검증. additive migration a401a401a401 |
| CLI 검사 대기 | cli.scan/upload/wait, show_scan | test_cli_wait의 Git·ZIP·기존 ID 공통 종료 코드, 비동기 제출 시 단일 POST |
| API·토큰 사용량/CSV | Usage, routes_metrics.py | REST/MCP HTTP 요청과 이전 부분 MCP 도구 호출 구분, 역할 범위, onprem/bedrock/systemone 분리, null와 0 구분 |
| 공지/VOC/내부 검토 | routes_boards.py, Boards.tsx | Markdown XSS, visibility, revision conflict, 읽음/상태/고정 |
| stg 비노출 기능 개발 | AAG_BOARDS_ENABLED | false이면 메뉴와 API 모두 숨김 |
| Graphite & Plum / light·dark | styles.css | 6개 palette/mode 조합 대비 테스트 |
| CSS 기반 기존 로고 | Brand.tsx, original assets | 동일 SVG path, CSS+favicon 동시 변경 브라우저 테스트 |
| 웹폰트/코드 하이라이트 | Pretendard/D2Coding, Markdown | 자체 제공 폰트, 다크 코드 고정, raw HTML 미허용 |
| API/MCP 가이드·CLI | Integrations.tsx, cli.py, mcp_server.py | 공통 서비스/권한, CLI exit codes, 실제 MCP transport |
| Astro Starlight 문서 | docs/ | 문서 빌드 |
| 컨테이너/K8s/DB migration | Dockerfile, deploy/, Alembic | migration 및 구성 검증; 이미지·클러스터 실행 별도 |

## 범위 구분

실행 중인 임의 MCP 서버에 연결해 도구를 실행하거나 업로드 코드를 샌드박스에서 실행하는 제품이 아닙니다. 이 버전의 MCP 검사는 업로드/저장소의 `tools.json` 정적 메타데이터이며, 네트워크 endpoint와 stdio 실행 스캔은 기본 공격 표면에 포함하지 않습니다.

SystemOne은 현재 보조 검토 질문(noul)으로 통합했습니다. 임의 choice/score 질문 실행 서비스, 운영 과금 단가 편집, 지속적인 세션 포스트모템 수집은 이 제품의 구현 요구사항으로 확정되지 않았습니다. 특히 Claude Code 세션/커밋/릴리스 포스트모템 프롬프트 논의는 본 제품의 사용자 데이터 수집 기능으로 전환하지 않았습니다.

사내 인증·엔진·정책 코드가 제공되지 않았으므로 내부 구현의 모든 세부 동작을 재현했다고 주장하지 않습니다. 새로운 확정 요구사항은 이 표에 추가하고 실제 계약·UI·테스트와 함께 반영합니다.


## 통합 검색 활성화 / Search rollout

AAG_SEARCH_ENABLED는 기본값과 배포 예제에서 false입니다. 먼저 additive migration을 적용한 뒤 운영자 DB 접근으로 aag reindex-findings --batch-size 100을 실행합니다. 명령은 한 번에 최대 100개 ID를 읽고 각 작업의 결과만 따로 처리·커밋합니다. 중단하면 완료된 버전을 보존하며 같은 명령으로 재개합니다. 읽을 수 없는 과거 결과는 완료로 추정하지 않습니다.

색인 준비 후 flag를 활성화하면 상단 검색과 /api/search가 함께 열립니다. 기존 원본 검사·검토 권한은 그대로 적용되며 공유 링크는 접근 권한을 부여하지 않습니다. 오류·준비 중·0건은 서로 다른 상태입니다. 롤백은 flag를 끄고 읽기 호환 schema를 유지합니다. 첫 페이지/다음 페이지 측정은 합성 데이터와 해당 실행 환경에만 해당하며 운영 지연 보장이 아닙니다.

예외 신청 및 적용 이력 마이그레이션 `a701a701a701`은 이력이 있으면 하위 버전으로의 스키마 변경을 중단합니다. 운영에서 이전 바이너리로 되돌릴 때는 추가된 테이블을 유지하세요.
