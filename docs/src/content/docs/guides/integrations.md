---
title: REST·MCP·CLI·Device Code
---

REST 명세는 실행한 서버의 `/api/docs`, JSON 계약은 `/api/openapi.json`에서 확인합니다.

```bash
curl "$AAG_URL/api/scans?wait=30" \
  -H "Authorization: Bearer $AAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"url":"https://github.com/owner/repository","profile":"full","force_rescan":true}'
```

기본 비동기 접수는 202, 대기 안에 완료되면 200입니다. 대기 시간이 지나도 작업을 취소하지 않습니다. `GET /api/scans/{id}`, `POST /api/scans/{id}/cancel`, `/export?format=sarif`로 진행 상태·취소·내보내기를 제공합니다.

`AAG_API_KEYS_ENABLED`는 기본 `false`입니다. 운영자가 [SSO 계정·그룹 동기화](../operations/deployment/)를 검증한 후 명시적으로 켜기 전에는 기존 키 사용과 새 키 발급이 차단됩니다.

Remote MCP는 `/mcp/`의 Streamable HTTP이며 `scan`, `get_scan`, `list_scans` 도구를 제공합니다. Bearer API 키가 필요하고 REST와 같은 ScanService를 호출합니다. stdio MCP/로컬 SDK는 이 버전의 공식 인터페이스가 아닙니다.

Device Code Flow는 **서비스 자체 API 키 발급 프로토콜**입니다. OAuth provider의 동적 client registration 구현이 아닙니다.

1. 웹의 도구 연결 등록에서 이름과 Client ID를 생성합니다.
2. 도구가 `POST /api/device/authorize`에 `client_id`를 전달합니다.
3. 응답의 8자리 `user_code`를 로그인한 웹에서 확인합니다. 등록 도구·등록자·권한을 확인하고 승인 또는 거절합니다.
4. 도구는 5초 이상 간격으로 `/api/device/token`에 `client_id`, `device_code`를 전달합니다.
5. 한 번만 반환되는 `aag_sk_` 키를 안전하게 보관합니다. 코드는 10분, 키는 90일 유효합니다.

`authorization_pending`, `slow_down`, `access_denied`, `expired_token`을 처리해야 합니다. 키 원문은 서버에서 다시 조회할 수 없습니다. 연결 등록 비활성화는 미완료 grant를 거절하며 이미 발급된 키는 계속 유효합니다.

**도구 연결 등록**에서 등록자는 앱별 활성 키 수와 마지막 키 사용 시각을 확인할 수 있습니다. **키 회수 범위 확인**을 선택해 대상 수를 검토하고, 사유를 입력한 뒤 **회수 확정**을 누르세요. 다른 사용자가 이 등록을 통해 승인한 키도 포함됩니다. 확인 이후 활성 키 집합이 바뀌면 최신 범위로 다시 확인해야 합니다. 비활성화된 등록에서도 기존 활성 키를 회수할 수 있습니다.

발급 앱이 기록되기 전 생성된 키나 개인 키는 앱 이름이 같아도 일괄 회수 대상에서 제외됩니다. 키 소유자는 API 키 화면에서 개별 키를 회수할 수 있습니다.

```bash
aag device-login CLIENT_ID
aag scan https://github.com/owner/repository --profile full --wait
aag upload package.zip --profile static
aag get SCAN_ID
```

CLI는 완료된 비허용 판정에 exit code 2, 실행 실패·취소에 1을 반환합니다. 무기한 API 응답을 기다리지 않도록 요청 timeout과 서버 검사 전체 timeout을 적용합니다.

## 제출 재시도

CLI의 Git·ZIP 제출은 실행마다 새 키를 만들고 전송 오류, HTTP 5xx 또는 불완전한 접수 응답을 받으면 같은 키로 한 번 다시 보냅니다. 재시도 후에도 접수 결과가 불분명하면 CLI가 출력한 키를 `--idempotency-key`로 지정하고 같은 입력을 제출하세요. 여러 프로세스에 걸친 CI 재시도는 최초 제출부터 같은 키를 지정할 수 있습니다. 별도 재검사에는 새 키를 사용하세요. 중복 방지는 해당 헤더를 지원하는 서버에서 제공됩니다.

## CLI 검사 대기

`aag scan https://github.com/example/project.git --wait` 또는 `aag upload package.zip --wait`는 검사가 끝날 때까지 기다린 뒤 결과 JSON을 출력합니다. 대기 없이 제출하면 접수 응답의 `id`로 나중에 `aag wait <scan-id>`를 실행할 수 있습니다. 이 명령은 기존 검사만 조회합니다.

CI에서 대기 명령의 종료 코드는 완료된 검사의 최종 판정(`effective_verdict`)이 ALLOW이면 0, REVIEW·BLOCK이면 2입니다. 실패·취소는 1입니다. 비동기 제출의 종료 코드 0은 접수 성공을 뜻합니다.

## 기존 키 교체 준비

API 키 화면에서 **새 키로 교체 준비 (Prepare replacement key)**를 선택하면 서버에서 현재 계정과 발급 가능 상태, 해당 키를 다시 확인하고 이름·권한만 발급 폼에 채웁니다. 만료 기간은 별도로 선택합니다. 발급·폐기 권한은 기존 서버 API에서 다시 검사합니다.

1. 새 키를 발급하고 한 번 표시되는 원문을 비밀 저장소에 보관하세요. 원문은 URL, 브라우저 저장소, 초안, 감사 기록에 저장하지 않으며 다시 조회할 수 없습니다.
2. 연결된 도구의 키를 바꾸고 실제 요청이 성공하는지 확인하세요. 새 키 발급은 이전 키를 폐기하지 않습니다.
3. 도구 반영을 확인한 후 이전 키의 **폐기 (Revoke)**를 선택하고 사유를 입력하세요. 자동 폐기나 기존 키의 자동 연장은 제공하지 않습니다.

응답이 유실되어 발급 여부가 불명확하면 **현재 키 목록 확인 (Check current keys)**으로 서버 목록을 확인합니다. 자동으로 발급 요청을 재전송하지 않습니다. 이미 발급되었지만 원문을 받지 못한 키는 사용할 수 없으므로 별도로 폐기하고, 필요하면 명시적으로 새 키를 발급하세요. 발급이 비활성화되거나 SSO 계정·그룹 확인이 불가능한 상태에서는 교체 준비로 제한을 우회할 수 없습니다.

## 현재 반입 가능 여부 조회

MCP 마켓이나 CI는 `GET /api/admission`에 소스 유형(`git` 또는 `upload`), 검사에 저장된 소스 식별자(`source`), 추출한 소스 내용의 SHA256(`content_hash`), 요구 프로필(`static` 또는 `full`)을 전달합니다. ZIP 파일 자체의 SHA256과 추출한 내용의 해시는 서로 다른 값입니다. 조회는 과거 검사나 사람의 결정을 변경하지 않습니다.

아래 CI 예시는 HTTP 오류, 잘못된 응답, 근거 검사 누락, 재검사 필요 또는 차단 상태에서 실패합니다. 같은 CI 계정의 `scan:read` 키를 사용하고 키 원문은 비밀 저장소에서 주입하세요.

```bash
set -euo pipefail
curl --silent --show-error --fail --get "$AAG_URL/api/admission" \
  -H "Authorization: Bearer $AAG_API_KEY" \
  --data-urlencode "source_type=upload" \
  --data-urlencode "source=$AAG_SOURCE" \
  --data-urlencode "content_hash=$AAG_CONTENT_HASH" \
  --data-urlencode "profile=full" |
  jq -es 'length == 1 and (.[0] |
    .status == "usable" and
    (.reasons == ["current_evidence"] or .reasons == ["review_approved"]) and
    (.evidence_scan_id | type == "string" and test("^[0-9a-f]{32}$")))'
```

| 상태 | 호출자의 처리 |
| --- | --- |
| `usable` | 응답의 `evidence_scan_id`로 허용 근거를 확인합니다. |
| `rescan_required` | `reasons`를 확인하고 필요한 프로필로 재검사합니다. |
| `blocked` | 반입을 중단하고 권한 범위 내의 근거 검사와 차단 사유를 확인합니다. |

### 근거를 선택하는 기준

기본 조회 범위는 인증한 계정입니다. 대화형 관리자·검토자는 권한이 있는 소유자를 `owner_id`로 지정할 수 있습니다. API 키로는 본인 소유 범위만 조회합니다. 다른 프로필의 결과는 요구 프로필의 허용 근거로 사용하지 않습니다.

같은 소유자·소스·내용·프로필의 실제 검사 중 엔진 실행 시각이 가장 최근인 결과를 기준으로 합니다. 더 최근에 실패했거나 원본 시각을 확인할 수 없는 시도는 이전 허용 결과로 되돌아가는 것을 막습니다. 실제 검사 시각이 같은 복수 결과는 차단, 재검사 필요, 사용 가능 순서로 판단합니다.

캐시 사본은 원본의 유효기간을 연장하거나 새 허용 근거가 될 수 없습니다. 선택된 원본과 연결된 사본에서 더 제한적인 판정이나 거절 결정이 확인되면 함께 반영합니다. 이후 새 예외를 등록해 위험을 허용하려면 **기존 캐시를 사용하지 않고 다시 검사**를 선택해 새로운 근거를 만드세요.

판정에 사용한 정책 버전과 엔진 revision을 현행 설정과 비교하고, 필수 엔진 완료와 실제 검사 시각 기준 TTL을 확인합니다. 예외로 억제한 발견은 검사 당시 실제 적용한 규칙 중 범위가 같고 현재 유효한 규칙이 있어야 합니다. 사후에 만든 규칙이나 적용 이력이 없는 과거 억제 기록은 허용 근거가 되지 않습니다. 검토 승인에 의존하는 경우 원본 검사의 승인 결정, 독립 검토자 자격과 유효 판정도 일치해야 합니다.

새 검사에는 소스와 프로필을 기준으로 실행해야 할 엔진별 횟수가 기록됩니다. 같은 종류의 Skill/MCP 파일이 여러 개면 각각 포함합니다. 조회 시 실제 실행 건수와 대조하며, Full은 저장된 SBOM과 Syft·Grant가 집계한 패키지 수도 확인합니다. 예상 실행 횟수가 기록되기 전의 검사와 그 캐시 사본은 엔진을 다시 실행해 새 근거를 만들어야 합니다.

내장 엔진·Syft·Grype·Grant는 검사에 저장된 도구 버전을 확인합니다. Grype는 사용한 취약점 DB의 근거도 확인합니다. OSV와 Cisco 도구는 개별 버전을 보고하지 않을 수 있으므로 실제 실행 완료와 설정된 엔진 revision을 확인합니다. 운영자가 도구나 DB를 갱신하면 엔진 revision도 갱신해야 합니다.

| 대표 사유(`reasons`) | 의미 |
| --- | --- |
| `current_evidence`, `review_approved` | 현재 검사 근거 또는 원본에 대한 유효한 승인과 일치합니다. |
| `policy_block`, `review_rejected`, `review_required` | 위험 발견, 거절 결정 또는 필요한 사람의 판단 때문에 사용할 수 없습니다. |
| `no_evidence`, `profile_mismatch` | 조회 범위에 일치하는 근거가 없거나 다른 프로필의 검사만 있습니다. |
| `policy_changed`, `scanner_revision_changed`, `configuration_changed` | 현행 정책·엔진 revision·검사 구성이 달라졌습니다. |
| `evidence_incomplete`, `evidence_expired`, `provenance_unknown` | 검사 범위·유효기간·원본 실행 시각 또는 캐시 출처를 확인해야 합니다. |
| `reviewer_unverified` | 승인에 의존하는 검사에서 현재 독립 검토자 자격을 확인할 수 없습니다. SSO 사용 시 연결된 계정과 검토자 그룹도 확인합니다. |
| `exception_invalid` | 억제된 발견을 현재 유효하게 허용하는 원래 적용 규칙이 없습니다. |

## 사내 CI의 ZIP 제출

GitLab·GHES에서 보호된 작업이 만든 ZIP을 제출하려면 서명자 등록과 업로드 절차를 따르세요. [CI ZIP 출처 검증](../ci-zip/)
