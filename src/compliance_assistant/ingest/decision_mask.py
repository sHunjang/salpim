"""결정문에서 처분받은 곳의 이름을 가리고, 다 가렸는지 자신 없으면 "제외"로 판정한다.

한 줄 요약:
    이름을 "○○"으로 바꾼 글과, 아직 이름이 남았을지 모르는 이유 목록을 함께 돌려준다.
    이유가 하나라도 있으면 그 결정문은 검색 색인에 넣지 않는다.

처리 순서:
    1) 필요한 칸만 고른다. 신청인·위원 이름·대표자 칸은 처음부터 가져오지 않는다.
    2) 신청인 칸에 적힌 이름을 본문에서 찾아 바꾼다.
    3) "㈜○○", "○○(이하 '피심인')"처럼 이름이 오는 자리를 보고 바꾼다. 웹 주소도 지운다.
    4) 남은 글을 다시 훑는다. 모르는 영문 낱말이나 별칭이 있으면 "의심"으로 적는다.

왜 "의심되면 제외"인가:
    이름을 놓치면 특정 기업을 위반과 묶어 공개하게 된다. 결정문 몇 건을 잃는 것보다 훨씬 나쁘다.

알려진 한계:
    표시가 전혀 없는 한글 이름(예: 서비스 이름만 덜렁 나오는 경우)은 이 규칙으로 찾지 못한다.
    그래서 색인하기 전에 표본을 사람이 읽어 확인해야 한다.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

# 검색에 쓰는 칸. 여기에 없는 칸(신청인, 위원서명, 별지 등)은 결과에 들어가지 않는다.
SECTIONS = ("안건명", "결정요지", "주문", "이유")
MASK = "○○"

_MARK = r"(?:주식회사|㈜|\(주\)|유한책임회사|유한회사|재단법인|사단법인|학교법인|의료법인)"
_WORD = r"[가-힣A-Za-z0-9&.\-]+"
_URL = re.compile(r"(?:https?://|www\.)[^\s<>)\"']+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|kr|io)\b")
_TAG = re.compile(r"<[^>]*>")
_LATIN = re.compile(r"[A-Za-z][A-Za-z.&\-]+")
_ALIAS = re.compile(r"이하\s*,?\s*['‘’\"“]([^'‘’\"“”]{1,40})['‘’\"”]")
# 따옴표 없이 적은 별칭: "(이하 가나시)". 이름인 경우가 있어서 있으면 의심한다
_BARE_ALIAS = re.compile(r"\(\s*이하\s*,?\s*([가-힣A-Za-z][^'‘’\"“”()]{0,30})\)")
# 끝말만 봐도 기관 이름인 낱말: "가나병원", "다라시청". 앞부분이 있는 것만 가린다
_INSTITUTION = re.compile(
    r"[가-힣]+(?:시청|구청|군청|도청|특별시|광역시|특별자치시|특별자치도|병원|대학교|"
    r"고등학교|중학교|초등학교|공단|은행|교육청|보건소|주민센터|행정복지센터|체육센터|문화재단)"
)
# "가나다(이하 '피심인')": 괄호 바로 앞 낱말이 이름 자리다
_BEFORE_ALIAS = re.compile(rf"({_WORD}(?:[ ,]+[A-Za-z.]+)*)\s*(?=\(\s*이하\s*,?\s*['‘’\"“]피심인)")

# 이름이 아니라고 확인한 영문 낱말 (소문자로 비교). 모르는 낱말은 모두 의심한다.
SAFE_LATIN = frozenset(
    "ip id url sql db api pc sms vpn https http ssl tls web was otp ftp ssh cctv it ai "
    "injection credential stuffing brute force xss csv excel pdf cookie log gdpr edpb e-mail "
    "email isms isms-p kisa os sso crm erp app sdk mac no".split()
)
# 법령·지침처럼 이름이 아닌 별칭
_SAFE_ALIAS = re.compile(
    r"피심인|위원회|해커|이용자|정보주체|유출|위탁자|수탁자|처리자|조사|보호법|시행령|시행규칙|"
    r"고시|기준|지침|망법|해설서|고지사항|규정|규칙|GDPR|EDPB|행태정보|개인정보"
)


@dataclass
class Masked:
    """가린 결과. doubts가 비어 있을 때만 색인할 수 있다."""

    sections: dict[str, str]
    replaced: int = 0
    doubts: list[str] = field(default_factory=list)

    @property
    def usable(self) -> bool:
        return not self.doubts


def applicant_names(text: str | None) -> list[str]:
    """신청인 칸에서 이름만 꺼낸다. 긴 이름부터 돌려준다.

    칸 모양: "㈜가나다 (사업자등록번호 :      )대표자 홍길동". 뒤쪽 정보는 잘라 내고 이름만 쓴다.
    긴 것부터 바꿔야 "가나다라"가 "○○라"로 반만 가려지는 일이 없다.
    """
    names: set[str] = set()
    for line in re.split(r"[\n\t]+|(?:^|\s)\d+\.\s", text or ""):
        head = re.split(r"\(?\s*사업자\s*등록번호|대표자|대표이사|주소", line)[0]
        core = " ".join(re.sub(_MARK, " ", head).split()).strip(" ,.()")
        if len(core.replace(" ", "")) >= 2:
            names.add(core)
        for person in re.findall(r"(?:대표자|대표이사)\s*:?\s*([가-힣]{2,4})(?![가-힣])", line):
            names.add(person)
    return sorted(names, key=len, reverse=True)


def _name_pattern(name: str) -> re.Pattern[str]:
    """이름의 띄어쓰기가 달라도 찾는다. 앞뒤에 붙은 ㈜ 등도 함께 가린다."""
    loose = r"\s*".join(re.escape(ch) for ch in name if not ch.isspace())
    return re.compile(rf"(?:{_MARK}\s*)?{loose}(?:\s*{_MARK})?", re.IGNORECASE)


def find_doubts(text: str) -> list[str]:
    """가린 글에 이름이 남았을지 모르는 곳을 종류별로 센다. 낱말 자체는 적지 않는다(로그용)."""
    doubts = []
    latin = {w.lower().strip(".-&") for w in _LATIN.findall(text)}
    unknown = {w for w in latin if len(w) > 1 and w not in SAFE_LATIN}
    if unknown:
        doubts.append(f"모르는 영문 낱말 {len(unknown)}종")
    aliases = {a.strip() for a in _ALIAS.findall(text)}
    odd = {a for a in aliases if a and a != MASK and not _SAFE_ALIAS.search(a)}
    if odd:
        doubts.append(f"모르는 별칭 {len(odd)}종")
    bare = {a.strip() for a in _BARE_ALIAS.findall(text)}
    if any(not _SAFE_ALIAS.search(a) for a in bare):
        doubts.append("따옴표 없는 별칭이 있음")
    if re.search(_MARK, text):
        doubts.append("법인 표시가 남음")
    return doubts


def mask_decision(record: dict, extra_names: Sequence[str] = ()) -> Masked:
    """의결서 한 건을 가린다. record는 API 응답의 '의결서' 부분이다.

    extra_names: 이 결정문의 신청인은 아니지만 함께 가릴 이름 (다른 결정문의 신청인, 서비스 이름).
    """
    own = applicant_names(record.get("신청인"))
    names = sorted({*own, *extra_names}, key=len, reverse=True)
    sections: dict[str, str] = {}
    replaced = 0
    found_own = False
    for key in SECTIONS:
        text = _TAG.sub(" ", str(record.get(key) or ""))
        text = _URL.sub("[주소]", text)
        for name in names:
            text, n = _name_pattern(name).subn(MASK, text)
            replaced += n
            found_own = found_own or (n > 0 and name in own)
        for pattern in (rf"{_MARK}\s*{_WORD}", rf"{_WORD}\s*{_MARK}"):
            text, n = re.subn(pattern, MASK, text)
            replaced += n
        text, n = _INSTITUTION.subn(MASK, text)
        replaced += n
        text, n = _BEFORE_ALIAS.subn(MASK, text)
        replaced += n
        if text.strip():
            sections[key] = text.strip()
    result = Masked(sections, replaced, find_doubts("\n".join(sections.values())))
    if own and not found_own:
        # 신청인 이름이 있는데 본문에서 하나도 못 찾았다 = 다른 표기로 적혀 있을 수 있다
        result.doubts.append("신청인 이름을 본문에서 찾지 못함")
    return result
