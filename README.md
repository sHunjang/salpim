# 개인정보·AI 컴플라이언스 어시스턴트

개인정보 보호법과 AI 기본법에 대한 질의응답과 문서 점검을 돕는 **로컬 모델 기반 정보 제공·점검 보조 도구**입니다. 개인 포트폴리오 프로젝트입니다.

> **법률 자문이 아닙니다.** 이 도구의 답변과 점검 결과는 참고용 정보이며, 특정 기업이 법을 위반했다고 판단하지 않습니다. 실제 판단은 전문가와 상의하세요.

레포 이름(`salpim`)과 로컬 폴더 이름(`privacy-ai-compliance-assistant`)이 다른 것은 의도한 것입니다.

## 화면

**질문하기**: 답과 근거 조문을 나란히 보여 줍니다. 노란 줄은 답이 근거로 든 항입니다. 로컬 모델이 실제로 쓴 답입니다.

![질문하기 화면](docs/images/web-answer.png)

**문서 점검**: 처리방침에 법이 정한 항목이 있는지 규칙으로 찾습니다. 문서는 지어낸 예시입니다.

![문서 점검 화면](docs/images/web-check.png)

**AI 진단**: 질문에 답하면 AI 기본법의 고지·표시 의무와 고영향 AI 해당 여부를 살펴봅니다.

![AI 진단 화면](docs/images/web-ai.png)

조문 출처: 국가법령정보센터(법제처 국가법령정보 공동활용)

## 현재 상태

2026-12-24 기준: 웹 화면에서 가입·로그인하고 질문하면 답과 조문 원문을 함께 볼 수 있습니다. 답변은 Apple Silicon 맥에서만 만들 수 있습니다(MLX).

- 처음 보는 평가 40문항: 답해야 할 32개 중 28개에 답하고, 범위 밖 8개 중 7개를 거절했습니다(#35). **답의 내용이 맞는지는 채점하지 않았습니다.**
- 검색: 조정용 49문항 Recall@5 0.816, 처음 보는 32문항 0.859. 리랭커는 처음 보는 문항에서 점수를 낮춰 뺐습니다(#31).
- 자세한 수치는 [evaluation.md](docs/evaluation.md)에 있습니다.

| 기능 | 상태 |
|---|---|
| 법령 RAG 질의응답 (조문 단위 검색, 시행일 표시, 범위 밖 질문 거절) | 완료 (#35), 웹 화면 (#41) |
| 결정례·판례 RAG (개인정보보호위원회 결정문, 대법원 판례) | 결정문 330건을 웹 화면에서 검색 (#25, #44). 판례는 예정 |
| 문서 점검 (개인정보 처리방침, AI 고지, 고영향 AI 자가진단) | 처리방침 점검 완료(#42, 처음 보는 글에서 있는 항목 37개 중 30개 찾음). AI 고지·고영향 AI 자가진단 완료(#43) |
| 질문에 맞는 기능 고르기 (도구 라우팅) | 완료 (#44). 법령 질문 100개를 모두 맞게 보냄. 처음 보는 여러 기능의 요청 80개는 52개를 바로, 27개는 제안으로 안내 |
| 로그인·권한 관리, 개인정보 마스킹, 프롬프트 인젝션 방어 | 완료 (#32~#35). 조문에 심은 지시는 시험 8개 중 2개를 막지 못함 |
| 평가셋과 품질 지표 (Recall@k, 인용 정확도, 거절 정확도 등) | Recall@k, 인용 정확도, 거절 정확도 측정. 나머지는 예정 |
| 로컬 모델 LoRA 파인튜닝과 전후 비교 | [학습 데이터](docs/training-data.md) 730문장(로컬 모델이 씀)으로 학습하고 시험 410문장으로 비교. [조항 분류 0.867 → 0.923](docs/evaluation.md#lora-전후-비교-50-2026-12-31), 라우터보다 낫지 않아 서비스에는 넣지 않음 |
| 온프레미스 Docker Compose 배포, 클라우드 데모 모드 | 예정 |

## 설계 원칙

- 서비스 실행 중에는 외부 LLM API를 호출하지 않습니다 (로컬 모델만 사용).
- 판정은 코드가 하고, LLM은 요약·설명·초안만 맡습니다.
- 수집한 원문 데이터는 레포에 올리지 않습니다.

## 데이터 출처

법령 데이터의 출처는 **법제처 국가법령정보센터**([law.go.kr](https://www.law.go.kr))이며, [국가법령정보 공동활용](https://open.law.go.kr) Open API로 받습니다. 이 프로젝트는 법제처와 관련이 없고 후원을 받지 않습니다. 법령의 정확한 내용과 현행 여부는 국가법령정보센터에서 확인하세요. 이용 조건은 [데이터 출처](docs/data-sources.md)에 정리했습니다.

## 문서

- [아키텍처](docs/architecture.md): 구성도(v0.1 초안)와, 구성도와 현재 결정의 차이
- [기술 결정](docs/tech-decisions.md): 무엇을 왜 골랐는지
- [데이터 출처](docs/data-sources.md): 공식 출처, 수집 원칙, 미확인 항목
- [평가](docs/evaluation.md): 지표와 전후 비교표
- [보안](docs/security.md): 비밀 정보 보호와 서비스 보안 계획
- [트러블슈팅](docs/trouble-shooting.md): 겪은 문제와 해결
- [면접 대비](docs/interview-prep.md): 단계별 질문과 모범 답안
- [로드맵](docs/roadmap.md): 전체 일정과 이슈 흐름
- [작업 계획](docs/plan/issues.yaml): 라벨·마일스톤·이슈의 단일 출처

## 작업 방식

- 이슈 1개 → 브랜치(`type/N-slug`) 1개 → PR 1개. 테스트와 코드 검토를 통과한 PR만 merge commit으로 병합합니다.
- Claude Code 스킬로 흐름을 맞춥니다: `/start-issue N` → 작업 → `/open-pr` → (병합) → `/after-merge N`.
- 공개 레포이므로 키, 인증값, 수집 원문, 회사 이름은 커밋하지 않습니다. 자세한 장치는 [보안](docs/security.md)에 있습니다.

## 개발 환경

필요한 것: [uv](https://docs.astral.sh/uv/). Python 3.12는 uv가 설치합니다. 학습용 MLX는 Apple Silicon 맥에서만 설치됩니다.

```bash
uv sync                                  # .venv 생성 + 기본 의존성 + dev 그룹(pytest, ruff)
uv run pytest -q                         # 테스트
uv run ruff check . && uv run ruff format --check .
uv run python scripts/check_env.py       # Python·메모리·MLX 장치 점검
uv sync --group train                    # 학습용 MLX가 필요할 때만 (그냥 uv sync는 이를 다시 지움)
```

타입 검사는 시스템에 설치한 pyright를 씁니다 (`brew install pyright`, 설정은 `pyproject.toml`의 `[tool.pyright]`).

### 서비스 실행 (Apple Silicon 맥)

PostgreSQL이 필요합니다. 법령 원문은 레포에 없으므로 `scripts/`의 수집·청킹 스크립트로 먼저 만들어야 합니다. 결정례 검색까지 쓰려면 `scripts/build_decision_vectors.py`도 한 번 돌립니다.

1. `.env.example`을 `.env`로 복사하고 `DATABASE_URL`과 `LOAD_MODELS=true`를 넣습니다. `http`로 시험할 때만 `COOKIE_SECURE=false`로 둡니다.
2. 서버를 켭니다. 켠 직후에는 모델을 불러오느라 질문을 받지 못합니다.

```bash
uv sync --group train
uv run --group train --env-file .env uvicorn --factory compliance_assistant.api.app:create_app
```

3. 브라우저에서 `http://localhost:8000`을 엽니다. 관리자는 `uv run --env-file .env python -m compliance_assistant.cli create-superuser`로 한 번만 만듭니다.
