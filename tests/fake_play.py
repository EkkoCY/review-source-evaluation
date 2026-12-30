"""SYNTHETIC Google Play responses for offline tests. Never a source of findings."""
import json
import random
import re
import time
from urllib.parse import unquote

NOW = int(time.time()) - 25 * 3600
PHRASES = ["The app keeps crashing after the latest update and nobody helps.", "Very easy to use and I love the interface.",
           "I was charged twice and still have no refund from customer service.", "Good", "ok", "👍👍", "nice app",
           "Me encanta esta aplicación, funciona muy bien todos los días.", "Too many ads between every single lesson, please fix."]


def dataset(app_id, n=2100):
    rng = random.Random(app_id)
    t, out = NOW, []
    gap = rng.choice([60, 600, 9000])
    for i in range(n):
        t -= rng.randint(1, gap)
        text = rng.choice(PHRASES)
        if i % 25 == 0:
            text = (text + " ") * 20
        text = text[:500]
        reply = [None, "Thanks for writing", [t + 3600]] if i % 7 == 0 else None
        ver = None if i % 10 == 0 else "1.2.%d" % (i % 5)
        out.append([f"{app_id}-{i}", ["Secret Name", [None, None, None, [None, None, "http://avatar"]]],
                    rng.choice([1, 1, 2, 3, 4, 5, 5, 5]), None, text, [t, 0], i % 3, reply, None, None, ver])
    return out


class FakePlay:
    def __init__(self, fail_on=(), short_apps=()):
        self.calls, self.fail_on, self.short = 0, set(fail_on), set(short_apps)

    def post(self, url, body, headers, timeout=None):
        self.calls += 1
        if self.calls in self.fail_on:
            raise OSError("simulated network failure")
        q = unquote(body.decode())
        app = re.search(r'\[\\"([\w.]+)\\",7\]', q).group(1)
        count = int(re.search(r"\[2,2,\[(\d+)", q).group(1))
        m = re.search(r'null,\\"off(\d+)\\"', q)
        start = int(m.group(1)) if m else 0
        rows = dataset(app, 450 if app in self.short else 2100)
        page = rows[start:start + count]
        more = start + count < len(rows)
        payload = json.dumps([page, [None, f"off{start + count}"] if more else None])
        return ")]}'\n\n" + json.dumps([["wrb.fr", "oCPfdb", payload, None, None, None, "generic"]])
