# 작업 중 실수와 재발 방지

작업 중 확인한 실수와 실패를 날짜순으로 기록한다. 각 항목에는 현상, 원인, 해결 또는 현재 상태, 다음에 적용할 구체적인 예방 조치를 남긴다. 비밀정보, 개인정보, 원본 민감 로그는 기록하지 않는다.

## 2026-10-31: GitHub CLI 인증 실패

- 현상: `gh auth status`가 현재 GitHub CLI 계정의 인증을 실패로 보고했다.
- 원인: 로컬 CLI에 저장된 토큰이 유효하지 않다고 표시됐다.
- 대응: 별도로 연결된 GitHub 앱의 저장소 접근 권한을 확인했다. CLI 인증 문제는 앱 연결의 성공 여부와 별개로 취급한다.
- 예방: PR 작업을 시작하기 전에 사용할 GitHub 경로의 인증과 저장소 권한을 확인하고, 인증정보 자체는 문서나 로그에 기록하지 않는다.

## 2026-10-31: 샌드박스에서 Python 테스트 캐시 접근 실패

- 현상: `uv run pytest`가 기본 사용자 캐시 디렉터리에 접근하지 못하고 시작 전에 종료됐다.
- 원인: 해당 캐시가 이 작업의 쓰기 허용 경로 밖에 있다.
- 대응: 임시 캐시로 재실행했지만 네트워크 제한 때문에 의존성 다운로드가 실패했다. 저장소의 고정 의존성 설치를 권한이 허용된 환경에서 실행해 해결했다.
- 예방: 제한된 환경에서 `uv`를 실행할 때 캐시 위치와 프로젝트 가상환경의 쓰기 권한을 먼저 확인한다.

## 2026-10-31: 테스트에서 API 키 발급 경로를 잘못 지정

- 현상: 감사 내보내기 권한 테스트의 준비 단계가 405로 실패했다.
- 원인: 기존 라우터의 경로를 확인하지 않고 API 키 생성 경로를 추측했다.
- 대응: 실제 라우터에 정의된 경로를 확인해 테스트를 수정했다. 실패 출력에 일회용 테스트 토큰이 포함되어 해당 요청의 응답을 변수에 저장하고 별도로 상태를 검사하도록 변경했다.
- 예방: 기존 API를 이용하는 테스트를 작성하기 전에 라우터와 기존 테스트의 요청 경로를 확인하고, 인증 헤더를 포함한 호출을 assertion 안에 직접 넣지 않는다.

## 2026-10-31: 문서 의존성 확인 경로 오류

- 현상: 문서 디렉터리 안에서 의존성 설치 여부를 검사하면서 디렉터리 이름을 중복해 붙였다.
- 원인: 명령의 작업 디렉터리를 경로 계산에 반영하지 않았다.
- 대응: 현재 작업 디렉터리 기준 경로로 다시 확인했다. 로컬 문서 의존성은 설치되지 않았으므로 문서 빌드는 CI에서 확인한다.
- 예방: 명령에 작업 디렉터리를 지정할 때 상대 경로가 그 위치를 기준으로 해석되는지 먼저 확인한다.

## 2026-10-31: subprocess 종료 테스트의 간헐적 권한 오류

- 현상: 전체 Python 테스트에서 출력 한도 초과 후 프로세스 그룹 종료가 `PermissionError`로 한 차례 실패했다. 변경 전 전체 실행과 이후 해당 테스트 단독 실행은 통과했다.
- 원인: 종료 시점의 권한 오류까지 확인했지만 간헐적 발생 원인은 아직 특정하지 못했다.
- 대응: 실패를 숨기지 않고 기록했으며 CI 결과와 추가 실행을 확인한다.
- 예방: 프로세스 종료 관련 테스트 실패는 재실행 결과뿐 아니라 최초 오류와 재현 여부를 함께 기록하고, 원인을 확인하기 전 환경 문제로 단정하지 않는다.

### Browser installation mirror (2026-11-02)

- Failure: the first Playwright Chromium download returned a truncated archive in this environment.
- Resolution: Playwright retried against its alternate mirror and the browser tests ran successfully.
- Prevention: verify browser installation and run the browser suite before relying on screenshots; retain the retry output when diagnosing download failures.

### Mobile account submenu (2026-11-02)

- Failure: the nested account menu extended beyond a 390px viewport despite being visible to the browser.
- Resolution: reduce menu widths on small screens and verify the submenu's bounding box.
- Prevention: inspect narrow viewport screenshots and assert horizontal menu bounds, not visibility alone.

### Profile migration lint (2026-11-02)

- Failure: the new migration did not meet Ruff import ordering.
- Resolution: sorted the imports and reran lint and migration checks.
- Prevention: run both Ruff check and format checks on migrations before the full test suite.
- A temporary Playwright config in the frontend root was picked up by the formatting glob. It was formatted for local verification and excluded from the PR; keep local test configuration formatted or outside checked globs.

### Profile save during session changes (2026-11-02)

- Failure: a delayed profile-save response could update a later login session's sidebar, and typing during a pending save could be overwritten.
- Resolution: re-fetch authoritative profile data for the current account after each completed save, keep successful saves synchronized after navigation, and disable the input during save.
- Prevention: exercise delayed responses across logout and login in a browser test, including unchanged identity data.
### Review revisit verification (2026-11-02)

- Failure: a browser-test setup command used repository-relative paths while already in the frontend directory, so it could not create the test files.
- Cause and resolution: the command's working directory was overlooked; the files were created from the repository root and the test was rerun.
- Prevention: check paths against the command's declared working directory before creating files or launching a test.

- Failure: the first mobile screenshot captured the sidebar halfway through its closing animation, obscuring the review panel.
- Cause and resolution: the capture followed the viewport resize before the CSS transition settled. The test now enables reduced motion and waits until the sidebar is outside the viewport.
- Prevention: wait for the final responsive layout before taking screenshots, and inspect the captured image as well as checking for overflow.

- Failure: an exact label lookup stopped resolving after a controlled textarea had been filled, although the textbox retained the correct accessible name and value.
- Resolution: the browser test now locates the control by its textbox role and accessible name.
- Prevention: use accessible role-and-name selectors for assertions on populated form controls and inspect the accessibility snapshot when selectors behave unexpectedly.

- Failure: the frontend formatting check picked up an unformatted temporary Playwright configuration and failed; a subsequent forced-remove command was rejected by the command policy.
- Cause and resolution: the temporary file matched the check's `*.ts` glob. It was removed by its exact path without force, after which the formatting check passed.
- Prevention: remove temporary configuration files before repository-wide format checks and use a specific non-forced removal command.

### Scan scope regression verification (2026-11-02)

- Failure: an authorization test initially assumed the bootstrap administrator was not reviewer-qualified, but the fixture creates that administrator with the reviewer flag enabled. The test now explicitly removes the qualification and checks the administrator and API-key boundaries separately.
- Prevention: inspect fixture roles and permissions before asserting role-specific behavior, and use concise test tracebacks so fixture data such as temporary test tokens is not printed.
- Failure: the first browser assertion ran after the URL changed but before the lazy-loaded scans screen replaced the dashboard, and an initial mobile screenshot captured the sidebar mid-transition. The test now waits for the scans heading and the sidebar's final position before taking screenshots.
- Prevention: wait for the destination UI and completed responsive transitions, not only the navigation URL, before inspecting controls or capturing screenshots.
- Failure: a file-creation command used a repository-relative prefix while already in the frontend directory. It was rerun from the repository root with the correct paths.
- Prevention: check the command's working directory before constructing relative output paths.

### Parallel changes to lessons (2026-11-02)

- Failure: independent branches appended to the same end of the lessons file and Git reported a merge conflict.
- Resolution: retained both branches’ entries and verified the merged diff.
- Prevention: rebase each PR on current main and review shared documentation before merging.
### Review branch refresh (2026-11-02)

- Failure: a connector upload helper assumed that temporary orchestration metadata from an earlier task was still available after the handoff.
- Resolution: reconstruct the file list and object hashes from the committed Git tree before uploading.
- Prevention: derive handoff state from durable repository objects rather than in-memory tool state.

### Usage accounting formatting check (2026-11-02)

- Failure: the first `ruff format --check` run reported unformatted new tests and metric helpers.
- Cause: the format check was run before formatting the edited files.
- Resolution: ran the repository formatter on the changed Python files.
- Prevention: format changed files before running the final lint and format checks.

### Usage browser verification setup (2026-11-02)

- Failures: a formatter ran from the repository root and found none of the frontend paths; the first usage browser test expected an API-key creation response of 200 instead of 201.
- Cause: the command's working directory and the existing route's documented status were not checked first.
- Resolution: reran the local formatter from `frontend` and corrected the browser test to expect 201.
- Prevention: confirm the command directory and inspect route status codes before writing browser setup assertions.

### Usage screenshot timing (2026-11-02)

- Failure: the first mobile screenshot caught the sidebar sliding out and the chart bars still animating.
- Cause: the capture followed a viewport change and data load before animations had finished.
- Resolution: request reduced motion, disable screenshot animations, and wait for a populated chart bar before capture.
- Prevention: inspect screenshots at each viewport and wait for visible chart geometry rather than only page visibility.

### Unobserved usage history and repeatable browser tests (2026-11-02)

- Failures: review found that pre-collection MCP HTTP days appeared as zero, and a second browser test run on the same database failed its absolute count assertions.
- Cause: zero-filled buckets assumed data existed before collection began, while the browser fixture reused its database across runs.
- Resolution: persist the collection-start boundary, mark earlier days unknown and the first day partial, and compare browser counts to scoped baselines with a unique key.
- Prevention: test the collection boundary explicitly and rerun stateful browser scenarios against the same database.

### Responsive chart capture retry (2026-11-02)

- Failure: the browser test timed out while waiting for a chart bar after resizing.
- Cause: the chart replaced its SVG path during a responsive rerender, leaving an in-page wait attached to a detached element.
- Resolution: poll a fresh locator and wait for its geometry to stabilize.
- Prevention: reacquire responsive chart elements while waiting instead of holding a DOM node through a resize.

### Coverage note browser assertion (2026-11-02)

- Failure: a browser assertion still expected the original sentence after adding the rollback limitation.
- Cause: the test matched an entire sentence whose wording had intentionally changed.
- Resolution: assert the two meaningful coverage statements independently.
- Prevention: keep browser assertions focused on the behavior or facts the UI must communicate.

### Dashboard scope fixture after integration (2026-11-02)

- Failure: two dashboard-scope browser tests timed out after merging the usage changes.
- Cause: their mocked metrics response lacked the new REST and MCP fields needed by the dashboard.
- Resolution: update the fixture to include the corresponding usage fields and rerun the combined suite.
- Prevention: inspect and update shared API response fixtures whenever a screen gains required response fields.

### Git push authentication (2026-11-02)

- Failure: direct Git push could not authenticate without an interactive credential prompt.
- Cause: the local Git remote lacked usable push credentials in this environment.
- Resolution: publish the branch through the connected GitHub service.
- Prevention: verify the intended publication channel before attempting a push and keep credential prompts disabled in automation.

### Main refresh object race (2026-11-02)

- Failure: an immediate object lookup failed while a concurrent fetch was still updating the local object store.
- Cause: the lookup ran before the fetch completed.
- Resolution: retried after the fetch reported the updated branch and verified the commit before rebasing.
- Prevention: wait for the fetched ref or object before starting dependent Git operations.

### Admin key verification (2026-11-02)

- Failure: the first browser-test setup used paths relative to the repository while already inside the frontend directory, and assumed the login form followed the selected language. A later fixture edit also changed an expected count without adding its intended row.
- Cause: commands and fixtures were written before checking their exact working directory, existing labels, and resulting test data.
- Resolution: corrected the paths and labels, added the missing synthetic row, and reran the tests. Synthetic credential-bearing responses were separated from assertions so failure output does not print their values.
- Prevention: inspect the command working directory and existing UI labels first; verify fixture changes before relying on a failing assertion, and keep credentials out of assertion expressions and fixture output.

### Admin key state and usage windows (2026-11-02)

- Failure: returning from a revoked key initially showed the old list state, and future-dated records were included in a rolling 30-day total. A mobile capture also caught the sidebar mid-transition.
- Cause: the list retained its previous fetch, the usage window had no upper bound, and the screenshot was taken immediately after changing viewport size.
- Resolution: refresh and clamp the list on return, bound the usage window at the current time, and wait for the sidebar to finish moving before capture. Apply the same wait to the account-settings mobile capture, which independently had the same issue.
- Prevention: test return navigation after mutations, seed records on both sides of time windows, and check mobile element bounds before screenshots.

### Isolated browser configuration and pagination bounds (2026-11-02)

- Failure: the first complete browser suite failed on a boards workflow, and the formatting check reported a temporary configuration file. Oversized page numbers also caused a database offset overflow during regression testing.
- Cause: the isolated test configuration did not reproduce the normal boards flag, its temporary TypeScript file was not formatted before the check, and page inputs had no database-safe upper bound.
- Resolution: match the normal test flags, format and remove the temporary configuration, and validate pagination inputs before querying.
- Prevention: compare isolated test settings with the repository configuration before running the suite, exclude temporary files from final checks, and test extreme numeric inputs at API boundaries.

### Admin key API and MCP event compatibility (2026-11-02)

- Failure: the first admin-key implementation changed an existing array response and counted historical MCP tool events as HTTP requests.
- Cause: the admin endpoint's external consumers and the concurrent MCP HTTP instrumentation were not accounted for in the initial design.
- Resolution: retain the array endpoint, provide a separate paginated search endpoint, and label REST HTTP, MCP HTTP and legacy tool records separately with explicit MCP collection coverage.
- Prevention: check existing endpoint contracts and coordinate event units and collection boundaries across concurrent features before defining metrics or UI labels.

### Concurrent lessons entries (2026-11-02)

- Failure: integrating the current main branch produced a conflict in the lessons log.
- Cause: independent feature branches appended entries at the same end of the file.
- Resolution: preserve both sets of entries and verify the combined branch.
- Prevention: merge concurrent append-only entries deliberately and check for conflict markers before committing.

### Cross-branch integration setup (2026-11-02)

- Failure: an integration worktree command used the new directory as its working directory before it existed. The first combined browser suite also failed two dashboard tests after MCP metrics changed the response shape.
- Cause: setup order and independently changed mock fixtures were missed.
- Resolution: create the worktree from the existing checkout, and coordinate the dashboard fixture updates with the MCP metrics work.
- Prevention: create a worktree before selecting it as a working directory, and run combined browser tests when concurrent features share an API response.

### Browser verification after main update (2026-11-02)

- Failure: five review browser checks used an older frontend entrypoint after new hashed assets had been built.
- Cause: the served `dist/index.html` still referenced the earlier bundle; the reason it was stale has not been established.
- Resolution: rebuild, verify the entrypoint references the new bundle, and rerun the browser suite.
- Prevention: verify the generated entrypoint after rebuilding an integrated branch before using browser-test failures to diagnose source changes.

### Identity lifecycle tests and browser captures (2026-11-02)

- Failure: the existing successful OIDC login test returned 503 after the new lifecycle gate was introduced; its fixture supplied an identity token but no authoritative lifecycle response.
- Cause and resolution: a valid identity token is not proof of a currently enabled upstream account. The OIDC test now explicitly supplies a mocked lifecycle result, while separate tests exercise missing and unavailable sources.
- Prevention: update authentication fixtures when adding a new mandatory trust boundary and test both the missing-provider and successful-provider cases.
- Failure: initial screenshot capture could not connect to a server launched in a different execution session, and an immediate mobile capture caught a responsive transition mid-animation.
- Resolution and prevention: start the server and browser in the same execution session, wait for readiness, and wait for responsive transitions before capturing each layout. Captures contain only synthetic data.

### Identity revocation review (2026-11-02)

- Failure: review reproduced a credential issued after a concurrent revocation sweep and a device grant exchanged after it expired during provider checks.
- Cause and resolution: authorization and issuance used separate transactions, and polling reused a timestamp captured before network calls. Single-process revocation generations now guard issuance, and exchange checks expiry again immediately before consumption.
- Prevention: exercise concurrent deactivation between identity verification and each credential write, and advance the clock across external calls in expiry tests.
- Failure: a Keycloak gateway 404 or a group moving between paginated reads could be mistaken for an authoritative removal and permanently revoke an active user's credentials.
- Resolution and prevention: ambiguous results now fail closed without a destructive sweep; the verifier must independently confirm Keycloak access and upstream status, bound to the requested access-group ID. Test gateway errors, moving membership, and independently confirmed removal separately.
- Failure: an initial browser-test command used a path prefixed with `frontend/` while already running in that directory, so the intended test file was not created.
- Prevention: resolve paths against the command's actual working directory and check that targeted tests are discovered before interpreting a browser run.

### Noninteractive Git push (2026-11-02)

- Failure: pushing the reviewed branch failed because Git had no noninteractive GitHub credentials available.
- Resolution: publish the same committed tree using the connected GitHub app instead; no credentials are stored in the repository.
- Prevention: verify the available authenticated publishing path before relying on command-line push.

### Migration validation scratch database (2026-11-02)

- Failure: a migration-test setup command was rejected because it attempted to remove a fixed temporary database path.
- Resolution: use a unique new temporary SQLite path for each validation run.
- Prevention: avoid deleting a pre-existing path as test setup; select an isolated scratch path instead.

### Notification inbox integration (2026-11-16)

- Failures: the first preview check could not find its accessible menu name; rapidly changing tab and category restored the old tab.
- Cause: Radix's generated `aria-labelledby` took precedence over the explicit menu label, and a category handler retained the previous route render's tab value.
- Resolution: explicitly override the generated menu label reference and update independent filters against the current browser URL. The browser scenarios now pass without inserting artificial waits between filter actions.
- Prevention: inspect the accessibility tree and test successive filter changes during route transitions, rather than assuming a click has already committed a React render.
- Failures: mark-all was disabled when unread items were beyond the visible page, and a failed count request prevented manual list refresh.
- Cause: the button only examined visible rows, while list invalidation was coupled to successful count responses.
- Resolution: enable mark-all from the full inbox unread count and advance list refresh independently of count success. Both cases were reproduced with failing browser checks before fixing them.
- Prevention: include multi-page unread boundaries and partial endpoint outages in inbox verification.
- Failures: visual inspection found a preference form without panel padding and vertically stacked checkbox rows; the initial preview capture included a lazy-loading background.
- Cause and resolution: shared label styles inherited `flex-direction: column` and the base panel supplied no padding. Specify row direction/padding in the notification styles and wait for loaded inbox rows before capturing the preview.
- Prevention: inspect settings as well as list screenshots, at desktop and mobile widths, and wait for meaningful content before captures.
- Setup notes: an initial Playwright CDN download was not a valid archive; its built-in alternate host completed the install. Lint also removed an unused test import, and one patch was reapplied after checking the formatter's actual line layout.
- Prevention: use the installer's supported fallback, run lint before commits, and match patches to the current formatted source.

### Notification review boundaries (2026-11-16)

- Review reproduced a stale tab reading a new cookie account's inbox, an uncommitted delivery consumed by mark-all, lost row focus during polling, and an unrelated preference overwritten by another device.
- Resolution: bind each notification request to the rendered account and reconcile sessions; use a per-recipient counter held through commit for snapshots; preserve same-filter rows during refresh while clearing denied data; send preference deltas. Native new-tab links use an opening route that persists read state, and filtered unread counts govern mark-all.
- Prevention: exercise shared-cookie tabs, open database writer transactions, delayed refresh with a focused row, and independently changed settings rather than only sequential single-tab flows. Regression tests reproduced each material issue before the fix.
- Integration verification then found that older identity-mocked browser tests made real unauthenticated count requests, triggering the new fail-closed session reconciliation. Their fixtures now supply the count response alongside the mocked identity; real-session notification tests retain the real API.
- Prevention: when a shared authenticated shell gains a new mandatory read, update identity mocks to model its session consistently and rerun the complete browser suite. Use short traceback output for credential-bearing fixtures so failure diagnostics do not print synthetic token values.

### Browser runner drift (2026-11-16)

- Failure: PR CI could not install Chromium dependencies because `ubuntu-latest` selected Ubuntu 26.04, unsupported by the repository's locked Playwright 1.56.1.
- Resolution: pin the web job to Ubuntu 24.04, which is present in that Playwright release's dependency manifest; keep the same browser and test versions.
- Prevention: pin browser-test runner OS versions alongside the Playwright lockfile and review OS support before changing either. Rerun CI rather than bypassing a failed required check.

### Convenience design contract review (2026-11-16)

- Failure: an initial planning draft combined API-key scan summaries with human-review details, left legacy decisions ambiguous during changes-requested, and omitted the requested snapshot commit from persisted Job fields. Some execution-plan prose also used the wrong language. These were document defects found before implementation or publication.
- Resolution: restrict review sections to authorized interactive sessions, gate every decision path on workflow state, bind content submissions to the captured account, persist target_commit/rerun_mode, and rewrite the plans in Korean.
- Prevention: check proposed convenience paths against existing authorization contracts, trace failure retries through stored fields, review transition tables against legacy endpoints, and validate feature coverage, cross-links and document language before publishing a plan.


### A1 session return verification and fixtures (2026-11-17)

- Failure: the unmodified backend baseline timed out in two full-profile `wait_job` tests on this machine. Cause: globally installed scanner binaries were discovered, unlike CI's application-only environment. Resolution: run backend and browser-test API processes with `.venv/bin:/usr/bin:/bin` as PATH and invoke uv by its absolute path; all scanner production code stays unchanged. Prevention: record scanner availability when establishing a baseline and keep deterministic unit/integration verification separate from installed-scanner smoke tests.
- Setup failures: the shell has no `python` alias, Chromium had not been installed for the locked Playwright version, and first-pass imports/generated Alembic source did not satisfy Ruff formatting. Resolution: use the project `.venv/bin/python`, install the locked Chromium bundle in temporary storage, and apply Ruff import/format tools. Prevention: check executable/browser paths and format generated migration source before final checks.
- Fixture defect found during self-review: the first stale-account payload draft used guessed scan/board fields and a nonexistent comment target; the first synthetic OIDC screenshot result used unsupported verdict/severity/action values. Resolution: use the real ScanRequest/PostRequest fields, a real owned target and BLOCK/high/builtin/security response values. Prevention: derive fixtures from the real schema and policy contract so removing an authorization guard would permit the mutation being tested.
- Browser failure: intercepting only the external authorization URL never ran after the real login endpoint's redirect; Chromium attempted DNS for the synthetic host. Cause: route interception did not cover the redirected authorization request. Resolution: serve a real loopback HTTPS authorization fixture using an ephemeral self-signed certificate, scoped test-only TLS relaxation, and the real callback/JWT/PKCE handlers. Token/discovery/JWKS doubles remain at the external boundary. Prevention: use a real HTTP redirect chain for browser SSO tests and never weaken production TLS or log authorization parameters.
- Regression fixture failures: fake identity/profile tests navigated to real unauthenticated scan reads and correctly reached the new expiry flow. One older expectation also applied a delayed save after a same-account new login generation. Resolution: provide matching synthetic read responses and require the old generation's save result to be discarded. Prevention: keep all authenticated reads consistent with identity doubles and test both a different account and a new generation of the same account.
- Capture failure: the initial 390px screenshot caught the sidebar halfway through its responsive transform and obscured the content. Resolution: wait until the sidebar's right edge is outside the viewport and assert no document horizontal overflow before capture. Prevention: wait for stable responsive layout, not merely setViewportSize, for every mobile evidence image.
- Browser selector failure: an expiry test looked for an existing tab as a button after cookies were cleared; the real poll had already moved to the expiry view. Resolution: assert the expiry notice directly after the normal four-second job poll. Prevention: use observed accessible roles and test the real asynchronous trigger instead of an unnecessary intermediate action.

- Cross-tab gap reproduced during self-review: a successful SSO callback reloaded the second app but did not broadcast its newly verified account, leaving the first tab's prior form visible until polling. Resolution: publish an observation marker only when the account returned by `/auth/me` changes, including null on logout/expiry; normal reads do not broadcast again. Prevention: use a real two-tab SSO callback without manually injecting the storage event, and assert both stale-submit rejection before observation and old-form removal afterwards. Local storage coordinates invalidation only and never establishes authentication.
- Controller setup failures: a fetch into protected main checkout metadata was initially denied and then succeeded using the approved metadata-write permissions. The first GitHub repository lookup also used an unsupported argument alias before its discovered schema was read. Prevention: use the correct permissions for Git metadata writes and read the exact deferred-tool schema before calling it; never log authentication values.

- Final browser-suite failure: the shared backend rejected the last workflow login with the unchanged 10/IP/minute limiter after adding two local-login regressions to the existing real-session suite. Resolution: keep the local-return test on the local app and run generic expiry through the isolated real OIDC fixture, then run the whole suite on a fresh disposable API/database. Prevention: include shared rate budgets in integration-test isolation; do not weaken production rate limits or add sleeps to hide test interference.

### A1 independent review fixes (2026-11-17)

- Review finding: notification responses rejected by the API generation gate as 409 were treated as current server account conflicts. An old Alice request could therefore reconcile a newer Alice session and remount its edited form. Cause: the wrapper checked account ID but did not compare the request generation before its reconciliation side effect. Resolution: capture the generation when the notification request starts and require it to remain current before reconciling a server 409. Prevention: cover delayed GET/PATCH requests through the real notification hook and delayed mark-read/preferences responses across same-account logout/login, then assert the newer edited form survives. Keep a current server-409 positive control so the fix does not suppress authoritative conflicts.
- Review finding: common read errors were reduced to text and the prior browser test merely navigated away/back, leaving the required 403 permission recovery and 503/network retry controls unimplemented. Resolution: preserve HTTP status/read-retry eligibility in useLoad, show bilingual permission guidance with a full-size dashboard action for 403, and provide an explicit retry that reissues only the failed GET for connection/503 errors. Prevention: click the actual recovery controls in browser tests, retain the authenticated account, and verify a failed mutation is never replayed by read recovery.
- RED evidence: the real notification-hook tests reproduced two unwanted reconciliations; the delayed preferences browser response restored a newly edited checkbox. Six new read-policy unit cases and four actual-control browser cases failed before implementation. After the fixes the focused six browser cases and all 65 frontend units passed.
- Test setup corrections: Vitest discovers `.test.ts`, not `.test.tsx`, in this repository, and a generic Comments label also matched a category select before the settings form settled. Resolution: render the real hook with createElement in a `.test.ts` file and target the checkbox by accessible role. Prevention: inspect test discovery patterns and ambiguous accessible labels before interpreting setup failures as product RED.

### A2 draft storage and browser boundaries (2026-11-17)

- Setup mistakes: the first test-write command repeated the `frontend/` prefix while already in that directory, so no test file was created; the initial router text replacement left the removed BrowserRouter JSX behind, and a context default inferred the literal `true` return type. Resolution: correct the working-directory-relative path, mount RouterProvider, and declare the confirmation return type as boolean. Prevention: inspect the actual file after mechanical edits and run TypeScript before browser verification. The required RED evidence was then obtained from the real storage behavior assertions against importable unimplemented stubs, not from these setup errors.
- Browser selector failures: controlled textarea content affected an implicit wrapping label, and a latest-decision text query also matched the disclosure copy. Resolution: add stable bilingual aria-labels to controlled textareas and scope the latest-server assertion to the existing review panel. Prevention: keep the user-facing accessible name stable as the controlled value changes and scope repeated content by its semantic section.
- Browser harness races: the first cancel/continue test attached its second dialog handler before the first router-effect confirmation had completed. A later full-document goto ran immediately after the URL changed while the destination had not yet rendered, leaving a counting-only dialog listener unable to handle a residual beforeunload. Resolution: await each dialog decision, await the destination heading, and remove the counter before document navigation. Prevention: synchronize against the completed user-visible transition, not only a changed URL. A canceled reload also leaves Playwright's reload/load wait pending; trigger the browser's location.reload and assert the beforeunload decision and preserved form instead.
- Clock test failure: installing Playwright's clock still advances with wall time, so a 299ms fast-forward could exceed the 300ms debounce after action overhead. Resolution: pause the installed clock at a fixed time before entering data, then advance exactly 299ms and 1ms. Prevention: distinguish installed and paused virtual clocks when asserting timer boundaries; never add sleeps or weaken the production debounce to repair a test.
- Product gap reproduced in self-review: an already expired tab had no current user ID, so an explicit logout observation skipped its retained draft cleanup. Resolution: invalidate stored foreign-account drafts directly from the observation, then establish identity only through auth/me. A second RED case showed that an unauthenticated startup read in another tab broadcast null and erased same-account expiry drafts. Resolution: only explicit logout publishes null; expired/unauthenticated reads retain drafts, while verified different-account reads clear them. Prevention: test expiry, explicit logout and other-account observation separately, including an expired observer tab and a newly opened unauthenticated tab. This narrows the earlier A1 lesson's null-on-expiry behavior for the A2 preservation contract.
- Product gap reproduced in self-review: treating every read failure as an unsupported schema permanently disabled the underlying form when sessionStorage itself was blocked. Resolution: distinguish malformed/unsupported saved data from browser storage failures; only unsupported data requires explicit discard, and unavailable storage leaves inputs editable with a visible warning. Prevention: assert form editability as well as error visibility for storage getter and quota failures.
- A1 review harness note: an optional reviewer harness assumed `frontend/node_modules/esbuild`, which is absent from the locked Vite 8/Rolldown dependency tree. No reproduction ran, and the static finding was correctly reported as static. Resolution: the A1 fixer reproduced it through the real hook in existing Vitest with RED→GREEN evidence. Prevention: inspect installed locked tooling before choosing a harness and do not install an unrelated bundler for review.
- Product gap reproduced in self-review: internal-comment cleanup lived in the Comments form, which never mounts after qualification loss makes the whole review unreadable. Resolution: prune the authenticated account's internal comment drafts when auth/me confirms loss of staff qualification; retain public and other-account drafts. Prevention: exercise same-account reconciliation with the old form still dirty, then advance its pending debounce and fire visibility/pagehide after pruning to prove stale cleanup cannot recreate the draft.
- Resumed-run setup failure: the temporary Playwright browser directory had disappeared between work sessions. All 73 full-suite cases failed at browser launch before product interactions; the earlier shell launcher also had an unavailable process handle after the runtime transition. Resolution: inspect the configured browser path, reinstall the repository-locked Chromium bundle there, and rerun against a fresh API/database. Prevention: recheck ephemeral browser/tool paths when resuming a long task and distinguish launch failures from product regressions; never treat a disappeared process handle as a completed validation.
- Copy-review correction: a touched NewScan screen retained a decorative inherited heading, and read-only draft previews exposed field keys rather than localized user labels. Resolution: use factual scan-result scope copy and localized labels/choice values; regenerate all seven images and rerun build, unit, format and the four focused cases. A first copy batch repeated the frontend working-directory prefix mistake and the shell continued into unchanged-code validation after Python failed. Resolution: switch edits to the absolute task root and verify the actual diff. Prevention: gate multi-step mutation scripts on edit success and inspect changed UI copy before claiming its validation.

### A2 review round 1 — preservation and completion ownership (2026-11-17)

- I1: newly polled board/review detail pages used the shared State component's error branch, which unmounted their editors. Browser-write failure made the in-memory input irrecoverable. Resolution: opt authorized cached targets into stable child rendering with read error/retry alongside; keep same-target data through transient reads and explicit retry, but clear denied/unknown data so a retry cannot revive it. Prevention: test original textarea identity, focus and values through 503/network and recovery while draft writes fail, then assert 403 removes protected fields.
- I1 authority boundary: cached read preservation initially retained a review request form after its mutation had already returned409 and the following GET returned503. The unchanged review-revisit regression caught the stale submit action. A board revision409 had the same risk, including after closing/reopening its Editor. Resolution: keep rejected review input read-only; retain the rejected board revision in the parent, require a successful revision advancement, then explicit re-edit/discard before another submission. A different response object with the rejected revision is not fresh eligibility. Prevention: test failed and stale-successful reads, replacement editors, both re-edit/discard paths and exact submitted revisions [1,2]. Only pristine explicitly discarded fields adopt the newly verified server base; dirty fields remain untouched.
- I2: the inherited author-first edit predicate granted a demoted notice author writable recovery, while the server requires current administrator status for every notice write. Resolution: check board kind and current admin qualification before author/staff ownership in both the detail action and draft writability. Prevention: authenticate the same notice author as admin, save a draft, reconcile as user or reviewer and assert no Edit/Restore/Re-edit/Save action.
- I3: authentication generation stayed current during ordinary SPA unmount, so an old success callback cleared the same tuple's newer draft and could navigate its replacement away. Resolution: invalidate form lifetime in layout cleanup, maintain current tuple ownership, and capture submission instance/sequence/version plus fields/base revision. All five draft submitters gate destructive success/reset/refresh/navigation on markSubmitted(receipt), and guard errors/finally by current submission lifetime. Prevention: hold a real POST across leave/return/new edit, release it, fire lifecycle flushes and assert newer storage/input and route remain unchanged; also cover newer input in the same mounted form and authoritative current success.
- Test correction: the first board-conflict evidence query expected the body as an exact standalone text node, but the latest-content disclosure includes title and body in one paragraph. Resolution: assert the scoped disclosure text rather than changing product content. Prevention: inspect actual accessible content and separate a selector failure from the revision-eligibility regression, which was independently reproduced before its fix.
- I1 status precision: the first recovery classifier recognized503/network only, so an HTTP500 server/DB outage still unmounted the same cached-authorized input. Resolution: classify GET5xx failures as transient and keep authorization denials/non-retryable failures separate; POST failures never gain retry. Prevention: pin GET500/502/504 and POST500/504 policy cases plus real board/comment500 preservation with unavailable storage, followed by permission403 hiding.
- Capture correction: focusing a lower review comment scrolled the page, and Chromium full-page capture displaced fixed sidebar/skip-link painting. Resolution: normalize scroll to the document top only inside opt-in capture, preserving the active element and the subsequent focus assertions. Prevention: inspect fixed chrome in full-page evidence as well as document width; do not change product focus behavior to manufacture screenshots.

- Tracking-script correction: a final docs update again resolved repository-relative paths from the docs directory and failed before editing; the unguarded shell still launched an unchanged-docs build. Resolution: rerun using the absolute task root and `set -e`, inspect the actual tracking diff, then build the edited docs. Prevention: make the absolute repository root and fail-fast shell mandatory for multi-step edit/validation commands.

### A2 review round 2 — receipt version reuse (2026-11-17)

- Residual I3/R1: a receipt captured version1, but conflict discard reset the mounted form to0 and one new edit reused1. Releasing the earlier accepted board PUT then cleared the newer draft and closed the editor. Resolution: keep edit versions monotonic across discard, qualification pruning, successful clear and pristine server-field/base adoption; only a new form instance initializes at0. Keep `isCurrentSubmission` independent of edit version so the pending request settles busy while stricter `markSubmitted` rejects destructive completion. Prevention: delay an accepted PUT across the revision2 poll, discard the resulting conflict, make exactly one new edit, release success and assert editor/value/storage plus enabled Save after lifecycle flush. Audit every reset rather than only direct typing.

- Communication note (controller-supplied): progress updates repeatedly mixed Japanese or a Han-script word into Korean, including further recurrences during E1 and B3 (a Han-script substitution for the Korean word for comparison). Resolution: restate the update in natural Korean. Prevention: scan the entire final outgoing message, not only its intended draft sentence, for Han, Hiragana and Katakana characters before sending, while allowing ordinary technical English; remove unintended language mixing. No product behavior changed.

## 2026-11-17 — A3 saved views and list return

- A create-name conflict initially set the same read-only conflict flag as a stale edit revision, leaving a corrected new name unable to submit. The browser regression failed on the disabled save button. Only an existing edit now requires explicit revision acknowledgement; new-view validation conflicts preserve input and allow an explicit retry. Keep create validation and edit CAS recovery separate.
- The first ownership test sent an empty PATCH and the first CAS race reused an existing name, testing request validation/name uniqueness instead of ownership/CAS. Use a valid changed field and unique synthetic race names so each assertion exercises its intended boundary.
- SQLite migration inspection reused a pooled connection after another process dropped and recreated tables and returned stale index metadata. Discard pooled connections after every external migration before inspecting the schema; PostgreSQL and SQLite roundtrips both use isolated synthetic storage.
- Browser setup initially omitted the existing OIDC helper's HTTPS trust option, used a Korean locator after selecting English, and omitted Origin on explicit fixture writes. Reuse the fixture's complete trust/language/CSRF contract, with absolute fixture API URLs; do not weaken production authentication or CSRF to repair tests.
- A broad Scans locator could select sidebar navigation before lazy detail content mounted. Scope the return action to main content. Select the scope control by its combobox role; wrapping-label lookup did not consistently identify it despite its accessible name.
- A delayed-default test passed its URL assertion but left a second intercepted GET running at teardown. Intercept one controlled request and await its fulfillment before asserting and finishing. This was test teardown, not evidence of stale navigation; the completed-response assertion separately confirms that a newer explicit URL wins.
- The controller's sandbox-level PostgreSQL readiness probe could not see the owned server, leading to a redundant restart attempt; no data changed. Verify readiness in the same escalated execution context used by database tests before restarting any owned fixture.

- Self-review found that a network failure after an accepted save allowed retry before checking current resources. A browser test aborted the accepted response and failed on the still-enabled save button. Ambiguous writes now require an explicit latest-view reload before further mutations; no write is replayed automatically.
- Immediate viewport-resize capture caught a finite sidebar transition mid-animation. Disable animations in opt-in evidence captures and inspect mobile images before publishing them. Saved-view panels reuse the existing form-panel padding rather than adding color tokens.

- Existing browser scenarios with a mocked identity need the new personal saved-view read to belong to that same synthetic session. Extend those fixtures with an empty saved-view response rather than accidentally calling an unauthenticated live API and expiring the mocked session.

- Full browser validation exposed duplicate failure alerts on denied scan scopes. Keep the single server failure alert and render scope-correction guidance as a status note. The preexisting scope regression now verifies denial and recovery together.
- A slow initial saved-view GET could overwrite a mutation's newer refreshed list or surface an obsolete server failure. Browser regressions reproduced both. Sequence every read and discard stale successes and failures; keep mutation lifetime/account/edit checks separate.
- A saved review filter allowed rejected/approved status while the existing list forwarded only pending. The strengthened browser case reproduced an unwanted pending row under rejected status. Forward the explicit status and preserve it through pagination; assert displayed rows, not only URL text.
- Queryless entries cannot be classified from the router key shape or sessionStorage URL alone. Track successfully observed account/auth-generation/resource/history entries only for the current document. A fresh document applies the current default even with a retained router key; observed within-document POP preserves the prior standard list. Explicit query and validated detail-return context always win. Across-document back to an unobserved queryless entry may apply the current default.
- Expanding A3 beyond fifteen browser scenarios hit the owned OIDC fixture's real per-minute limit. Start and stop that existing fixture per A3 scenario, preserving production limits without shared-login sleeps. Wait for the actual lazy page heading before going back; URL changes can precede committed content.

- A first-query parsing regression hid later parameters after a second question mark (for example a synthetic token field after a search value). The unit test reproduced persistence of the forbidden field. Parse the whole query after the first delimiter, validate every parameter, and validate context before it enters router return state as well as before sessionStorage writes.


## 2026-11-17 — A3 round1 review I1/I2

- I1: useLoad invalidated an old path only in its effect, so a changed-path render still exposed the previous data/loading state to pagination and scroll effects. A delayed same-mounted broad-page3 → restrictive-page1 → Back regression observed page3 rewritten to page1 before its response. Associate successful snapshots with their actual request path and hide mismatched-path data/error/loading synchronously. Preserve same-target authorized snapshots through transient reads/retry. Test delayed query transitions as well as remounted detail return.
- The loader identity fix alone kept the URL but restored scroll0 instead of the prior900: one last-list slot had been replaced by the restrictive query. Preserve validated URL/scroll per opaque history-entry identity, and mark scroll restoration complete only after matching rows and the scheduled restore; cancel a scheduled restore on cleanup.
- I2: the earlier controller/implementation ruling allowed current defaults to replace queryless URLs on cross-document Back. That ruling contradicted the binding history contract and is superseded. Store only an opaque generated entry UUID in history state and validated account/resource/URL/scroll context in tab storage. Use actual browser back_forward intent across document recreation, supplemented by within-document entry observations. A fresh navigate/relogin/reload still applies current defaults; actual Back preserves the original URL even if cached metadata is unavailable. The regression proves a new document (old JS marker absent) and navigation type back_forward, then verifies reload of the retained entry applies the current default.
- A build was attempted while intentionally RED unit imports for the not-yet-created entry helpers were still present. Finish that dependent helper implementation before using a complete TypeScript build as the next checkpoint; the final build and focused tests verify the completed dependency chain.


## 2026-11-17 — B1 rerun validation

- Browser test setup initially reused an older local E2E database after adding Job columns, so startup failed with a missing column. Use a fresh owned E2E port/database for schema changes (or migrate an owned fixture); never alter shared application data to make tests pass.
- The first browser fixture omitted the existing HTTPS certificate test option, so SSO did not complete. Reuse the complete `oidcFixture` setup, including `ignoreHTTPSErrors` for its owned synthetic provider; production TLS/auth rules remain unchanged.
- Two browser checks raced draft debounce or a same-path query transition and edited the departing form. Wait for visible saved-draft state and the destination form before testing late-response preservation; arbitrary sleeps do not prove lifecycle order.
- Focused skip-link/scroll state initially misaligned desktop/mobile evidence; normal main-region focus, font readiness and top scroll corrected it without production CSS changes. A screenshot helper also assumed every state had an h1 and timed out on denied origins. Focus the existing main region and reset scroll after font readiness; do not hide the skip link or change production CSS for evidence.
- An initial heredoc used a repository-relative path while already in `frontend`, so the test file was not written. Resolve paths against the command working directory before writes. Ruff also flagged two test import orders; run the configured formatter/import sorter before final validation.


## 2026-11-17 — B1 review gate consistency

- A binding Korean/English UI gap was initially reported as failed spec compliance but Minor/Approved. The verdict and severity were corrected to Important/Needs fixes; check that requirement gaps, issue grades and the final assessment agree before publishing a review.
- A controller `send_message` to an idle reviewer queued instructions without starting work. `followup_task` resumed the reviewer; use followup for idle work and reserve send_message for an agent already running.


## 2026-11-17 — E1 precise links and summaries

- Two test-write commands repeated the `frontend/` prefix from an already-selected frontend directory and did not write their intended files. Resolution: use the absolute worktree root for subsequent edits, inspect created files, and rerun the intended RED checks. Prevention: fail fast on writes and validate working-directory-relative paths before any dependent test command.
- Browser setup initially selected previously used ports whose owned local E2E databases predated Job lineage columns. Startup failed with a missing column, before product checks. Resolution: preserve those databases and select port28435 only after verifying its database did not exist. Prevention: verify a fresh database path, rather than assuming a different port is unused; do not reset shared data.
- The first mobile detail-tools menu was anchored to its narrow trigger and extended outside the viewport; the browser could see the copy button but could not click it. Resolution: use a normal, wrapping inline tools panel on mobile and existing color tokens. Prevention: exercise the actual mobile action and document-width checks before accepting screenshots.
- Two initial browser assertions had selector errors: print has two hidden tools groups, and the shared read alert contains both the original failure and recovery guidance. Resolution: assert zero visible tools and scope the failure to its alert. The clipboard-summary assertion also read the old copied link before its asynchronous GET settled; wait for the copied summary value. Prevention: distinguish locator/async harness failures from product regressions and await user-visible completion.
- Generated summaries initially used English-only fixed labels. Resolution: provide fixed Korean/English headings, labels and notices without changing the locale-free builder API; verify Korean tools and bilingual summary on desktop/mobile. Prevention: include generated artifact text in localization review, as well as React controls.
- Rendered Markdown regression: punctuation encoded as numeric entities blocked raw Markdown syntax but remark-gfm decoded those entities and auto-linked bare URLs, domains and emails. The actual builder→React Markdown check found six active links where only the canonical scan link was permitted. Resolution: put punctuation-bearing user values in CommonMark code spans, with a fence longer than every input backtick run and normalized control/newline characters; keep simple text readable. Prevention: test the actual Python builder output through the production frontend renderer, including URL/email, backtick and newline attacks, instead of relying only on raw-output substring assertions. The web CI job already prepares the Python environment used by this integration test.
- The code-span escape fix exposed the inherited dark inline-code fill when printing from dark mode. A focused print CSS assertion reproduced that fill against white paper. Resolution: remove inline-code fill and use the literal print-ink token within the summary print scope. Prevention: print the escaped summary from dark mode as well as inspecting its light-mode screen view.
- Existing A3 I1 failed in the E1 full suite and again alone: Back restored0 instead of the recorded on-screen900. A no-console in-memory diagnostic proved that native change saw scroll900 before its queued scroll event; the event arrived only after the filter URL changed and the shorter page had clamped to0. The entry therefore still stored0; request-path masking and RAF restore sequencing were unchanged. Resolution: return an explicit, account/current-URL/matching-data guarded `rememberPosition` callback from useListContext and call it before filter/tab/page/query navigation and SavedViews Apply. A provisional native-change listener was replaced because click-only navigation should use the same explicit contract without global interception. Prevention: retain the original no-sleep browser assertion and exercise immediate scroll→filter→Back, rather than waiting for a storage event in the test. Temporary diagnostics are removed; no production logs added.


## 2026-11-17 — E1 review round1 literal query preservation

- I1: Findings' generic URL updater treated `all` as a deletion sentinel for every field, including literal q. Actual controlled-input typing a→al→all erased the search field and prevented completing allow. Resolution: interpret `all` only for severity/engine; preserve every other nonempty value. Prevention: type each character through the real controlled input and assert each visible intermediate value, URL retention, all-filter reset, polling/reload and exact duplicate selection. Empty q still clears normally. The initial zero-delay multi-character probe observed an intermediate value; waiting on each visible character made the named sentinel failure deterministic without sleeps. An initial fixture edit script failed an indentation-specific replacement assertion before writing anything; inspect actual formatting and gate edits before dependent commands.

## 2026-11-17 — C1 review assignment and recovery

- A rapid review403 followed by session reconciliation invalidated the account generation before a pending draft debounce ran. Flushing only the decision form still lost a newly typed comment on the same page (reproduced by the real OIDC browser test). Flush every registered form through `sessionCoordinator.flush()` before qualification reconciliation; ordinary409 resource reload must retain the current form lifetime. Keep the rapid co-located draft regression and receipt guards.
- An untouched decision draft initially retained the pre-claim revision. Let a pristine loaded form adopt the latest revision/initial fields, incrementing its monotonic authored version. Dirty/candidate drafts never adopt polling revisions; test claim→release→claim→decision and explicit409 recovery together.
- Initial browser fixture assumptions used a nonexistent SSO button and select labels whose wrapping text included option labels. Inspect current link/role contracts first; use explicit localized accessible names for workflow selects. A conditional tab array also needed a tuple type to satisfy `Tabs` at build time.
- Responsive captures taken immediately after resizing included the sidebar's outgoing CSS transition. Capture with reduced motion, disable animations and verify the sidebar has left the mobile viewport before recording evidence. Keep capture opt-in and synthetic only.
- A first formatting invocation used `npm --prefix ... exec` with paths relative to the frontend, but that command retained the repository working directory. Run formatting from the explicit frontend directory. Locate files with `rg --files` before reads instead of guessing split component filenames. Imported pytest fixtures also require the explicit fixture-import lint annotation.
- Unknown write outcomes require an actual fresh authorized resource read before enabling an explicit retry. A local acknowledgement button alone does not establish current state. The uncertain-release regression preserves its reason and exercises read→manual retry without automatic replay.

- The first concurrency review overlooked the existing last-admin `FOR UPDATE` lock, which can include a reviewer decision's requester/notification recipient. A synchronized real PostgreSQL decision plus admin demotion reproduced `DeadlockDetected`: reviewer User → recipient FK versus admin requester User → reviewer User. Use `FOR NO KEY UPDATE` for active-admin serialization; it still serializes admin permission changes while allowing FK KEY SHARE. Keep the dual-engine real-HTTP regression and verify lock strength across existing callers, not only new notification sequence rows.
- The initial full browser run exposed incomplete pre-C1 review mocks: `/events` fell through to the real unauthenticated API, whose401 correctly expired the synthetic session. Stop the known-broken owned runner, add the missing authorized events response and current revision/workflow/assignee fixture fields, and rerun existing assertions. Keep fixture contracts synchronized when adding authenticated reads; never weaken production401 handling to accommodate mocks.
- A controller multiline JavaScript command used an ordinary quoted string and failed with SyntaxError before any tool/file action. It was corrected with a `String.raw` template and quoted Python heredoc. Use explicit multiline templates or structured arguments and avoid untrusted interpolation; no product/source change resulted from that failed command. The same controller error recurred after the C1 commit; no tool action occurred. During C2, a String.raw command also contained an unescaped nested backtick and failed before any tool action. Always use String.raw or structured multiline arguments, and avoid nested backticks (use concatenation or encoded content); verify the outer JavaScript parses before dispatch. The D3 controller scratch command repeated this with Markdown backticks; String.raw does not escape JavaScript delimiters. No shell action occurred. In the final delivery wave the same delimiter mistake recurred before execution; use delimiter-free script content or an independently encoded payload for long Markdown generation.

- C1 initially implemented keyset `after` activity pagination but omitted the source spec's public `page` parameter, which FastAPI silently ignored. A dual-engine page2 assertion reproduced the wrong first page. Add validated page/page_size with the same stable created_at/id order, retain after only as an additive option, and reject ambiguous page>1+after. Compare the actual API table to tests, not only the implementation brief's abbreviated endpoint list.

- The new release form initially treated any review read error as lost write eligibility, disabling its textarea and dropping focus even for a previously authorized cached503 read. The focused browser assertion reproduced that loss. Accept retryable same-target read recovery for the assignment form while retaining revision/qualification/unknown-write guards, matching the existing decision/comment contract. An earlier full browser run also observed one existing saved-view scenario with concurrent Failed to fetch/loading state; its unchanged traced isolated rerun passed, followed by the final full129/129 pass. Record all outcomes, avoid speculative shared-state fixes, and require final-head validation.


## C2 review changes validation (2026-11-17)
- The first new browser RED used a click timeout and cleanup obscured the missing-control assertion. An explicit visibility assertion now proves the absent control, with a bounded scenario timeout that leaves time for owned-fixture cleanup.
- Additive review_updates and legacy atomic-claim delivery changed existing notification DTO/count expectations. Update complete fixtures and assert each distinct event exactly once; retain the existing decision-event deduplication assertion.
- The first settings browser assertion navigated to general /settings instead of the existing /notifications?view=settings screen. Inspect the actual settings link before writing a route assertion.
- The scoped lock-order review found legacy claim notification allocation was placed before decision Job/audit writes. Move both legacy notifications after all domain/events/audit changes and retain the existing sorted inbox helper. Check producer call order, not only helper transaction ownership.
- Documentation heredocs initially emitted literal backslash-n separators. Read the generated Markdown tail and place the traceability row inside its existing table before the docs build.
- The full-check wrapper used zsh's read-only status name for a captured exit code, so the wrapper failed after its child command. Use a task-specific result_code variable (or return the command directly); inspect each child log rather than treating a trailing wrapper failure as a product test failure.
- Ruff flagged imported parametrized fixture names as unused/redefined in the new test module. Use explicit fixture re-export (workflow as workflow) and sorted imports, matching pytest discovery without broad lint suppression.
- A lesson update used a repository-relative path while the command workdir was docs. The read failed before mutation. Keep documentation edits at repository root and build-only commands in docs, and inspect the actual workdir before composing relative paths.
- A quoted Boolean server_default="true" in SQLAlchemy metadata becomes SQLite text, so raw DB-default preference rows failed the IS TRUE delivery predicate (RED on SQLite; PostgreSQL passed). Use SQLAlchemy true() for the model default, matching the migration's sa.true(), and test delivery after raw insertion that omits the new column on both engines.

## 2026-11-17 — C3 follow-up implementation checks

- Initial code discovery assumed conventional file names (backend/alembic, scan_service.py, Rerun.tsx) that this repository does not use. Reads failed without edits. Resolved by locating the actual migration/service and existing Scans form paths with rg --files; inspect the inventory before assuming module names.
- The first linked-visibility test kept the synthetic owner’s reviewer qualification enabled, so a foreign-requester link correctly remained staff-visible. Corrected the fixture to remove that qualification before asserting hidden links. Authorization tests must explicitly establish both ownership and independent staff permissions.
- The first C3 browser run used the OIDC synthetic job as a ZIP rerun origin even though its legacy fixture source type is zip, while real uploads use upload. The final flow creates an actual static ZIP scan and waits for completion. End-to-end lineage tests must use the real submission API’s persisted source contract.
- That initial browser failure was masked by context-close cleanup after an action timeout. Cleanup now tolerates an already-closed browser and an explicit visibility assertion precedes the action, preserving the primary failure. A sandbox process-inspection attempt was denied; owned browser-process diagnostics use escalation.
- A documentation append failed at JavaScript parsing because Markdown backticks were embedded in a raw template literal. No shell command ran. Use plain prose or escape template delimiters when constructing multiline tool scripts.
- Browser setup originally selected the wrapped Decision label with an exact accessible-name match; the select’s option text is included in that wrapping label. The existing form defaults to rejection, so the test now uses its explicit Decision reason label and verifies the actual saved decision. Use observed explicit accessibility names instead of guessing implicit label text.
- First lint pass found compact one-line fixture branches and unused test imports. Ruff’s fixer removed imports and its formatter expanded branches; final lint is run separately after formatting so a later formatter exit does not conceal earlier lint failure.
- The synthetic403 browser test initially expected permanent read-only state even after auth/me requalified the same owner. App intentionally remounts during reconciliation. Corrected the assertion to both persisted reason drafts, explicit restoration and no automatic replay; authorization loss and renewed qualification are separate outcomes.
- A rollback assertion assumed the assignee was the first notification recipient. The actual reviewer set also contains a synthetic bootstrap reviewer and is globally sorted. Fault injection now waits until both legitimate event kinds have been emitted, then verifies complete rollback; do not assume fixture-generated identifiers sort after named actors.

## 2026-11-17 — B2 source history implementation checks

- Initial discovery assumed return_to.py/returnTo.ts; both reads failed without mutation. Located the actual return_paths.py/returnPaths.ts with rg --files. Inventory filenames before assuming module names.
- An implementation command failed during JavaScript parsing because TypeScript template literals were embedded in String.raw. No shell command ran. Use string concatenation inside generated source or an independently quoted structured patch.
- First lint pass found unused test imports; the scoped Ruff fixer removed them. Keep test imports minimal and rerun lint separately from formatting.
- Two first browser assertions used exact getByText against text nodes whose parent also contained a link or retry guidance. The recorded accessibility trees showed correct empty/error UI. Assert the empty container's and alert's actual text, while retaining separate actionable-link/retry checks.
- The first visual pass showed history heading and filters against the panel edge because the existing panel class supplies borders but no content padding. Applied the established panel-heading structure and narrowly scoped spacing without new color tokens. Inspect desktop and mobile captures before declaring UI completion.
- Root screenshot QA found the new Korean review column showed raw pending/in_review values. Reproduced with a table-text browser assertion, localized status and reused workflowLabel; the same assertion passed with 대기 · 검토 중. Pin translated review/workflow output in the Korean browser state before capture approval.
- The isolated copy regression first used a frontend-relative CLI path from repository root, then lacked the frontend package's ESM setting. Neither reached product assertions. Use the actual frontend CLI path and a temporary package.json with type=module for out-of-tree Playwright probes.
- An exact replacement for the review JSX missed Prettier's line breaks, so the first attempted copy fix still failed the same assertion. Inspected the rendered expression, replaced each actual expression and confirmed GREEN. Assert replacement counts or inspect the changed source before rebuilding.


## 2026-11-17 — B3 stored evidence comparison checks

- Initial discovery assumed absent scanner/domain and browser test filenames. The reads failed without product edits; located the actual modules and existing fixture files instead. Inspect the repository file inventory before assuming conventional paths.
- Additional malformed-result coverage test showed that a stored coverage_complete flag plus completed engines could hide an absent or malformed findings array. Required a valid stored findings array before reporting complete comparison coverage; RED then GREEN on SQLite/PostgreSQL. Keep malformed and partial records distinct from an observed empty list.
- First lint pass found unsorted new test imports. Applied Ruff's scoped import fix and reran lint separately from formatting. Use the repository import grouping in new fixtures.
- Mobile visual QA found overly narrow table cells despite a passing page-overflow assertion. Scoped minimum table width to the comparison screen's mobile layout and made its contained scroll keyboard-focusable. Test actual column readability and keyboard scrolling as well as page overflow.
- The first unlinked-ZIP confirmation capture showed Loading because absence of tables also holds while a request is pending. Wait for the actual confirmation button before capture; screenshots must assert the intended state, not merely absence of the next state.

- Running the combined B2/B3 focused suite with capture enabled also regenerated three existing B2 images. Restored those task-generated changes from the clean base; kept only the new B3 evidence. Limit capture-enabled runs to the intended feature spec and use capture-disabled regression runs for predecessor specs.


## 2026-11-17 — E2 authorized search implementation checks

- Initial discovery assumed nonexistent source_query/routes_reviews and some frontend helper filenames. Those reads failed without mutations; inventory and existing imports located job_query/review_query/findingSelection. Inspect actual filenames before opening guessed paths.
- The first synthetic Job fixture omitted required profile, so initial failures tested fixture construction. Added the explicit static profile and reran RED to verify missing search modules/routes instead. Ensure required model fields are complete before interpreting RED.
- Initial browser runs stopped at the test provider's self-signed HTTPS page, before search assertions. Traced auth config and rendered URL, then matched the existing OIDC fixture's ignoreHTTPSErrors test context. This setting is test-only; production TLS/auth is unchanged. Recheck provider context before attributing browser failures to UI.
- A manually obsolete FindingIndex row with a current Job version exposed a false complete result. RED asserted unknown total; a shared pending-index predicate now includes stale row schema versions for both reads and backfill. Test both job and row version boundaries.
- Initial lint found imports appended below test functions. Moved the imported shared fixture to the module import block and used the scoped Ruff formatter. Keep shared fixture imports at the top.
- First benchmark next-page EXPLAIN used only the anchor job, while HTTP used the complete timestamp/ID/ordinal OR predicate. Changed the measured query to the exact keyset expression. Query plans must describe the same statement as the measured request.
- A multi-file edit call failed JavaScript parsing because a literal Markdown backtick ended its String.raw template. No shell mutation ran; removed the embedded delimiter and reran. Keep multiline shell source free of unescaped host-language delimiters.

- Root screenshot QA found scans/reviews captures byte-identical: the assertion used their shared source label and accepted outgoing content before navigation settled. Required type=reviews, selected tab, review ID and reason before capture; focused test passed with distinct review evidence. Every capture needs state-specific assertions.
- Self-review identified an unbounded forged cursor ordinal reaching SQLite INTEGER binding. Reproduced OverflowError, then bounded ordinals to the schema integer range and mapped numeric decode overflow to 422. Validate cursor scalar ranges before database binding.

- Final source review found search tab styling used active while the existing shared tabs stylesheet expects selected. Reused the established selected class without new colors; aria-selected stays the semantic boundary. Match existing component class contracts before validating visual states.

- Independent review visibility also applies to the live review status joined into finding snippets. A synthetic different-requester record was invisible through the original review GET but its status appeared in a finding snippet. RED reproduced this; reused review_queue_predicates inside the outer join so source access cannot grant review projection access.

## 2026-11-17 — D1 typed notification targets

- Initial source inspection assumed nonexistent routes_keys/test_migrations and returnTo filenames. Failed reads made no changes; actual imports and file inventory located the existing modules. Use the repository inventory before opening conventional names.
- The first new HTTP mutation helper omitted Origin, producing CSRF403 instead of exercising target authorization. Added the fixture's actual public origin and reran the same cases. Copy the complete existing HTTP security fixture contract, not only its session cookie.
- Separate target lookups after the authorized notification query exposed a transferred key's updated label. Reproduced on SQLite and PostgreSQL; projected only public label/state in the same authorized SQL statement. Keep authorization and response projection within one database snapshot.
- Existing key/exception lists cap results at500/1000, so selecting only from those rows incorrectly treats an older valid notification target as missing. Added one bounded optional exact-target query, retaining the capped ordinary list and appending at most one authorized item. Test old targets beyond the cap and foreign/role-lost actors.
- Browser assertions initially used an exact text label that included nested option text and expected a component-specific denial message before the app's403 gate. Used the rendered combobox accessible name and existing protected-route alert. Inspect the accessibility tree before changing production behavior to fit a test.
- The list error state exposed only the page Refresh control; the required inline Retry assertion failed. Added an explicit bilingual GET retry beside the error. Verify the actual recovery action, and use the account menu for language changes instead of storage changes overwritten by fixture initialization.

- Root visual QA rejected the first mobile captures because resizing from desktop caught the sidebar's150ms transition and clipped the content. Capture now asserts the sidebar's real right edge is offscreen after any needed user-visible close action. Assert settled layout geometry rather than merely setting viewport size.
- Ruff identified the imported pytest fixture as a redefinition when its test parameter used the same name. Matched existing explicit fixture re-export syntax and reran lint; avoid suppressing only the unused-import warning for reusable fixtures.

- D1 review I1 found that replacing Actor-based notification checks with live User SQL checks omitted the OIDC privilege ceiling. External group removal can lower the authenticated Actor while persisted roles remain unchanged. Eight SQLite/PostgreSQL real-auth regressions reproduced exception/reviewer/foreign-scan leakage. Inbox visibility now intersects each live admin/reviewer predicate with its effective Actor flag; owner access and delivery's existing local checks remain intact. When centralizing authorization, test both stale local grants and externally attenuated actors, including partial admin/reviewer loss, across list/count/read-all/single mutation.

## 2026-11-17: D2 탐색 경로와 초기 미구현 검증

- 현상: 최초 탐색에서 `docs/plans`와 `backend/alembic/versions`가 없었고, 신규 detector/CLI/UI의 RED 검증이 실패했다. 문서 작성 도구 호출 한 번은 템플릿 문자열 속 Markdown backtick 때문에 실행 전에 구문 오류가 났다.
- 원인: 문서와 migration 위치를 일반 경로로 추정했고, 두 문자열 문법의 구분자를 겹쳐 썼다. 테스트 실패는 각각 아직 없는 감지 모듈, CLI 명령, 관리자 섹션을 검증한 의도된 RED였다.
- 해결: 실제 `docs/superpowers/plans`, `backend/migrations/versions` 경로를 확인하고 기존 규약에 연결했다. 문서 문자열을 안전하게 구성해 재실행했다. 두 DB에서 감지 22개와 운영 중심 46개를 구현 후 검증했다.
- 예방: 새 경로는 `rg --files`로 먼저 확인하고 도구의 JavaScript와 쉘 문자열 경계를 구분한다. 정확한 float 일정 비교는 DB 문자열 표현으로 추정하지 않고 검증된 스냅샷으로 비교하며, 활성화 시각도 프로세스 시작 시각으로 추정하지 않는다.

## 2026-11-17: D2 브라우저 상태 locator 범위

- 현상: 7개 시나리오 중 실패 상태와 GET 오류 검증 2개가 실패했다.
- 원인: 실패라는 같은 문구가 운영 상태와 최근 실행에 각각 있어 strict locator가 둘을 선택했다. 기존 공통 오류 컴포넌트는 오류 본문과 재시도 안내를 같은 부모에 표시하므로 exact text로 본문만 선택할 수 없었다.
- 해결: 실제 접근성 snapshot을 확인하고 운영 상태는 panel의 status 역할, 오류는 alert 역할 안의 본문으로 검증한다. 제품 화면이나 오류 처리를 우회하지 않았다.
- 예방: 복수 문맥에 존재하는 문구는 역할과 영역으로 먼저 한정하고, 공통 컴포넌트의 실제 DOM/접근성 트리를 확인한 뒤 locator를 작성한다.
- 초기 Ruff 검증은 정렬되지 않은 신규 import와 사용하지 않는 테스트 지역 변수를 지적했다. import를 정리하고 변수 할당을 제거했으며, 최종 전체 lint/format 검증을 통과했다. 새 테스트 작성 뒤 관련 lint도 함께 확인한다.

## 2026-11-17: D2 CLI 설정 실패의 진단 경계

- 현상: 자체 검토에서 설정 로더가 예외를 내면 안전한 집계 JSON을 출력하지 못하는 경계를 발견했고, 합성 비공개 진단으로 재현한 테스트가 실패했다.
- 원인: 데이터베이스 생성/실행만 예외를 정제하고 그보다 앞선 설정 로딩은 보호하지 않았다.
- 해결: 설정 로딩 실패도 원문 예외 대신 run_failed와 실패 종료 코드로 변환한다.
- 예방: 운영 명령의 실패 테스트는 실제 처리뿐 아니라 설정 로딩·연결 생성 등 시작 전 단계도 포함하고, 예외 본문을 출력하지 않는지 검증한다.

## 2026-11-17: D2 미리보기의 SQLite 연결 시작 경계

- 현상: 리뷰의 실제 CLI probe에서 dry-run이 기존 DELETE journal을 WAL로 바꾸고, 없는 DB 경로에 파일/부모 디렉터리를 생성했다.
- 원인: 감지 함수의 SELECT-only 분기만 검증했고, CLI가 먼저 만드는 일반 Database의 mkdir·journal_mode hook은 검증하지 않았다. 기존 CLI 테스트가 이미 초기화된 DB 객체를 반환하는 mock을 사용해 이 경계를 가렸다.
- 해결: 미리보기만 실제 읽기 전용 연결을 사용한다. SQLite는 mode=ro/query_only와 일반 잠금을 사용하고 mkdir·journal_mode 변경을 생략한다. PostgreSQL은 read-only 트랜잭션을 사용한다. 새 CLI 테스트는 unopened DELETE DB의 SHA256/mode, 없는 파일/부모, 실제 WAL 커밋 가시성과 두 엔진의 쓰기 거부를 검증한다.
- 제한 확인: SQLite의 mode=ro도 조용한 WAL DB에서 잠금용 -wal/-shm 파일을 만들 수 있다. controller는 이를 일반 조정 파일로 허용하되 DB 내용·스키마·행·영구 journal mode 변경과 새 DB/부모 생성은 금지하도록 범위를 명시했다. immutable/nolock/custom VFS를 추가하지 않았다. 읽기 전용 exclusive 잠금 probe는 I/O 오류가 나 사용하지 않았다.
- 테스트 준비에서 파일명에 넣은 물음표가 SQLite URL의 query 구분자로 해석돼 WAL 파일 검증이 실패했다. 실제 대상 경로를 확인하고 URL 구분자를 제외한 공백/# 이름으로 고쳤다.
- 예방: read-only 계약은 처리 함수뿐 아니라 새 연결의 시작/종료와 파일 상태까지 검증한다. 일반 엔진 객체로 대체하지 않고 실제 CLI 생성자를 통과시키며, DB 변경과 엔진의 조정 파일 동작을 구분해 문서화한다.

### 키 교체·예외 재검토 구현 (2026-11-17)

- 현상: OIDC 브라우저 fixture가 로그인 단계에서 identity unavailable로 종료됐다. 원인은 외부 Keycloak group mock이 다음 페이지에도 같은 그룹을 반환한 것이었다. 실제 group 조회의 first offset을 반영하고 빈 마지막 페이지를 반환해 해결했다. 예방: 외부 HTTP fixture도 실제 pagination 종료 조건까지 구현하고, 준비 단계 실패를 기능 RED로 세지 않는다.
- 현상: 첫 교체 구현이 사용자가 고른 만료 기간을 90일로 초기화했다. 원인은 준비를 전체 폼 초기화로 취급한 것이었다. 이름·권한만 복사하도록 수정하고 7일 선택 보존을 실제 브라우저에서 RED/GREEN 검증했다. 예방: 준비 동작은 명시된 필드만 바꾸고 나머지 선택은 보존한다.
- 현상: 교체 발급 뒤 이름 기반 locator가 이전·신규 키를 동시에 찾았고, select의 선택 값 변경 뒤 getByLabel exact가 해석되지 않았으며, 기존 한국어 새 검사 제목을 잘못 추정했다. 선택한 key_id의 aria-current 행과 combobox role, 실제 기존 제목으로 수정했다. 예방: 동일 이름의 독립 ID와 값이 바뀐 접근성 트리를 고려하고 이미 구현된 문구·경로를 먼저 확인한다.
- 현상: 모바일 예외 행의 상태/해제 버튼이 본문 옆 너비를 차지해 해시와 안내가 좁게 분절됐다. 실제 390px 캡처에서 확인하고 선택 예외 본문 너비 검증 후 본문 flex basis를 조정했다. 예방: 긴 해시가 있는 행은 모바일에서 본문이 충분한 너비를 갖는지 수치와 캡처를 함께 확인한다.
- 현상: 탐색 중 확장자·파일명을 추측해 session.ts, drafts.tsx, 존재하지 않는 route/test 파일을 읽으려다 실패했다. 실제 rg --files 결과로 경로를 확인해 진행했다. 예방: 알려지지 않은 파일은 먼저 목록에서 확인하고 일괄 명령의 앞선 실패가 뒤의 필요한 읽기를 중단하지 않도록 독립 조회를 분리한다.
- 현상: 문서 작성 도구 호출의 raw template 안에 Markdown backtick을 중첩해 JavaScript 구문 오류가 났으며 파일 쓰기 전 종료됐다. 템플릿 안의 중첩 구분자를 제거해 해결했다. 예방: 긴 문서는 heredoc을 사용하고 바깥 도구 언어의 문자열 구분자도 함께 확인한다.

- 현상: 자기 검토에서 기존 서버가 scan:write 단독 키도 허용하지만 교체 UI의 이진 scope 변환은 read 권한까지 추가한다는 위험을 확인했다. 실제 write-only 준비가 read+write로 바뀌는 RED를 만든 뒤 서버가 반환한 scopes 배열을 그대로 복사하고 단독 write 선택을 표현했다. 예방: scope는 UI의 대표 조합으로 추정하지 않고 서버의 허용된 모든 조합을 보존하며 실제 토큰의 read 거부를 검증한다.
- 현상: 원본/변경 ZIP의 실제 검사 회귀에서 규칙 ID를 추측해 준비 assertion이 실패했다. 실제 정책의 exec.remote ID로 수정했다. 예방: 기존 도메인 식별자는 구현을 확인한 뒤 fixture에 리터럴로 기록하고 준비 오류를 기능 실패로 세지 않는다.

### 키 교체 응답 복구와 최신 목록 유지 검토 수정 (2026-11-17)

- 현상: 서버가 키를 발급한 뒤 HTTP 201 본문이 비거나 잘려도 입력이 지워지고 다시 발급할 수 있었다. 원인은 공통 API 파서가 본문 해석 실패를 빈 객체로 반환하지만 발급 완료 경로가 토큰을 검증하지 않은 것이었다. 현재 서버 토큰 형식의 사용 가능한 원문을 받은 경우에만 성공 처리하고, 그렇지 않으면 입력을 보존한 채 불명확 결과와 명시적 GET 확인 단계로 이동하도록 수정했다. 예방: 민감한 일회 반환 mutation은 HTTP 성공과 필요한 응답 값의 완전성을 따로 확인하고, 실제 서버가 수락한 요청의 빈/잘린 성공 본문을 회귀로 검증한다.
- 현상: 저장 응답을 기다리는 중 새 입력을 작성하거나 폐기 폼을 취소하면 새 키·예외가 목록에 없거나 폐기된 키가 활성으로 남았다. 원인은 파괴적 폼 초기화의 강한 edit guard 뒤에 목록 갱신을 놓은 것이었다. 현재 mounted/account/submission 확인 아래 목록을 갱신하고, 강한 guard는 입력 초기화에만 적용하도록 수정했다. 예방: 늦은 성공 회귀는 새 입력 보존·busy 종료뿐 아니라 실제 저장된 리소스의 최신 표시도 함께 검증한다.
- 현상: 기존 13개와 새 5개 브라우저 사례를 한 OIDC 앱에서 빠르게 실행하자 기존 분당 15회 로그인 제한으로 1개 준비 단계가 실패했다. 별도 소유 OIDC 앱/DB를 사용하는 새 사례 그룹으로 나눠 해결했으며 운영 제한, 인증 경로, 재시도나 sleep은 바꾸지 않았다. 예방: 실제 인증 fixture에 사례를 추가할 때 그룹별 인증 예산도 확인하고 독립 앱으로 분리한다.


## 2026-11-17 — 최종 생성 응답 복구와 전달 추적

- 원인: 공통 api()가 성공 JSON 해석 실패를 빈 객체로 바꾸고 생성 소비자가 ID를 확인하지 않은 채 초안을 삭제했다. 해결: 성공 decode 실패를 불명확한 응답으로 분류하고 ID 확인을 강한 receipt 초기화보다 앞에 둔다. 204/205와 text는 명시적인 별도 계약으로 유지한다. 예방: 실제 서버 commit 뒤 empty/truncated/ID 없는 body를 각각 전달하고 한 POST·입력 보존·명시 GET·실제 대상 복구를 브라우저에서 검증한다.
- 원인: 검토 polling은 이미 수락된 요청을 발견해 불명확한 결과의 작성 폼을 숨길 수 있었다. 해결: 복구 상태에서는 입력을 보존하고 검증 제어는 잠긴 fieldset 밖에 둔다. 예방: 실제 생성 후 polling과 지연 응답·새 편집을 함께 검증한다.
- 원인: 명시적인 게시글 검증 GET의 결과 카드만 갱신해 주변 목록에 오래된 빈 상태가 남았다. root 화면 QA에서 발견했고 실제 post-row assertion이 실패했다. 해결: 약한 현재 receipt guard 아래 목록도 갱신하고 새 편집은 보존한다. 예방: 복구 카드와 원래 목록의 동일 리소스·입력 보존을 함께 검증한 뒤 캡처한다.
- 도구/fixture: 첫 npm 단위 명령은 repository root에서 package.json을 찾지 못했다. frontend 작업 디렉터리로 수정했고 실제 RED를 다시 확인했다. 처음 업로드 탭을 button으로 선택해 중단했으며 실제 tab role로 고쳤다. 한 문자열 치환은 newline escape를 이중 처리해 success 오류 throw/import가 빠졌고 단위 실패가 잡았다. 정확한 newline과 TypeScript 확인으로 해결했다. 예방: cwd·접근성 role·치환 결과를 실행 전에 확인하고 녹색 결과 전 성공을 주장하지 않는다.
- 캡처: 첫 최종 browser run은 14/15 성공 후 board mobile 캡처/정리에서 timeout했다. 불명확 상태의 입력은 페이지 snapshot에 남아 있었고 제품 assertion 실패로 분류하지 않았다. 실제 sidebar 위치 안정화와 screenshot 제한 시간을 추가한 독립 재실행은 성공했다. 예방: 모바일 전환의 실제 bounds를 확인하고 teardown에서 fixture 정리를 보장한다.
- 전달 추적: 기능별 보고서에는 최신 증거가 있었지만 체크인된 플랜·요구사항이 초기 상태를 유지했다. 해결: 14개 tested/squash head·CI·22개 판단/비용·5개 Minor를 영구 전달 기록에 연결한다. 예방: 최종 병합 단계에서 실제 전달표와 원본 체크리스트를 함께 대조하고 broad 이전 결과와 최종 집중 검증을 구분한다.
- 이전 D3 optional final-audit append는 담당 범위를 벗어나 자동 승인 검토에서 거절됐고 재시도하지 않았다. 허용된 task 보고서의 실제 인터페이스를 controller가 최종 조정에 사용했다. 예방: 지정된 보고서와 controller 소유 통합 기록의 쓰기 범위를 구분하고 승인되지 않은 append를 확대하지 않는다.

### 최종 범위 재검토의 확인 범위 (2026-11-17)

- 현상: 새 검토 확인 GET의 review 필드를 truthiness로 검사해 false/0/빈 문자열을 literal null과 구분하지 못했다. 범위 재검토의 실제 함수 probe가 확인했다. 원인: 잘못된 GET 회귀가 빈 전체 객체만 다뤘다. 판단: 서버 existing-review 검사·unique job_id·경합 409, 프런트 409 입력 보존이 중복과 삭제를 막고 자동 POST도 없어 비차단 M6로 명시적으로 보류했다. 비용은 잘못된 확인 안내와 사용자가 누르는 불필요한 409 한 번이다. 예방: 후속 수정에서 nullable 필드는 literal null 또는 유효한 DTO만 허용하고 false/0/빈 문자열을 각각 검사한다. 서버 중복 차단 변경 시 우선 재평가한다.
- 도구 현상: 잔여 영향 확인 중 존재하지 않는 scan_service.py 경로를 추정해 첫 rg 인자에서 오류가 났다. 실제 backend/aag 검색 결과의 routes_scans.py와 models.py로 확인했다. 예방: 파일명이 불확실하면 먼저 rg --files로 위치를 확인하고 특정 경로를 추측하지 않는다. 제품 변경은 없었다. CI 호환성 확인에서도 컴포넌트 이름을 파일명으로 추정해 없는 JobDetail.tsx를 읽으려 했다. rg --files로 실제 Scans.tsx를 찾았으며 같은 위치 확인 절차를 적용한다.

## 2026-11-17: 최종 CI의 기존 검토 재방문 테스트 기대 불일치

- 현상: 최종 수정 CI 44085112810에서 browser 198개는 통과하고 review-revisit.spec.ts의 503 뒤 즉시 재요청 활성화 기대 한 개만 실패했다. 나머지 필수 CI job 4개는 성공했다. 인프라나 간헐적 실패가 아니다.
- 원인: 생성 결과가 불명확하면 명시적 현재 리소스 GET까지 재전송을 차단하는 계약으로 바꾸면서 기존 요청 폼 테스트의 즉시 활성화 기대를 놓쳤다. 로컬 집중 118개 선택에 기존 review-revisit.spec.ts를 포함하지 않아 전체 CI가 이 누락을 발견했다.
- 해결: 같은 실패를 새 포트에서 먼저 재현했다. 제품 코드는 그대로 두고 기존 테스트가 503 뒤 입력 보존·버튼 비활성·POST 1회·강제 submit 재전송 차단을 확인하도록 정합화했다. 명시적 Check latest review의 GET 응답을 보류한 동안에도 차단하고 literal null 확인 완료 후에만 재요청을 허용하는지 확인한다. 기존 busy·상태 없음 검증은 유지했다.
- 예방: 공유 소비자의 동작 계약을 바꿀 때 rg로 해당 폼·행동의 기존 spec을 찾아 집중 검증 집합에 포함한다. 새 회귀만 선택하지 않고 기존 오류·복구·busy 기대도 함께 검토한다. CI 실패의 실제 원인과 수정 전/후 검증을 구분해 기록한다.


### 결과 비교 화면 검증 (2026-11-18)

- 현상: 새 worktree의 Playwright가 기본 캐시에서 Chromium을 찾지 못해 기준선 7개가 시작 전 실패했다. 원인은 해당 버전의 브라우저가 별도 임시 캐시에 있던 것이며, `PLAYWRIGHT_BROWSERS_PATH`를 그 위치로 지정해 7개가 통과했다. 예방: 브라우저 바이너리 버전과 캐시 경로를 확인한 후 E2E를 실행한다.
- 현상: 기존 전체 검사 테스트 2개가 3초 대기 한도를 초과했다. 호스트 PATH의 실제 Syft/Grype가 탐지된 환경에서는 재현됐고, 외부 스캐너를 PATH에서 제외한 동일 테스트는 통과했다. 예방: 누락 엔진을 전제로 하는 기준선은 외부 스캐너 경로를 명시적으로 통제하고 실제 엔진 통합은 별도로 검증한다.
- 현상: 요구사항 표에 새 설명을 마지막 열 구분자 뒤에 붙여 표 구조가 어긋났다. 설명을 기존 셀 안으로 옮겼다. 예방: 표를 수정한 뒤 열 경계와 문서 빌드를 함께 확인한다.
- 현상: 문서 교정 스크립트를 frontend 디렉터리에서 실행해 저장소 루트 기준 경로를 찾지 못했다. 루트에서 다시 실행했다. 예방: 파일 변경과 명령 실행의 작업 디렉터리를 각각 명시적으로 확인한다.
- 현상: 화면 너비에 따라 동일 분류 필터 두 사본의 표시를 전환할 때 포커스가 숨겨진 버튼에서 빠졌다. 화면 크기 변경 후 같은 분류의 보이는 버튼으로 포커스를 이어 주고 왕복 resize 테스트로 검증했다. 예방: 반응형으로 포커스 가능한 요소를 교체할 때 키보드 포커스의 이전 경로도 검증한다.
- 현상: 대비 테스트 추가 시 frontend 디렉터리에서 다시 루트 기준 경로를 사용해 파일 수정이 실패했고, 이어진 테스트는 기존 테스트만 실행했다. 작업 디렉터리에 맞는 경로로 추가하고 테스트 수 증가를 확인했다. 예방: 여러 명령을 함께 실행할 때 선행 단계 실패 시 중단하고, 변경 전후 테스트 수와 실제 diff를 확인한다.

### Bun 빌드 전환 검증 (2026-12-02)

- Bun 1.4.5로 Playwright 1.56.1을 실행하자 테스트 목록과 결과 없이 종료 코드 0이 반환됐다. Node가 PATH에 없을 때도 Bun이 Node를 대신 실행해 같은 현상이 발생했다. E2E 스크립트에서 이 경우를 오류로 처리하고 CI에 Node 24를 명시했다. 러너를 바꿀 때는 테스트 탐색 건수와 전체 실행 결과를 함께 확인한다.
- 브라우저 설치 중 Playwright가 공유 캐시에서 다른 버전의 Chromium 두 개를 정리했다. 해당 버전을 다시 설치했다. 격리된 워크트리에서 브라우저를 준비할 때는 전용 캐시 또는 `PLAYWRIGHT_SKIP_BROWSER_GC=1`을 사용한다.
- CI 파일이 포함된 브랜치의 HTTPS 푸시는 OAuth 연결의 `workflow` 권한 부재로 거절됐다. 같은 저장소에 설정된 SSH 연결을 확인했다. 워크플로 변경을 전달할 때는 해당 파일을 쓸 수 있는 기존 인증 경로를 사용한다.
- Playwright 1.65.2에서는 Bun으로 기존 Chromium 테스트 201개를 실행할 수 있어 Node 우회를 제거했다. CI는 Playwright의 JSON 보고서를 읽어 실제로 통과한 테스트가 있는지 확인한다. 전체 Chromium을 설치하다 디스크가 가득 찬 뒤에는 이 스위트가 실행하는 headless shell만 설치해 검증했다.
- 문서 개발 서버 점검에서 시작 명령의 종료를 서버 종료로 잘못 판단했다. 이 환경의 Astro는 서버를 백그라운드에 띄우고 CLI를 종료했다. `astro dev status`에 나온 주소와 `astro preview` 주소에서 실제 문서의 HTTP 200 응답을 확인한 뒤 서버를 종료했다. 개발 서버 검증은 CLI 수명 대신 문서 응답을 기준으로 한다.

### 캐시 만료 검증 (2026-12-02)

- 첫 회귀 테스트의 제어 시계는 엔진 실행 중에도 멈춰 있어 실행 시작과 요청 완료를 구별하지 못했다. 내장 엔진 실행 중 시계를 10초 전진시키고, 완료 기준 TTL 안에 있지만 시작 기준 TTL에 도달한 요청이 새 엔진 실행을 만드는지 확인한다.
- 로컬 Full 테스트 두 건에서 호스트에 설치된 외부 스캐너 실행이 폴링 제한을 넘었다. 외부 엔진 미설치 계약은 CI 백엔드와 같은 실행 경로에서 검증하고 바이너리·DB 통합 검증은 별도로 실행한다.

### Grype 버전 근거 (2026-12-02)

- DB 상태 단독 출력 구조를 최초 보고서 fixture에 사용해 실제 Grype의 중첩 필드가 검증되지 않았다. 고정 버전의 보고서 생성 코드를 확인해 `descriptor.db.status`를 fixture로 삼고, 중첩 실패 상태도 어댑터 테스트에서 거부한다. 향후 어댑터 수정 시 실행 명령과 같은 보고서 생성 경로의 스키마를 대조한다.
- 독립 리뷰에서 DB 상태 누락을 성공으로 간주하던 기본값을 발견했다. 새 Grype 실행은 명시적 valid=true를 요구하고 내·외부 오류가 충돌하면 실패한다. 과거 결과의 표시 호환성과 현재 엔진 성공 계약은 각각 테스트한다.

### 접수 복구 검증 (2026-12-02)

- 이전 전체 검증에서 로컬 디스크 부족으로 테스트용 DB 쓰기와 브라우저 임시 파일 생성이 중단됐다. 이 작업에서 생성한 임시 DB와 의존성을 정리하고 PostgreSQL WAL 크기를 줄인 뒤 재실행했다. 긴 검증 전 가용 공간과 실행 중인 테스트를 확인하고 각 실행의 임시 경로를 분리한다.
- 로컬 브라우저 캐시에 잠금 버전이 사라져 최초 E2E가 앱 시작 전에 실패했다. 해당 버전 Chromium을 설치한 뒤 구현 전 기능 실패와 수정 후 성공을 다시 확인했다.
- 응답 유실 뒤 게이트웨이 오류를 받으면 CLI에서 복구 키를 잃거나 웹 폼에서 새 키를 생성할 수 있었다. 복구 키의 수명을 폼 입력 버전에 연결하고 CLI가 5xx·잘못된 접수 응답을 재시도하도록 했다. 유실 → 429 → 성공과 연속 502 경로에서 키가 유지되는지 회귀 테스트로 확인한다.

### 필수 엔진 복구 (2026-12-02)

- 과거 기록에서 엔진 배열이 누락되면 PostgreSQL의 JSON 캐스트가 문자열을 만들어 엔진별 조회가 실패했다. DB가 빈 배열을 생성하도록 바꾸고 SQLite와 PostgreSQL 양쪽에서 배열 누락과 잘못된 타입을 검증한다.
- ZIP의 저장 유형은 `upload`인데 최초 복구 안내에서 `zip`을 비교해 Git 인증정보 안내를 표시했다. 실제 업로드 응답을 사용하는 브라우저 테스트로 ZIP 재선택 안내와 재검사 폼을 함께 확인한다.
- 독립 리뷰에서 엔진 목록이 객체이거나 발견 항목이 null인 과거 기록이 상세 화면 렌더링을 중단하는 사례를 확인했다. 표시에 사용할 배열을 검증하고 원본 JSON은 보존한다. 손상된 두 형식을 검사 상세와 검토 상세의 브라우저 회귀에 포함한다.
- 캐시 회귀의 첫 합성 입력이 실제 탐지 규칙에 매칭되지 않아 준비 단계에서 실패했다. 규칙에 매칭되는 입력으로 교체한 뒤 수정 전 커밋에서 잘못된 캐시 적중을 재현했다. 회귀 테스트의 첫 실패가 검증할 동작에서 발생하는지 확인한다.
- 구버전 필드를 행 단위로 거르는 과정에서 줄 번호를 문자열로 보고한 엔진의 정상 위험 발견까지 숨겨졌다. 선택 필드는 개별적으로 정규화하고, 같은 지문의 순서·심각도·제목을 유지하는지 단위 테스트로 확인한다.

### 앱별 키 회수 (2026-12-02)

- 테스트용 OIDC 인증서와 로그인 완료를 확인하기 전에 등록 API를 호출해 최초 브라우저 테스트가 401에서 중단됐다. fixture 인증서를 허용하고 인증된 도구 화면이 열릴 때까지 기다린 뒤, 실제 발급 키의 회수 범위가 표시되지 않는 실패를 재현했다.
- 독립 리뷰에서 계정 전환과 키 집합 변경이 모두 409여서 이전 계정 화면이 새 계정의 앱 목록을 읽을 수 있음을 확인했다. 서버의 키 집합 충돌에 코드를 부여하고 계정이 바뀌면 현재 세션부터 다시 확인한다. 브라우저에서 쿠키만 바뀐 상태의 GET 순서를 검증한다.

### 발견 예외 신청 링크 (2026-12-02)

- 예외 신청 링크의 로그인 복귀를 점검하면서 브라우저와 서버의 허용 조건 차이를 확인했다. 예외 탭의 단일 신청 ID를 같은 조건으로 검증하고, 미완료 엔진 조회 링크도 브라우저에서 보존한다. 양쪽 테스트에 정상·중복·잘못된 값을 포함한다.
- 같은 지문과 순번을 유지한 채 원본 증거가 달라져도 초기 승인 로직은 변경을 식별하지 못했다. 신청 시 선택한 발견의 정규화된 해시를 저장하고 승인 시 다시 비교한다. 테스트 준비의 누락된 import를 수정한 뒤 양쪽 DB에서 실제 증거 변경으로 실패하는지 확인했다.
- 독립 리뷰에서 검사 전체의 최근 100건을 먼저 조회하면 다른 발견의 신청이 원본 결정을 가릴 수 있었다. 선택된 지문과 순번을 먼저 필터링하고, 적용 검사에서 해당 신청 ID로 직접 조회한다. 만료일을 수정해야 할 때 입력한 사유와 시각이 보존되는지도 브라우저에서 검증한다.

### 현재 반입 여부 조회 (2026-12-02)

- SQLite JSON 필드 조회의 숫자 재직렬화가 실제 엔진 시작 시각의 소수 자릿수를 바꿔 정상 검사에 출처 불명을 반환했다. 원래 숫자 표현을 보존해 비교하도록 수정했다. 합성 정수 시각 외에도 실제 엔진 실행·읽기 전용 키·HTTP 조회를 연결해 SQLite와 PostgreSQL의 정밀도를 확인한다.
- 독립 리뷰에서 Skill 실행 결과가 사라지거나 저장된 SBOM과 패키지 수가 달라도 과거 완료 비트만으로 사용 가능 판정이 나오는 사례를 재현했다. 소스에서 계산한 예상 엔진별 횟수를 실제 결과와 대조하고, Full은 SBOM·Syft·Grant의 개수 및 외부 엔진 종료 코드와 발견 근거를 함께 검증한다.
- CI 예제가 상태와 검사 ID만 확인해 서로 모순된 사유 코드를 받아들였다. 출력이 한 건이고 상태·사유·검사 ID가 모두 허용 응답과 맞을 때만 통과시킨다. 두 정상 사유, 누락·모순·다중 응답과 JSON 오류를 예제에 직접 입력해 검증했다.
- Grant의 대상 판정이 비준수인데 패키지별 위반이 비어 있으면 Full 검사와 반입 조회가 모두 허용됐다. 대상 판정과 발견 근거를 엔진 어댑터에서 대조하고 실제 Full 제출부터 조회까지 회귀 테스트로 확인한다.

### SBOM 패키지 영향 조회 (2026-12-04)

- 브라우저 테스트가 관리자 탭을 일반 버튼으로 찾았다. 실제 접근성 역할인 `tab`으로 수정했고, 관리자 검색부터 소유자의 Full 재검사 화면까지 다시 검증했다. 새 테스트에서도 공통 컴포넌트의 역할을 먼저 확인한다.
- 모바일 캡처에서 재검사 요청 글과 버튼이 패널 테두리에 닿는 것을 발견했다. 기존 폼 패널의 여백을 적용하고 동일한 휴대폰 너비에서 다시 캡처했다. 새 검사 상세 패널은 소유자의 실제 데이터 상태에서 작은 화면까지 확인한다.
- 독립 리뷰에서 PyPI의 같은 패키지가 점과 하이픈 표기 차이로 영향 목록에서 누락됐다. 색인·조회·요청 중복 판별에 동일한 PyPA 이름 정규화를 적용하고, 과거 SBOM과 재요청을 별칭으로 검증한다.

### 개발 도구 경고 정비 (2026-12-07)

- Starlight의 문서 컬렉션에 `404.md`를 추가한 시도는 기존 누락 경고를 없앴지만 Astro의 동적 문서 경로와 기본 404 경로가 충돌했다. 기본 경로를 비활성화하고 명시적인 `src/pages/404.astro`에서 Starlight 레이아웃과 한국어 번역을 사용했다. 기본 경로와 사용자 지정 base에서 빌드 경고, 잘못된 주소의 HTTP 404 응답, 홈 링크를 함께 확인한다. 모바일에서 안내의 마지막 단어가 끊겨 두 번째 문장을 줄이고 다시 캡처했다.
- `httpx2`를 확인할 때 백엔드 디렉터리만 복사한 환경에는 ZIP 검증 스크립트가 없어 관련 테스트가 실패했다. 전체 추적 트리에서 다시 검증했다. 별도로 호스트에 설치된 실제 스캐너는 변경 전후 모두 테스트의 짧은 대기 시간을 초과했다. 의존성 변경은 전체 추적 트리와 CI와 같은 스캐너 없는 PATH에서 확인하고, 실제 스캐너 실행 검증은 해당 컨테이너 검사로 진행한다.
- 인앱 브라우저 연결에서 런타임이 가리킨 브라우저 서비스 파일을 찾지 못했다. 저장소에 고정된 Playwright로 같은 로컬 페이지를 열어 데스크톱과 모바일을 캡처했다. 시각 확인을 시작할 때 연결 상태를 확인하고, 연결 실패와 페이지의 렌더링 실패를 구분한다.
- PostgreSQL 테스트 URL에 소켓·포트 쿼리를 넣으면 일부 fixture가 `?options=`를 다시 붙여 초기화에 실패했다. 쿼리 없는 테스트 DB URL과 `PGHOST`·`PGPORT`를 분리해 다시 실행한다.

### CI의 ZIP 출처 검증 (2026-12-04)

- Git 템플릿을 쓰지 않는 테스트 저장소에는 `.git/info`가 없어 아카이브 속성 검증이 준비 단계에서 중단됐다. fixture에 디렉터리를 만든 뒤 체크아웃의 로컬 속성이 제출 파일을 누락시키지 못하는지 확인했다. 보호된 CI의 원본 저장소와 검증용 Git 환경을 분리한 상태에서 실제 커밋 아카이브로 테스트한다.
- 과거 DB 마이그레이션 fixture가 최신 Job ORM으로 행을 추가해, 아직 없는 ZIP 출처 컬럼을 쓰려고 했다. 해당 버전에 존재하던 컬럼만 명시해 기존 행을 만들고 두 DB에서 마이그레이션을 다시 검증했다. 신뢰 설정 입력 오류도 합성 값으로 시험해 키 자료가 오류 메시지에 노출되지 않도록 했다.
- 첫 전체 CI에서는 기존 저장 보기를 적용한 뒤 뒤로 가는 테스트에서 복원된 스크롤 좌표가 0이었다. ZIP 메타데이터 경로와 저장 보기 경로의 diff를 대조했고, 같은 head에서 로컬 전체 209건과 실패 사례 단독 5회가 통과했다. 발생 시점을 확정하지 못했으므로 기대 좌표와 검증 조건을 유지한다. 재발 시 GitHub의 브라우저 스냅샷과 목록 진입별 저장·복원 좌표를 비교하고 전체 웹 검사의 성공을 확인한 뒤 병합한다.

### 검사 비교·복귀와 검토 요청 확인 (2026-12-07)

- 비교 화면은 서버의 422만 보고 모든 요청에 미연결 ZIP 확인을 표시했다. 기존 `unlinked_zip` 코드를 로더를 통해 전달하고 실제 비교 사유가 일치할 때만 확인 버튼을 표시한다. 무관한 422를 별도 브라우저 사례로 확인한다.
- 과거 비교 기록의 발견 심각도가 객체 프로토타입 멤버 이름과 일치하면 화면이 렌더링에 실패했다. 비교 API가 전달할 수 있는 값을 타입에 반영하고, 번역된 심각도는 알려진 값에만 적용한다. 알 수 없는 심각도를 넣은 비교 결과가 화면에 표시되는지 확인한다.
- 상세에서 요약으로 이동할 때 검색 목록 상태를 새 라우트로 전달하지 않았고, 비교에서 돌아갈 때는 경로를 현재 비교 검사로 다시 만들었다. 검색·상세·요약과 두 다른 이력 행을 비교하는 여정을 추가해 원래 목록 또는 이력의 URL까지 검증한다.
- 검토 상태 확인이 거짓으로 평가되는 값을 검토 없음으로 받아들였다. 명시적 null이나 정상 식별자를 요구하고, 잘못된 응답에서 재제출을 열지 않음을 검증한다.
- 로컬 PostgreSQL 초기화에서 기본 SQL_ASCII를 사용해 기존 테스트가 준비 단계에서 실패했다. 같은 전용 서버에 UTF-8 DB를 만든 후 다시 실행했다. 테스트 대상 DB의 인코딩을 초기화 직후 확인한다.
- 이력 복귀 캡처에서 화면에 표시된 텍스트로 필터를 찾자 실제 접근성 이름과 달랐다. 컨트롤의 접근성 이름과 실제 값, 페이지의 두 번째 결과를 모두 확인한 후 다시 캡처했다. Bun 명령은 작업 디렉터리를 지정해 실행하고 종료 코드와 실행한 테스트 수를 함께 확인한다.
- 독립 리뷰에서 상세의 탭·발견 필터를 바꾸면 Router가 이동 상태를 버리는 경로도 재현했다. 계정과 목록 URL을 검증한 상태만 상세 내부의 쿼리 변경에 함께 넘긴다. 이력 복귀 URL은 전체 길이를 제한해 인코딩된 한글 ref를 보존한다. 검토 확인은 요청한 검사와 같은 검사 ID인지도 대조한다.
- 수정 전 로컬 전체 백엔드 실행에서 macOS 프로세스 그룹 종료가 한 번 `PermissionError`를 반환했다. 이전 교훈에도 남아 있는 증상으로, 같은 환경에서 해당 테스트를 따로 다섯 번 통과했다. 부정 테스트를 유지하고 전체 CI와 최종 코드의 테스트 결과를 별도로 확인한다.

### 워크트리 도구 버전 설치 (2026-12-07)

- 기존 mise 2026.5.9에서 uv의 GitHub 아티팩트 증명 검증이 실패했다. 공식 릴리스 해시를 확인한 mise 2026.12.4로 같은 설정을 설치하자 Bun 1.4.5와 uv 0.13.4가 실행됐다. 증명 검증 오류가 반복되면 mise를 업데이트하고 검증이 활성화된 상태에서 다시 설치한다.

- 검사 워크플로 브랜치와 병행한 도구 PR이 작업 교훈 문서 끝에 각각 기록을 추가해 충돌했다. 두 섹션을 모두 보존하고 최신 main과 합친 뒤 검증을 다시 실행한다.
