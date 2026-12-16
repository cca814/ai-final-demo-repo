import pytest

from app.codes import ALPHABET, generate_code, is_valid_custom_code


def test_c1_generated_code_has_seven_characters():
    assert len(generate_code(7)) == 7


def test_c2_generated_code_uses_base58_only():
    assert len(ALPHABET) == 58
    assert not set("0OIl") & set(ALPHABET)
    for _ in range(200):
        assert set(generate_code(7)) <= set(ALPHABET)


def test_c3_generated_codes_do_not_repeat():
    generated = {generate_code(7) for _ in range(1000)}
    assert len(generated) == 1000


@pytest.mark.parametrize("code", ["nycu", "my-link_2", "abc", "a" * 32])
def test_c4_valid_custom_codes(code):
    assert is_valid_custom_code(code)


@pytest.mark.parametrize("code", ["ab", "a" * 33, "a b", "中文", "abc\n", ""])
def test_c5_invalid_custom_codes(code):
    assert not is_valid_custom_code(code)


@pytest.mark.parametrize("code", ["api", "docs", "redoc", "static", "API"])
def test_c6_reserved_words_are_rejected(code):
    assert not is_valid_custom_code(code)
