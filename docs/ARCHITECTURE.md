# 로컬 구조 제안

현재 구현 범위와 전체 설계의 차이는 [Phase 1 저장 결정](ADR/0004-manual.md)을 참조한다.

단일 사용자 PC에서 FastAPI가 UI 정적 파일과 API를 같은 루프백 출처로 제공한다. UI는 DB와 실행기에 직접 접근하지 않는다. 기본 관리에는 브라우저 자동화 도구나 모델이 필요 없다.

## 흐름

1. Projects에서 대상을 기록한다. Requirements에서 입력 어댑터가 원문 위치와 인수 기준 후보를 분리한다.
2. 확인된 버전을 규칙 엔진에 전달한다. Test Cases에서 근거와 기대결과를 수정하고 버전별로 승인한다.
3. Test Runs에서 수동 결과를 기록하거나 정책 검사 후 격리 작업자에게 승인된 실행 계획을 전달한다. 실제 네트워크 접근은 정책을 강제하는 전용 경로만 허용한다.
4. 작업자는 정제된 이벤트를 반환한다. 백엔드가 결과와 증적 참조를 저장한다. Defects에서 재시험을 연결하고 Traceability에서 양방향으로 탐색한다.
5. Dashboard와 Reports는 동일한 집계 쿼리를 사용한다. Settings에서 언어, 테마, 보존 기간, 공급자 동의를 관리한다.

## SQLite 초안

[계획 버전 고정 근거](ADR/0003-plan.md)

각 표의 id는 기본키다. 화살표 대신 *_id로 외래키를 표시한다. 프로젝트별 복합 외래키로 다른 프로젝트의 연결을 거부한다.

|표|주요 열과 관계|
|---|---|
|project, target|project(name, archived_at), target(project_id, origin, ownership_note)|
|scope_grant|target_id, path, methods, expires_at, budget, concurrency, approved_by, revoked_at|
|requirement_rev|project_id, logical_key, revision, source_ref, origin_kind, text, category, acceptance, confirmed_at|
|case_rev|project_id, logical_key, revision, purpose, type, priority, preconditions, inputs, steps, expected, method, rationale, approved_at|
|coverage|requirement_rev_id, case_rev_id 쌍 유일, 다대다 연결|
|plan, plan_requirement, plan_case|plan(project_id, frozen_at), plan_requirement(plan_id, requirement_rev_id), plan_case(plan_id, case_rev_id). 각 연결 쌍은 유일하다.|
|run, result|run(project_id, plan_id, scope_grant_id, environment, started_at), result(run_id, case_rev_id, status, actual, duration_ms, error, prior_result_id)|
|evidence|result_id, local_ref, media_type, expires_at, deleted_at|
|defect, defect_result|defect(project_id, severity, state, reproduction), defect_result(defect_id, result_id, role)로 최초 실패와 재시험 구분|

프로젝트·논리 키·버전 조합은 유일하다. 승인본은 불변이며 수정 시 새 버전과 연결을 한 트랜잭션에 기록한다. 계획 확정 시 미연결 요구사항을 포함한 범위와 승인 사례 버전을 고정한다. 실행마다 계획에 속한 사례의 결과만 허용하며 결과가 없는 계획 사례는 대기로 센다. 동일 계획·사례의 재시험은 직전 결과를 참조하고 이전 행을 보존한다. 수동 실행은 범위 승인 참조를 비워 두고 네트워크 실행에는 필수로 둔다. 외래키 검사를 모든 연결에서 활성화한다. 증적 파일은 사용자 전용 디렉터리에 임시 저장 후 이름을 바꾸고 시작 시 고아 파일을 정리한다. 만료 후 삭제 사실만 남긴다.

## 실행 계약

Runner의 capabilities로 지원 동작을 확인하고 prepare(plan, grant), run(cancel_token), close() 순으로 처리한다. 예외에도 close를 보장한다. plan은 허용된 동작, 입력, 기대 조건, 제한 시간으로 구성한다. 임의 스크립트는 받지 않는다. Playwright는 실행별 새 컨텍스트, HTTPX는 실행별 클라이언트를 사용한다. 향후 Appium은 기기·앱 식별자와 초기화 범위를 별도 승인받는다.

## AI 경계

기본 규칙 엔진은 독립 모듈이다. 선택적 Provider.propose(redacted_input, schema_version)는 요구사항 참조, 절차, 기대 후보, 근거 목록을 반환한다. Ollama, 사용자 키 기반 OpenAI·Anthropic·Google, 사내 호환 API는 후보 어댑터다. 로컬 모델도 명시적으로 활성화한다. 외부 전송 전 공급자·목적지와 실제 정제 본문을 보여주며 본문 변경 시 동의를 무효화한다. Pydantic으로 미지 필드, 크기, 참조와 동작을 검증한 뒤 초안으로만 저장한다. 실패 시 원문을 로그에 남기거나 다른 제공자로 자동 전송하지 않는다.
