# 진행 기록

CLAUDE.md에서 옮긴 지난 기록이다. 세션마다 읽지 않아도 되고, 예전 결정의 경위를 찾을 때만 본다.
지금 상태와 다음 할 일은 CLAUDE.md "현재 상태"에 있다. 이슈가 끝나면 아래 "지난 상태 기록" 끝에 한 줄을 더한다.
옛 기록에는 지금과 다른 규칙("병합은 사용자" 등)이 그때 모습대로 남아 있다. 지금 규칙은 CLAUDE.md를 따른다.

## 지난 상태 기록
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
- 진행: 이슈 #6 평가셋 24문항 완료(PR #14). #7(PR #15), #8(PR #16), #17(PR #18)도 2026-12-23에 모두 병합. `hand-written` 이슈지만 사용자 요청으로 Claude가 작성하고 사용자가 리뷰했다.
- 진행: 이슈 #7 (2026-12-23, 브랜치 `feat/7-baseline-rag`, #14 위에 쌓음). Baseline 검색 점수 Recall@5 0.725(bge-m3, 20문항), 결정 004.
- 진행: 이슈 #8 (2026-12-23, 브랜치 `docs/8-error-analysis`). 틀린 7문항 분석. 개선 순서는 리랭커 → 조문 참조 따라가기 → 평가셋 확대. BM25 혼합은 점수를 낮춰서 보류.
- 진행: 이슈 #17 학습 데이터 (2026-12-23, 브랜치 `feat/17-training-data`). 조항 분류 260 + 도구 선택 150문장, 검사·분할 코드, 기준 점수(매크로 F1 0.839 / 0.846), `docs/training-data.md`와 발표 자료. 라벨은 사용자 요청으로 Claude가 다시 확인해 2문장을 바꿨다(**사람 검수는 없음**). 다음은 로컬 LLM 선정이며, 시작하기 전에 사용자와 이야기한다.
- 진행: **이슈 #19 완료** (2026-12-24, PR #20 병합 `5598ea4`). 로컬 LLM 선정. **기본 모델은 `google/gemma-4-E4B-it` 4bit**(사용자 결정, 결정 006). 후보 3개와 한국어 특화 모델 2개를 비교했다. gemma도 정답 조문을 받고 20개 중 4개의 내용을 틀렸다(Claude 채점, 사람 검수 없음). LoRA 학습 때는 그래디언트 체크포인트를 켠다(10.79 → 6.26 GiB).
- 2026-12-24 사용자 지시: "알아서 프로젝트를 진행해봐". Claude의 판단으로 이슈를 진행하고 커밋·푸시·PR까지 한다(`hand-written` 이슈 포함, PR에 밝힌다). 병합은 사용자. 대량 API 호출과 마스킹 방침은 사용자에게 묻는다.
- 2주차 이슈 #21~#25 생성 (2026-12-24). 순서: 인용 검증기 → 평가셋 확대 → 리랭커 → 조문 참조 따라가기 → 결정례.
- 진행: 이슈 #21 인용 검증기 (2026-12-24, 브랜치 `feat/21-citation-checker`). `rag/citations.py`, 결정 007. 인용 오류 16개 중 11개를 찾음, 잘못 지적 0. gemma의 내용 오류 4개는 잡지 못함.
- 진행: **이슈 #21 완료** (2026-12-24, PR #26 병합 `93dd13a`).
- 진행: 이슈 #22 평가셋 확대 (2026-12-24, 브랜치 `feat/22-expand-evalset`). 조정용 60 + 최종용 40문항(`law_qa_final.jsonl`, 마지막 비교 때만 채점), 결정 008. 새 76문항은 Claude가 썼고 **사람 검수는 없음**. 검색 Baseline은 조정용 49문항에서 Recall@5 0.816(기존 20문항은 그대로 0.725, 새 문항이 더 쉬움).
- 진행: **이슈 #22 완료** (2026-12-24, PR #27 병합 `6fbd50b`).
- 진행: 이슈 #23 리랭커 (2026-12-24, 브랜치 `feat/23-reranker`). `Qwen/Qwen3-Reranker-0.6B`, 후보 20개(결정 009). 조정용 Recall@5 0.816 → 0.929, 질문당 4.5초 추가. 정답이 2개인 문항 7개에서 하나씩 놓친다.
- 진행: **이슈 #23 완료** (2026-12-24, PR #28 병합 `e96fbbc`).
- 진행: 이슈 #24 조문 참조 따라가기 (2026-12-24, 브랜치 `feat/24-article-references`). 1등 조문과 이어진 조문 1개 추가(결정 010). 조정용 0.929 → 0.959(조문 6개 기준), 3문항 개선.
- 진행: **이슈 #24 완료** (2026-12-24, PR #29 병합 `396a8d6`).
- 진행: 이슈 #25 결정례 (2026-12-24, 브랜치 `feat/25-decisions`). 표본 20건 수집, 이름 가리기(`ingest/decision_mask.py`)와 "의심되면 제외" 판정 작성. 사용자 허락 후 920건 수집(1건 실패), 330건 색인(결정 011). 결정례 질문 20개 Recall@5 0.90 → 리랭커 0.95. 이름 목록 `data/raw/decisions/extra_names.txt`는 이 맥북에만 있다. 사람 검수 없음.
- 2026-12-24 사용자 지시: 프로젝트 전체를 Claude가 끝까지 자동으로 진행한다. 코드 리뷰와 면접 준비는 **프로젝트가 끝난 뒤 함께** 하므로, 이슈마다 "리뷰 완료"를 기다리거나 면접 질문을 내지 않는다. 병합은 사용자. 병합 전이면 앞 브랜치 위에 쌓는다.
- 진행: 이슈 #25 PR #30. 최종용 채점(이슈 #31): 리랭커가 처음 보는 32문항에서 Recall@5를 0.859 → 0.781로 낮춤. **법령 검색 기본은 벡터 검색만**(결정 012). 최종용 문항을 보고 검색기를 고치지 않는다.
- 3주차 이슈 #32~#35 생성.
- 진행: 이슈 #31 PR #36(#30 위에 쌓음). 이슈 #32 로그인 (브랜치 `feat/32-auth`, #36 위에 쌓음, 결정 013).
- 진행: 이슈 #32 PR #37. 이슈 #33 권한·관리자 (브랜치 `feat/33-admin`, #37 위에 쌓음, 결정 014). `hand-written`이지만 자동 진행 지시에 따라 Claude가 작성.
- 2026-12-24 사용자 지시: 앞으로 테스트와 코드 검토를 통과한 PR은 Claude가 병합한다. 위의 "병합은 사용자"를 대신한다.
- 진행: **이슈 #25·#31·#32·#33 완료** (2026-12-24, PR #30 `ee20f4a`, #36 `a53859e`, #37 `a63038a`, #38 `e7b6ef6` 병합).
- 진행: **이슈 #34 완료** (2026-12-24, PR #39 병합 `b8ef9e6`). 개인정보 마스킹, 결정 015.
- 진행: **이슈 #35 완료** (2026-12-24, PR #40 병합 `fc637af`). 질의응답 API, 결정 016. 최종용: 답해야 할 32개 중 28개에 답함, 범위 밖 8개 중 7개 거절. 내용 채점은 안 함. 조문에 심은 지시는 8개 중 2개를 따름.
- 4주차 이슈 #41~#44 생성 (2026-12-24). "형광펜 법전" 시안을 사용자가 승인했다.
- 진행: **이슈 #41 완료** (2026-12-24, PR #45 병합 `0932496`). 웹 화면(로그인, 질문하기, 내 기록, 관리자), 결정 017.
- 진행: **이슈 #42 완료** (2026-12-24, PR #46 병합 `c51eb68`). 처리방침 점검과 화면, 결정 018. 처음 보는 글 8개에서 있는 항목 37개 중 30개 찾음. 실제 처리방침으로는 재지 않음.
- 진행: **이슈 #43 완료** (2026-12-24, PR #47 병합 `49df4a8`). AI 고지·고영향 AI 자가진단, 결정 019. README에 화면 사진 3장 추가.
- 진행: 이슈 #44 도구 라우팅 (2026-12-24, 브랜치 `feat/44-tool-routing`, 결정 020). 규칙 → 임베딩 → 애매하면 법령 검색 + 제안. 결정례 검색을 화면에 연결(LLM 요약 없음). 결정문을 다시 만들면 `scripts/build_decision_vectors.py`도 다시 돌린다.
- **다음 시작 지점**: 5주차 LoRA. 먼저 Claude가 쓴 문장을 학습에 써도 되는지 이용 조건을 확인한다. 업로드 문서를 LLM에 넣기 전에 인젝션 문제를 다시 다룬다. 실제 처리방침 시험 묶음은 이용 조건부터 확인.
- 진행: **이슈 #44 완료** (2026-12-24, PR #48 병합 `eab66bc`).
- 2026-12-24: Claude가 쓴 문장을 학습에 써도 되는지 확인. 공식 문서끼리 안내가 어긋나, 학습 문장은 로컬 LLM이 새로 쓰고 Claude의 문장은 채점에만 쓰기로 했다(사용자 결정).
- 2026-12-31: 5주차 이슈 #49·#50 생성, #49 시작. 이슈 #51로 CLAUDE.md를 나눔.
- 진행: 이슈 #49 학습 데이터 교체 (2026-12-31, 브랜치 `feat/49-local-training-data`, 결정 021). 로컬 LLM이 쓴 1,208문장에서 730문장을 골랐고, Claude의 410문장은 시험용으로 옮겼다. 라우터가 바로 맞힌 수는 그대로, 엉뚱한 제안은 법령 질문 100개 중 9 → 19개로 늘었다.
- 진행: **이슈 #49 완료** (2026-12-31, PR #53 병합 `1f54271`).
- 진행: 이슈 #50 LoRA와 전후 비교 (2026-12-31, 브랜치 `feat/50-lora-compare`, 결정 022). 시험 매크로 F1 조항 분류 0.867 → 0.923, 도구 선택 0.889 → 0.905(우연일 수 있는 차이). 결정례 질문은 20개 중 11 → 3개로 나빠져 라우터를 바꾸지 않았다. 어댑터 파일은 이 맥북의 `training/lora/adapters/`에만 있다(gitignore). 다시 만들려면 약 50분이 걸린다.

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
- Step 3 이슈 #1부터 `start-issue` → 작업 → `open-pr` → (검사를 통과하면 Claude가 병합) → `after-merge` 흐름. 각 이슈가 끝나면 "단계(이슈)가 끝날 때마다" 절차를 지킨다.
- 한 단계가 끝나면 멈추고 사용자의 확인을 기다린다. 사용자가 "계속"이라고 할 때까지 다음 단계로 넘어가지 않는다.

## 자동화 구성 (이슈 #1에서 만든다)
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
