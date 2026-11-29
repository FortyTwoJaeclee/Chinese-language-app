import pytest

from lib.ko_rules import gloss_errors, hun_errors, hun_warning, note_errors


@pytest.mark.parametrize("ok", ["사랑하다", "바(bar)", "SNS에 공유하다·자랑하다", "8", "1,000", "~하기 쉽다", "TV를 보다"])
def test_gloss_calibrated_exemptions(ok):
    assert gloss_errors(ok) == []


@pytest.mark.parametrize("bad,needle", [
    ("", "empty"), ("TODO: love", "TODO"), ("love 사랑", "English"), ("love", "Hangul"),
    ("가" * 61, "longer"), (None, "empty"),
])
def test_gloss_errors(bad, needle):
    errs = gloss_errors(bad)
    assert errs and any(needle in e for e in errs)


def test_note_rules():
    assert note_errors(None) == []
    assert note_errors("설명입니다.") == []
    assert note_errors("x" * 10)
    assert note_errors("가" * 201)
    assert note_errors("TODO 설명")
    assert note_errors(5)


def test_hun_rules():
    assert hun_errors("사랑 애") == []
    assert hun_errors("")
    assert hun_errors("TODO: 애")
    assert hun_errors("ai")
    assert hun_errors("가" * 61)


def test_hun_warning_is_warn_only():
    assert hun_warning("게으를 란", ["나", "라"]) is not None
    assert hun_warning("사랑 애", ["애"]) is None
    assert hun_warning("사랑 애", []) is None
