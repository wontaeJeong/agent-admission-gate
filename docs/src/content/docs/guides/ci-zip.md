---
title: GitLab·GHES CI의 ZIP 출처 검증
description: 보호된 CI에서 저장소·커밋·ZIP을 서명하고 검사 결과에서 검증 근거를 확인합니다.
---

사내 GitLab 또는 GitHub Enterprise Server(GHES)의 CI가 직접 원본 커밋을 아카이브하고 서명해 `POST /api/scans/upload`에 제출합니다. 서버는 제출에 사용한 API 키, 배포 시 등록한 공개키, 저장소, 커밋과 실제 ZIP 바이트를 확인한 뒤 검사를 접수합니다. 검사 상세에서 출처 검증 결과와 엔진 판정을 각각 확인할 수 있습니다.

| 검사 상세 → 메타데이터 | 의미 |
| --- | --- |
| 신뢰된 CI 서명 검증 완료 (`verified`) | 등록된 제출자·서명과 실제 ZIP이 모두 일치합니다. |
| 제출자 직접 입력 (`declared`) | 사용자가 입력한 저장소와 커밋입니다. CI 서명 근거가 없습니다. |
| 검증되지 않은 출처 (`unverified`) | 출처 정보 없이 받은 일반 ZIP입니다. 새 접수는 ZIP 파일 SHA256을 기록합니다. |
| 출처 기록 없음 | 기능 도입 전 ZIP입니다. 과거 검사에서 CI 신원을 추정하지 않습니다. |

### AAG 운영자 설정

1. CI 전용 계정에 `scan:write` API 키를 발급하고 **키 ID**를 확인합니다. 발급 원문은 CI의 비밀 저장소에 보관합니다.
2. 보호된 서명 환경에서 Ed25519 키 쌍을 준비합니다. 개인키는 해당 CI 작업만 읽을 수 있는 파일로 제공하고, AAG 운영자에게 공개키(PEM SubjectPublicKeyInfo)와 서명 키 ID를 전달합니다.
3. AAG의 `AAG_CI_ZIP_TRUST`에 서명 키 ID별 제공자, 저장소 URL, CI API 키 ID, 공개키를 등록합니다. 기본값은 빈 매핑 `{}`입니다. 아래 명령은 GitLab 저장소 하나에 대한 JSON 값을 만듭니다. GHES에는 별도의 항목과 키를 사용하고 `provider`를 `ghes`로 설정합니다.

```bash
jq -cn --arg kid release-gitlab --arg account_key_id "$CI_AAG_API_KEY_ID" \
  --arg repo 'https://gitlab.example.test/platform/agent' \
  --rawfile pub release-ed25519.pub \
  '{($kid): {provider:"gitlab", repository:$repo, api_key_id:$account_key_id, public_key:$pub}}'
```

저장소 URL은 플랫폼이 제공하는 정규 HTTPS 프로젝트 주소를 사용합니다. 사용자 정보, 쿼리, fragment, percent escape, 끝의 `.git`이나 슬래시를 넣지 않습니다. 저장소는 메타데이터로만 취급됩니다. 등록해도 AAG가 해당 주소에 접속하거나 기존 Git 복제 허용 범위를 확대하지 않습니다.

### 보호된 CI 작업에서 제출

플랫폼 운영자가 고정한 버전의 `tools/ci_zip.py`와 Python 환경(PyJWT와 cryptography 포함)을 체크아웃 바깥에 설치합니다. 작업이 보호된 브랜치의 push에서만 실행되고, 대상 저장소의 코드나 설치 스크립트가 서명 키에 접근할 수 없도록 서명 단계를 격리합니다. 서명 작업 정의와 러너도 운영자가 통제해야 합니다.

| 플랫폼 | 작업에 제공할 값 | 확인할 보호 설정 |
| --- | --- | --- |
| GitLab | `AAG_CI_PROVIDER=gitlab`, GitLab이 제공한 `CI_PROJECT_URL`, `CI_PROJECT_DIR`, `CI_COMMIT_SHA` 및 브랜치·보호 상태 | 보호 브랜치 push와 보호된 파일형 변수. [GitLab CI 변수](https://docs.gitlab.com/ci/variables/) · [기본 변수](https://docs.gitlab.com/ci/variables/predefined_variables/) |
| GHES | `AAG_CI_PROVIDER=ghes`, Actions가 제공한 `GITHUB_SERVER_URL`, `GITHUB_REPOSITORY`, `GITHUB_WORKSPACE`, `GITHUB_SHA` 및 이벤트·ref 상태 | 보호 브랜치 push, 배포 환경의 브랜치 제한과 비밀 접근. [GHES Actions 변수](https://docs.github.com/en/enterprise-server@3.22/actions/reference/workflows-and-actions/variables) · [환경 보호](https://docs.github.com/en/enterprise-server@3.20/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) |

공통으로 `AAG_CI_SIGNING_KEY_ID`, `AAG_CI_SIGNING_KEY_FILE`, `AAG_API_KEY`, `AAG_URL`을 보호된 작업에 제공하고, 요청 하나에 고유한 `AAG_UPLOAD_ID`를 발급합니다. 아래 예시는 작업 임시 디렉터리가 체크아웃 밖에 있는 Bash 러너용입니다.

```bash
set -euo pipefail
umask 077
out="$(mktemp -d)/signed"
/opt/aag/venv/bin/python -I /opt/aag/tools/ci_zip.py "$AAG_CI_PROVIDER" "$out"
repo="$(jq -er .repository "$out/origin.json")"
commit="$(jq -er .commit_sha "$out/origin.json")"
curl --fail --silent --show-error "$AAG_URL/api/scans/upload" \
  -H "Authorization: Bearer $AAG_API_KEY" -H "Idempotency-Key: $AAG_UPLOAD_ID" \
  --form "file=@$out/archive.zip;filename=release.zip;type=application/zip" \
  --form-string "origin_repository=$repo" --form-string "origin_commit=$commit" \
  --form "ci_attestation=<$out/attestation.jwt" --form-string 'profile=full'
```

도구는 CI의 저장소·커밋을 로컬 Git origin과 HEAD에 대조하고 그 커밋을 ZIP으로 만듭니다. 서명은 저장소, 커밋, 제공자, ZIP 파일 SHA256과 짧은 유효기간에 적용됩니다. 제출된 코드나 빌드 스크립트를 실행하지 않습니다. 커밋 아카이브에 들어간 파일이 검사의 범위입니다.

승인된 응답에는 검사 ID가 있습니다. 응답 유실 후에는 아직 유효한 **같은 ZIP·서명·요청 키**로 재시도합니다. 새 서명으로 새 검사를 제출할 때는 새 요청 키를 사용합니다. 검증할 수 없는 서명, 등록되지 않은 제출자, 출처나 ZIP 불일치는 접수 단계에서 거절됩니다.

### 일반 ZIP과 검증 기록

일반 업로드에는 기존처럼 `file`과 프로필만 전달합니다. 출처를 직접 기록할 때는 `origin_repository`와 `origin_commit`을 함께 보내고 서명 필드는 생략합니다. 어떤 방식으로 제출했는지는 검사 상세 메타데이터와 권한이 있는 `GET /api/scans/{id}`의 `zip_provenance`에서 확인합니다. 엔진 캐시를 재사용해도 이번 제출의 출처를 확인합니다.

`artifact_sha256`은 전송된 ZIP 파일의 해시이고, `content_hash`는 압축 해제한 검사 대상 내용의 해시입니다. 검증된 기록의 `attestation_sha256`은 받은 서명문을 식별합니다. 독립 감사를 위해 CI의 보호된 증거 저장소에 ZIP·서명문·당시 공개키를 보관하면 두 해시와 Ed25519 서명을 다시 확인할 수 있습니다.

사내 적용 시 플랫폼 버전이 보호 상태 변수를 제공하는지, 지정한 브랜치·러너·CI 제출자만 서명할 수 있는지 확인하세요. 비보호 브랜치, 잘못된 제출 키와 교체 전 서명 키를 거절하는지도 확인합니다. 키를 교체할 때는 새 매핑으로 실제 제출을 확인한 뒤 이전 매핑을 제거하고 이전 API 키를 회수합니다.

마이그레이션 `aa10aa10aa10`은 기존 검사의 출처 필드를 비워 둡니다. ZIP 출처 기록이 생기면 이 버전 아래로 DB를 다운그레이드할 수 없습니다. 애플리케이션을 되돌릴 때는 추가된 컬럼을 유지해 검사 증거를 보존하세요.
