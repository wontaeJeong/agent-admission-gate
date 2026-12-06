<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/brand/original/readme-banner-dark.svg">
  <img alt="Agent Admission Gate" src="assets/brand/original/readme-banner-light.svg" width="100%">
</picture>

# Agent Admission Gate

**에이전트 도구와 Skill을 반입하기 전에, 위험 근거를 확인하고 판정·검토 이력을 남기는 서비스.**

FastAPI + React 기반의 독립 구현입니다. Cisco 제품이 아니며, 사내 소스·주소·인증정보를 포함하지 않습니다. Git 저장소 또는 ZIP 패키지를 접수하고 정적 검사, SBOM, 취약점·라이선스 검사, 선택한 모델의 보조 판단을 동일한 정책으로 통합합니다.

## 실행

Python 3.12+와 Git이 필요합니다. 처음에는 저장소의 `mise.toml`을 확인하고 `mise trust`를 실행합니다. 저장소 루트에서 `mise install`로 Bun과 uv의 고정 버전을 설치합니다. 셸에 mise가 활성화되어 있지 않으면 `mise exec -- make install`처럼 실행합니다.

```bash
cp .env.example .env
# .env의 AAG_BOOTSTRAP_PASSWORD를 12자 이상의 비밀번호로 설정
uv sync --frozen
cd frontend && bun install --frozen-lockfile && bun run build && cd ..
make worktree-info
make run
```

출력된 `AAG_API_PORT`의 `http://localhost:<포트>`에서 `admin`과 설정한 비밀번호로 로그인합니다. 기존 계정의 비밀번호는 재시작으로 변경되지 않습니다. 다른 로컬 사용자는 `uv run aag create-local-user USERNAME`으로 생성합니다. SSO 운영 환경은 [배포 가이드](docs/src/content/docs/operations/deployment.md)를 따릅니다.

API 키와 Device Code 발급은 기본 비활성입니다. 로컬 개발에 필요하면 `AAG_API_KEYS_ENABLED=true`를 명시합니다. OIDC 환경에서 키를 사용하려면 별도로 Keycloak 및 상위 디렉터리의 계정·그룹 확인 연동을 구성하고 검증해야 합니다. 이 연동을 켜기 전 대화형 세션은 기존 로컬 권한을 따르므로 상위 계정이나 그룹 변경이 즉시 반영되지 않습니다.

Docker Compose에는 PostgreSQL 18.1이 포함됩니다. 아래 두 환경변수를 직접 설정한 후 실행하세요. 개발용 Compose만 스키마를 자동 생성합니다.

```bash
export AAG_BOOTSTRAP_PASSWORD='replace-with-your-strong-password'
export POSTGRES_PASSWORD='replace-with-a-different-strong-password'
make compose-up
```

워크트리별 API·Vite·E2E·Compose 포트와 Compose 프로젝트 이름은 `make worktree-info`로 확인합니다. Compose는 `AAG_COMPOSE_PORT`로 접속하고 `make compose-down`으로 현재 체크아웃의 컨테이너를 종료합니다. 다른 Compose 명령은 `python3 tools/worktree.py compose ps`처럼 실행합니다. 기본 체크아웃은 기존 Compose 프로젝트 이름과 8000번 포트를 사용합니다. 연결된 워크트리는 포트와 볼륨이 분리됩니다.

Vite 개발 시 별도 터미널에서 `make dev-api`와 `make dev-web`을 실행합니다. 포트가 이미 사용 중이면 `AAG_API_PORT`, `AAG_WEB_PORT`, `AAG_E2E_PORT`, `AAG_COMPOSE_PORT` 중 해당 값을 관련 터미널에서 동일하게 지정합니다.

## 구현 범위

- **검사:** Git/ZIP, static/full, 비동기 접수와 최대 30초 동기 대기, 동시 실행 제한, 취소, 소스 SHA256 기반 캐시, 강제 재검사, JSON/SARIF 내보내기.
- **판정:** ALLOW/REVIEW/BLOCK, 원래 판정과 최종 판정 분리, 엔진 누락·실패 시 검토 필요, 동작 범주와 발견 위치·개선 방법.
- **검토·권한:** user/admin 역할과 독립적인 reviewer 자격, 본인 승인 차단, 사유 필수, 내부 코멘트, 감사 로그, 소스 해시·만료일에 묶인 예외.
- **알림함:** 검사 완료·실패·취소, 검토 요청·승인·반려, 공개 코멘트의 개인 알림. 상단 벨, 미읽음 배지, 유형 필터, 읽음·보관·복원, 계정별 수신 설정, 90일 보존. [사용 가이드](docs/src/content/docs/guides/notifications.md).
- **인증·연동:** Keycloak 호환 OIDC + PKCE, HttpOnly 세션, 1회 노출 API 키, 개인/관리자 키 관리, 8자리·10분 Device Code Flow, 90일 키, REST·CLI·Remote MCP.
- **운영 화면:** 역할별 대시보드, Recharts 차트, 7/14/30/90일, 작업 목록/검색, 상세 8개 탭, 관리자 운영·사용자·전체 키·감사·예외·Action·LLM 화면.
- **사용량:** REST/MCP HTTP 요청을 별도로 집계하고 이전의 부분 MCP 도구 호출 기록을 구분, 제공자·모델별 토큰, 캐시 토큰, 지연·실패, CSV. MCP HTTP 수집은 이 버전부터 시작하며 HTTP 상태가 도구 성공을 보장하지 않습니다. On-prem/Bedrock/SystemOne 구분; 미보고 토큰·비용은 null.
- **공지·VOC:** 공지/내부 검토/VOC, Markdown·미리보기, 비공개 글, 내부 코멘트, 상태·고정·읽음·수정 충돌 방지. 기본 비노출: `AAG_BOARDS_ENABLED=false`이면 메뉴와 API 모두 차단.
- **브랜드:** 기존 Gate/Shield/Check 로고 형태 유지, CSS 브랜드 토큰, 다크/라이트·Plum/Teal/Blue, 런타임 파비콘, Pretendard Variable·D2Coding, 항상 어두운 코드 블록.

[전체 요구사항 추적표](docs/src/content/docs/operations/requirements.md) · [보안 경계](SECURITY.md) · [디자인 계약](DESIGN.md)

## 엔진과 외부 연결

| 프로필 / 엔진 | 실제 동작 | 필요한 외부 구성 |
| --- | --- | --- |
| static / builtin | 소스 규칙과 동작 범주 검사 | 없음 |
| static / Cisco Skill | 발견한 `SKILL.md` 디렉터리 검사 | `skill-scanner` |
| static / Cisco MCP | 발견한 `tools.json` 메타데이터 검사 | `mcp-scanner` |
| full / Syft → Grype + Grant | SBOM·CVE·라이선스, 패키지 수 대조 | 각 CLI와 최신 Grype DB |
| full / OSV (선택) | 소스·잠금파일 취약점 검사 | `AAG_OSV_ENABLED=true`, `osv-scanner` |
| full / 모델 | 정적 근거의 보조 검토 | 온프렘 OpenAI 호환 API, Bedrock Converse 또는 SystemOne |

**`runtime` 빌드 타깃과 기본 Compose는 Git과 내장 검사기만 포함합니다.** 전체 엔진 이미지는 `docker build --target scanners -t aag:scanners .`로 빌드합니다. 설치되지 않은 필수 엔진이나 미설정 모델을 정상 통과로 취급하지 않습니다. 정적 ALLOW는 악성 행위가 없다는 보장이 아닙니다. 업로드 코드를 실행하거나 임의 MCP 서버에 접속하는 기능은 제공하지 않습니다.

외부 SSO·실제 Bedrock/온프렘 모델·검사기 바이너리·Kubernetes 클러스터와의 현장 통합 검증은 배포자가 수행해야 합니다. 이 저장소의 자동 검증은 API/권한/상태 전이/어댑터 계약/브라우저 동작을 확인하며, 운영 성능·침투 테스트를 대체하지 않습니다.

## 개발과 검증

```bash
make check                  # Python lint/format, TypeScript/build, theme contrast
uv run pytest               # API, authorization, policy, input boundaries, adapters
cd frontend
bun run browser:install
bun run test:e2e             # 실제 서버 + 브라우저 흐름
cd ../docs && bun install --frozen-lockfile && bun run build  # Astro Starlight
```

`browser:install`과 `test:e2e`는 설치된 Playwright 버전에 해당하는 브라우저 캐시를 공유합니다. 기본 경로는 `${XDG_CACHE_HOME:-~/.cache}/agent-admission-gate/playwright/<버전>`입니다. 다른 캐시를 사용할 때는 설치와 테스트 양쪽에 같은 `PLAYWRIGHT_BROWSERS_PATH`를 지정합니다.

한 프로세스/한 replica로 시작합니다. 업로드·클론 데이터와 일시 인증정보는 임시 작업 공간/메모리에서만 사용하며 재시작 시 미완료 작업은 FAILED로 복구합니다. 다중 replica, durable queue, 객체 저장소 및 대규모 집계로의 전환은 [확장 계획](docs/src/content/docs/operations/deployment.md#확장-계획)에 명시되어 있습니다.

자체 코드의 배포 라이선스는 아직 지정하지 않았습니다. 의존성·폰트·외부 엔진의 라이선스는 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)를 확인하세요.
