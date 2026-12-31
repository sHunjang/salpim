---
paths:
  - "src/compliance_assistant/security/**"
  - "src/compliance_assistant/db/**"
  - "src/compliance_assistant/api/**"
  - "src/compliance_assistant/cli.py"
  - "tests/security/**"
  - "docs/security.md"
---

# 로그인·권한·마스킹·API

- 가입은 항상 `user`다. 요청에 `role`을 받지 않는다.
- 남의 기록은 403이 아니라 404로 답한다. 있는지도 알려 주지 않기 위해서다.
- 질문은 개인정보를 가린 뒤에만 검색·LLM에 넘기고, 기록에도 가린 질문만 저장한다.
- 감사 로그에는 이메일과 비밀번호를 적지 않는다.
- 슈퍼유저 비밀번호는 `.env`로 받지 않고 CLI로 입력받는다(결정 014).
- 방어 코드를 고치면, 그 코드를 지웠을 때 테스트가 실패하는지도 확인한다.
- 알려진 한계는 `docs/security.md`에 있다.
