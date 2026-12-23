# 작업 로드맵

> 기준일: 2026-12-21. 이슈 #1~#3 완료, 다음은 #4.
> 1주차 범위: **A안 확정** (2026-12-21 사용자 결정). #4~#6을 1주차, #7~#8을 2주차 초로 옮겼다.
> 일정의 기준은 CLAUDE.md "일정"이다. 아래 날짜 중 완료되지 않은 것은 **계획**이다.
> 그림은 GitHub에서 Mermaid로 그려진다. VS Code에서 보려면 Mermaid를 지원하는 미리보기 확장이 필요하다.

## 1. 전체 일정 (6주)

```mermaid
gantt
    title 개인정보·AI 컴플라이언스 어시스턴트 일정
    dateFormat YYYY-MM-DD
    axisFormat %m/%d
    todayMarker on

    section 1주차 환경·법령 RAG
    이슈1 레포 뼈대와 운영 규칙        :done,   i1, 2026-12-18, 4d
    이슈2 uv 환경                     :done,   i2, 2026-12-21, 1d
    이슈3 데이터 출처 확인             :done,   i3, 2026-12-21, 1d
    이슈4 법령 수집                   :active, i4, 2026-12-22, 1d
    이슈5 조문 청킹 (직접 작성)        :crit,   i5, after i4, 2d
    이슈6 평가셋 20문항 (직접 작성)    :crit,   i6, after i4, 2d

    section 2주차 검색 개선·결정례·인용
    이슈7 Baseline RAG와 점수 (이월)   :i7, 2026-12-24, 2d
    이슈8 오류 분석 리포트 (이월)       :i8, after i7, 1d
    로컬 LLM 후보 실측·선정             :llm, after i8, 2d
    검색 개선·결정례 파이프라인·인용 검증기 :w2, after i8, 4d

    section 3주차 인증·보안
    인증·RBAC·슈퍼유저·관리자·마스킹·인젝션 방어 :w3, 2026-12-31, 7d

    section 4주차 문서 점검·라우팅
    처리방침·AI 고지·고영향 AI 점검·표본 통계·라우팅·UI :w4, 2027-01-07, 7d

    section 5주차 LoRA
    학습 데이터 합성·LoRA·전후 비교 :w5, 2027-01-14, 7d

    section 6주차 배포·문서화
    GGUF·Docker·클라우드 데모·CI·README·보고서·영상 :w6, 2027-01-21, 8d
```

## 2. 1주차 이슈 흐름과 산출물

```mermaid
flowchart LR
    I1["이슈1 레포 뼈대<br/>규칙·스킬·템플릿"]:::done
    I2["이슈2 uv 환경<br/>check_env.py"]:::done
    I3["이슈3 데이터 출처<br/>redact.py·data-sources"]:::done
    I4["이슈4 법령 수집<br/>원문 + manifest"]:::next
    I5["이슈5 조문 청킹<br/>직접 작성"]:::hand
    I6["이슈6 평가셋 20문항<br/>직접 작성"]:::hand
    I7["이슈7 Baseline RAG<br/>첫 점수"]:::todo
    I8["이슈8 오류 분석"]:::todo

    I1 --> I2 --> I3 --> I4 --> I5 --> I7
    I4 --> I6 --> I7
    I7 --> I8

    classDef done fill:#d3f0d3,stroke:#2e7d32,color:#1b3d1b
    classDef next fill:#fff3c4,stroke:#b58900,color:#4d3b00
    classDef hand fill:#ffe0e0,stroke:#c62828,color:#4d1010
    classDef todo fill:#eeeeee,stroke:#757575,color:#333333
```

| 색 | 의미 |
|---|---|
| 초록 | 완료 |
| 노랑 | 다음 작업 |
| 빨강 | `hand-written`: 시그니처·힌트·테스트를 받고 사용자가 직접 작성 |
| 회색 | 예정 |

## 3. 이슈별 상태와 산출물

| 이슈 | 내용 | 작성 방식 | 상태 | 산출물 |
|---|---|---|---|---|
| #1 | 레포 뼈대와 운영 규칙 | 전체 코드 | 완료 (PR #9) | 폴더 구조, `.env` 보호, 스킬 3개, 템플릿, docs 골격 |
| #2 | uv 환경 | 전체 코드 | 완료 (PR #10) | `pyproject.toml`, `uv.lock`, `check_env.py` (GPU 권장 메모리 13.32 GiB) |
| #3 | 데이터 출처 확인 | 전체 코드 + 문서 | 완료 (PR #11) | `redact.py`, `verify_sources.py`, `data-sources.md` |
| #4 | 법령 수집 | 전체 코드 | **다음** | 법령 3개 원문(`data/raw`, git 제외), 수집 manifest |
| #5 | 조문 단위 청킹 | **직접 작성** | 예정 | 조문 청크(장·절, 항·호·목, 시행일 메타데이터) |
| #6 | 평가셋 20문항 이상 | **직접 작성** | 예정 | 평가셋 JSON |
| #7 | Baseline RAG와 점수 | 전체 코드 | 예정 (2주차 초로 이월) | 첫 검색·답변, Recall@k 등 첫 점수 |
| #8 | 오류 분석 리포트 | 문서 | 예정 (2주차 초로 이월) | 틀린 문항 분석, 2주차 개선 방향 |

## 4. 데이터가 흘러가는 길 (1주차 끝 기준, 계획)

```mermaid
flowchart LR
    API["법제처 Open API"] -->|"이슈4 수집<br/>OC 제거"| RAW[("data/raw<br/>법령 원문")]
    RAW -->|"이슈5 청킹"| CH[("조문 청크<br/>+ 시행일 메타데이터")]
    CH -->|"이슈7 임베딩"| VDB[("벡터 DB")]
    Q["질문"] --> RET["검색"]
    VDB --> RET --> ANS["답변 + 인용<br/>(○○ 기준)"]
    EVAL[("이슈6 평가셋")] -->|"이슈7 채점"| SCORE["Recall@k 등"]
    RET --> SCORE
```

## 5. 남은 결정과 후속 과제

| 구분 | 내용 | 언제 |
|---|---|---|
| 결정 | 시행예정 개정(개인정보 보호법 제21910호, 2027-03-09 시행)을 수집 범위에 넣을지 | #5 |
| 결정 | 임베딩 모델과 벡터 DB 확정 (라이선스·Python 3.12 호환 확인) | #7 |
| 결정 | 로컬 LLM 선정: 후보 3개 + 비교용 1개를 평가셋 점수·메모리로 실측 (후보는 tech-decisions 001) | 2주차 |
| 결정 | 웹 UI와 백엔드 포트 구조, 임베딩·리랭커 서빙 방식 (구성도 차이 4·5번) | 4·6주차 |
| 후속 | `/open-pr` 안전 검사를 "실제 OC 값 비교"로 개선 (정규식 오탐 3회) | 다음 기회 |
| 후속 | 남은 원격 브랜치 정리 또는 자동 삭제 설정 (사용자) | 아무 때나 |
| 확인 | 숫자 호출 한도, 저작권 안내 원문, 결정문 기업명 표기 방식 | 2·3주차 |
