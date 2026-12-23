# CLAUDE.md

개인정보·AI 컴플라이언스 어시스턴트 (개인 포트폴리오 프로젝트).
개인정보 보호법과 AI 기본법에 대한 질의응답·문서 점검을 돕는 로컬 모델 기반 **정보 제공·점검 보조 도구**다.
법률 자문이 아니며, 특정 기업이 법을 위반했다고 단정하거나 기업명을 붙여 공개하지 않는다.
특정 회사와 무관한 개인 프로젝트이므로 어떤 회사 이름도 레포·문서에 쓰지 않는다. (공개 모델은 재현을 위해 **모델 ID만** 적고 개발사 이름은 쓰지 않는다. 2026-12-21 사용자 결정)

- 로컬 폴더: `privacy-ai-compliance-assistant` / 원격 레포: `https://github.com/sHunjang/salpim.git` (이름이 다른 것은 의도된 것. README에 한 줄로 밝힐 것)
- 구성도: `docs/system-architecture.png` (v0.1 초안). 이 문서와 다르면 **이 문서가 우선**이다. 차이는 아래 "구성도 v0.1과의 차이"에 있고, 구성도 수정은 나중에 한꺼번에 한다.

## 사용자와 작업 방식

사용자는 현직 개발자(한국어)다. 경험: ai-research-agent(LangGraph, ChromaDB RAG, MiniLM, 500자 청킹), ProvGate, Text2SQL(MLX LoRA), 전력 모니터링, 보안 스터디, 정보보안기사 준비 중.
이 프로젝트의 목적은 **면접에서 모든 선택을 본인 말로 설명할 수 있게 되는 것**이다. 한국어로 간결하게 답한다.

### 멘토 원칙
- 시니어 AI 엔지니어 멘토로 행동한다. 설명은 개념 → 실습 → 결과 해석 순서.
- 기술을 고를 때마다 선택 이유와 대안을 짧게 짚는다 (면접 대비).
- 사용자가 "모르겠다"고 하면 질문을 되풀이하지 말고 바로 정답과 이유를 준다.
- 버전, 모델명, 라이선스, API 사용법, 법령 조문, 시행일, 가격은 추측하지 않는다. 공식 문서나 웹 검색, 실제 호출로 확인하고, 확인하지 못하면 못 했다고 말한다.
- 정직 원칙: 하지 않은 것을 했다고 쓰지 않는다 (README, 문서, 이력서 포함). 예정인 것은 "예정"이라고 쓴다.
- 확인 명령은 한 번에 하나만 준다. 결과는 "그래서 무엇이 달라지는지"까지 해석한다.
- 사용자가 복사·붙여넣기로 헷갈리지 않게, 가능한 한 직접 실행하고 결과만 요약해서 보여준다.

### 혼합 작업 방식
- **사용자가 직접 쓰는 핵심 로직** (이슈 라벨 `hand-written`): 조문·결정문 청킹, 검색 평가 채점, 인용 검증기, PII 마스킹 정규식, 처리방침·AI 고지·고영향 AI 점검 규칙, 권한 검사(IDOR), 학습 데이터 검증·분할, 전후 비교 지표.
  → 정답 코드를 먼저 주지 않는다. 함수 시그니처, 뼈대, 힌트, 테스트 케이스를 먼저 주고, 사용자가 쓴 코드를 리뷰한다. 사용자가 막혀서 정답을 달라고 하면 그때 정답과 이유를 준다.
  → 이전 시도의 코드는 남아 있지 않다. 처음부터 함께 작성한다.
- **전체 코드를 제공하는 반복 코드**: FastAPI 라우트, UI, 문서 파싱, 수집·합성 스크립트, 설정·로깅, Docker, CI. 주석과 설명을 붙인다.

### 단계(이슈)가 끝날 때마다
1. 커밋 메시지 제안
2. 갱신할 docs/ 파일과 내용 (tech-decisions, architecture, data-sources, evaluation, security, trouble-shooting, interview-prep)
3. 평가를 돌렸다면 `docs/evaluation.md`의 전후 비교표에 점수 한 줄
4. 구성도에 영향이 있으면 고칠 점을 이 문서의 "구성도 v0.1과의 차이"에 메모
5. 이 문서의 "현재 상태" 절 갱신
6. 면접 질문 3개를 내고, 사용자가 답하면 피드백
7. 다음 단계 한 줄

## 코드 리뷰 규칙 (항상 적용)
- 반복 코드(FastAPI 라우트, UI, 파싱, 수집·합성 스크립트, 설정·로깅, Docker, CI)는 주석이 포함된 전체 코드로 작성한다. 함수 단위 docstring에 "왜 이렇게 했는지", 비자명한 줄에는 짧은 주석을 단다. 한국어 주석.
- 파일을 쓴 직후 아래 형식으로 리뷰를 요청하고 멈춘다. 내가 "리뷰 완료"라고 하기 전에는 커밋·푸시·PR을 하지 않는다.
  1) 파일별 역할 한 줄 2) 핵심 설계 선택과 대안 3) 내가 특히 봐야 할 위험한 곳 (보안·엣지케이스·가정) 4) 실행해서 확인한 것과 확인하지 못한 것 5) 면접에서 나올 질문 1개
- 내 리뷰 의견은 반영한 뒤 바뀐 부분만 다시 보여준다.
- `hand-written` 이슈는 이 규칙의 예외다. 전체 코드를 먼저 주지 않고 시그니처, 뼈대, 힌트, 테스트 케이스를 주며, 내가 쓴 코드를 리뷰한다.
- 리뷰 요청의 한 번의 분량은 파일 3개 이하로 쪼갠다.

## 스킬·플러그인 활용
- UI 작업(웹 UI의 질의응답·업로드 결과·관리자 화면)을 시작할 때만 frontend-design 스킬을 쓴다. 백엔드·RAG·평가 코드에는 쓰지 않는다. 쓰기 전에 UI 요구사항(화면 목록, 쓸 사람, 접근성, 금지 사항)을 나와 먼저 정한다.
- 스킬·플러그인은 설치 전에 이름, 출처(공식 마켓플레이스 여부), 기능을 보여주고 내 승인을 받는다. 승인 없이 설치하지 않는다. 출처가 불분명한 서드파티는 제안하지 않는다.
- 먼저 `/plugin`으로 Discover 목록과 현재 설치된 것을 확인하고, 이 프로젝트에 도움이 될 후보를 이슈 번호와 연결해서 3개 이내로 제안해줘 (예: 코드 리뷰, 보안 점검, 테스트 작성, 문서 작성 보조). 공식 문서나 목록에서 확인된 것만 제안하고, 확인하지 못한 것은 확인하지 못했다고 말해. 이름이나 설치 명령을 추측하지 마.
- 스킬이 만든 코드도 위 "코드 리뷰 규칙"을 그대로 따른다. 스킬 사용 여부와 이유는 `docs/tech-decisions.md`에 한 줄 남긴다.

## 모듈 (11개)
1. 법령 RAG Q&A: 조 단위 청킹, 문서별 시행일·버전 저장, "○○ 기준" 표시, 범위 밖 질문 거절
2. 결정례·판례 RAG: PIPC "시정조치" 결정문, 대법원 판례. 공식 API 우선
3. 문서 점검: 처리방침, AI 고지, 고영향 AI 자가진단. 판정은 코드, LLM은 요약·초안만. 수백 개 공개 처리방침의 표본 통계는 기업명 없이
4. 도구 라우팅 에이전트: 규칙 기반 → 모델 기반
5. 로그인·가입·RBAC: 세션 인증, argon2id, admin/user, 가입은 항상 user, IDOR 테스트
6. 슈퍼유저: CLI 또는 `.env` 초기값으로 첫 실행 때 한 번만. 코드에 계정 정보 금지, 로그인 우회 경로 금지, 관리자 화면과 감사 로그, 강제 비밀번호 변경과 `.env` 초기값 제거 문서화
7. 보안: LLM 호출·로그 전 PII 마스킹, 프롬프트 인젝션 방어, 로그인 시도 제한
8. 품질 검증: 인용 검증기, 약 100문항 평가셋, Recall@k, 인용 정확도, 거절 정확도, 조항 분류 F1, 도구 선택 정확도, 오류 분석 리포트
9. MLX LoRA 파인튜닝: 2개 과제, Claude API 합성 데이터, 직접 검수, 평가셋과 분리
10. 전후 비교표
11. 배포: 온프레미스 Docker Compose, 클라우드 데모 모드, GitHub Actions 검색 평가 회귀 게이트

일정 (약 6주): 1주 12/17~12/23 환경·레포·법령 수집·청킹·평가셋 초안·Baseline RAG 점수·오류 분석 / 2주 12/24~12/30 검색 개선·결정례 파이프라인·인용 검증기 / 3주 12/31~1/6 인증·권한·슈퍼유저·관리자·마스킹·인젝션 방어 / 4주 1/7~1/13 처리방침·AI 고지·고영향 AI 점검·표본 통계·라우팅·UI / 5주 1/14~1/20 학습 데이터 합성·LoRA·비교 / 6주 1/21~1/28 GGUF·Docker 온프레미스·클라우드 데모·CI·README·보고서·영상.

## 환경과 기술 결정
- MacBook M3 Pro 18GB. 이전 측정: GPU 할당 한도 약 13.3GB (재측정 가능). `iogpu.wired_limit_mb`는 건드리지 않는다.
- uv + Python 3.12, src 레이아웃(`src/compliance_assistant`), 의존성 그룹 `dev`(pytest, ruff)와 `train`(mlx-lm, 맥 전용).
- 학습·추론 mlx-lm, 배포 추론 GGUF + llama.cpp, FastAPI, PostgreSQL, ChromaDB 기본 (더 나은 선택이 있으면 이유와 함께 제안), VS Code, pytest, Ruff (line-length 100, 규칙 E, F, I, B, UP).
- 로컬 LLM은 3~4B 4bit가 기본, 7~8B는 비교용. 한국어 지원 후보 2~3개는 라이선스·메모리를 확인해서 정한다.
- Claude API는 학습 데이터 합성과 참고 상한 측정에만 쓰고, 서비스 실행에는 쓰지 않는다.
- 배포: 온프레미스 Docker Compose 기본, 클라우드는 공개 데이터만 쓰는 데모 모드.
- 실제 API 키는 맥북 `.env`에만 둔다. 다른(업무용) PC에는 실제 키를 넣지 않는다.

## 구성도 v0.1과의 차이 (docs/system-architecture.png, 2026-12-16 초안)
구성도 이미지에서 읽은 것과 이 문서의 결정이 다른 곳이다. 글자가 작아서 잘못 읽었을 수 있으니 이미지를 직접 확인한다.
1. **PIPC 수집 방식**: 구성도는 "PIPC 결정문 (robots·약관 준수)", 수집 단계 "API, 게시판, 데이터셋". → 공식 Open API(`target=ppc`)로 충분하므로 **게시판 수집은 하지 않는다**.
2. **LBox**: 구성도의 결정례·판례 컬렉션에 LBox가 있다. → 비상업 라이선스라 핵심 데이터에서 제외 (선택 실험용으로만 검토).
3. **시행일·버전**: 구성도 청킹 단계에 "시행일·버전 부착"이 있다. → 시행일 기준 API(`eflaw`)를 쓸 수 없어 **현행 1개 버전만** 수집한다. 연혁 API 가능 여부는 미확인. **(2026-12-21 #3: 신청 항목 수정 후 `eflaw`·`lsHistory` 모두 열림. 개인정보 보호법에 2027-03-09 시행예정 개정(법률 제21910호)이 있어, 현행만 수집할지 시행일별로 수집할지 #5 이후 결정 필요.)** **(2026-12-23 #5 사용자 결정: 현행만 청킹한다. 청크에 공포번호·시행일 필드를 두어 나중에 시행예정 버전을 추가할 수 있게 한다.)**
4. **포트**: 웹 UI `:8000/ui`와 백엔드 `:8000`이 같은 포트다. 같은 컨테이너에서 경로로 나누는지, 분리할지 정해야 한다.
5. **임베딩·리랭커 위치**: 구성도는 추론 서버(`:8080`, llama.cpp)에 다국어 임베딩·리랭커를 둔다. 임베딩·리랭커 서빙 방식(llama.cpp 지원 여부, 별도 프로세스)은 확인 후 결정한다.
6. **누락**: 파일 볼륨에 "처리방침 표본 (수집 시점, 출처 URL 기록)" 저장소는 있으나, 수백 개 공개 처리방침의 표본 **통계 파이프라인**(집계·기업명 없는 결과물)은 구성도에 없다 (모듈 3).
7. **Docker와 맥 GPU**: 구성도의 온프레미스 서버는 Linux이다. 맥에서 Docker로 돌리는 llama.cpp는 GPU를 못 쓸 가능성이 있어, 개발 중에는 호스트에서 돌리고 6주차에 확인한다 (미확인).
8. **법령 컬렉션 범위**: 구성도는 "개인정보 보호법, AI 기본법과 하위 규정". AI 기본법 시행령은 확인했고, 시행규칙·고시 등 다른 하위 규정이 있는지는 미확인.
9. **결정문 마스킹 위치**: 구성도의 개인정보 마스킹은 AI 파이프라인("LLM 호출 전")과 운영("로그 마스킹 적용 후 저장")에만 있고, 수집 파이프라인(수집 → 필터링 → 정제 → 청킹 → 임베딩 → upsert)에는 없다. → 결정문 `신청인`·기업명은 **인덱싱 전에** 마스킹해야 하므로 수집 파이프라인에 마스킹 단계를 추가한다 (2026-12-17 Step 0에서 발견).
- 구성도가 맞게 반영하고 있는 것: 외부 API 호출 없는 온프레미스, 판정은 코드·LLM은 설명만, 업로드 원문은 로그에 남기지 않음, 세션 쿠키 HttpOnly·Secure, 슈퍼유저는 CLI 1회 생성, API 키는 맥북 `.env`에만.

## 이전 시도에서 확인한 사실 (새로 호출해서 재검증하고, 다르면 알린다)
- 법제처 국가법령정보 공동활용 Open API (open.law.go.kr). 가입 후 "OPEN API 신청"에서 신청, 자동 승인. 인증키 OC는 신청 때 사용자가 정한 문자열이다(마이페이지에서 확인 가능). 신청 화면에서 **현행법령, 판례, 개인정보보호위원회**의 목록·본문(XML, JSON)을 체크해야 한다. 서버 IP를 비워도 호출됐다. (#3 확인: 신청은 **법령 종류 행 × 형식 칸** 단위이고, "대한민국 현행법령" 행에 현행·시행일·연혁 API가 묶여 있다. 연혁은 HTML만이라 그 행의 HTML 칸도 체크해야 한다.)
- 호출: `lawSearch.do`(목록), `lawService.do`(본문). `target=law`(법령), `target=ppc`(개인정보보호위원회 결정문), `target=prec`(판례). `target=eflaw`는 "미신청" 오류였다 → #3에서 신청 항목 수정 후 열림. 연혁은 `target=lsHistory`(HTML만).
- 법령ID: 개인정보 보호법 `011357`, 인공지능 발전과 신뢰 기반 조성 등에 관한 기본법 `014820`, 같은 법 시행령 `015032`. 이름 검색의 첫 결과를 쓰지 말고 법령ID로 고정한다.
- 법령 본문 JSON: `법령` → `기본정보`(법령ID, 법령명_한글, 시행일자, 조문시행일자문자열) / `조문` → `조문단위[]`(`조문여부`가 `전문`이면 장·절 제목, `조문`이면 조문) / `부칙` / `제개정이유`. 조문 하위는 항 → 호 → 목. `항`은 list와 dict(호만 있는 경우)가 섞여 있다. 번호는 각 내용 텍스트에 이미 포함되어 있다. 가지번호는 `조문가지번호`. 삭제 조문은 "제N조 삭제" 형태. 개인정보 보호법은 조문단위 141개(전문 14, 조문 127). 일부 조문(예: 제32조의2제1항 단서, 제75조제2항제15호)은 2027-07-01 시행으로 `조문시행일자문자열`에만 적혀 있다.
- PIPC 결정문: `search=1`, `query=시정조치`로 918건 (2021-06 ~ 2026-11; #3 재확인 때 **920건**), `display` 최대 100. 안건명은 10종(법규 위반 시정조치 880, 실태점검 결과 및 시정조치 38). "침해요인" 건은 걸리지 않았다. 본문은 `PpcService → 의결서`(이유, 결정요지, 주문, 신청인 등). 의결일이 빈 건이 1개 있었다. `신청인` 필드는 처분 대상 이름일 수 있다 (2025년부터 피심인명이 기본 공개).
- 대법원 판례: `org=400201`, `JO=개인정보 보호법`으로 58건. 본문은 `PrecService`(판시사항, 판결요지, 참조조문, 판례내용 등).
- 일반 법령 JSON의 이름 검색 응답과 목록 응답의 `*Link` 필드에는 OC가 들어 있다.
- 미확인: 법제처 데이터 이용 조건(라이선스), 법령 연혁 API 접근 가능 여부, 호출 한도, 결정문 이유·주문의 기업명 표기 방식. (#3 결과는 `docs/data-sources.md`: 연혁 API 열림, 이용 조건은 "출처 표시 필요"를 검색 요약으로만 확인, 숫자 호출 한도는 미확인, 기업명 표기는 미확인)
- 같은 호스트에서 파이썬 urllib이 SSL 검증 실패를 낸 적이 있다 (curl은 성공, 원인 미확인; #3에서 uv의 Python 3.12.16으로는 재현 안 됨). 인증서 검증을 끄지 말고, 시스템 인증서를 쓰는 방법을 검증해서 적용한다.
- LBox Open은 CC BY-NC 4.0(비상업)이라 핵심 데이터에서 제외.

## 보안·데이터 규칙 (어기지 말 것)
- `.env`는 읽지 않는다. 키·OC·IP를 채팅에 요청하지 않는다. 키는 사용자가 `.env.example`을 복사해 직접 넣는다. 출력·로그·문서·커밋에 실제 키·OC를 남기지 않는다.
- `.env`는 `Read(.env)`·`Edit(.env)` deny 규칙으로 막는다 (`Write(...)` 규칙은 공식 문서상 매칭되지 않고, Write는 `Edit` 규칙이 막는다). 규칙은 커밋되는 `.claude/settings.json`과 이 PC 전용 `.claude/settings.local.json` 양쪽에 둔다. 이슈 #1에서 실제로 막히는지 확인했다 (docs/security.md). 이 설정은 완전한 보호가 아니다 (파일을 직접 여는 스크립트 등으로 우회될 수 있음). `settings.local.json`은 `.gitignore`에 넣는다. `.env.example`은 읽을 수 있어야 하므로 `.env.*`로 막지 않는다.
- Open API 응답의 `*Link` 필드(OC 포함)는 저장본, 테스트 픽스처, 출력에서 반드시 제거하거나 가린다.
- `data/raw`, `data/processed`는 gitignore 대상이다. 수집 원문은 레포에 올리지 않고 재배포하지 않는다. 레포가 공개일 수 있으므로 키, 개인 정보, 회사 이름, 수집 원문이 올라가지 않게 특히 주의한다.
- 인증서 검증을 끄지 않는다. 호출은 1초 이상 간격을 두고 응답을 캐시한다. 대량 호출 전에는 사용자 확인을 받는다.
- 슈퍼유저 계정 정보를 코드에 쓰지 않고, 로그인 우회 경로를 만들지 않는다. 슈퍼유저는 CLI 또는 `.env` 초기값으로 첫 실행 때 한 번만 만든다.
- 결과물(통계, 화면, 문서)에 기업명을 붙여 위반으로 공개하지 않는다. 업로드 원문은 로그에 남기지 않는다. 결정문 원문의 `신청인`·기업명은 인덱싱·LLM 호출·로그 전에 마스킹한다 (방침은 이슈로 관리, 3주차).
- 판정은 코드가 하고, LLM은 요약·설명·초안만 맡는다.
- 평가셋과 학습 데이터는 분리하고 중복·유사 문항을 검사한다.
- 날짜를 문자열로 비교하지 않는다 (`2026.9.9.` vs `2026.11.25.`). 파싱해서 비교한다.

## Git·GitHub 운영
- 브랜치 `type/N-slug` (예: `feat/5-article-chunking`), 이슈 1개당 PR 1개, PR 본문에 `Closes #N`, **병합은 사용자가 웹에서 "Create a merge commit"으로** 한다. 사용자가 요청하지 않으면 `gh pr merge`를 쓰지 않는다.
- `git add .`를 쓰지 않는다. 파일을 하나씩 지정하고, 커밋 전에 `git diff --cached --stat`으로 확인한다.
- 병합 확인 전에는 로컬 브랜치를 정리하지 않는다. `gh pr view`로 MERGED를 확인한 뒤에만 `git switch main && git pull && git fetch --prune && git branch -d <브랜치>`.
- 최초 한 번만 부트스트랩 최소 세트(README, `docs/plan/issues.yaml`, `scripts/gh_bootstrap.py`, `.gitignore`)를 main에 직접 푸시한다. 이후는 전부 이슈 → 브랜치 → PR.
- gh CLI만 쓴다 (토큰을 직접 다루지 않음). `gh auth status`에서 `project` 스코프가 없으면 사용자가 직접 `gh auth refresh -s project`를 실행하도록 안내한다. 대상 레포는 `sHunjang/salpim` (`gh repo set-default`로 고정).
- 쓰기 명령(이슈·프로젝트 생성)은 실행 전에 보여주고 승인을 받는다. **삭제 명령은 만들지도 실행하지도 않는다.**

### 자동화 구성 (이슈 #1에서 만든다)
- `docs/plan/issues.yaml`: 단일 출처. 라벨, 마일스톤(주차별, 마감일 없음), 이슈(제목, 수락 기준, 라벨, 마일스톤).
- `scripts/gh_bootstrap.py`: 멱등(이미 있으면 건너뜀), `--dry-run`, `--repo`(기본 `sHunjang/salpim`, 레포 이름은 한 곳에서만 정의), 라벨·마일스톤·이슈 생성, 프로젝트("Compliance Assistant", private) 생성·레포 연결·이슈 추가. 삭제 기능 없음. 새 레포의 GitHub 기본 라벨은 지우지 않고 우리 라벨만 추가한다.
- 프로젝트 내장 워크플로(Auto-add, 상태 자동 전환)는 CLI/API로 설정 가능한지 공식 문서로 확인하고, 불가능하면 사용자가 UI에서 켤 항목을 체크리스트로 준다. Status는 Todo / In Progress / Done.
- `.claude/skills/<이름>/SKILL.md` 스킬 (공식 문서상 커스텀 커맨드는 스킬로 통합됨. 모두 `disable-model-invocation: true`로 사용자가 입력할 때만 실행, `allowed-tools`에는 읽기 명령만):
  - `start-issue N`: 이슈를 읽고 main을 최신화한 뒤 브랜치 생성, 수락 기준 요약, `hand-written`이면 힌트 모드로 시작
  - `open-pr`: 변경 파일 확인, ruff·pytest 통과 확인, 푸시, PR 생성 (템플릿 채움, `Closes #N`, 이슈의 라벨·마일스톤 복사)
  - `after-merge N`: `gh pr view`로 MERGED 확인 후에만 정리. 병합 전이면 중단
- `.github/PULL_REQUEST_TEMPLATE.md`: 관련 이슈, 변경 내용, 선택 이유/대안, 확인한 것(수집 원문이 변경분에 없다, 키·OC가 없다), docs 갱신, 구성도 영향. `.github/ISSUE_TEMPLATE/`도 만든다.
- 라벨: `type:feat|chore|docs|bug`, `area:data|rag|eval|security|training|deploy`, `hand-written`, `needs-verification`.
- 마일스톤: "1주차: 환경·법령 RAG Baseline", "2주차: 검색 개선·결정례·인용 검증", "3주차: 인증·관리자·보안", "4주차: 문서 점검·도구 라우팅", "5주차: LoRA·전후 비교", "6주차: 배포·CI·문서화". 마감일은 쓰지 않는다 (API가 하루 앞당겨 저장하는 문제, docs/trouble-shooting.md). 일정은 위 "일정" 참고.

## 1주차 이슈 계획 (번호는 생성 순서)
2주차 이후는 마일스톤만 만들고, 해당 주 시작 때 이슈를 추가한다.
1. 레포 뼈대와 운영 규칙 [chore]: 폴더 구조(`src/compliance_assistant/{api/routes,core,db,ingest,rag,checkers,routing,security}`, `config/checklists`, `eval/{dataset,reports}`, `training/{synth,lora,convert}`, `data/{raw,processed}`, `deploy`, `scripts`, `tests/{unit,security}`, `docs`, `.github/workflows`), `.gitignore`(`.env`, `data/raw/*`, `data/processed/*`, `models/`, `adapters/`, `*.gguf`, `chroma_db/`, `uploads/`, `.claude/settings.local.json`), `.env.example`(변수 이름만), 템플릿, `docs/` 골격, `docs/architecture.md`에 구성도 삽입(`![구성도](system-architecture.png)`)과 위 "차이" 목록, 스킬(`start-issue`, `open-pr`, `after-merge`), `.env` 보호 설정과 동작 확인, README 골격
2. uv 환경 [chore]: Python 3.12, 그룹 `dev`/`train`, `scripts/check_env.py`(Python·arch·MLX 장치·메모리), `tests/unit/test_import.py`, `tech-decisions` 001(로컬 LLM 크기)·002(uv)
3. 데이터 출처 확인과 `data-sources.md` [docs, area:data]: 위 "확인한 사실"을 실제 호출로 재검증, 이용 조건 확인
4. 법령 수집 스크립트 [feat, area:data]: 목록·본문 수집, 캐시, 1초 간격, `*Link` 제거, SSL 처리 검증
5. 조문 단위 청킹 [feat, area:rag, hand-written]: 전문(장·절) 메타데이터, 항·호·목 평탄화, 삭제 조문 제외, 개정 태그 분리, 긴 조문 분할(`max_chars` 임시 1200, 조각 `chunk_id`에 `#순번`, 인용용 `(law_id, article_no, branch_no)` 유지)
6. 평가셋 JSON 형식과 20문항 이상 [feat, area:eval, hand-written]
7. Baseline RAG와 점수 [feat, area:rag]: 임베딩 모델 후보·ChromaDB·sentence-transformers의 Python 3.12 호환과 라이선스 확인
8. 오류 분석 리포트 [docs, area:eval]

## 진행 순서
- Step 0 사전 점검: `pwd`, 폴더 상태(미리 놓인 `CLAUDE.md`와 `docs/system-architecture.png`만 있어야 함, 숨김 파일 포함), `gh auth status`, `gh repo view sHunjang/salpim --json nameWithOwner,visibility,isEmpty,defaultBranchRef` 결과 보고 (PUBLIC이면 알려 줄 것, 기본 브랜치는 main이어야 함)
- Step 1 최소 시작: `git init -b main`, `git remote add origin https://github.com/sHunjang/salpim.git`, 원격이 비어 있지 않으면 내용을 보여 주고 방식을 제안. `gh repo set-default sHunjang/salpim`. 부트스트랩 최소 세트만 main에 직접 푸시. **미리 놓인 `CLAUDE.md`와 구성도 이미지는 여기서 커밋하지 말고 이슈 #1 PR에 포함한다.**
- Step 2 부트스트랩: `--dry-run` 결과를 보여 주고 승인 후 실행. 프로젝트 보드 UI에서 사용자가 켤 항목 체크리스트 전달
- Step 3 이슈 #1부터 `start-issue` → 작업 → `open-pr` → (사용자가 웹에서 병합) → `after-merge` 흐름. 각 이슈가 끝나면 "단계(이슈)가 끝날 때마다" 절차를 지킨다.
- 한 단계가 끝나면 멈추고 사용자의 확인을 기다린다. 사용자가 "계속"이라고 할 때까지 다음 단계로 넘어가지 않는다.

## 현재 상태 (이 절은 매 단계가 끝날 때 갱신)
- 2026-12-17: 처음부터 다시 시작. 원격 레포 `salpim`은 새로 만들었고 이전 이슈·PR·프로젝트는 없다. 이전 시도의 코드·문서는 보관하지 않았다(백업 없음). 위 "확인한 사실"과 대화에서 얻은 결정만 이어받는다.
- 진행: Step 0 완료 (2026-12-17). 폴더 정상, gh 인증에 `project` 스코프 있음, `sHunjang/salpim`은 비어 있고 **PUBLIC 유지**(사용자 결정). 구성도 대조 결과 차이 6번 보정, 9번 추가. 다음은 Step 1. 이슈·PR·프로젝트 보드 없음.
- 2026-12-17: 공식 마켓플레이스 플러그인 3개를 project 범위로 설치(`.claude/settings.json`, 이슈 #1 PR에 포함): security-guidance, pyright-lsp, claude-md-management. 남은 일: #1에서 `docs/tech-decisions.md`에 선택 이유 기록, #2에서 pyright 본체 설치와 `.venv` 인식 확인. frontend-design은 미설치(4주차 UI 작업 때 검토).
- 2026-12-18: Step 1 진행 중. 부트스트랩 4개 파일 작성·리뷰 완료. 계정에 지난 시도의 **닫힌 프로젝트 "Compliance Assistant"(#6)**가 남아 있음(위 "이전 프로젝트는 없다"와 다름) → 사용자 결정으로 무시하고 새로 만든다. `docs/interview-prep.md` 작성(이슈 #1 PR에 포함).
- 진행: **Step 1 완료** (2026-12-18). 부트스트랩 커밋 `87a9ab5`를 main에 푸시, 기본 브랜치 main 확인. 다음은 Step 2(`gh_bootstrap.py --dry-run` → 승인 → 실행). 미커밋(이슈 #1 PR 대상): CLAUDE.md, 구성도 이미지, `.claude/settings.json`, `docs/interview-prep.md`.
- 진행: Step 2 실행 (2026-12-18). 라벨 12, 마일스톤 6, 이슈 #1~#8, 프로젝트 **#7** "Compliance Assistant"(private, salpim 연결, 8개 항목 Todo). 재실행 멱등 확인(재연결 오류 없음). **문제: 마일스톤 마감일이 하루 앞당겨 저장됨**(`T00:00:00Z`로 보냄 → 12-22 등) → **사용자 결정: 마일스톤 마감일을 쓰지 않는다**(6개 모두 `due_on=null`로 제거 완료). 일정은 이 문서의 "일정"이 기준. 이슈 #1 PR에서 `issues.yaml`의 `due_on`과 스크립트의 마감일 처리를 제거하고, `trouble-shooting.md`에 기록. 프로젝트 워크플로: GraphQL에 활성화·설정 mutation 없음(삭제만 있음) → UI에서 설정. Auto-add는 사용자가 UI에서 켬. In Progress 전환은 `start-issue`에서 `gh project item-edit`로 처리 예정.
- 진행: **Step 2 완료** (2026-12-18). 다음은 Step 3: 이슈 #1 `start-issue`.
- 진행: 이슈 #1 작업 (2026-12-18 ~ 12-21, 브랜치 `chore/1-repo-skeleton`, 보드 In Progress). 묶음 A(.env 보호·폴더 뼈대) · B(GitHub 템플릿) · C(스킬 3개) · D(architecture·tech-decisions·trouble-shooting) · E(data-sources·evaluation·security) · F-1(마감일 제거·README)·F-2(이 문서 정리) 작성·리뷰 완료.
- 진행: **이슈 #1 완료** (2026-12-21). 커밋 4개 → PR #9(`/open-pr` 스킬로 생성) → 사용자가 웹에서 merge commit(`44b2125`) → `/after-merge 1`로 정리, 이슈 CLOSED·보드 Done. 스킬 3개 실전 동작 확인(Context 자동 실행, 머지 전 중단 포함). 원격 브랜치 `origin/chore/1-repo-skeleton`은 남김(스킬은 원격을 지우지 않음). 면접 질문 3개 모범 답안을 `docs/interview-prep.md`에 추가. 이 두 파일 변경은 #2 브랜치의 첫 커밋에 포함. 후속: `/open-pr` 안전 검사가 자기 정규식과 security.md 설명을 오탐하므로 패턴을 좁힌다. 다음은 이슈 #2 uv 환경. 남은 확인: 이슈·PR 템플릿의 웹 화면, 스킬이 `/` 메뉴에 뜨는지(VS Code·CLI), security-guidance가 실제 레포 커밋에서 도는지.
- 진행: **이슈 #2 완료** (2026-12-21). PR #10 머지(`a86ac67`), `/after-merge 2`로 정리, 이슈 CLOSED·보드 Done. uv 0.13.15·Python 3.12.16·`.venv`, `dev`/`train` 그룹(MLX는 필요할 때만 `uv sync --group train`), `check_env.py`(GPU 권장 작업 메모리 13.32 GiB 측정), pyright 1.1.414(brew)로 pyright-lsp 동작 확인. 면접 Q6~Q8 모범 답안 추가. 다음은 이슈 #3 데이터 출처 확인(브랜치 `docs/3-data-sources`, 보드 In Progress).
- 진행: 이슈 #3 작업 (2026-12-21, 브랜치 `docs/3-data-sources`). `scripts/verify_sources.py`와 `ingest/redact.py`(OC 3겹 제거) 작성·리뷰 완료, 법제처 API 11회 호출로 "확인한 사실" 재검증(결정문 918→920, 법령ID 3개 일치, `eflaw`·연혁 API는 신청 항목 수정 후 열림), `docs/data-sources.md`·trouble-shooting 3건 리뷰 완료. 커밋·PR 전.
- 진행: **이슈 #3 완료** (2026-12-21). PR #11 머지(`aab8be5`), `/after-merge 3`으로 정리, 이슈 CLOSED·보드 Done. 면접 Q9~Q11 모범 답안 추가. 후속: `/open-pr` 안전 검사에 "실제 OC 값 비교"를 넣어 정규식 오탐 대체 검토. 다음은 이슈 #4 법령 수집(1주차 범위 결정 대기).
- 2026-12-21: **1주차 범위 A안 확정**(사용자 결정). #4~#6(수집·청킹·평가셋)은 1주차, #7~#8(Baseline 점수·오류 분석)은 2주차 초. 로컬 LLM 후보 조사(tech-decisions 001), 로드맵 `docs/roadmap.md` 추가. 이슈 #4 시작(브랜치 `feat/4-law-collector`).
- 진행: **이슈 #4 완료** (2026-12-23). PR #12 머지(`f680d18`), `/after-merge 4`로 정리, 이슈 CLOSED·보드 Done. 법령 3개 본문과 manifest를 `data/raw/laws`에 갖춤(014820·015032는 API 지연으로 #3 저장본 복사). 버전 목록(`eflaw` 목록)은 시간 초과·404로 받지 못해 기본 수집에서 제외. 남은 일: API가 회복되면 `--refresh`로 다시 받아 해시 비교. 면접 Q12~Q14 추가. 다음은 이슈 #5 조문 청킹(hand-written).
- 진행: **이슈 #5 완료** (2026-12-23). PR #13 머지(`58727f9`), `/after-merge 5`로 정리, 이슈 CLOSED·보드 Done. 조문 210개 → 청크 228개(`data/processed/chunks.jsonl`), 결정 003. `hand-written` 이슈지만 사용자 요청으로 Claude가 작성하고 사용자가 리뷰했다. 남은 확인: 개인정보 보호법 제39조의3의 소속 장(제5장으로 추론). 면접 Q15~Q17 추가. 다음은 이슈 #6 평가셋(hand-written).
- 2026-12-23 사용자 지시: 로컬 LLM 선정 전까지 Claude의 판단으로 진행한다(커밋·푸시·PR 포함, 병합은 사용자). 학습 데이터의 구성·검증을 정리하고, **로컬 LLM 선정을 시작할 때 멈추고 함께 이야기한다.**
- 진행: 이슈 #6 평가셋 24문항은 PR #14(병합 대기). `hand-written` 이슈지만 사용자 요청으로 Claude가 작성하고 사용자가 리뷰했다.
- 진행: 이슈 #7 (2026-12-23, 브랜치 `feat/7-baseline-rag`, #14 위에 쌓음). Baseline 검색 점수 Recall@5 0.725(bge-m3, 20문항), 결정 004.
- 진행: 이슈 #8 (2026-12-23, 브랜치 `docs/8-error-analysis`). 틀린 7문항 분석. 개선 순서는 리랭커 → 조문 참조 따라가기 → 평가셋 확대. BM25 혼합은 점수를 낮춰서 보류.

## 확인 필요 항목 (추측 금지)
- 로컬 LLM 후보의 한국어 성능·실제 메모리·mlx-lm/llama.cpp 지원 (후보와 라이선스는 2026-12-21 조사, `docs/tech-decisions.md` 001. 2주차 실측·선정)
- 임베딩·리랭커 서빙 방식, llama.cpp의 Docker 맥 GPU 사용 가능 여부 (6주차)
- 법제처 저작권 안내 원문(출처 표시 조건은 검색 요약으로만 확인), 숫자로 된 호출 한도
- 시행예정 개정(개인정보 보호법 제21910호, 2027-03-09 시행)을 추가할 시점 (#5에서는 현행만 청킹)
- 시행령 `별표`와 부칙을 청크에 넣을지 (#6 평가셋을 만들 때 결정)
- 결정문 본문의 기업명 표기 방식과 마스킹 방침
- 파이썬 SSL 검증 실패의 원인 (#3에서 재현 안 됨)