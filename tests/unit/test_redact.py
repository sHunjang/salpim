"""redact 모듈 테스트. 실제 키가 아닌 가짜 값만 쓴다."""

import json

import pytest

from compliance_assistant.ingest.redact import (
    assert_no_secret,
    mask_oc_params,
    redact_links,
    sanitize,
)

FAKE_OC = "fake-oc-value"  # 실제 OC 아님


def _sample() -> dict:
    """법제처 목록 응답과 비슷한 모양의 가짜 데이터 (영문·한글 링크 필드 섞음)."""
    link = f"/DRF/lawService.do?OC={FAKE_OC}&target=law&ID=011357&type=HTML"
    return {
        "LawSearch": {
            "totalCnt": "1",
            "law": [
                {"법령ID": "011357", "법령명한글": "개인정보 보호법", "법령상세링크": link},
                {"id": "2", "detailLink": link, "비고": f"참고 주소 {link}"},
            ],
        }
    }


def test_redact_links_removes_korean_and_english_link_keys():
    out = redact_links(_sample())
    items = out["LawSearch"]["law"]
    assert "법령상세링크" not in items[0]
    assert "detailLink" not in items[1]
    # 링크가 아닌 필드는 그대로 남는다
    assert items[0]["법령ID"] == "011357"


def test_redact_links_does_not_mutate_input():
    data = _sample()
    redact_links(data)
    assert "법령상세링크" in data["LawSearch"]["law"][0]


def test_mask_oc_params_masks_values_inside_free_text():
    out = mask_oc_params({"비고": f"주소 ...?OC={FAKE_OC}&target=law"})
    assert out["비고"] == "주소 ...?OC=***&target=law"


def test_mask_oc_params_ignores_other_params_ending_with_oc():
    # "DOC=" 같은 다른 이름은 건드리지 않는다
    assert mask_oc_params("?DOC=abc&x=1") == "?DOC=abc&x=1"


def test_sanitize_leaves_no_secret_anywhere():
    text = json.dumps(sanitize(_sample()), ensure_ascii=False)
    assert_no_secret(text, FAKE_OC)  # 예외가 나지 않아야 한다


def test_assert_no_secret_raises_without_echoing_secret():
    with pytest.raises(RuntimeError) as exc:
        assert_no_secret(f"... {FAKE_OC} ...", FAKE_OC)
    assert FAKE_OC not in str(exc.value)


def test_assert_no_secret_rejects_empty_secret():
    with pytest.raises(ValueError):
        assert_no_secret("anything", "")
