#!/usr/bin/python3
# -*- coding: utf-8 -*-
"""MAINUAN LIMPEZA - idiomas: pt-PT, pt-BR, es, fr e en.

O idioma segue o sistema (qualquer outro idioma usa inglês), mas pode ser escolhido na barra
lateral; a escolha fica em ~/.config/mainuan-limpeza/settings.json. Os textos usam chaves e o
formato de mensagens ICU simples ({var} e {count, plural, one {...} other {...}}).
"""
import os
import re
import json

SUPPORTED = ("pt-PT", "pt-BR", "es", "fr", "en")
NAMES = {"pt-PT": "Português (Portugal)", "pt-BR": "Português (Brasil)", "es": "Español",
         "fr": "Français", "en": "English"}
HERE = os.path.dirname(os.path.abspath(__file__))
_lang = "en"
_cache = {}


def settings_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "mainuan-limpeza", "settings.json")


def load_settings():
    try:
        with open(settings_path(), encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(**kw):
    d = load_settings()
    d.update(kw)
    for k in [k for k, v in d.items() if v is None]:
        d.pop(k)
    p = settings_path()
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except OSError:
        pass


def _from_code(code):
    c = code.replace("-", "_").split(".")[0].split("@")[0].lower()
    if c == "pt_br":
        return "pt-BR"
    if c.startswith("pt"):
        return "pt-PT"
    if c.startswith("es"):
        return "es"
    if c.startswith("fr"):
        return "fr"
    return "en"


def system_locale_code(env=None):
    """Código de idioma ativo (ex.: 'pt_PT'), lido do ambiente e dos ficheiros do sistema."""
    env = os.environ if env is None else env
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        for part in env.get(var, "").split(":"):
            if part and part not in ("C", "POSIX") and not part.startswith("C."):
                return part.split(".")[0]
    for f in ("/etc/default/locale", "/etc/locale.conf"):
        try:
            with open(f) as fh:
                for line in fh:
                    k, _s, v = line.strip().partition("=")
                    v = v.strip("\"'")
                    if k in ("LANG", "LANGUAGE") and v and v != "C" and not v.startswith("C."):
                        return v.split(":")[0].split(".")[0]
        except OSError:
            pass
    return "en_US"


def detect_lang(env=None):
    return _from_code(system_locale_code(env))


def chosen_lang():
    v = load_settings().get("language")
    return v if v in SUPPORTED else None


def set_lang(lang):
    global _lang
    _lang = lang if lang in SUPPORTED else "en"


def get_lang():
    return _lang


def _table(lang):
    if lang not in _cache:
        try:
            with open(os.path.join(HERE, "locales", lang + ".json"), encoding="utf-8") as f:
                _cache[lang] = json.load(f)
        except (OSError, ValueError):
            _cache[lang] = {}
    return _cache[lang]


# ------------------------------------------------------------------ formato ICU (subconjunto)
def _plural_cat(lang, n):
    try:
        n = float(n)
    except (TypeError, ValueError):
        return "other"
    if lang == "fr":
        return "one" if n in (0, 1) else "other"
    return "one" if n == 1 else "other"


def _find_close(s, i):
    depth = 0
    while i < len(s):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(s) - 1


def _format(msg, values, lang):
    outp = []
    i = 0
    while i < len(msg):
        ch = msg[i]
        if ch != "{":
            outp.append(ch)
            i += 1
            continue
        j = _find_close(msg, i)
        body = msg[i + 1:j]
        i = j + 1
        if "," in body and re.match(r"^\s*\w+\s*,\s*plural\s*,", body):
            name, _p, rest = body.split(",", 2)
            name = name.strip()
            n = values.get(name, 0)
            opts = {}
            k = 0
            while k < len(rest):
                m = re.match(r"\s*(=?\w+)\s*\{", rest[k:])
                if not m:
                    break
                sel = m.group(1)
                start = k + m.end() - 1
                end = _find_close(rest, start)
                opts[sel] = rest[start + 1:end]
                k = end + 1
            sel = "=%s" % n if "=%s" % n in opts else _plural_cat(lang, n)
            text = opts.get(sel, opts.get("other", ""))
            text = text.replace("#", _num(n, lang))
            outp.append(_format(text, values, lang))
        else:
            name = body.strip()
            v = values.get(name, "{" + name + "}")
            outp.append(_num(v, lang) if isinstance(v, int) and not isinstance(v, bool) else str(v))
    return "".join(outp)


def _num(n, lang):
    if isinstance(n, float) and n != int(n):
        return ("%.1f" % n).replace(".", "," if lang != "en" else ".")
    try:
        n = int(n)
    except (TypeError, ValueError):
        return str(n)
    s = "{:,}".format(n)
    sep = {"en": ",", "fr": " ", "es": ".", "pt-PT": " ", "pt-BR": "."}.get(lang, ",")
    return s.replace(",", sep) if abs(n) >= 10000 or lang == "en" else s.replace(",", "")


def t(key, **values):
    msg = _table(_lang).get(key)
    if msg is None:
        msg = _table("en").get(key, key)
    if not values and "{" not in msg:
        return msg
    return _format(msg, values, _lang)


def tr_for(lang, key, **values):
    msg = _table(lang).get(key) or _table("en").get(key, key)
    return _format(msg, values, lang)


def qt_locale_name():
    return {"pt-PT": "pt_PT", "pt-BR": "pt_BR", "es": "es_ES", "fr": "fr_FR", "en": "en_US"}.get(_lang, "en_US")
