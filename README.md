<div align="center">

# VeriQA

**요구사항부터 결함 재시험까지, 내 PC에 기록하는 QA 도구**

[![VeriQA에서 첫 시험 시작하기 · 빠른 시작 안내로 이동](docs/screens/intro.jpg)](#start)

[**빠른 시작**](#start)　·　[**화면 둘러보기**](#screens)　·　[**사용 가이드**](docs/USER_GUIDE.md)　·　[**이슈**](https://github.com/mujang3/VeriQA/issues)

[![CI](https://github.com/mujang3/VeriQA/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/mujang3/VeriQA/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-5144cf)](LICENSE)
![Preview](https://img.shields.io/badge/Status-Preview-137e70)

프로젝트 관리 · [@mujang3](https://github.com/mujang3)

</div>

**“예약은 1~6명까지 가능한데, 7명도 예약된다면?”** VeriQA에서 인원 제한을 요구사항으로 등록하면 경계값 사례 여섯 개를 만들 수 있습니다. 7명 예약이 성공하면 실패 기록에 결함을 연결하세요. 수정 후 재시험을 통과해도 최초 실패와 당시의 요구사항을 다시 확인할 수 있습니다.

| 작업 | VeriQA에서 할 수 있는 일 |
| --- | --- |
| 시험 설계 | 요구사항을 버전별로 관리하고 경계값과 동등분할 근거를 검토합니다. |
| 실행과 판정 | 승인한 사례에 실제 결과를 기록하고 판정별로 필터링합니다. 자동 시험은 내장 예약 예제로 체험할 수 있습니다. |
| 결함 추적 | 추적표에서 계획별 시험 범위, 최초 실패, 재시험 결과를 비교합니다. |
| AI 초안 검토 | 선택한 모델과 전송 내용을 확인하고, 제안받은 사례를 직접 승인합니다. AI 없이도 기본 기능을 사용할 수 있습니다. |

<a id="start"></a>

## 빠른 시작

현재 **프리뷰** 단계입니다. Windows, macOS, Linux에서 사용할 수 있습니다. 첫 설치에는 인터넷 연결이 필요합니다.

### 소스에서 실행하기

Git, Python 3.12, Node.js 24를 준비하세요. 아래 명령은 macOS와 Linux 기준입니다. Windows PowerShell에서는 가상환경 활성화 명령을 `.\.venv\Scripts\Activate.ps1`로 바꾸세요.

```sh
git clone https://github.com/mujang3/VeriQA.git
cd VeriQA
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
npm ci
npm run build
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

<details>
<summary><b>빌드된 VeriQA-preview.zip을 가지고 있다면</b></summary>

Python 3.12가 설치된 PC에서 압축을 풀고 `VeriQA` 폴더에서 실행하세요. GitHub의 소스 ZIP에는 빌드된 화면이 포함되지 않습니다.

```sh
python veriqa.py install
python veriqa.py start
```

[프리뷰 ZIP 만드는 방법](docs/RELEASE.md)

</details>

브라우저에서 [http://127.0.0.1:8000](http://127.0.0.1:8000)을 열고 **실습 프로젝트 만들기**를 누르세요. 예제 데이터로 바로 시작할 수 있습니다.

<a id="screens"></a>

## 화면 둘러보기

![VeriQA 첫 화면에서 새 프로젝트를 만들거나 예약 서비스 실습을 시작할 수 있습니다.](docs/screens/welcome.jpg)

| 프로젝트 요약 | 테스트케이스 검토 | AI 요청 미리보기 |
| :---: | :---: | :---: |
| ![다크 모드에서 승인 대기 6건과 미해결 결함을 보여 주는 프로젝트 화면](docs/screens/overview.jpg) | ![예약 인원별 경계값 사례와 검토 및 승인 버튼](docs/screens/cases.jpg) | ![모의 응답의 모델, 목적지와 전송 동의가 표시된 화면](docs/screens/review.jpg) |

1. **프로젝트**에서 예약 서비스 실습을 열고 승인 대기 사례 6건을 확인하세요.
2. **테스트케이스**에서 7명 사례의 기대결과를 확인하고 **검토 및 승인**을 누르세요. 직접 시험한 뒤 **결과 기록**에 판정과 실제 동작을 남기세요.
3. **요구사항 → AI 제안**에서 모의 응답을 선택하면 외부 전송 없이 초안 검토를 연습할 수 있습니다.

> [!IMPORTANT]
> VeriQA는 개인용 로컬 도구입니다. 데이터는 기본적으로 사용자 홈의 `.veriqa/local.db`에 암호화 없이 저장됩니다. 민감정보를 입력하지 마세요. 백업 전에는 서버를 종료하세요. 저장 위치는 `VERIQA_DB`로 변경할 수 있습니다. [백업과 복구 안내](docs/USER_GUIDE.md)

## 기능별 가이드

<details>
<summary><b>시험 설계와 추적</b></summary>

1. 요구사항에서 **경계값 생성**을 선택하고 정수 최솟값과 최댓값을 입력하세요. 각 경계의 앞뒤와 경계 자체를 생성합니다. BVA는 경계값, EP는 동등분할 근거입니다. 기대결과는 검토 후 승인하세요.
2. **추적표 → 계획 확정**을 누르면 현재 요구사항과 승인 사례가 고정됩니다. 계획 전 기록은 소급 집계하지 않습니다.
3. 시험 기록에서 실패 건에 결함을 등록하고 재시험하세요. 재시험 통과 후 결함을 닫을 수 있습니다. 기존 버전의 재시험은 요구사항이나 사례를 수정하기 전에 진행하세요. 증적은 텍스트 참조로 기록합니다.
4. 추적표에서 계획을 선택하고 사례를 펼쳐 최초 실패와 재시험을 비교하세요. [집계 방식과 제한](docs/ADR/0005-trace.md)을 확인하세요.

</details>

<details>
<summary><b>계획별 시험 보고서</b></summary>

**추적표 → 계획 선택 → 시험 보고서**에서 미리보기를 열고 HTML 또는 JSON을 저장하세요. 내보내기는 현재 화면의 데이터를 사용합니다. HTML은 오프라인 열람과 인쇄에, JSON은 분자와 분모를 이용한 검산에 적합합니다.

최신 판정이 PASS로 바뀌어도 최초 FAIL은 실행 이력에 남습니다. 결과 ID를 시험 기록과 대조하세요. 보고서에는 자유 입력 원문과 증적 파일이 포함되지 않습니다. ID와 시각은 남으므로 외부 공유 전 검토하세요.

내장 예약 조회에서 관측한 응답 헤더는 시험 기록의 상세 정보와 보고서에 표시됩니다. 누락 항목은 검토 대상으로 남습니다. [집계와 개인정보 처리 범위](docs/ADR/0008-report.md)를 참고하세요.

</details>

<details>
<summary><b>선택 사항 · AI 제안</b></summary>

요구사항에서 **AI 제안 → 모의 응답 → 요청 미리보기**를 선택하세요. 목적지와 본문을 확인하고 한 번의 요청에 동의하면 예시 초안이 생성됩니다. 모의 응답은 고정된 예시이며 모델 추론을 수행하지 않습니다. 기존 경계값 생성은 AI 설정과 독립적으로 동작합니다.

실제 모델을 쓰려면 서버 시작 전 아래 환경 변수를 설정하세요. 모델명은 설치하거나 사용 권한이 있는 모델을 지정합니다. 키는 로컬 비밀 관리 도구에서 서버 환경으로 주입하고 코드나 채팅에 붙여 넣지 마세요.

|공급자|서버 설정|요청 목적지|
|---|---|---|
|Ollama|`VERIQA_OLLAMA_MODEL`에 로컬 설치 모델명 지정|로컬 `127.0.0.1:11434/api/chat`|
|OpenAI|`VERIQA_OPENAI_MODEL`에 JSON 모드를 지원하는 Chat Completions 모델명 지정, `VERIQA_OPENAI_KEY`에 사용자 키 주입|`https://api.openai.com/v1/chat/completions`|

OpenAI 요청은 외부 전송이며 비용이 발생할 수 있습니다. Ollama도 설치 환경의 클라우드 기능을 확인하세요. 자동 가림은 일부 패턴만 처리합니다. **미리보기에 민감정보가 보이면 전송하지 마세요.** 모델이 만든 절차와 기대결과는 별도 검토가 필요한 초안입니다. [동의 및 응답 검증 설계](docs/ADR/0007-proposals.md)를 참고하세요.

</details>

<details>
<summary><b>웹·API 자동 시험 체험</b></summary>

웹 시험은 가상환경에서 `python -m playwright install chromium`을 한 번 실행하거나 기존 Chromium의 실행 파일 경로를 `CHROMIUM`으로 지정하세요. API 시험에는 브라우저가 필요 없습니다. 서버는 작업자 수를 늘리지 않고 실행하세요.

1. 프로젝트의 시험 대상에 `demo://reservation`을 입력하세요. 내장 서비스는 1~6명 예약을 허용합니다.
2. 요구사항에 인원 제한을 등록하고 경계값을 1~6으로 생성합니다. 7명 사례의 기대결과가 거절인지 확인하고 승인합니다. 추적표에서 집계하려면 계획을 먼저 확정합니다.
3. 테스트케이스의 **자동 시험**에서 API 또는 Web을 고르고 표시된 경로에 동의한 뒤 실행합니다. Web에서는 입력 필드를 가린 화면 저장을 선택할 수 있습니다.
4. 시험 기록에서 판정과 실제결과, 소요 시간, 선택한 화면 증적을 확인합니다. 수동 사례는 입력 데이터에 정수 하나를, 기대결과에 허용·거절 또는 Accept·Reject를 사용합니다. 자유 형식 시험 절차는 실행하지 않습니다.

한 번에 한 건만 실행합니다. 중지나 시간 초과는 ERROR로 기록합니다. 실제 외부 사이트, 사내망, 사용자 PC의 다른 서버는 자동 시험 대상에 포함하지 않습니다. [실행 범위와 보존 정책](docs/ADR/0006-automation.md)을 확인하세요.

</details>

<details>
<summary><b>모바일 웹 시험</b></summary>

**기기 없이 체험**하려면 프로젝트 대상을 `demo://reservation`으로 지정하고 승인한 정수 사례의 **자동 시험**에서 Android 또는 iOS 모의 시험을 선택하세요. 모의 기록은 계획 통계에서 제외합니다. 실행 방식을 변경하면 동의를 다시 확인합니다.

**Appium 연동은 실험 단계**입니다. 실물 기기 검증은 남아 있습니다. 가상 기기에서 실행한 Chrome과 Safari의 결과는 [통합 검사 기록](https://github.com/mujang3/VeriQA/actions/workflows/integration.yml)에서 확인하세요. 허가받은 전용 시험 환경에서만 사용하세요. Appium이 기기에 보조 앱을 설치하거나 브라우저 상태를 바꿀 수 있습니다.

|환경|프로젝트 대상|서버 시작 전 지정할 기기 환경 변수|
|---|---|---|
|Android Chrome · UiAutomator2|`appium://android/reservation`|`VERIQA_ANDROID_UDID`|
|iOS Safari · XCUITest|`appium://ios/reservation`|`VERIQA_IOS_UDID`|

1. 같은 PC에 [Appium](https://appium.io/docs/en/latest/)과 해당 드라이버를 준비하세요. Android는 SDK와 호환 ChromeDriver, iOS는 macOS와 Xcode 및 WebDriverAgent 설정이 필요합니다.
2. 시험 기기 한 대를 지정하고 위 환경 변수에 해당 기기의 식별자를 로컬로 설정하세요. 식별자를 저장소나 채팅에 공유하지 마세요.
3. 별도 터미널에서 `appium --address 127.0.0.1 --port 4723`을 실행하고 VeriQA 서버를 시작합니다. 프로젝트에 표의 대상을 입력하고 승인된 예약 조회 사례의 **자동 시험**을 엽니다.
4. 브라우저와 동작 범위를 확인한 후 실행합니다. 내장 페이지에 대한 data URL 탐색을 제한하는 기기에서는 실행에 실패할 수 있습니다. 관리 정책을 변경하지 마세요.

[세션 정리와 실기기 검증 목록](docs/ADR/0009-mobile.md)을 확인하세요. 임의 사이트, 네이티브 앱, 모바일 화면 캡처는 지원하지 않습니다.

</details>

## 검증

빌드 후 앱을 종료하고 같은 가상환경에서 실행합니다. 브라우저 시험은 임시 DB와 8000번 포트를 사용합니다.

```sh
python -m pip install -r requirements-test.txt
python -m playwright install chromium
python -m unittest -v
```

기존 Chromium을 사용할 때는 설치 단계 대신 `CHROMIUM` 환경 변수에 실행 파일의 절대 경로를 지정합니다.

[기본 CI](https://github.com/mujang3/VeriQA/actions/workflows/ci.yml)는 세 운영체제에서 빌드, API, 브라우저, ZIP 설치를 검사합니다. [통합 검사](https://github.com/mujang3/VeriQA/actions/workflows/integration.yml)는 Ollama, Android 에뮬레이터와 iPhone 시뮬레이터를 사용합니다. 실물 기기 검증은 남아 있습니다.

## 프로젝트 문서

- **제품** · [로드맵](ROADMAP.md) · [요구사항](docs/REQUIREMENTS.md) · [시험 전략](docs/TEST_STRATEGY.md) · [초기 설계](docs/PHASE_0.md)
- **개발** · [구조와 데이터 모델](docs/ARCHITECTURE.md) · [기술 선택](docs/ADR/0001-stack.md) · [실행 격리](docs/ADR/0002-execution.md) · [작업 지침](AGENTS.md)
- **보안** · [보안 정책](SECURITY.md) · [위협 모델](docs/THREAT_MODEL.md) · [표준 매핑](docs/STANDARDS_MAPPING.md)

## 라이선스

VeriQA는 [Apache License 2.0](LICENSE)을 따릅니다.
