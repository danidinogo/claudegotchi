import pytest

from claudegotchi.mail import find_code


@pytest.mark.parametrize("subject, body, code", [
    ("Your verification code", "Use 482913 to sign in. It expires in 10 minutes.", "482913"),
    ("Tu código de acceso es 7731", "Hola", "7731"),
    ("Sign in to GitHub", "Verification code: 123 456\nIf this wasn't you...", "123456"),
    ("Confirm your login", "Your code is ABCD-1234", "ABCD-1234"),
])
def test_finds_codes(subject, body, code):
    assert find_code(subject, body)[0] == code


def test_ignores_years_and_unrelated_mail():
    assert find_code("Newsletter", "Our 2026 roadmap has 12345 items") is None
    assert find_code("Your code", "Copyright 2026. Your code is 99120.")[0] == "99120"


def test_magic_link_fallback():
    label, clip = find_code("Sign in to Example", "Click https://example.com/auth/magic?t=abc to log in")
    assert label == "LINK" and clip.startswith("https://example.com/auth/magic")
