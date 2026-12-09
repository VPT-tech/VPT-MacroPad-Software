"""Прошивка компілюється так, як її компілює Arduino IDE.

IDE вставляє прототипи всіх функцій скетчу перед першою функцією; якщо тип параметра
оголошено нижче, у IDE компіляція падає, хоча хостові тести (без цього кроку) проходять.
Скетч проганяється через той самий крок (tests/firmware_sim/arduino_ide_preprocess.py)
і компілюється з моками Arduino API."""
import os
import shutil
import subprocess

import pytest

from conftest import ROOT

SIM_DIR = os.path.join(ROOT, "tests", "firmware_sim")
FW = os.path.join(ROOT, "firmware", "VPT_MacroPad", "VPT_MacroPad.ino")

import sys  # noqa: E402
sys.path.insert(0, SIM_DIR)
import arduino_ide_preprocess as ide  # noqa: E402


def _cxx():
    cxx = os.environ.get("CXX", "g++")
    if shutil.which(cxx) is None:
        pytest.skip("немає C++ компілятора")
    return cxx


def _compile(path):
    return subprocess.run(
        [_cxx(), "-std=gnu++17", "-fsyntax-only", "-I", os.path.join(SIM_DIR, "mocks"),
         f'-DFW_SOURCE="{path}"', "-x", "c++", os.path.join(SIM_DIR, "fw_stdio.cpp")],
        capture_output=True, text=True)


def test_firmware_compiles_with_ide_generated_prototypes(tmp_path):
    src = open(FW, encoding="utf-8").read().replace("\r\n", "\n")
    out = tmp_path / "VPT_MacroPad_ide.ino"
    out.write_text(ide.generate(src, "VPT_MacroPad.ino"), encoding="utf-8")
    assert out.read_text(encoding="utf-8").count("#line") > 40      # прототипи справді вставлено
    r = _compile(str(out))
    assert r.returncode == 0, r.stderr[-3000:]


def test_preprocessor_reproduces_the_ide_failure(tmp_path):
    """Самоперевірка: тип, оголошений після першої функції, ламає збірку так само, як в IDE."""
    sketch = (
        "#include <Arduino.h>\n"
        "static int first() { return 1; }\n"
        "struct Late { int v; };\n"
        "void useLate(Late &l) { l.v = first(); }\n"
        "void setup() {}\nvoid loop() {}\n"
    )
    out = tmp_path / "bad.ino"
    out.write_text(ide.generate(sketch, "bad.ino"), encoding="utf-8")
    text = out.read_text(encoding="utf-8")
    assert text.index("void useLate(Late &l);") < text.index("struct Late")
    r = subprocess.run([_cxx(), "-std=gnu++17", "-fsyntax-only", "-I", os.path.join(SIM_DIR, "mocks"),
                        "-x", "c++", str(out)], capture_output=True, text=True)
    assert r.returncode != 0 and "Late" in r.stderr
