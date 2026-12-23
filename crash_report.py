# crash_report.py
"""Хто винен в аварійному закритті: Windows записує в «Журнал подій» модуль, у якому стався збій.

FATAL_CRASH.txt показує лише, що в ту мить робив Python. Коли падає чужа бібліотека (розширення
провідника, драйвер, кодек), її назва є тільки тут — тож переносимо її у VPT_Pad.log.
"""
import logging
import os
import re
import subprocess
import sys
import threading
import time

log = logging.getLogger("vpt")
_QUERY = "*[System[Provider[@Name='Application Error'] and (EventID=1000) and " \
         "TimeCreated[timediff(@SystemTime) <= {ms}]]]"


def parse_events(xml):
    """Події «Application Error» -> [{"app", "module", "code", "offset", "time"}] (новіші спершу)."""
    out = []
    for ev in re.findall(r"<Event\b.*?</Event>", xml or "", re.S):
        data = [re.sub(r"<[^>]+>", "", d).strip() for d in re.findall(r"<Data(?:\s[^>]*)?>(.*?)</Data>", ev, re.S)]
        when = re.search(r"SystemTime=['\"]([^'\"]+)", ev)
        if len(data) >= 8:
            out.append({"app": data[0], "module": data[3], "code": data[6], "offset": data[7],
                        "time": when.group(1) if when else ""})
    return out


def recent_crashes(hours=24, limit=20):
    if sys.platform != "win32":
        return []
    query = _QUERY.format(ms=int(hours * 3600 * 1000))
    r = subprocess.run(["wevtutil", "qe", "Application", f"/q:{query}", f"/c:{limit}", "/rd:true", "/f:xml", "/uni:true"],
                       capture_output=True, timeout=15, creationflags=0x08000000)
    text = r.stdout.decode("utf-16", "replace") if r.stdout[:2] == b"\xff\xfe" or b"\0" in r.stdout[:20] \
        else r.stdout.decode("utf-8", "replace")
    own = os.path.basename(sys.executable).lower()
    names = {own, own.replace("pythonw.exe", "python.exe"), own.replace("python.exe", "pythonw.exe")}
    return [e for e in parse_events(text) if e["app"].lower() in names]


def log_last_crash_later(delay=0.0, hours=1):
    """У фоні: останній збій цієї програми (або її вікна вибору файла) — у журнал."""
    if sys.platform != "win32":
        return

    def run():
        time.sleep(delay)
        try:
            for e in recent_crashes(hours)[:3]:
                log.warning("Windows crash record %s: %s failed in %s (code %s, offset %s)",
                            e["time"], e["app"], e["module"], e["code"], e["offset"])
        except Exception as e:           # журнал подій недоступний — програма працює і без цього запису
            log.info("crash records not available: %s", e)
    threading.Thread(target=run, daemon=True, name="crash-report").start()
