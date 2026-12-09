"""Відтворює крок Arduino IDE / arduino-cli, який генерує прототипи функцій скетчу.

IDE (через ctags) знаходить усі функції .ino, для яких ще немає оголошення, і вставляє їхні
прототипи перед ПЕРШОЮ функцією скетчу (або раніше — перед першим рядком, де ім'я функції
використано як вказівник: "&name" / "(name)"). Якщо тип параметра оголошено нижче за цю
точку, компіляція в IDE падає ("'MacroRun' was not declared in this scope"), хоча той самий
код без цього кроку компілюється. Хостові тести і збірка без ctags цей крок пропускають,
тож скетч проганяється через цей скрипт і компілюється ще раз.

    python arduino_ide_preprocess.py <скетч.ino> <вихідний файл>
"""
import re
import sys

_FUNC_HEAD = re.compile(
    r"^(?P<ret>(?:[A-Za-z_][\w:<>,]*[\s\*&]+)+)(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^()]*)\)\s*(?:const\s*)?$")
_KEYWORDS = {"if", "for", "while", "switch", "return", "sizeof", "else", "do"}


def _blank_comments_and_strings(src):
    """Та сама довжина й рядки, але коментарі, рядкові та символьні літерали — пробіли."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("//", i):
            j = src.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("".join(ch if ch == "\n" else " " for ch in src[i:j]))
            i = j
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            j = min(n, j + 1)
            out.append(c + " " * (j - i - 2) + c if j - i >= 2 else " " * (j - i))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _decls(src):
    """Оголошення верхнього рівня: [(рядок, текст до '{' або ';', закінчення)]."""
    clean = _blank_comments_and_strings(src)
    # директиви препроцесора не входять до оголошень
    clean = re.sub(r"(?m)^[ \t]*#.*$", lambda m: " " * len(m.group(0)), clean)
    decls, depth, start = [], 0, 0
    for idx, ch in enumerate(clean):
        if ch == "{":
            if depth == 0:
                decls.append((start, clean[start:idx], "{"))
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                start = idx + 1
        elif ch == ";" and depth == 0:
            decls.append((start, clean[start:idx], ";"))
            start = idx + 1
    result = []
    for pos, text, end in decls:
        lead = len(text) - len(text.lstrip())
        line = src.count("\n", 0, pos + lead) + 1
        result.append((line, " ".join(text.split()), end))
    return result


def _function(text):
    m = _FUNC_HEAD.match(text)
    if not m or m.group("name") in _KEYWORDS:
        return None
    ret = m.group("ret").strip()
    if "=" in text or ret.split()[0] in ("struct", "enum", "class", "union", "typedef", "return"):
        return None
    return m.group("name")


def generate(src, filename="sketch.ino"):
    decls = _decls(src)
    functions, declared = [], set()
    for line, text, end in decls:
        name = _function(text)
        if not name:
            continue
        if end == "{":
            functions.append((line, name, text))
        else:
            declared.add(name)
    if not functions:
        return src
    insert_at = functions[0][0]
    names = [f[1] for f in functions]
    lines = src.split("\n")
    # Ім'я функції, використане як вказівник ("&name" / "(name)") в іншому оголошенні —
    # прототипи вставляються ще раніше (та сама наївна перевірка, що й в arduino-cli)
    for line, text, _ in decls:
        own = _function(text)
        code = lines[line - 1]
        for n in names:
            if n != own and (("&" + n) in code or ("(" + n + ")") in code.strip()):
                insert_at = min(insert_at, line)
    protos = []
    for line, name, text in functions:
        if name in declared:
            continue
        protos.append(f'#line {line} "{filename}"')
        protos.append(text + ";")
    protos.append(f'#line {insert_at} "{filename}"')
    return "\n".join(lines[:insert_at - 1] + protos + lines[insert_at - 1:])


def main(argv):
    src = open(argv[1], encoding="utf-8").read().replace("\r\n", "\n")
    out = generate(src, argv[1].replace("\\", "/"))
    with open(argv[2], "w", encoding="utf-8") as f:
        f.write(out)


if __name__ == "__main__":
    main(sys.argv)
