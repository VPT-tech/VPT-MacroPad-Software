# history.py
"""Скасування і повернення змін призначень (Ctrl+Z / Ctrl+Y).

Кожна зміна запам'ятовує призначення одного профілю «до» і «після». Профіль впізнаємо за самим
об'єктом, а не за номером: номери зсуваються, коли якийсь профіль видаляють.

Якщо потім видалити чи перейменувати макрос, групу або текст, ті самі правки вносяться і в
запам'ятані стани (snapshots()) — скасування не поверне посилання на те, чого вже немає.
Історія живе до закриття програми.
"""
import copy
from contextlib import contextmanager

ASSIGNMENT_KEYS = ("actions", "enc_modes")
LIMIT = 100


class Change:
    __slots__ = ("prof", "bid", "label", "before", "after", "keys")

    def __init__(self, prof, bid, label, before, keys):
        self.prof, self.bid, self.label, self.before, self.keys = prof, bid, label, before, keys
        self.after = None


def _snapshot(prof, keys):
    return {k: copy.deepcopy(prof[k]) for k in keys if k in prof}


class History:
    def __init__(self, limit=LIMIT):
        self._limit = limit
        self._done, self._undone = [], []

    @contextmanager
    def change(self, prof, label, bid=None, keys=ASSIGNMENT_KEYS):
        """Усе, що змінено в профілі всередині with, — один крок історії.
        label — функція без аргументів: опис мовою, яка буде на момент показу."""
        c = Change(prof, bid, label, _snapshot(prof, keys), keys)
        try:
            yield c
        finally:
            c.after = _snapshot(prof, keys)
            if c.after != c.before:
                self._done.append(c)
                del self._done[:-self._limit]
                self._undone.clear()

    def undo(self, profiles):
        return self._step(self._done, self._undone, "before", profiles)

    def redo(self, profiles):
        return self._step(self._undone, self._done, "after", profiles)

    @staticmethod
    def _step(src, dst, state, profiles):
        while src:
            c = src.pop()
            # профіль уже видалено або зміна втратила сенс (видалили сам макрос) — беремо попередню
            if c.before == c.after or not any(p is c.prof for p in profiles):
                continue
            target = getattr(c, state)
            for k in c.keys:
                if k in target:
                    c.prof[k] = copy.deepcopy(target[k])
                else:
                    c.prof.pop(k, None)
            dst.append(c)
            return c
        return None

    def snapshots(self):
        """Запам'ятовані стани — для правок, що стосуються всіх профілів (видалили макрос тощо)."""
        return [s for c in self._done + self._undone for s in (c.before, c.after)]

    def last(self):
        return self._done[-1] if self._done else None

    def clear(self):
        self._done.clear()
        self._undone.clear()
