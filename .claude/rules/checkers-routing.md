---
paths:
  - "src/compliance_assistant/checkers/**"
  - "src/compliance_assistant/routing/**"
  - "config/checklists/**"
  - "scripts/eval_policy.py"
  - "scripts/eval_routing.py"
---

# 문서 점검·도구 라우팅

- 판정은 코드가 한다. "모름" 때문에 결론이 달라질 수 있으면 "직접 확인"으로 안내한다.
- 점검 질문과 규칙에는 근거 조문을 적는다. 조문이 실제로 있는지는 테스트가 확인한다.
- 처리방침 점검은 실제 처리방침으로 재지 않았다. 시험 묶음을 만들기 전에 이용 조건부터 확인한다.
- 라우터는 규칙 → 임베딩 순서로 고르고, 애매하면 법령 검색으로 보내며 다른 기능을 제안한다(결정 020). 법령 질문을 놓치지 않는 것이 먼저다.
