from decimal import Decimal

from app.analytics.services import quantize_percent
from app.auth.services import email_error, normalize_email, password_error
from app.errors import FormInvalid
from app.security import safe_next
from app.surveys.validation import parse_survey_form
from werkzeug.datastructures import MultiDict


def test_percent_rounding():
    assert quantize_percent(2, 3) == Decimal("66.67")
    assert quantize_percent(1, 3) == Decimal("33.33")
    assert quantize_percent(0, 3) == Decimal("0.00")
    assert quantize_percent(0, 0) == Decimal("0.00")
    assert quantize_percent(5, 12) == Decimal("41.67")


def test_password_is_not_trimmed_and_email_is():
    assert password_error("  1234567890") is None
    assert password_error("short") is not None
    assert password_error("correct-horse", "other-horse!!") is not None
    assert normalize_email("  A@Example.COM ") == "a@example.com"
    assert email_error("not-an-email") is not None


def test_safe_next_rejects_external_urls():
    assert safe_next("/dashboard") == "/dashboard"
    assert safe_next("https://evil.example") is None
    assert safe_next("//evil.example") is None
    assert safe_next("/\\evil") is None


def test_duplicate_options_are_rejected():
    form = MultiDict(
        [
            ("title", "Опрос"),
            ("description", ""),
            ("question_count", "1"),
            ("question_text_0", "Вопрос"),
            ("option_count_0", "2"),
            ("option_text_0_0", "Да"),
            ("option_text_0_1", " да "),
        ]
    )
    try:
        parse_survey_form(form)
    except FormInvalid as exc:
        assert any("не должны повторяться" in error for error in exc.errors)
    else:
        raise AssertionError("ожидалась ошибка")
