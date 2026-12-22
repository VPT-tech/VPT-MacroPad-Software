# i18n.py
"""Мова інтерфейсу.

Тексти в коді — українською (вони ж ключі), англійські відповідники — у lang_en.py.

    tr("Видалити")                        — текст поточною мовою;
    tr("Доступна версія {v}", v=ver)      — з підстановкою;
    N_("Масштаб")                         — позначка для констант модуля: сам текст не змінюється,
                                            перекладається в місці показу — tr(NAMES[key]);
    tr("undo::Скасувати")                 — контекст перед «::», коли одне слово має різний переклад;
    plural("steps", 5)                    — «5 кроків» / «5 steps».

За замовчуванням — англійська; мова зберігається в налаштуваннях (config["language"]) і
перемикається у вікні «Налаштування» без перезапуску програми.
tests/test_i18n.py стежить, щоб кожен текст інтерфейсу мав переклад.
"""
import os
import re

LANGUAGES = (("en", "English"), ("uk", "Українська"))
# Змінна середовища — для тестів і знімків екрана
DEFAULT_LANGUAGE = os.environ.get("VPT_PAD_LANG", "en")

_lang = DEFAULT_LANGUAGE
_CTX = re.compile(r"^[a-z]+::")

_PLURALS = {
    "steps": {"uk": ("{n} крок", "{n} кроки", "{n} кроків"), "en": ("{n} step", "{n} steps")},
    "programs": {"uk": ("{n} програма", "{n} програми", "{n} програм"), "en": ("{n} app", "{n} apps")},
}


def is_supported(code):
    return any(code == c for c, _name in LANGUAGES)


def language():
    return _lang


def set_language(code):
    global _lang
    _lang = code if is_supported(code) else (DEFAULT_LANGUAGE if is_supported(DEFAULT_LANGUAGE) else "en")
    return _lang


def N_(text):
    return text


def tr(text, /, **kw):
    if _lang == "uk":
        out = _CTX.sub("", text)
    else:
        from lang_en import EN
        out = EN.get(text)
        if out is None:
            out = _CTX.sub("", text)
    return out.format(**kw) if kw else out


def plural(kind, n):
    forms = _PLURALS[kind][_lang if _lang in _PLURALS[kind] else "en"]
    if len(forms) == 2:
        form = forms[0] if n == 1 else forms[1]
    elif n % 10 == 1 and n % 100 != 11:
        form = forms[0]
    elif 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        form = forms[1]
    else:
        form = forms[2]
    return form.format(n=n)


def decimal(text):
    """«1.5» -> «1,5» там, де так прийнято."""
    return text.replace(".", ",") if _lang == "uk" else text


# ------------------------------------------------------------------ стандартні назви профілів
def default_profile_name(number):
    return tr("Профіль {n}", n=number)


def is_default_profile_name(name):
    """«Профіль 4» / «Profile 4» — назва, яку дала програма, а не користувач."""
    return bool(re.fullmatch(r"(Профіль|Profile) \d+", (name or "").strip()))


def localized_profile_name(name):
    """Назва профілю після зміни мови: стандартні («Медіа», «Профіль 4») перекладаються,
    власні назви користувача не змінюються."""
    from lang_en import EN
    from config import BUILTIN_PRESETS
    clean = (name or "").strip()
    m = re.fullmatch(r"(?:Профіль|Profile) (\d+)", clean)
    if m:
        return default_profile_name(int(m.group(1)))
    for uk in BUILTIN_PRESETS:
        if clean in (uk, EN.get(uk, uk)):
            return tr(uk)
    return name


# ------------------------------------------------------------------ стандартні вікна Qt
def install_qt_translation(app):
    """Кнопки «Так / Ні / Скасувати» й вікна Qt — мовою інтерфейсу (англійська в Qt вбудована)."""
    if app is None:
        return
    from PySide6.QtCore import QTranslator, QLibraryInfo, QLocale
    old = getattr(app, "_vpt_qt_translator", None)
    if old is not None:
        app.removeTranslator(old)
        app._vpt_qt_translator = None
    if _lang != "uk":
        return
    translator = QTranslator(app)
    if translator.load(QLocale(QLocale.Language.Ukrainian, QLocale.Country.Ukraine), "qtbase", "_",
                       QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(translator)
        app._vpt_qt_translator = translator
