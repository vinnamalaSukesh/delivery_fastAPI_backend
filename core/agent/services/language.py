LANGUAGE_NAMES = {"en": "English", "es": "Spanish", "ar": "Arabic"}


def get_language_name(code: str | None) -> str | None:
    if not code:
        return None
    return LANGUAGE_NAMES.get(code, code)