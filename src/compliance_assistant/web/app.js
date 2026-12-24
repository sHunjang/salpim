// 화면 전체. 빌드 도구 없이 브라우저가 바로 읽는다.
//
// 안전 규칙: 서버에서 온 글은 모두 "글자"로만 넣는다(textContent). HTML로 넣지 않으므로
// 답이나 질문에 <script>가 섞여 있어도 화면에 글자로 보일 뿐이다.

const $ = (id) => document.getElementById(id);
let me = null; // 로그인한 사용자. 화면 표시에만 쓰고, 권한은 서버가 매번 확인한다
let turn = 0; // 몇 번째 화면인지. 서버를 기다리는 동안 화면이 바뀌었으면 늦게 온 자료를 버린다

/** 태그를 만든다. 예: el("p", { class: "soft" }, "글", 다른태그) */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter((c) => c != null));
  return node;
}

class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function api(method, path, body) {
  let response;
  try {
    response = await fetch(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "서버에 연결할 수 없습니다. 서버가 켜져 있는지 확인하세요.");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (response.ok) return data;
  if (response.status === 401 && me) {
    me = null;
    showLogin("로그인이 끝났습니다. 다시 로그인하세요.");
  }
  const detail = typeof data?.detail === "string" ? data.detail : "입력한 내용을 확인하세요.";
  throw new ApiError(response.status, detail);
}

const say = (text) => ($("status").textContent = text); // 화면을 읽어 주는 프로그램에 알린다
const errorLine = () => el("p", { class: "error", role: "alert" });
function showError(line, error) {
  line.replaceChildren(el("span", { class: "warn" }, error.message));
}

function show(title, ...nodes) {
  document.title = `${title} | 법령 도우미`;
  $("main").replaceChildren(...nodes);
  scrollTo(0, 0);
  const heading = $("main").querySelector("h1");
  heading?.setAttribute("tabindex", "-1");
  heading?.focus(); // 키보드 사용자가 새 화면의 처음부터 읽게 한다
}

const dateText = (iso) =>
  new Date(iso).toLocaleString("ko-KR", { month: "long", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
const lawDate = (iso) => {
  const [y, m, d] = iso.split("-").map(Number);
  return `${y}년 ${m}월 ${d}일`;
};

// ── 로그인, 가입, 비밀번호 ───────────────────────────────

function field(id, label, type, autocomplete, hint) {
  const input = el("input", { id, type, autocomplete, required: true, "aria-describedby": hint ? `${id}-hint` : null });
  if (autocomplete === "new-password") input.minLength = 12;
  return [el("label", { for: id }, label), input, hint ? el("p", { id: `${id}-hint`, class: "soft" }, hint) : null];
}

/** 입력 칸과 버튼 하나로 된 화면. 보내는 동안 버튼을 잠가 두 번 보내지 않게 한다 */
function formView(title, intro, fields, button, submit, ...extra) {
  const error = errorLine();
  const go = el("button", { class: "main-button" }, button);
  const form = el(
    "form",
    {
      onsubmit: async (event) => {
        event.preventDefault();
        go.disabled = true;
        error.replaceChildren();
        try {
          await submit((id) => $(id).value);
        } catch (e) {
          showError(error, e);
        } finally {
          go.disabled = false;
        }
      },
    },
    fields.flat(),
    error,
    el("div", { class: "actions" }, go, extra),
  );
  $("top").replaceChildren();
  show(title, el("div", { class: "narrow" }, el("span", { class: "brand" }, "법령 도우미"), el("h1", {}, title), el("p", { class: "soft" }, intro), form));
}

const login = async (email, password) => {
  me = await api("POST", "/auth/login", { email, password });
  start();
};

function showLogin(intro = "개인정보 보호법과 AI 기본법을 조문 원문과 함께 찾아봅니다.") {
  turn++; // 로그아웃한 뒤에 늦은 답이 나타나지 않게 한다
  formView(
    "로그인",
    intro,
    [field("email", "이메일", "email", "username"), field("password", "비밀번호", "password", "current-password")],
    "로그인",
    (v) => login(v("email"), v("password")),
    el("button", { type: "button", class: "text-button", onclick: showSignup }, "가입하기"),
  );
}

function showSignup() {
  formView(
    "가입",
    "이메일과 비밀번호만 있으면 됩니다.",
    [field("email", "이메일", "email", "username"), field("password", "비밀번호", "password", "new-password", "12자 이상")],
    "가입하기",
    async (v) => {
      await api("POST", "/auth/signup", { email: v("email"), password: v("password") });
      await login(v("email"), v("password"));
    },
    el("button", { type: "button", class: "text-button", onclick: () => showLogin() }, "로그인으로 돌아가기"),
  );
}

function showPassword() {
  const first = me.must_change_password;
  formView(
    "비밀번호 바꾸기",
    first ? "처음 받은 비밀번호를 바꿔야 쓸 수 있습니다." : "바꾸면 모든 기기에서 로그아웃됩니다.",
    [field("current", "지금 비밀번호", "password", "current-password"), field("next", "새 비밀번호", "password", "new-password", "12자 이상")],
    "비밀번호 바꾸기",
    async (v) => {
      const next = v("next");
      await api("POST", "/auth/password", { current_password: v("current"), new_password: next });
      await login(me.email, next);
    },
    first ? null : el("a", { class: "text-button", href: "#/ask" }, "취소"),
  );
}

async function logout() {
  try {
    await api("POST", "/auth/logout");
  } catch (error) {
    // 서버의 로그인이 살아 있는데 나간 것처럼 보이면 안 된다. 401이면 api()가 이미 로그인 화면을 띄웠다
    if (me) alert(`로그아웃하지 못했습니다. ${error.message}`);
    return;
  }
  me = null;
  showLogin();
}

// ── 조문과 답 ────────────────────────────────────────────

/** 조문 한 줄. 예외는 분홍, 인용한 나머지 글은 노랑으로 칠한다 */
function lawLine(line) {
  const pen = (text, kind) => (text ? el("span", { class: kind }, text) : null);
  const base = line.cited ? "pen" : "";
  const parts = [];
  let last = 0;
  for (const [start, end] of line.exceptions) {
    parts.push(pen(line.text.slice(last, start), base), pen(line.text.slice(start, end), "warn"));
    last = end;
  }
  parts.push(pen(line.text.slice(last), base));
  const isClause = /^[①-⑳]/.test(line.text);
  if (!isClause) return el("p", { class: /^(\d|[가-하]\.)/.test(line.text) ? "item" : "" }, parts);
  const [first, ...rest] = parts.filter(Boolean);
  const number = el("span", { class: "no" }, pen(first.textContent[0], base));
  first.textContent = first.textContent.slice(1).trimStart();
  return el("p", { class: "clause" }, number, first, rest);
}

/** 형광펜 표시가 생기기 전에 저장한 기록은 줄 정보가 없어 글만 보여 준다 */
const plainLines = (text) => text.split("\n").map((line) => ({ text: line, cited: false, exceptions: [] }));

function lawPage(source) {
  const later = source.partial_effective_dates.map(([where, date]) => `${where}은 ${lawDate(date)}부터 시행`);
  return el(
    "article",
    { class: "law" },
    el("h3", {}, `${source.article} ${source.title}`),
    el("p", { class: "soft" }, [`${source.law_name}, ${lawDate(source.effective_date)} 시행`, ...later].join(". ")),
    (source.lines ?? plainLines(source.text)).map(lawLine),
  );
}

const foldedLaw = (source) =>
  el("details", {}, el("summary", {}, `${source.article} ${source.title}`), lawPage(source));

/** 인용한 줄에 있는 예외를 답 옆에 다시 알린다 */
function thingsToCheck(result) {
  const rows = [];
  for (const s of result.sources.filter((s) => s.cited)) {
    const seen = new Set();
    for (const line of s.lines.filter((l) => l.cited && l.exceptions.length)) {
      const where = s.article + (line.paragraph ? ` 제${line.paragraph}항` : "");
      if (seen.has(where)) continue;
      seen.add(where);
      rows.push([where, "예외가 있습니다. 분홍 줄을 읽어 보세요."]);
    }
  }
  for (const problem of result.problems) rows.push(["답의 오류", `자동 검사에서 발견: ${problem}`]);
  if (!rows.length) return null;
  return [
    el("h2", {}, "원문에서 확인할 곳"),
    el("ul", { class: "rows" }, rows.map(([where, what]) => el("li", {}, el("b", {}, el("span", { class: "warn" }, where)), el("span", {}, what)))),
  ];
}

const maskedText = (counts) => {
  const names = { rrn: "주민등록번호", phone: "전화번호", email: "이메일", card: "카드번호", account: "계좌번호", license: "운전면허번호", passport: "여권번호" };
  const list = Object.entries(counts).map(([kind, n]) => `${names[kind] ?? kind} ${n}개`);
  return list.length ? `${list.join(", ")}를 가리고 처리했습니다.` : null;
};

const EXAMPLES = ["가게에 CCTV를 달 때 무엇을 지켜야 하나요?", "AI가 만든 사진이라고 표시해야 하나요?"];
const examples = () => [
  el("h2", {}, "이렇게 물어보세요"),
  EXAMPLES.map((q) => el("p", {}, el("button", { class: "text-button", onclick: () => ask(q) }, q))),
];

const TITLES = { refused: "이 질문에는 답할 수 없습니다", withheld: "답을 보여 드리지 않습니다" };

/** 답 화면. 방금 받은 답과 저장된 기록에 똑같이 쓴다 */
function resultView(result, below) {
  const cited = result.sources.filter((s) => s.cited);
  const rest = result.sources.filter((s) => !s.cited);
  const masked = maskedText(result.masked);
  const title = TITLES[result.status];
  const left = el(
    "section",
    { class: "left" },
    el("h1", {}, result.question),
    masked && el("p", { class: "soft" }, masked),
    title && el("h2", {}, el("span", { class: "warn" }, title)),
    el("p", { class: "answer" }, result.answer),
    result.status === "answered" ? thingsToCheck(result) : null,
    result.status === "refused" ? examples() : null,
    el("p", { class: "soft notice" }, result.notice),
    below,
  );
  if (!result.sources.length) return left;
  const key = cited.length
    ? el("div", { class: "key" }, el("span", {}, el("span", { class: "pen" }, "노란 줄"), " 답이 근거로 든 곳"), el("span", {}, el("span", { class: "warn" }, "분홍 줄"), " 예외"))
    : null;
  return el(
    "div",
    { class: "split" },
    left,
    el("section", { class: "right", "aria-label": "조문 원문" }, key, cited.map(lawPage), rest.length ? el("p", { class: "soft" }, cited.length ? "함께 찾은 조문" : "찾은 조문") : null, rest.map(foldedLaw)),
  );
}

// ── 질문하기 ─────────────────────────────────────────────

function askForm(label, value = "") {
  const input = el("textarea", { id: "question", rows: 2, maxlength: 500, required: true, "aria-describedby": "privacy" });
  input.value = value;
  input.addEventListener("keydown", (e) => {
    // 한글을 조합하는 중의 Enter는 글자를 끝내는 것이라 보내지 않는다
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      input.form.requestSubmit();
    }
  });
  const submit = (e) => {
    e.preventDefault();
    if (input.value.trim().length >= 2) ask(input.value.trim());
  };
  return el(
    "form",
    { onsubmit: submit },
    el("label", { for: "question" }, label),
    el("div", { class: "ask" }, input, el("button", { class: "main-button" }, "질문하기")),
    el("p", { id: "privacy", class: "soft notice" }, "전화번호나 주민등록번호 같은 번호는 자동으로 가립니다. 이름과 주소는 가려지지 않으니 적지 마세요."),
  );
}

function showAsk(value = "", error) {
  const line = errorLine();
  if (error) showError(line, error);
  show("질문하기", el("div", { class: "page" }, el("h1", {}, "개인정보와 AI, 법에는 뭐라고 되어 있을까요"), askForm("질문", value), line, examples()));
  if (value) $("question").focus();
}

// 질문과 맞는 기능. 서버가 고르고, 사용자가 바꿀 수 있다
const TOOLS = {
  policy_check: { title: "문서 점검에서 할 수 있어요", text: "처리방침 내용을 붙여 넣으면 빠진 항목을 찾아봅니다.", href: "#/check", go: "문서 점검 열기", name: "처리방침 점검" },
  ai_notice_check: { title: "AI 진단에서 할 수 있어요", text: "질문에 답하면 AI를 쓴다는 고지와 생성물 표시 의무를 살펴봅니다. 문구 자체를 평가하지는 않습니다.", href: "#/ai", go: "AI 진단 열기", name: "AI 고지 진단" },
  high_impact_check: { title: "AI 진단에서 할 수 있어요", text: "질문에 답하면 고영향 AI에 해당할 수 있는지 살펴봅니다.", href: "#/ai", go: "AI 진단 열기", name: "고영향 AI 진단" },
};

const askWith = (question, tool, text) => el("button", { type: "button", class: "text-button", onclick: () => ask(question, tool) }, text);

/** 질문 대신 다른 화면이 맞을 때. 잘못 골랐으면 법령에서 찾을 수 있게 한다 */
function guideView(tool, question) {
  const t = TOOLS[tool];
  return el(
    "div",
    { class: "page" },
    el("h1", {}, t.title),
    el("p", {}, question),
    el("p", { class: "soft notice" }, t.text),
    el("div", { class: "actions" }, el("a", { class: "main-button", href: t.href }, t.go), askWith(question, "law_search", "법령에서 답 찾기")),
  );
}

const decisionTitle = (d) => `${d.decided_on ? `${lawDate(d.decided_on)} 결정` : "날짜 없는 결정"}, ${d.kind} 부분`;

/** 찾은 결정문. 첫 건만 펼쳐 둔다 */
function decisionView(result, below) {
  const masked = maskedText(result.masked);
  const found = result.decisions.map((d, i) =>
    el("details", { open: i === 0 }, el("summary", {}, decisionTitle(d)), el("article", { class: "law" }, d.text.split("\n").map((line) => el("p", {}, line)))),
  );
  const none = result.available ? "비슷한 결정문을 찾지 못했습니다." : "이 서버에는 결정문이 없어 찾아볼 수 없습니다.";
  return el(
    "div",
    { class: "page" },
    el("h1", {}, result.question),
    masked && el("p", { class: "soft" }, masked),
    el("h2", {}, found.length ? `비슷한 결정 ${found.length}건` : none),
    found,
    found.length ? el("p", { class: "soft notice" }, result.notice) : null,
    below,
  );
}

/** 법령에서 찾은 답 아래에 두는 다른 길 */
function otherWay(question, suggest) {
  if (TOOLS[suggest]) return el("p", { class: "notice" }, "찾던 것이 아닌가요? ", el("a", { class: "text-button", href: TOOLS[suggest].href }, `${TOOLS[suggest].name} 열기`));
  return el("p", { class: "notice" }, askWith(question, "decision_search", "비슷한 결정 사례 찾기"));
}

function replyView(reply, question) {
  const again = askForm("이어서 질문하기");
  if (!reply.result) return guideView(reply.tool, question);
  if (reply.tool === "decision_search") return decisionView(reply.result, [el("p", { class: "notice" }, askWith(question, "law_search", "법령에서 답 찾기")), again]);
  return resultView(reply.result, [otherWay(question, reply.suggest), again]);
}

async function ask(question, tool) {
  const mine = ++turn;
  const seconds = el("span", {}, "0초");
  show(
    "찾는 중",
    el("div", { class: "page" }, el("h1", {}, "찾는 중"), el("p", {}, question), el("p", { class: "soft notice" }, "조문을 읽고 답을 쓰면 5초에서 20초쯤 걸립니다. 앞에 다른 질문이 있으면 더 걸립니다. ", seconds, " 지났습니다.")),
  );
  const started = Date.now();
  const timer = setInterval(() => (seconds.textContent = `${Math.round((Date.now() - started) / 1000)}초`), 1000);
  try {
    const reply = await api("POST", "/qa", { question, tool });
    if (mine !== turn) return;
    show(reply.result?.question ?? "안내", replyView(reply, question));
    say("결과가 나왔습니다");
  } catch (error) {
    if (mine === turn && me) showAsk(question, error); // 적은 질문을 잃지 않게 다시 채워 준다
  } finally {
    clearInterval(timer);
  }
}

// ── 문서 점검 ────────────────────────────────────────────

const FILE_MAX = 300_000;
const MARKS = { found: ["찾음", "pen"], missing: ["못 찾음", "warn"], check: ["직접 확인", ""] };

/** 글 파일을 읽는다. 옛 한글 파일(EUC-KR)도 받는다 */
async function readText(file) {
  if (!/\.(txt|md)$/i.test(file.name)) throw new Error("txt나 md 파일만 열 수 있습니다. 다른 문서는 내용을 복사해 붙여 넣으세요.");
  if (file.size > FILE_MAX) throw new Error("파일이 너무 큽니다. 300KB까지 열 수 있습니다.");
  const bytes = await file.arrayBuffer();
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  } catch {
    return new TextDecoder("euc-kr").decode(bytes);
  }
}

function showCheck() {
  const error = errorLine();
  const input = el("textarea", { id: "document", rows: 12, maxlength: 100000, required: true, "aria-describedby": "keep" });
  const file = el("input", {
    id: "file",
    type: "file",
    accept: ".txt,.md",
    onchange: async () => {
      error.replaceChildren();
      if (!file.files[0]) return;
      try {
        input.value = await readText(file.files[0]);
        say("파일을 불러왔습니다");
      } catch (e) {
        showError(error, e);
      }
      file.value = ""; // 같은 파일을 고쳐서 다시 고를 수 있게 한다
    },
  });
  const go = el("button", { class: "main-button" }, "점검하기");
  const submit = async (event) => {
    event.preventDefault();
    const mine = turn;
    go.disabled = true;
    error.replaceChildren();
    try {
      if (input.value.trim().length < 30) throw new Error("처리방침 전체를 넣어 주세요. 30자보다 짧습니다.");
      const { result, lines } = await api("POST", "/checks/privacy-policy", { text: input.value });
      if (mine !== turn) return;
      show("점검 결과", checkView(result, lines, el("p", { class: "notice" }, el("button", { class: "text-button", onclick: route }, "다른 문서 점검하기"))));
    } catch (e) {
      if (mine === turn) showError(error, e);
    } finally {
      go.disabled = false;
    }
  };
  show(
    "문서 점검",
    el(
      "div",
      { class: "page" },
      el("h1", {}, "처리방침에 빠진 항목이 있을까요"),
      el("p", { class: "soft" }, "개인정보 보호법 제30조가 정한 항목이 있는지 찾아봅니다."),
      el(
        "form",
        { onsubmit: submit },
        el("label", { for: "document" }, "처리방침 내용"),
        input,
        el("p", { id: "keep", class: "soft" }, "문서는 저장하지 않습니다. 결과와 찾은 문장만 내 기록에 남습니다."),
        el("label", { for: "file" }, "또는 파일에서 불러오기 (txt, md)"),
        file,
        error,
        el("div", { class: "actions" }, go),
      ),
    ),
  );
}

/** 점검 결과. lines가 있으면 문서에 표시해 보여 주고, 저장된 기록이면 찾은 문장만 보여 준다 */
function checkView(result, lines, below) {
  const row = (item) => {
    const [text, kind] = MARKS[item.status];
    return el(
      "li",
      {},
      el("b", {}, el("span", { class: kind }, text)),
      el(
        "div",
        {},
        el("p", {}, item.name),
        el("p", { class: "soft" }, [item.article, item.note].filter(Boolean).join(". ")),
        !lines && item.evidence ? el("p", { class: "quote" }, item.evidence) : null,
      ),
    );
  };
  const title = result.missing ? `${result.missing}가지를 찾지 못했습니다` : "꼭 적어야 하는 항목을 모두 찾았습니다";
  const left = el(
    "section",
    { class: "left" },
    el("h1", {}, title),
    el("p", { class: "soft" }, "개인정보 보호법 제30조 제1항과 대조했습니다."),
    el("ul", { class: "rows checks" }, result.items.map(row)),
    el("p", { class: "soft notice" }, result.notice),
    below,
  );
  if (!lines) return left;
  const marked = new Set(result.items.filter((i) => i.status === "found").map((i) => i.line));
  const missing = result.items.filter((i) => i.status === "missing");
  return el(
    "div",
    { class: "split" },
    left,
    el(
      "section",
      { class: "right", "aria-label": "점검한 문서" },
      el("div", { class: "key" }, el("span", {}, el("span", { class: "pen" }, "노란 줄"), " 항목을 찾은 문장"), missing.length ? el("span", {}, el("span", { class: "warn" }, "점선 칸"), " 찾지 못한 항목") : null),
      el(
        "article",
        { class: "law" },
        lines.map((line, i) => el("p", {}, marked.has(i) ? el("span", { class: "pen" }, line) : line)),
        missing.map((i) => el("p", { class: "missing" }, el("b", {}, i.name), ": 찾지 못했습니다. 문서에 있다면 어느 문장인지 직접 확인하세요.")),
      ),
    ),
  );
}

// ── AI 자가진단 ──────────────────────────────────────────

const AI_MARKS = {
  done: ["하고 있음", "pen"],
  todo: ["아직 안 함", "warn"],
  applies: ["해당 가능", "warn"],
  check: ["직접 확인", ""],
  none: ["해당 없음", ""],
};
const ANSWERS = { yes: "네", no: "아니요", unsure: "모름" };

async function showAiCheck() {
  const mine = turn;
  const list = await api("GET", "/checks/ai/questions");
  if (mine !== turn) return;
  const error = errorLine();
  const choice = (type, name, value, text, checked, onchange) =>
    el("label", { class: "choice" }, el("input", { type, name, value, checked, onchange }), el("span", {}, text));
  const question = (q) =>
    el(
      "fieldset",
      {},
      el("legend", {}, q.text),
      el("p", { class: "soft" }, [q.help, q.article].filter(Boolean).join(" ")),
      el("div", { class: "choices" }, Object.entries(ANSWERS).map(([value, text]) => choice("radio", q.id, value, text, value === "unsure"))),
    );
  const areaBoxes = () => [...form.querySelectorAll('input[name="area"]')];
  // "없음"이나 "모름"은 다른 영역과 함께 고를 수 없다
  const alone = ["none", "unsure"];
  const pickArea = (event) => {
    if (!event.target.checked) return;
    const single = alone.includes(event.target.value);
    for (const box of areaBoxes()) if (box !== event.target && (single || alone.includes(box.value))) box.checked = false;
  };
  const go = el("button", { class: "main-button" }, "진단하기");
  const form = el(
    "form",
    {
      onsubmit: async (event) => {
        event.preventDefault();
        go.disabled = true;
        error.replaceChildren();
        const data = new FormData(form);
        const answers = Object.fromEntries(list.question.map((q) => [q.id, data.get(q.id)]));
        try {
          const { result } = await api("POST", "/checks/ai", { answers, areas: data.getAll("area") });
          if (mine !== turn) return;
          show("진단 결과", aiView(result, el("p", { class: "notice" }, el("button", { class: "text-button", onclick: route }, "다시 진단하기"))));
        } catch (e) {
          if (mine === turn) showError(error, e);
        } finally {
          go.disabled = false;
        }
      },
    },
    list.question.map(question),
    el(
      "fieldset",
      {},
      el("legend", {}, "AI를 어디에 쓰나요? 모두 고르세요."),
      el("p", { class: "soft" }, "고영향 AI를 정한 영역입니다. 법 제2조 제4호"),
      list.area.map((a) => choice("checkbox", "area", a.id, a.text, false, pickArea)),
      choice("checkbox", "area", "none", "해당하는 영역 없음", false, pickArea),
      choice("checkbox", "area", "unsure", "모름", true, pickArea),
    ),
    error,
    el("div", { class: "actions" }, go),
  );
  show(
    "AI 진단",
    el(
      "div",
      { class: "page" },
      el("h1", {}, "우리 AI 서비스는 무엇을 알려야 할까요"),
      el("p", { class: "soft" }, "질문에 답하면 AI 기본법의 고지·표시 의무와 고영향 AI 해당 여부를 살펴봅니다. 모르는 것은 모름으로 두세요."),
      form,
    ),
  );
}

function aiView(result, below) {
  const row = (item) => {
    const [text, kind] = AI_MARKS[item.status];
    return el(
      "li",
      {},
      el("b", {}, el("span", { class: kind }, text)),
      el("div", {}, el("p", {}, item.name), el("p", { class: "soft" }, item.article), item.note ? el("p", { class: "soft" }, item.note) : null),
    );
  };
  const count = (status) => result.items.filter((i) => i.status === status).length;
  const todo = count("todo");
  const title = todo ? `하지 않는다고 답한 의무가 ${todo}가지 있습니다` : count("check") || count("applies") ? "확인할 것이 있습니다" : "답한 대로라면 더 할 일을 찾지 못했습니다";
  return el(
    "div",
    { class: "page" },
    el("h1", {}, title),
    el("p", { class: "soft" }, `${result.basis}을 기준으로 살펴봤습니다.`),
    el("ul", { class: "rows checks" }, result.items.map(row)),
    el("p", { class: "soft notice" }, result.notice),
    el(
      "details",
      {},
      el("summary", {}, "답한 내용"),
      result.answers.map((a) => el("p", {}, `${a.question} `, el("b", {}, ANSWERS[a.answer]))),
      el("p", {}, "쓰는 영역: ", el("b", {}, result.areas.join(", "))),
    ),
    below,
  );
}

// ── 내 기록 ──────────────────────────────────────────────

const table = (heads, rows) =>
  el("div", { class: "scroll" }, el("table", { class: "stack" }, el("thead", {}, el("tr", {}, heads.map((h) => el("th", { scope: "col" }, h)))), el("tbody", {}, rows)));

async function showRecords() {
  const mine = turn;
  const records = await api("GET", "/records?limit=100");
  if (mine !== turn) return;
  const error = errorLine();
  const remove = async (record, row) => {
    if (!confirm(`"${record.title}" 기록을 지울까요? 되돌릴 수 없습니다.`)) return;
    try {
      await api("DELETE", `/records/${record.id}`);
      row.remove();
      say("기록을 지웠습니다");
    } catch (e) {
      showError(error, e);
    }
  };
  const rows = records.map((r) => {
    const row = el(
      "tr",
      {},
      el("td", {}, el("a", { class: "text-button", href: `#/records/${r.id}` }, r.title)),
      el("td", {}, dateText(r.created_at)),
      el("td", {}, el("button", { class: "text-button", "aria-label": `지우기: ${r.title}`, onclick: () => remove(r, row) }, "지우기")),
    );
    return row;
  });
  show(
    "내 기록",
    el(
      "div",
      { class: "page" },
      el("h1", {}, "내 기록"),
      el("p", { class: "soft" }, "나만 볼 수 있습니다. 관리자 화면에도 나오지 않습니다."),
      error,
      rows.length ? table(["내용", "날짜", "할 일"], rows) : el("p", { class: "notice" }, "아직 기록이 없습니다. ", el("a", { class: "text-button", href: "#/ask" }, "첫 질문하기")),
    ),
  );
}

async function showRecord(id) {
  const mine = turn;
  const record = await api("GET", `/records/${id}`);
  if (mine !== turn) return;
  const back = el("p", { class: "notice" }, el("a", { class: "text-button", href: "#/records" }, "내 기록으로 돌아가기"));
  const view = {
    qa: () => resultView(record.body, back),
    decision: () => decisionView(record.body, back),
    privacy_policy: () => checkView(record.body, null, back),
    ai_check: () => aiView(record.body, back),
  }[record.kind];
  show(record.title, view());
}

// ── 관리자 ───────────────────────────────────────────────

const ROLES = { admin: "관리자", user: "사용자" };
const ACTIONS = { "user.update": "계정 변경", "superuser.create": "첫 관리자 만들기" };

/** {"role": ["user", "admin"]}처럼 [전, 후]로 온 변경 내용을 말로 바꾼다 */
function changeText(detail) {
  return Object.entries(detail)
    .map(([key, [before, after]]) => {
      if (key === "is_active") return after ? "정지를 품" : "정지함";
      if (key === "role") return `${ROLES[before] ?? before}에서 ${ROLES[after] ?? after}로`;
      return `${key}: ${after}`;
    })
    .join(", ");
}

async function showAdmin() {
  const mine = turn;
  const [users, audit] = await Promise.all([api("GET", "/admin/users?limit=100"), api("GET", "/admin/audit?limit=50")]);
  if (mine !== turn) return;
  const names = Object.fromEntries(users.map((u) => [u.id, u.email]));
  const error = errorLine();
  const change = async (user, body, question) => {
    if (!confirm(question)) return;
    try {
      await api("PATCH", `/admin/users/${user.id}`, body);
      await showAdmin();
      say("바꿨습니다");
    } catch (e) {
      showError(error, e);
    }
  };
  const actions = (u) => {
    if (u.email === me.email) return "내 계정은 바꿀 수 없음";
    const next = u.role === "admin" ? "user" : "admin";
    const button = (text, body, question) => el("button", { class: "text-button", "aria-label": `${text}: ${u.email}`, onclick: () => change(u, body, question) }, text);
    return [
      button(`${ROLES[next]}로 바꾸기`, { role: next }, `${u.email} 계정을 ${ROLES[next]}로 바꿀까요?`),
      u.is_active
        ? button("정지", { is_active: false }, `${u.email} 계정을 정지할까요? 바로 로그아웃됩니다.`)
        : button("정지 풀기", { is_active: true }, `${u.email} 계정의 정지를 풀까요?`),
    ];
  };
  const userRows = users.map((u) => el("tr", {}, el("td", {}, u.email), el("td", {}, ROLES[u.role] ?? u.role), el("td", {}, u.is_active ? "사용 중" : el("span", { class: "warn" }, "정지됨")), el("td", {}, actions(u))));
  const who = (id) => (id ? (names[id] ?? "목록에 없는 계정") : "명령어");
  const auditRows = audit.map((a) => el("tr", {}, el("td", {}, dateText(a.at)), el("td", {}, who(a.actor_id)), el("td", {}, ACTIONS[a.action] ?? a.action), el("td", {}, who(a.target_id)), el("td", {}, changeText(a.detail))));
  show(
    "관리자",
    el("div", { class: "page" }, el("h1", {}, "사용자"), error, table(["이메일", "권한", "상태", "할 일"], userRows), el("h2", {}, "관리 기록"), auditRows.length ? table(["언제", "누가", "무엇을", "누구에게", "내용"], auditRows) : el("p", { class: "soft" }, "아직 기록이 없습니다.")),
  );
}

// ── 화면 이동 ────────────────────────────────────────────

function drawTop(current) {
  const links = [["ask", "질문하기"], ["check", "문서 점검"], ["ai", "AI 진단"], ["records", "내 기록"], ...(me.role === "admin" ? [["admin", "관리자"]] : [])];
  // 주소가 그대로면 hashchange가 일어나지 않는다. 답을 보다가 "질문하기"를 눌러도 새로 그리게 한다
  const again = (e) => e.currentTarget.hash === location.hash && route();
  $("top").replaceChildren(
    el("span", { class: "brand" }, "법령 도우미"),
    el("nav", { "aria-label": "주요 메뉴" }, links.map(([id, text]) => el("a", { href: `#/${id}`, onclick: again, "aria-current": id === current ? "page" : null }, el("span", {}, text)))),
    el("a", { class: "text-button", href: "#/password" }, "비밀번호 바꾸기"),
    el("button", { class: "text-button", onclick: logout }, "로그아웃"),
  );
}

async function route() {
  if (!me) return showLogin();
  const mine = ++turn; // 기다리던 답이 있으면 버린다. 답은 내 기록에 남는다
  const [name, id] = location.hash.slice(2).split("/");
  if (me.must_change_password || name === "password") return showPassword();
  drawTop(name || "ask");
  try {
    if (name === "records" && id) await showRecord(encodeURIComponent(id));
    else if (name === "records") await showRecords();
    else if (name === "check") showCheck();
    else if (name === "ai") await showAiCheck();
    else if (name === "admin" && me.role === "admin") await showAdmin();
    else showAsk();
  } catch (error) {
    if (!me || mine !== turn) return; // 이미 로그인 화면이나 다른 화면으로 갔다
    const line = errorLine();
    showError(line, error);
    show("오류", el("div", { class: "page" }, el("h1", {}, "화면을 불러오지 못했습니다"), line));
  }
}

function start() {
  if (location.hash === "#/password") location.hash = "#/ask";
  else route();
}

addEventListener("hashchange", route);
try {
  me = await api("GET", "/auth/me");
} catch (error) {
  if (error.status !== 401) showLogin(error.message);
}
if (me) route();
else if (!$("top").childElementCount && !document.querySelector(".narrow")) showLogin();
