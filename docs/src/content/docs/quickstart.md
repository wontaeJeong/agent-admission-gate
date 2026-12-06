---
title: 실행 가이드
---

Python 3.12+와 Git을 준비하고 저장소 루트에서 `mise install`로 고정 버전의 Bun과 uv를 설치하세요. mise를 활성화한 셸에서 실행하거나 명령 앞에 `mise exec --`를 붙이세요.

```bash
cp .env.example .env
# AAG_BOOTSTRAP_PASSWORD를 설정합니다.
uv sync --frozen
cd frontend && bun install --frozen-lockfile && bun run build && cd ..
make worktree-info
make run
```

출력된 `AAG_API_PORT`의 `http://localhost:<포트>`에 접근하고 `admin`과 지정한 비밀번호를 사용합니다. 개발 전용 계정만 제공합니다. 스테이징/운영은 OIDC와 HTTPS를 사용해야 합니다.

추가 개발 사용자:

```bash
uv run aag create-local-user alice
```

첫 검사는 짧은 텍스트 파일을 담은 ZIP으로 확인할 수 있습니다. `SKILL.md` 또는 `tools.json`을 포함하면 각각의 외부 검사기가 필요합니다. Full 프로필은 설정되지 않은 엔진이나 모델이 있으면 REVIEW로 남습니다.

공지·VOC를 개발 중 확인할 때만 `AAG_BOARDS_ENABLED=true`로 켜세요. 기본값과 배포 예제는 모두 false입니다.

Vite 개발 서버를 사용할 때는 별도 터미널에서 `make dev-api`와 `make dev-web`을 실행하고 출력된 웹 주소를 엽니다. OIDC redirect URI에는 이 웹 주소를 사용합니다.
