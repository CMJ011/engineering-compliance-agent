# -*- coding: utf-8 -*-
"""从建标库章节页抓 GB 55032-2022 正文（官方 PDF 是图片版，无法提取文字）。

输出: data/parsed/GB55032-2022.chapters.json  ->  [{order, url, title, text}, ...]
"""
import json
import pathlib
import re
import time
import urllib.request
import html as htmlmod

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "parsed" / "GB55032-2022.chapters.json"
BASE = "http://www.jianbiaoku.com"
START = "/webarbs/book/170397/4850727.shtml"

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def fetch(url):
    req = urllib.request.Request(BASE + url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", errors="ignore")


def clean_text(raw):
    t = re.sub(r"<br\s*/?>", "\n", raw)
    t = re.sub(r"</p>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = htmlmod.unescape(t)
    t = t.replace("\u3000", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n\s*\n+", "\n", t)
    return t.strip()


def main():
    url = START
    seen = set()
    chapters = []
    while url and url not in seen:
        seen.add(url)
        page = fetch(url)
        m = re.search(r'<div class="book-content-text">(.*?)</div>', page, re.S)
        text = clean_text(m.group(1)) if m else ""
        tm = re.search(r"<title>(.*?)</title>", page, re.S)
        title = htmlmod.unescape(tm.group(1)).strip() if tm else ""
        chapters.append({"order": len(chapters) + 1, "url": url, "title": title, "text": text})
        print("%2d  %-6s %5d chars  %s" % (len(chapters), url.split("/")[-1][:-6], len(text), title[:50]))
        nm = re.search(r'<div class="next_catalog">\s*<a href="([^"]+)"', page)
        nxt = nm.group(1) if nm else None
        if not nxt or not nxt.startswith("/webarbs/book/170397/") or nxt == url:
            break
        url = nxt
        time.sleep(0.5)

    OUT.write_text(json.dumps(chapters, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", OUT, "chapters:", len(chapters))


if __name__ == "__main__":
    main()
