# -*- coding: utf-8 -*-
"""新形式(2026-11-23〜)のミドリのレポートを、見出しの表記ゆれを許して読み取る。

新形式の中身:
  今日の要点 / 5資産の現在地 / 材料の読み方 / 注目する価格の節目 / 次の予定 / カレンダーの変更
  土曜はさらに 週間の値動き / 資金の流れ / 来週のシナリオ / 30日以内の重要日程

方針:
  * 数字は本文に書かれた文字列だけを使う。読み取れなければ「不明」にする(補完や推測はしない)。
  * 読み取れない部分は捨てずに、本文(Markdown)のまま折りたたみで出す。
  * 見出しの書き方(## / **太字** / 番号つき / 「:」つき)は問わない。
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- 見出し

SECTION_PATTERNS = [
    ("long_schedule", r"(?:今後)?30\s*日(?:以内|間)?の?(?:重要)?日程|重要日程|30\s*日以内"),
    ("scenarios", r"(?:来週の)?シナリオ|上振れ.*下振れ"),
    ("flows", r"資金の流れ|資金フロー|投資部門別"),
    ("weekly", r"週間の値動き|今週の値動き|週間騰落|週間"),
    ("calendar", r"カレンダー(?:の)?(?:変更|更新|登録)?(?:なし|あり|は?ありません)?"),
    ("levels", r"(?:注目する)?価格の節目|節目|注目する価格|次の注目の節目.*|注目の節目.*"),
    ("review", r"前回の答え合わせ|答え合わせ.*"),
    ("news", r"材料の読み方|材料の見方|ニュースの読み方|材料"),
    ("assets", r"5\s*資産(?:の現在地)?|資産の現在地|現在地"),
    ("points", r"(?:今日の|今週の)?要点"),
    ("summary", r"(?:今日の|今週の)?ひとこと要約|ひとこと"),
    ("current", r"今日の時事.*|今週の.*時事.*|時事・社会情勢.*"),
    ("schedule", r"次の予定|今後3\s*日|3\s*日以内|直近の予定|予定"),
]
CORE = ("points", "assets", "news", "levels", "schedule", "calendar")
WEEKLY_KEYS = ("weekly", "flows", "scenarios", "long_schedule")

_NUM_PREFIX = re.compile(r"^(?:\d{1,2}\s*[.．)）、]|[①-⑩]|[A-Ea-e]\s*[.．)）])\s*")
_BOLD_HEAD = re.compile(r"^\*\*(.+?)\*\*\s*(.*)$")


def _classify(title: str):
    t = title.strip().strip("*").strip()
    t = _NUM_PREFIX.sub("", t).strip()
    t = re.sub(r"[:：]\s*$", "", t).strip()
    for key, pat in SECTION_PATTERNS:
        if re.match(r"^(?:" + pat + r")(?:\s*[（(][^)）]*[)）])?\s*(?:[:：].*)?$", t) or \
           re.match(r"^(?:" + pat + r")(?=[\s（(:：]|$)", t):
            return key, t
    # 「前回の答え合わせと注目する価格の節目」のように前置きが付く見出し
    if re.search(r"価格の節目|注目する価格", t):
        return "levels", t
    # 「5資産の現在地と週間騰落」(12/26〜の土曜) のように後ろに語が続く見出し
    if re.match(r"^(?:5\s*資産|資産の現在地)", t):
        return "assets", t
    return None, t


def parse_heading(line: str):
    """見出し行なら (key|None, タイトル, 同じ行の続き, '#の数' or 0, 太字か) を返す。"""
    raw = line.rstrip()
    if not raw.strip() or raw.startswith("    ") or raw.startswith("\t"):
        return None
    s = raw.strip()
    if s.startswith(("- ", "* ", "• ", "・", "|", ">")):
        return None
    hashes = 0
    m = re.match(r"^(#{1,6})\s*(.*)$", s)
    if m:
        hashes, s = len(m.group(1)), m.group(2)
    s_nonum = _NUM_PREFIX.sub("", s)
    bold = _BOLD_HEAD.match(s_nonum)
    if bold:
        key, title = _classify(bold.group(1))
        rest = bold.group(2).strip()
        # 「**今日の要点(3行):** 本文…」の本文は続きとして残す。見出しだけの太字行は rest が空。
        return key, title, rest, hashes, True
    if hashes:
        key, title = _classify(s_nonum)
        return key, title, "", hashes, False
    # 装飾なしの短い見出し行 (例: 「今日の要点(3行)」)
    if len(s_nonum) <= 30:
        key, title = _classify(s_nonum)
        if key:
            return key, title, "", 0, False
    return None


# ---------------------------------------------------------------- 共通の小物

def strip_md(s: str) -> str:
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"\1", s)
    return s.strip()


_BULLET = re.compile(r"^\s*(?:[-*•・]|\d{1,2}[.．)）]|[①-⑩])\s+")


def _unbullet(line: str) -> str:
    return _BULLET.sub("", line, count=1).strip()


def logical_items(lines: list[str]) -> list[str]:
    """箇条書き(とその字下げ行)を1項目にまとめる。箇条書きでない行はそれぞれ1項目。"""
    items: list[str] = []
    cur = None
    for ln in lines:
        if not ln.strip():
            cur = None
            continue
        if ln.lstrip().startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            items.append("\x00TABLE\x00" + "\x01".join(cells))
            cur = None
            continue
        if _BULLET.match(ln) and not ln.startswith(("    ", "\t")):
            cur = _unbullet(ln)
            items.append(cur)
        elif ln.startswith(("  ", "\t")) and items and cur is not None and not _BULLET.match(ln):
            items[-1] += " " + ln.strip()
            cur = items[-1]
        elif ln.startswith(("  ", "\t")) and _BULLET.match(ln) and items:
            # 入れ子の箇条書きは親の項目に追記 (改行で区切る)
            items[-1] += "\n" + _unbullet(ln)
        else:
            items.append(ln.strip())
            cur = None
    return items


def _table_cells(item: str):
    if item.startswith("\x00TABLE\x00"):
        return item[len("\x00TABLE\x00"):].split("\x01")
    return None


def is_table_header(cells) -> bool:
    j = " ".join(cells)
    return bool(re.search(r"資産|終値|前日比|日付|時刻|イベント|ニュース|材料|強気|弱気|区分|確度", j)) and not re.search(r"\d{1,3}(?:,\d{3})+|\d+\.\d+", j)


def _in_text(text: str, s: str) -> bool:
    if not s:
        return True
    if s in text:
        return True
    body = s.lstrip("+-")
    sign = s[0] if s[0] in "+-" else ""
    alts = [body] if not sign else [sign + body, "−" + body if sign == "-" else "＋" + body, "－" + body if sign == "-" else "+" + body, "▲" + body if sign == "-" else "+" + body]
    return any(a in text for a in alts) or (not sign and body in text)


# ---------------------------------------------------------------- 5資産

ASSETS = [
    ("日経225", r"日経\s*(?:平均|225)|Nikkei\s*225|Nikkei|N225"),
    ("金", r"金(?![利融属曜額])(?:先物|価格|相場)?|ゴールド|Gold|XAU"),
    ("ナスダック100", r"ナスダック\s*100|Nasdaq\s*-?\s*100|NASDAQ\s*-?\s*100|NQ|ナスダック|Nasdaq|NASDAQ"),
    ("原油", r"原油|WTI"),
    ("ビットコイン", r"ビットコイン|BTC|Bitcoin"),
]
SIGNS_NEG = "-−－▲△"
SIGNS_POS = "+＋"
NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
PCT_SIGNED = re.compile(r"(?<![\d/.,])([" + re.escape(SIGNS_POS + SIGNS_NEG) + r"])\s*(" + NUM + r")\s*(?:%|％)")
PCT_WORD = re.compile(r"(?<![\d/.,+\-−－▲△])(" + NUM + r")\s*(?:%|％)\s*(安|下落|下げ|低下|減|高|上昇|上げ|増)")
CHG_SIGNED = re.compile(r"(?<![\d/.,])([" + re.escape(SIGNS_POS + SIGNS_NEG) + r"])\s*(\$)?(" + NUM + r")(?!\d)(?!\s*(?:%|％))\s*(円|ドル|USD)?")
LEVEL = re.compile(r"(?<![\d/.,+\-−－▲△])(\$|US\$|USD\s*)?(" + NUM + r")(?!\d)(?![/\d])\s*(円|ドル|USD)?(?!\s*(?:%|％|月|日|時|週|年|営業日|bp|兆|億|万|倍))")


def _norm_sign(ch: str) -> str:
    return "-" if ch in SIGNS_NEG else "+"


def _pick_level(text: str):
    for m in LEVEL.finditer(text):
        num = m.group(2)
        digits = re.sub(r"\D", "", num)
        if "," not in num and "." not in num and len(digits) < 3:
            continue
        # 「11/21」「10:30」のような日付・時刻は除く
        tail = text[m.end():m.end() + 1]
        if tail == ":":
            continue
        pre = (m.group(1) or "")
        unit = m.group(3) or ""
        shown = ("$" if pre.strip().startswith(("$", "US$")) else ("USD " if pre.strip() == "USD" else "")) + num + unit
        return {"text": shown, "num": float(num.replace(",", "")), "unit": ("円" if unit == "円" else "ドル" if (unit in ("ドル", "USD") or pre.strip()) else "")}
    return None


def _row_from_text(label: str, rest: str, source: str) -> dict:
    row = {"label": label, "value": "", "change": "", "dir": "flat", "note": "", "unknown": False,
           "chgUnknown": False, "num": None, "unit": ""}
    lv = _pick_level(rest)
    if lv:
        row["value"], row["num"], row["unit"] = lv["text"], lv["num"], lv["unit"]
    pm = PCT_SIGNED.search(rest)
    if pm:
        sg = _norm_sign(pm.group(1))
        row["change"] = f"{sg}{pm.group(2)}%"
        row["dir"] = "dn" if sg == "-" else "up"
    else:
        pw = PCT_WORD.search(rest)
        if pw:
            sg = "-" if pw.group(2) in ("安", "下落", "下げ", "低下", "減") else "+"
            row["change"] = f"{sg}{pw.group(1)}%"
            row["dir"] = "dn" if sg == "-" else "up"
        else:
            cm = CHG_SIGNED.search(rest)
            if cm:
                sg = _norm_sign(cm.group(1))
                row["change"] = f"{sg}{cm.group(2) or ''}{cm.group(3)}{cm.group(4) or ''}"
                row["dir"] = "dn" if sg == "-" else "up"
    if "休場" in rest:
        row["note"] = "休場・前営業日" if "前営業日" in rest else "休場"
    nm = re.search(r"[（(]([^)）]*(?:\d{1,2}[:/]\d{1,2}|終値|時点|取得|JST|前営業日)[^)）]*)[)）]", rest)
    if nm and not row["note"]:
        row["note"] = nm.group(1).strip()
    if not row["value"] and not row["change"]:
        row["unknown"] = True
    elif "不明" in rest and not row["change"]:
        row["chgUnknown"] = True
    # 本文に無い文字列は出さない
    for k in ("value", "change"):
        if row[k]:
            core = re.sub(r"^(?:US\$|\$|USD\s*)", "", row[k])
            core = re.sub(r"(円|ドル|USD)$", "", core)
            if not _in_text(source, core):
                row[k] = ""
    if not row["value"] and not row["change"]:
        row["unknown"] = True
        row["note"] = ""
    return row


def _match_asset(text: str):
    for name, pat in ASSETS:
        m = re.match(r"^\**\s*(?:" + pat + r")\s*(?:[（(][^)）]*[)）])?\s*\**\s*[:：|\-–—]?\s*(.*)$", text)
        if m:
            # 「ナスダック」だけの行を100と見なすのは許容、ただし他資産の語頭に引っかからないよう長い語を優先済み
            return name, m.group(1)
    return None


def parse_assets(lines: list[str], source: str):
    items = logical_items(lines)
    rows: dict[str, dict] = {}
    used: set[int] = set()
    header = None
    for idx, it in enumerate(items):
        cells = _table_cells(it)
        if cells is not None:
            if is_table_header(cells):
                header = [strip_md(c) for c in cells]
                continue
            label, rest = cells[0], " ".join(cells[1:])
            text = strip_md(label) + " " + strip_md(rest)
            ma = _match_asset(strip_md(label))
            if ma:
                name = ma[0]
                rest = " ".join(cells[1:])
            else:
                continue
        else:
            text = strip_md(it).replace("\n", " ")
            ma = _match_asset(it.replace("\n", " ").strip()) or _match_asset(text)
            if not ma:
                continue
            name, rest = ma
            rest = strip_md(rest)
        if name in rows:
            continue
        row = _row_from_text(name, rest, source)
        # 週間騰落の列があれば、前日比とは別に持たせる(土曜の「5資産の現在地と週間騰落」)
        if cells is not None and header:
            wi = next((i for i, h in enumerate(header) if "週間" in h), None)
            di = next((i for i, h in enumerate(header) if "前日比" in h), None)
            if wi is not None and wi < len(cells):
                wk = strip_md(cells[wi]).strip()
                row["week"] = wk
                pm = PCT_SIGNED.search(wk)
                sg = _norm_sign(pm.group(1)) if pm else ("-" if wk.startswith(("-", "−", "－")) else "+")
                row["weekDir"] = "flat" if not re.search(r"\d", wk) else ("dn" if sg == "-" else "up")
            if di is not None and di < len(cells):
                dv = strip_md(cells[di]).strip()
                row["day"] = dv
                pm = PCT_SIGNED.search(dv)
                if pm:
                    sg = _norm_sign(pm.group(1))
                    row["change"] = f"{sg}{pm.group(2)}%"
                    row["dir"] = "dn" if sg == "-" else "up"
        rows[name] = row
        used.add(idx)
    out = []
    for name, _ in ASSETS:
        out.append(rows.get(name) or {"label": name, "value": "", "change": "", "dir": "flat", "note": "",
                                      "unknown": True, "chgUnknown": False, "num": None, "unit": ""})
    return out, used, items


def asset_supplement(lines: list[str]) -> dict:
    """5資産のカードに入らない参考行と、表の下の注記を原文のまま集める。"""
    _, used, items = parse_assets(lines, "\n".join(lines))
    refs = []
    notes = []
    header = None
    for idx, it in enumerate(items):
        c = _table_cells(it)
        if c is not None:
            if is_table_header(c):
                header = [strip_md(x) for x in c]
                continue
            if idx in used:
                continue
            label = strip_md(c[0])
            values = []
            for j, cell in enumerate(c[1:], 1):
                cell = strip_md(cell)
                if not cell:
                    continue
                h = header[j] if header and j < len(header) else ""
                if j > 1 and h and not re.search(r"取得時点|出典|時点", h):
                    values.append(h + " " + cell)
                else:
                    values.append(cell)
            refs.append({"label": label, "values": values})
        elif idx not in used:
            note = re.sub(r"^(?:注記|注)\s*[:：]?\s*$", "", strip_md(it).strip())
            if note:
                notes.append(it.replace("\n", " "))
    return {"refs": refs, "notes": notes}


# ---------------------------------------------------------------- 材料

TAG_RE = re.compile(r"[【\[（(]\s*(確定|観測・報道|観測|報道|推測|推定)\s*[】\]）)]")
BULL_RE = re.compile(r"^(?:強気に読む(?:なら|場合|と)?|強気の読み|強気(?:シナリオ|材料)?|買い材料|ブル)\s*[:：、,]?\s*")
BEAR_RE = re.compile(r"^(?:弱気に読む(?:なら|場合|と)?|弱気の読み|弱気(?:シナリオ|材料)?|売り材料|ベア)\s*[:：、,]?\s*")


def _tag_norm(t: str) -> str:
    if t in ("確定",):
        return "確定"
    if t in ("推測", "推定"):
        return "推測"
    return "観測"


def _find_tag(text: str):
    m = TAG_RE.search(text)
    if m:
        return _tag_norm(m.group(1)), (text[:m.start()] + text[m.end():]).strip()
    return "", text


def parse_news(lines: list[str]):
    body = "\n".join(lines)
    if re.search(r"新規材料なし|新しい材料(?:は)?(?:なし|ありません)", body) and not re.search(r"強気|弱気", body):
        return {"none": True, "items": [], "noneText": strip_md(body).strip()}
    # 表形式 (材料 | 強気 | 弱気 | 区分)
    table_rows = [logical for logical in logical_items(lines) if _table_cells(logical) is not None]
    if table_rows:
        head = None
        items = []
        for tr in table_rows:
            cells = _table_cells(tr)
            if head is None and any(re.search(r"強気", c) for c in cells) and any(re.search(r"弱気", c) for c in cells):
                head = cells
                continue
            if head is None:
                continue
            d = dict(zip(head, cells))
            title = bull = bear = tag = ""
            for h, v in d.items():
                if re.search(r"強気", h):
                    bull = v
                elif re.search(r"弱気", h):
                    bear = v
                elif re.search(r"区分|確度|種別|タグ", h):
                    tag = _tag_norm(strip_md(v).strip("【】[]()（） ")) if v.strip() else ""
                elif not title:
                    title = v
            t2, title = _find_tag(title)
            items.append({"title": strip_md(title), "tag": tag or t2, "body": [], "bull": bull, "bear": bear})
        if items:
            return {"none": False, "items": items}
    items = []
    cur = None
    target = None  # 'bull' | 'bear' | 'body'

    def new_item(title, lvl_hint=""):
        nonlocal cur, target
        tag, t = _find_tag(title)
        cur = {"title": strip_md(t).strip("：: "), "tag": tag, "body": [], "bull": "", "bear": ""}
        items.append(cur)
        target = "body"

    def handle_bb(plain):
        nonlocal target
        mb, me = BULL_RE.match(plain), BEAR_RE.match(plain)
        if not (mb or me):
            return False
        if cur is None:
            new_item("")
        if mb:
            rest = plain[mb.end():]
            split = re.search(r"[／/；;。]?\s*(?=弱気に読む|弱気[:：])", rest)
            if split and split.start() > 0:
                cur["bull"] = rest[:split.start()].strip(" 。;；／/")
                bear_rest = rest[split.end():]
                cur["bear"] = BEAR_RE.sub("", bear_rest, count=1).strip()
                target = "bear"
            else:
                cur["bull"] = rest.strip()
                target = "bull"
        else:
            cur["bear"] = plain[me.end():].strip()
            target = "bear"
        return True

    for ln in lines:
        if not ln.strip() or ln.lstrip().startswith("|"):
            continue
        indented = ln.startswith(("  ", "\t"))
        txt = _unbullet(ln.strip())
        plain = strip_md(txt)
        # 同じ行に強気/弱気が並ぶ形: 強気に読むなら…／弱気に読むなら…
        if handle_bb(plain):
            continue
        # 見出し的な行 = 新しい材料
        is_head = bool(re.match(r"^#{2,6}\s", ln.strip())) or bool(re.match(r"^\*\*[^*]+\*\*\s*[:：]?\s*$", txt)) \
            or (not indented and (_BULLET.match(ln) is not None) and cur is None) \
            or (not indented and _BULLET.match(ln) is not None and (re.match(r"^(?:\d{1,2}[.．)）]|[①-⑩])\s", ln.strip()) is not None or re.match(r"^(?:\d{1,2}[.．)）]|[①-⑩])\s", txt) is not None)) \
            or (not indented and bool(TAG_RE.search(plain)) and target in (None, "body", "bull", "bear") and not (cur and not cur["bull"] and not cur["bear"] and not cur["body"]))
        if is_head and not (indented and cur is not None):
            t = re.sub(r"^#{2,6}\s*", "", txt)
            new_item(t)
            # 太字見出しの後ろに本文が続く場合 (**タイトル:** 事実…)
            m = re.match(r"^\*\*(.+?)\*\*\s*[:：]?\s*(.+)$", t)
            if m and m.group(2).strip():
                tag, tt = _find_tag(m.group(1))
                cur["title"] = strip_md(tt).strip("：: ")
                cur["tag"] = cur["tag"] or tag
                if not handle_bb(strip_md(m.group(2).strip())):
                    cur["body"].append(m.group(2).strip())
            continue
        if cur is None:
            new_item(txt)
            continue
        tag, t2 = _find_tag(txt)
        if tag and not cur["tag"]:
            cur["tag"] = tag
            txt = t2
        if target == "bull":
            cur["bull"] += (" " if cur["bull"] else "") + strip_md(txt)
        elif target == "bear":
            cur["bear"] += (" " if cur["bear"] else "") + strip_md(txt)
        else:
            cur["body"].append(txt)
    items = [i for i in items if i["title"] or i["body"] or i["bull"] or i["bear"]]
    return {"none": not items, "items": items}


# ---------------------------------------------------------------- 節目

DOWN_KW = re.compile(r"割っ?た|割れ|割る|割り込|割込|下回|下抜|下割|ブレイクダウン|切っ?た|切れ|下落した|下がっ?た|割った")
UP_KW = re.compile(r"回復|超え|上回|上抜|突破|戻し|奪回|復帰|上放れ|ブレイクアウト|上がっ?た|届いた")
PRICE = re.compile(r"(?<![\d/.,])(\$|US\$)?(" + NUM + r")(?!\d)\s*(円|ドル|USD|ポイント|pt|\$)?(?!\s*(?:%|％|月|日|時|週|年|営業日|bp))")
SUBJECTS = [("日経225", r"日経(?:平均|225)|日経"), ("金", r"金(?![利融属曜額])|ゴールド|XAU"), ("ナスダック100", r"ナスダック\s*100|ナスダック|Nasdaq\s*100|Nasdaq"),
            ("原油", r"原油|WTI"), ("ビットコイン", r"ビットコイン|BTC"), ("ドル円", r"ドル円")]


def _subject(text: str):
    for name, pat in SUBJECTS:
        m = re.search(pat, text)
        if m:
            return name, m.group(0)
    return "", ""


def _blank_subjects(cl: str) -> str:
    """「日経225」「ナスダック100」の数字を価格と取り違えないよう、主語の語を空白にして価格を探す。"""
    out = cl
    for _, pat in SUBJECTS:
        out = re.sub(pat, lambda m: " " * len(m.group(0)), out)
    return out


_LEVEL_SPLIT = re.compile(r"(?<!\d),(?!\d{3})|[、。;；／]|(?<=\d),(?!\d)")


def _level_clauses(text: str):
    """括弧内では区切らず、区切り記号も残して元の文を復元できるようにする。"""
    opens = "（(【[「『"
    closes = "）)】]」』"

    def split(protect: bool):
        out = []
        depth = 0
        start = 0
        matches = {m.start(): m for m in _LEVEL_SPLIT.finditer(text)}
        for i, ch in enumerate(text):
            if protect and ch in opens:
                depth += 1
            elif protect and ch in closes:
                depth = max(0, depth - 1)
            if i in matches and depth == 0:
                part = text[start:i].strip()
                if part:
                    out.append({"text": part, "sep": ch})
                elif out:
                    out[-1]["sep"] = ch
                start = i + 1
        part = text[start:].strip()
        if part:
            out.append({"text": part, "sep": ""})
        return out

    depth = 0
    balanced = True
    for ch in text:
        if ch in opens:
            depth += 1
        elif ch in closes:
            depth -= 1
            if depth < 0:
                balanced = False
    if depth:
        balanced = False
    return split(balanced)


def _split_top(text: str, seps: str):
    """最上位の区切りだけで分割する。"""
    out, depth, start = [], 0, 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "（(【[「『":
            depth += 1
        elif ch in "）)】]」』":
            depth = max(0, depth - 1)
        hit = None
        if depth == 0:
            for sep in seps.split("|"):
                if text.startswith(sep, i):
                    hit = sep
                    break
        if hit:
            out.append(text[start:i].strip())
            i += len(hit)
            start = i
        else:
            i += 1
    out.append(text[start:].strip())
    return out


def _outside_level_brackets(text: str) -> str:
    out = []
    depth = 0
    for ch in text:
        if ch in "（(【[「『":
            depth += 1
            out.append(" ")
        elif ch in "）)】]」』":
            depth = max(0, depth - 1)
            out.append(" ")
        else:
            out.append(" " if depth else ch)
    return "".join(out)


def _norm_unit(pm) -> str:
    unit = pm.group(3) or ""
    pre = pm.group(1) or ""
    return "円" if unit == "円" else ("ドル" if (unit in ("ドル", "USD", "$") or pre) else unit)


_SEC_PRICE = re.compile(
    r"(?P<desc>"
    r"(?:(?:\d{1,2}/\d{1,2}|\d{1,2}月\d{1,2}日|\d{1,2}日|今日|本日|昨日|前日|今週|前週|直近|金曜|月曜)の?"
    r"(?:日足|終値|寄)?(?:安値|高値|終値|始値)?の?)"
    r"|(?:\d+日(?:移動平均|線)の?)"
    r"|(?:金曜の大阪夜間終値)?"
    r")?(?P<approx>約)?"
    r"(?P<price>(?:\$|US\$)?(?:" + NUM + r")(?:円|ドル|USD|ポイント|pt)?)"
    r"(?P<after>の大台|前後|近辺)?"
    r"(?P<paren>(?:[（(](?:[^（()）]|[（(][^（()）]*[)）])*[)）])?)"
)

_SEC_PREFIXES = [
    (r"(?:さらに|そのさらに)?その下(?:の目安|値)?は", "dn"),
    (r"(?:さらに|その)?下値(?:の)?(?:目安|メド|めど)は", "dn"),
    (r"さらに下は", "dn"),
    (r"下は", "dn"),
    (r"下値は", "dn"),
    (r"(?:さらに|そのさらに)?その上(?:の目安)?は", "up"),
    (r"(?:さらに|その)?上値(?:の)?(?:目安|メド|めど)は", "up"),
    (r"さらに上は", "up"),
    (r"上は", "up"),
    (r"上値は", "up"),
    (r"その先の上値(?:の)?(?:目安|メド)は", "up"),
    (r"その先の下値(?:の)?(?:目安|メド)は", "dn"),
    (r"その先(?:の目安)?は", "inherit"),
    (r"次(?:の目安)?は", "inherit"),
    (r"さらに", "inherit"),
]

_SEC_SUFFIXES = [
    (r"(?:が|は|を)(?:次の)?上値(?:の)?(?:目安|メド|めど|確認点)(?:となる|になる)?", "up"),
    (r"(?:が|は|を)(?:次の)?下(?:値)?(?:の)?(?:目安|メド|めど|確認点)(?:となる|になる)?", "dn"),
    (r"に定着すれば上値追い", "up"),
    (r"(?:が|は)次の(?:目安|メド|めど|確認点|節目)(?:となる|になる)?", "inherit"),
    (r"(?:が|は)(?:目安|メド|めど)", "inherit"),
]


def _secondary_levels(clause: str, inherited: str):
    """方向が明確な副次的な価格だけを返す。解釈できなければ None。"""
    s = clause.strip()
    tag = ""
    tm = re.search(r"(【[^【】]*】)$", s)
    if tm:
        tag = tm.group(1)
        s = s[:tm.start()].strip()

    direction = None
    explicit = False
    prefix = ""
    for pat, dr in _SEC_PREFIXES:
        m = re.match(pat, s)
        if m:
            prefix = m.group(0)
            s = s[m.end():].strip()
            direction = inherited if dr == "inherit" else dr
            explicit = dr != "inherit"
            break

    s = re.sub(r"(?:で|であり)$", "", s).strip()

    suffix_dir = None
    suffix = ""
    # 長い語尾を優先し、価格列全体に一致する語尾を探す
    candidates = []
    for pat, dr in _SEC_SUFFIXES:
        for m in re.finditer(r"(?:" + pat + r")$", s):
            candidates.append((m.start(), m.end(), dr))
    if candidates:
        candidates.sort(key=lambda x: x[0])
        a, b, dr = candidates[0]
        suffix = s[a:b]
        s = s[:a].strip()
        suffix_dir = inherited if dr == "inherit" else dr
        if direction and suffix_dir and direction != suffix_dir:
            return None
        if dr != "inherit":
            direction = dr
            explicit = True
        elif not direction:
            direction = suffix_dir

    if not prefix and not suffix:
        return None
    if direction not in ("up", "dn"):
        return None

    # 「その下は下値60,290円…と59,787円…」のような重複した方向の語
    labeled = []
    for part in _split_top(s, "と|や|および|及び|・|、"):
        lm = re.match(r"^(下値|上値)(?:の|は)?\s*(?=(?:約)?(?:\$|US\$)?\d)", part)
        if lm:
            ld = "dn" if lm.group(1) == "下値" else "up"
            if ld != direction:
                return None
            part = part[lm.end():]
        labeled.append(part)
    # 元の区切りを保つため、変更があった場合だけ再結合する
    original_parts = _split_top(s, "と|や|および|及び|・|、")
    if labeled != original_parts:
        s = "と".join(labeled)

    parsed = _secondary_prices(s)
    if not parsed:
        return None

    if direction == "dn":
        label = "次の下値の目安"
    else:
        label = "次の上値の目安"
    if suffix in ("に定着すれば上値追い",):
        label = "定着すれば上値追い"
    out = []
    for p in parsed:
        detail = ""
        if p["desc"]:
            detail = p["desc"].removesuffix("の")
        paren = p["paren"]
        if paren:
            inner = paren[1:-1].strip()
            detail = (detail.rstrip("の") + "・" + inner) if detail else inner
        if p["after"]:
            detail = (detail + p["after"]) if p["after"] != "の大台" else (detail + ("・" if detail else "") + "大台")
        text = f"{label}({detail})" if detail else label
        if tag:
            text += tag
        out.append({**p, "dir": direction, "text": text})
    return out


def _secondary_prices(s: str):
    parts = _split_top(s, "と|や|および|及び|・|、")
    # 「、」区切りの並列は呼び出し側でまとめる
    out = []
    for part in parts:
        part = part.strip()
        if not part:
            return None
        m = _SEC_PRICE.fullmatch(part)
        if not m:
            return None
        desc = m.group("desc") or ""
        # 日付だけの接頭辞は価格の説明として曖昧なので採用しない
        if desc and not re.search(r"安値|高値|終値|始値|移動平均|日線", desc):
            return None
        pm = PRICE.fullmatch(m.group("price"))
        if not pm:
            return None
        num = pm.group(2)
        digits = re.sub(r"\D", "", num)
        if "," not in num and "." not in num and len(digits) < 3:
            return None
        pre = pm.group(1) or ""
        shown = ("$" if pre else "") + num + (pm.group(3) or "")
        out.append({
            "price": shown,
            "shown": shown,
            "num": float(num.replace(",", "")),
            "unit": _norm_unit(pm),
            "desc": desc,
            "approx": m.group("approx") or "",
            "after": m.group("after") or "",
            "paren": m.group("paren") or "",
        })
    return out


def _direction_fits(p: dict, ref: dict, context: list[dict]) -> bool:
    if p["unit"] != ref["key"][1]:
        return False
    direction = p["dir"]
    same = [c for c in context if c["key"] == ref["key"] and c["rung"]["dir"] == direction]
    refs = [c["rung"] for c in same] if same else [ref["rung"]]
    # 参照する直近の同じ方向の節目と比べる。連鎖する副次水準はその直前を基準にする。
    base = ref["rung"]
    if base["dir"] != direction:
        base = refs[-1]
    n = p["num"]
    if base["num"] <= 0 or n <= 0:
        return False
    ratio = n / base["num"]
    if ratio < 0.67 or ratio > 1.5:
        return False
    return n > base["num"] if direction == "up" else n < base["num"]


def _join_level_parts(parts: list[dict]) -> str:
    s = ""
    for i, p in enumerate(parts):
        s += p["text"]
        sep = p["sep"]
        if i < len(parts) - 1:
            s += sep or " "
        elif sep == "。":
            s += "。"
    return s.strip()


def _supplementary_level_sentence(sentence: list[dict]) -> bool:
    """現在・過去の状況説明や、上下どちらにもなり得る補足は、節目のはしごに入れない。"""
    text = _join_level_parts(sentence)
    out = _outside_level_brackets(text).strip().rstrip("。")
    out = re.sub(r"【.*$", "", out).strip()
    # 答え合わせの明示的な記号付き記録は従来どおり
    if "→" in text:
        return False

    first = _outside_level_brackets(sentence[0]["text"]).strip()
    # 先物などの観測値を述べたあとに、確認したい点を続ける補足文
    if re.match(r"^(?:(?:日経225|ナスダック100|BTC|ビットコイン|原油|金)\s*[:：]\s*)?(?:CME[^、]*|夜間(?:の)?先物|先物)(?:は|が)", first):
        if len(sentence) > 1 and re.search(r"\d.*(?:円|ドル|[\d,])(?:で|だった|でした|となり|となっており)$", first):
            if not re.search(r"たら|れば|なら", first):
                return True
    # 別市場の終値などを現状として述べる文。最初の価格が節目ではない
    if re.search(r"(?:取引を終え|取引を終了|で引けた|で終えた|引けた)", first):
        if re.search(r"(?:下回|上回|割|超え|回復)", first):
            return True

    # 最初の価格そのものではなく、別の観測値を主語付きで示す文
    prefix_subj = re.match(
        r"^(?:(?:日経225|ナスダック100|BTC|ビットコイン|原油|金)\s*[:：]\s*)?"
        r"(?:CME[^、]*?|夜間(?:の)?先物|先物|現物|SQ値|SQ)(?:は|が)",
        first,
    )
    if prefix_subj:
        rest = first[prefix_subj.end():]
        # 「先物で」ではなく、先物自体の値を説明している場合
        observed = re.search(r"(?:下回って|上回って|割って|超えて).*(?:おり|いる|いた|た$)", rest)
        both = re.search(r"(?:上回る|上抜ける|回復する|超える)か(?:下回る|割る|下抜ける)", rest)
        if observed or both:
            return True

    if re.search(r"(?:上回る|上抜ける|回復する|超える)か(?:下回る|割る|下抜ける)", out):
        return True
    if re.search(r"未回復|回復していない|回復できていない", first):
        # 将来の条件ではなく、現在の状態を述べた文
        if not re.search(r"たら|れば|なら", first):
            return True

    # 「48,468ドルを上回った。」などの過去の事実だけを述べる文
    if re.search(r"(?:上回った|下回った|割った|割り込んだ|回復した|超えた|上抜けた|下抜けた|突破した)$", first):
        return True
    return False


def parse_levels(lines: list[str], assets: list[dict]):
    items = logical_items(lines)
    # 「前回の答え合わせ」の行は節目のはしごに混ぜず、上に振り返りとして出す
    review = []
    kept = []
    for it in items:
        t0 = strip_md(it).lstrip("-・ ").strip()
        if re.match(r"^(?:節目の答え合わせ|シナリオ条件の達成状況|時事のその後|前回の答え合わせ|答え合わせ)", t0):
            review.append(it.replace("\n", " "))
        else:
            kept.append(it)
    items = kept
    groups: dict[tuple, dict] = {}
    order = []
    other = []
    supplementary_keys = []
    for it in items:
        if _table_cells(it) is not None:
            c = _table_cells(it)
            if is_table_header(c):
                continue
            it = " ".join(c)
        text = strip_md(it).replace("\n", " ")
        why = ""
        wm = re.search(r"[（(]((?:根拠|理由|目安)[^)）]*)[)）]", text)
        if wm:
            why = wm.group(1).strip()
            text = (text[:wm.start()] + text[wm.end():]).strip()
        # 「日経225: 」のような頭の主語
        head_subject, head_word = _subject(text[:12])
        records = _level_clauses(text)
        sent_start = 0
        for idx, rec in enumerate(records):
            if rec["sep"] in ("。", ";", "；") or idx == len(records) - 1:
                sentence = records[sent_start:idx + 1]
                if _supplementary_level_sentence(sentence):
                    for part in sentence:
                        part["force_note"] = True
                sent_start = idx + 1
        found_any = False
        subj_name, subj_word = head_subject, head_word
        for rec in records:
            cl = rec["text"]
            pm = PRICE.search(_blank_subjects(cl))
            if not pm:
                continue
            num = pm.group(2)
            digits = re.sub(r"\D", "", num)
            if "," not in num and "." not in num and len(digits) < 3:
                continue
            direction_text = cl
            # 括弧内の説明だけで方向を決めないよう、括弧内で句読点があった場合は括弧外を見る
            if re.search(r"[（(【][^）)】]*[、。;；／][^）)】]*[）)】]", cl):
                direction_text = _outside_level_brackets(cl)
            d_m, u_m = DOWN_KW.search(direction_text), UP_KW.search(direction_text)
            if not d_m and not u_m:
                continue
            if d_m and u_m:
                direction = "dn" if d_m.start() < u_m.start() else "up"
            else:
                direction = "dn" if d_m else "up"
            s2, w2 = _subject(cl[:pm.start()])
            if s2:
                subj_name, subj_word = s2, w2
            unit = pm.group(3) or ""
            pre = pm.group(1) or ""
            shown = ("$" if pre else "") + num + unit
            nunit = "円" if unit == "円" else ("ドル" if (unit in ("ドル", "USD", "$") or pre) else unit)
            rest = cl[pm.end():]
            # 「59,262〜59,661円」のように単位が範囲の末尾にしかない場合は、その単位を使う
            if not unit and not pre:
                range_end = re.match(r"\s*[〜～~]\s*(?:" + NUM + r")\s*(円|ドル|USD|ポイント|pt)", rest)
                if range_end:
                    ru = range_end.group(1)
                    nunit = "ドル" if ru == "USD" else ru
            cond = re.sub(r"^[をがはにで]\s*", "", rest).strip()
            rung = {"dir": direction, "price": shown, "num": float(num.replace(",", "")), "text": cond or cl, "why": why}
            # 価格の前にある説明も、主語だけの場合を除いて残す
            before = cl[:pm.start()].strip()
            rec.update({"rung": rung, "before": before})
            key = (subj_name or subj_word or "", nunit)
            if key not in groups:
                groups[key] = {"subject": subj_word and subj_name or subj_word or "", "asset": subj_name, "unit": nunit, "rungs": [], "current": None}
                order.append(key)
            groups[key]["rungs"].append(rung)
            rec["key"] = key
            found_any = True
        if not found_any:
            if text.strip():
                other.append(it.replace("\n", " "))
            continue

        parsed = [rec for rec in records if "rung" in rec]
        context = list(parsed)
        last = None
        i = 0
        while i < len(records):
            rec = records[i]
            if "rung" in rec:
                last = rec
                before = rec.get("before", "")
                if before and not _redundant_level_prefix(before, rec["key"][0]):
                    prefix = _level_prefix_description(before, rec["key"][0])
                    rec["rung"]["lead"] = prefix.removesuffix("の")
                elif before.startswith("参考"):
                    qualifier = "参考"
                    if "先物" in before:
                        qualifier += "・先物"
                    rec["rung"]["lead"] = qualifier
                i += 1
                continue

            # 主語の後ろにある最初の文も、明示された方向なら後続の同じ資産に結び付ける
            ref = last or parsed[0]
            clause = rec["text"]
            subj_prefix = ""
            sm = re.match(r"^([^:：]{1,24})[:：]\s*", clause)
            if sm:
                sn, _ = _subject(sm.group(1))
                if sn:
                    clause = clause[sm.end():]
                    subj_prefix = sn
            if not last and subj_prefix and subj_prefix != ref["key"][0]:
                i += 1
                continue

            # 読点で続く価格の列や、行末の「と、」「、」をまとめる
            end = i
            merged = clause
            if re.match(r"^(?:その下|その上|さらに下|さらに上|その先|次(?:の目安)?は|さらに|上値は|下値は)", clause):
                while end + 1 < len(records) and "rung" not in records[end + 1] and records[end]["sep"] in ("、", ","):
                    nxt = records[end + 1]["text"]
                    if re.search(r"(?:と|や|および|及び|・)$", merged):
                        candidate = merged + nxt
                    elif _secondary_prices(nxt) or _secondary_list_tail(nxt):
                        candidate = merged + "と" + nxt
                    else:
                        break
                    if not (_secondary_levels(candidate, ref["rung"]["dir"]) or
                            (_partial_secondary(candidate, ref["rung"]["dir"]))):
                        break
                    merged = candidate
                    end += 1

            secondary = _secondary_levels(merged, ref["rung"]["dir"])
            if secondary:
                target = ref["key"]
                if not last:
                    wanted = secondary[0]["dir"]
                    matching = [c for c in parsed if c["key"] == target and c["rung"]["dir"] == wanted]
                    if matching:
                        ref = matching[0]
                ok = all(_direction_fits(p, ref, context) for p in secondary)
                # 無指定の文頭副次水準は、同じ資産の主語が明確な場合だけ
                if not last:
                    asset_hint = subj_prefix or head_subject
                    if not asset_hint or asset_hint != target[0]:
                        ok = False
                existing = groups[target]["rungs"]
                if any(any(abs(p["num"] - r["num"]) < 1e-9 for r in existing) for p in secondary):
                    ok = False
                if len({p["num"] for p in secondary}) != len(secondary):
                    ok = False
                if ok:
                    added = []
                    for p in secondary:
                        r = {"dir": p["dir"], "price": p["approx"] + p["price"], "num": p["num"], "text": p["text"], "why": why}
                        existing.append(r)
                        added.append(r)
                    for j in range(i, end + 1):
                        records[j]["done"] = True
                    # カンマで分かれた最初の節だけが副次水準でない場合に備える
                    furthest = max(added, key=lambda r: r["num"]) if added[0]["dir"] == "up" else min(added, key=lambda r: r["num"])
                    last = {"rung": furthest, "key": target, "secondary": True}
                    records[end]["secondary_ref"] = last
                    context.append(last)
                    i = end + 1
                    continue

            # 直前の条件文に読点で続く説明は、その節目の説明につなげる
            if i > 0 and records[i - 1].get("sep") in ("、", ","):
                prev = records[i - 1]
                attach = None
                if "rung" in prev and not prev.get("before_failed"):
                    attach = prev["rung"]
                elif prev.get("secondary_ref"):
                    attach = prev["secondary_ref"]["rung"]
                elif prev.get("continuation"):
                    attach = prev["continuation"]
                if attach is not None:
                    prev_text = prev["text"]
                    if re.search(r"(?:と|ば|たら|だら|り|が|ので|で|て|て、|までは|から)$", prev_text) or prev.get("continuation"):
                        # 別資産の説明を前の節目につなげない
                        sn, _ = _subject(rec["text"][:16])
                        if not sn or sn == (prev.get("key") or last or ref)["key"][0]:
                            attach["text"] += "、" + rec["text"]
                            rec["done"] = True
                            rec["continuation"] = attach
                            rec["continuation_key"] = prev.get("key") or prev.get("continuation_key")
            i += 1

        # 残りはすべて、同じ資産のカードに文章として残す。
        # 文の途中や先頭だけを切り取ると読みにくい場合は、元の一文全体を表示する。
        current_ref = parsed[0]["key"]
        sentences = []
        start = 0
        for idx, rec in enumerate(records):
            if rec["sep"] in ("。", ";", "；") or idx == len(records) - 1:
                sentences.append(records[start:idx + 1])
                start = idx + 1
        previous_note_target = None
        for sent in sentences:
            sentence_refs = [rec["key"] for rec in sent if "rung" in rec]
            sentence_refs += [rec["secondary_ref"]["key"] for rec in sent if rec.get("secondary_ref")]
            target = sentence_refs[0] if sentence_refs else current_ref
            sm = re.match(r"^([^:：]{1,24})[:：]", sent[0]["text"])
            if sm:
                sn, _ = _subject(sm.group(1))
                if sn and (not sentence_refs or sn != target[0]):
                    matching_keys = [k for k in groups if k[0] == sn and any(c["key"] == k for c in parsed)]
                    if not sentence_refs or sn != current_ref[0]:
                        target = matching_keys[0] if matching_keys else ("other" if sn != current_ref[0] else current_ref)

            missing = [j for j, rec in enumerate(sent) if "rung" not in rec and not rec.get("done")]
            if missing:
                show = sent
                first = missing[0]
                if missing == list(range(first, len(sent))):
                    show = sent[first:]
                note = _join_level_parts(show)
                if target == "other":
                    other.append(note)
                else:
                    notes = groups[target].setdefault("notes", [])
                    if previous_note_target == target and notes and notes[-1].endswith("。"):
                        notes[-1] += note
                    else:
                        notes.append(note)
                previous_note_target = target
            else:
                previous_note_target = None
            if sentence_refs:
                current_ref = sentence_refs[-1]
            elif target != "other":
                current_ref = target

        # 既存の節目と同じ価格について、確認事項だけを述べた重複節は全文を注記にする。
        for sent in sentences:
            textual = _join_level_parts(sent)
            if "→" in textual:
                continue
            for rec in sent:
                r = rec.get("rung")
                if not r or not r.get("lead"):
                    continue
                if not re.search(r"(?:できるか|られるか|かどうか)", r["text"]):
                    continue
                others = [q for q in groups[rec["key"]]["rungs"] if q is not r and q["num"] == r["num"] and q["dir"] == r["dir"]]
                if others:
                    for part in sent:
                        part["force_note"] = True
                    break

        # 補足の状況説明だけをはしごから外す。既存の正しい副次水準は変更しない。
        for sent in sentences:
            if not sent[0].get("force_note"):
                continue
            bad = [rec for rec in sent if "rung" in rec]
            if not bad:
                continue
            full = _join_level_parts(sent)
            if wm and wm.group(0) not in full:
                # 抽出した根拠・理由がこの文にあった場合は元の表記を戻す
                original_parts = _level_clauses(strip_md(it).replace("\n", " "))
                if len(original_parts) == len(records):
                    indices = [next(j for j, r in enumerate(records) if r is part) for part in sent]
                    candidate = _join_level_parts([original_parts[j] for j in indices])
                    if wm.group(0) in candidate:
                        full = candidate
            target = bad[0]["key"]
            for rec in bad:
                if rec["key"] not in supplementary_keys:
                    supplementary_keys.append(rec["key"])
            for rec in bad:
                gs = groups[rec["key"]]["rungs"]
                groups[rec["key"]]["rungs"] = [r for r in gs if r is not rec["rung"]]
            g = groups[target]
            notes = g.setdefault("notes", [])
            fragments = [n for n in notes if full in n]
            if fragments or any(full in n for n in other):
                continue
            replaced = False
            # 一文の後半だけが既存注記になっている場合は、全文に置き換える
            for j in range(1, len(sent)):
                frag = _join_level_parts(sent[j:])
                if not frag:
                    continue
                for ni, n in enumerate(notes):
                    if n == frag or n.endswith(frag):
                        notes[ni] = n[:-len(frag)] + full
                        replaced = True
                        break
                if replaced:
                    break
            if not replaced:
                notes.append(full)

    # 補足を外して空になったはしごは、同じ資産の別のはしごへ注記を移す。
    for key in list(order):
        g = groups[key]
        if g["rungs"] or not any(k == key for k in supplementary_keys):
            continue
        candidates = [k for k in order if k != key and groups[k]["rungs"] and k[0] == key[0] and (not key[1] or not k[1] or k[1] == key[1])]
        ns = g.get("notes", [])
        if candidates:
            groups[candidates[0]].setdefault("notes", []).extend(ns)
        else:
            other.extend(ns)
        del groups[key]
        order.remove(key)

    # 現在値 (5資産の本文にある数字だけを使う)
    byname = {a["label"]: a for a in assets}
    for key in order:
        g = groups[key]
        a = byname.get(g["asset"])
        if a and a.get("num") is not None and (not g["unit"] or not a.get("unit") or g["unit"] == a["unit"]):
            g["current"] = {"text": a["value"], "num": a["num"]}
        if g["asset"] == "":
            g["asset"] = ""
    return {"groups": [groups[k] for k in order], "other": other, "review": review}


def _secondary_list_tail(text: str) -> bool:
    return _secondary_levels(text, "up") is not None or _secondary_levels(text, "dn") is not None


def _partial_secondary(text: str, inherited: str) -> bool:
    t = re.sub(r"(?:と|や|および|及び|・)$", "", text).strip()
    return t != text and _secondary_levels(t, inherited) is not None


def _level_prefix_description(before: str, subject: str) -> str:
    s = before.strip()
    m = re.match(r"^(?:参考[:：]\s*)?([^:：]{1,30})[:：]\s*", s)
    if m:
        sn, _ = _subject(m.group(1))
        if sn == subject or s.startswith("参考"):
            s = s[m.end():].strip()
    for name, pat in SUBJECTS:
        if name == subject:
            m = re.match(r"^(?:" + pat + r")(?:(?:先物)?(?:は|が)|\s+)?\s*", s)
            if m and m.group(0):
                s = s[m.end():].strip()
            break
    return s.strip()


def _redundant_level_prefix(before: str, subject: str) -> bool:
    s = _level_prefix_description(before, subject)
    return not s or s in ("さらに", "また", "そして")


# ---------------------------------------------------------------- 予定

DATE_RE = re.compile(
    r"^(?:(?P<rel>今夜|今日|明日|明朝|明後日|今朝|あす)|(?:(?P<y>\d{4})[/年-])?(?P<m>\d{1,2})[/月](?P<d>\d{1,2})日?)"
    r"\s*(?:[（(](?P<dow>[日月火水木金土])(?:曜)?[)）])?\s*"
    r"(?:[〜～~－–—-]\s*(?:(?:\d{4}[/年-])?(?P<em>\d{1,2})[/月])?(?P<ed>\d{1,2})日?"
    r"\s*(?:[（(](?P<edow>[日月火水木金土])(?:曜)?[)）])?\s*)?"
    r"(?:(?P<t1>\d{1,2}:\d{2})(?:\s*[〜~–\-]\s*(?P<t2>\d{1,2}:\d{2}))?|(?P<allday>終日|時刻未定|未定))?\s*[:：\-–—]?\s*(?P<rest>.*)$"
)


DATE_RE_SINGLE = re.compile(
    r"^(?:(?P<rel>今夜|今日|明日|明朝|明後日|今朝|あす)|(?:(?P<y>\d{4})[/年-])?(?P<m>\d{1,2})[/月](?P<d>\d{1,2})日?)"
    r"\s*(?:[（(](?P<dow>[日月火水木金土])(?:曜)?[)）])?\s*"
    r"(?:(?P<t1>\d{1,2}:\d{2})(?:\s*[〜~–\-]\s*(?P<t2>\d{1,2}:\d{2}))?|(?P<allday>終日|時刻未定|未定))?\s*[:：\-–—]?\s*(?P<rest>.*)$"
)


_SCHEDULE_NEXT_DATE = re.compile(
    r"\s*(?:/|／)\s*(?=(?:\d{4}[/年-])?\d{1,2}[/月]\d{1,2}日?\s*[（(][日月火水木金土](?:曜)?[)）])"
)


def _schedule_items(lines: list[str]) -> list[str]:
    out = []
    for it in logical_items(lines):
        if _table_cells(it) is not None:
            out.append(it)
            continue
        # 小見出しの下にある入れ子の予定は、それぞれ独立した予定として扱う
        pieces = it.split("\n")
        if len(pieces) > 1 and _schedule_heading(pieces[0]):
            out.append(pieces[0])
            pieces = pieces[1:]
            chunks = pieces
        else:
            chunks = [it]
        for chunk in chunks:
            plain = strip_md(chunk)
            if not DATE_RE.match(plain):
                out.append(chunk)
                continue
            start = 0
            depth = 0
            cuts = []
            matches = {m.start() + len(m.group(0)) - len(m.group(0).lstrip()): m for m in _SCHEDULE_NEXT_DATE.finditer(chunk)}
            for i, ch in enumerate(chunk):
                if ch in "（(【[「『":
                    depth += 1
                elif ch in "）)】]」』":
                    depth = max(0, depth - 1)
                elif depth == 0 and i in matches and ch in "/／":
                    cuts.append(matches[i])
            for m in cuts:
                left = chunk[start:m.start()].strip()
                if left:
                    out.append(left)
                start = m.end()
            if chunk[start:].strip():
                out.append(chunk[start:].strip() if cuts else chunk)
    return out


def _schedule_heading(it: str) -> str:
    t = it.strip()
    m = re.fullmatch(r"(?:\*\*(.+?)\*\*|#{1,6}\s+(.+?))\s*[:：]?", t)
    if not m:
        return ""
    title = (m.group(1) or m.group(2) or "").strip().rstrip(":：").strip()
    if not title or DATE_RE.match(title):
        return ""
    return strip_md(title)


def parse_schedule(lines: list[str]):
    body = "\n".join(lines)
    items = []
    for it in _schedule_items(lines):
        heading = _schedule_heading(it) if _table_cells(it) is None else ""
        if heading:
            items.append({"date": "", "dow": "", "time": "", "title": heading, "raw": it, "heading": True})
            continue
        c = _table_cells(it)
        if c is not None:
            if is_table_header(c):
                continue
            it = " ".join(x for x in c if x)
        txt = strip_md(it).replace("\n", " ").strip()
        if not txt:
            continue
        m = DATE_RE.match(txt)
        if m and m.group("ed") and m.group("rel"):
            m = DATE_RE_SINGLE.match(txt)
        if m:
            date = m.group("rel") or f"{int(m.group('m'))}/{int(m.group('d'))}"
            time = m.group("t1") or ""
            if m.group("t2"):
                time += "〜" + m.group("t2")
            if not time and m.group("allday"):
                time = m.group("allday")
            title = m.group("rest").strip()
            if not time:
                tm = re.match(r"^(\d{1,2}:\d{2})(?:\s*[〜~–\-]\s*(\d{1,2}:\d{2}))?\s*[:：\-–—]?\s*(.*)$", title)
                if tm:
                    time = tm.group(1) + ("〜" + tm.group(2) if tm.group(2) else "")
                    title = tm.group(3).strip()
            entry = {"date": date, "dow": m.group("dow") or "", "time": time, "title": title or txt, "raw": it.replace("\n", " ")}
            if m.groupdict().get("ed"):
                entry["endDate"] = (f"{int(m.group('em'))}/" if m.group("em") else "") + str(int(m.group("ed"))) + ("" if m.group("em") else "日")
                entry["endDow"] = m.group("edow") or ""
            items.append(entry)
        else:
            items.append({"date": "", "dow": "", "time": "", "title": txt, "raw": it.replace("\n", " ")})
    none = (not items) or (len(items) == 1 and re.search(r"^(?:なし|予定なし|該当なし|特になし)", items[0]["title"]) is not None)
    return {"none": bool(none), "items": [] if none else items}


# ---------------------------------------------------------------- 土曜

UP_SC = re.compile(r"^(?:\**)(?:上振れ(?:シナリオ)?|強気シナリオ|アップサイド)")
DN_SC = re.compile(r"^(?:\**)(?:下振れ(?:シナリオ)?|弱気シナリオ|ダウンサイド)")


def _scenario_pair(plain: str):
    m = re.match(r"^(.*?)[:：]\s*↑\s*(.+?)\s*[/／]\s*↓\s*(.+)$", plain)
    if m and m.group(1).strip():
        return {"title": m.group(1).strip(), "up": m.group(2).strip(), "down": m.group(3).strip()}
    m = re.match(r"^(?:→\s*)?上振れ(?:なら|の場合|時)?\s*[:：]?\s*(.+?)\s*[/／]\s*下振れ(?:なら|の場合|時)?\s*[:：]?\s*(.+)$", plain)
    if m and plain.lstrip().startswith("→"):
        return {"title": "まとめ", "up": m.group(1).strip(), "down": m.group(2).strip()}
    return None


def parse_scenarios(lines: list[str]):
    pairs = []
    pair_rest = []
    paired_lines = set()
    for idx, ln in enumerate(lines):
        if not ln.strip():
            continue
        plain = strip_md(_unbullet(ln.strip()))
        pair = _scenario_pair(plain)
        if pair:
            pairs.append(pair)
            paired_lines.add(idx)
        else:
            pair_rest.append(strip_md(ln))
    if pairs:
        cards = []
        for pair in pairs:
            for kind, label in (("up", "上振れ"), ("down", "下振れ")):
                cards.append({"kind": kind, "title": label, "sub": pair["title"], "lines": [pair[kind]]})
        # 混在する旧形式の行も取り込めるよう、残りがあれば別途保持する
        return {"cards": cards, "rest": pair_rest, "pairs": pairs}

    cards = []
    cur = None
    rest = []
    for ln in lines:
        if not ln.strip():
            continue
        s = _unbullet(ln.strip()) if not ln.lstrip().startswith("#") else re.sub(r"^#+\s*", "", ln.strip())
        plain = strip_md(s)
        # 1行に上振れ・下振れが並ぶとき
        parts = re.split(r"(?=(?<![\w])下振れ(?:シナリオ)?\s*[:：])", plain) if (UP_SC.match(plain) and re.search(r"下振れ(?:シナリオ)?\s*[:：]", plain)) else [plain]
        for part in parts:
            kind = "up" if UP_SC.match(part) else ("down" if DN_SC.match(part) else "")
            if kind:
                m = re.match(r"^(上振れ(?:シナリオ)?|下振れ(?:シナリオ)?|強気シナリオ|弱気シナリオ|アップサイド|ダウンサイド)\s*(?:[（(]([^)）]*)[)）])?\s*[:：]?\s*(.*)$", part)
                title = m.group(1) if m else ("上振れシナリオ" if kind == "up" else "下振れシナリオ")
                body = (m.group(3) if m else "").strip()
                cur = {"kind": kind, "title": title, "sub": (m.group(2) or "") if m else "", "lines": [body] if body else []}
                cards.append(cur)
            elif cur is not None:
                cur["lines"].append(part)
            else:
                rest.append(part)
    ok = {c["kind"] for c in cards} >= {"up", "down"}
    return {"cards": cards if ok else [], "rest": rest if ok else [strip_md(l) for l in lines if l.strip()]}


# ---------------------------------------------------------------- 全体

def parse(markdown: str):
    """新形式なら構造を、そうでなければ None を返す。"""
    text = (markdown or "").replace("\r\n", "\n")
    lines = text.split("\n")
    sections = []
    preamble = []
    cur = None
    rec_level = None  # 認識した見出しが # 形式なら、その段数
    for ln in lines:
        h = parse_heading(ln)
        # 番号付き太字の未知の見出しは「その他」の区切りにする(前の節に混ぜない)
        if h and not h[0] and h[4] and re.match(r"^(?:#{1,6}\s*)?(?:\*\*)?\s*\d{1,2}\s*[.．)）、]", ln.strip()):
            h = ("other",) + tuple(h[1:])
        # 装飾なしの行(例: 本文の「カレンダー変更なし」)は、すでに同じ節が始まっていれば本文として扱う
        if h and h[0] and not h[3] and not h[4] and cur is not None and any(x["key"] == h[0] for x in sections):
            h = None
        if h and h[0]:
            key, title, rest, hashes, bold = h
            if hashes and (rec_level is None or hashes < rec_level):
                rec_level = hashes if rec_level is None else min(rec_level, hashes)
            cur = {"key": key, "title": title, "lines": [rest] if rest else []}
            sections.append(cur)
            continue
        if h and not h[0] and h[3] and rec_level is not None and h[3] <= rec_level and sections:
            cur = {"key": "other", "title": h[1], "lines": [h[2]] if h[2] else []}
            sections.append(cur)
            continue
        if cur is None:
            preamble.append(ln)
        else:
            cur["lines"].append(ln)
    keys = [s["key"] for s in sections]
    if "points" not in keys or sum(1 for k in set(keys) if k in CORE and k != "points") < 2:
        return None
    # 同じ種類が2回出たら、後のものは「その他」にまわす
    seen = set()
    for s in sections:
        if s["key"] != "other" and s["key"] in seen:
            s["key"] = "other"
        seen.add(s["key"])
    for s in sections:
        while s["lines"] and not s["lines"][0].strip():
            s["lines"].pop(0)
        while s["lines"] and not s["lines"][-1].strip():
            s["lines"].pop()
    by = {s["key"]: s for s in sections if s["key"] != "other"}
    src = {k: "\n".join(v["lines"]) for k, v in by.items()}
    out = []
    assets_rows = None
    if "assets" in by:
        assets_rows, _, _ = parse_assets(by["assets"]["lines"], src["assets"])
    for s in sections:
        k = s["key"]
        d = {"key": k, "title": s["title"], "md": "\n".join(s["lines"]).strip()}
        L = s["lines"]
        if k == "points":
            items = [i for i in logical_items(L) if _table_cells(i) is None]
            pts = [i.replace("\n", " ") for i in items]
            if len(pts) == 1:
                sents = _sentences(pts[0])
                if len(sents) >= 2:
                    pts = sents
            d["lines"] = pts
        elif k == "assets":
            d["assets"] = assets_rows
            supplementary = asset_supplement(L)
            if supplementary["refs"]:
                d["assetRefs"] = supplementary["refs"]
            if supplementary["notes"]:
                d["assetNotes"] = supplementary["notes"]
        elif k == "news":
            d["news"] = parse_news(L)
        elif k == "levels":
            d["levels"] = parse_levels(L, assets_rows or [])
        elif k in ("schedule", "long_schedule"):
            d["schedule"] = parse_schedule(L)
        elif k == "calendar":
            d["text"] = " / ".join(strip_md(_unbullet(x)) for x in L if x.strip())
        elif k == "weekly":
            rows, used, items = parse_assets(L, d["md"])
            found = [r for r in rows if not r["unknown"]]
            d["assets"] = found
            rest_lines = [it.replace("\n", " ") for i, it in enumerate(items) if i not in used and _table_cells(it) is None]
            d["rest"] = rest_lines if found else []
        elif k == "scenarios":
            d["scenarios"] = parse_scenarios(L)
        out.append(d)
    pre = "\n".join(preamble).strip()
    return {"preamble": pre, "sections": out}


def _sentences(text: str):
    from summary import split_sentences
    return split_sentences(text)


def headline(v2) -> str:
    for s in v2["sections"]:
        if s["key"] == "points" and s.get("lines"):
            return strip_md(s["lines"][0])
    return ""


def validate(v2) -> list[str]:
    """ルーティンが後で確認できるよう、気になる点を文字列で返す。"""
    warn = []
    keys = [s["key"] for s in v2["sections"]]
    for need in ("points", "assets", "news", "levels", "schedule", "calendar"):
        if need not in keys:
            warn.append(f"見出しが見つからない: {need}")
    other = [s["title"] for s in v2["sections"] if s["key"] == "other"]
    if other:
        warn.append("未対応の見出し(本文のまま表示): " + " / ".join(other))
    for s in v2["sections"]:
        if s["key"] == "points" and len(s.get("lines", [])) != 3:
            warn.append(f"要点が3行ではない({len(s.get('lines', []))}行)")
        if s["key"] == "assets" and all(a["unknown"] for a in s["assets"]):
            warn.append("5資産がすべて不明(書式が読み取れていない可能性)")
        if s["key"] == "news" and not s["news"]["none"] and not any(i["bull"] or i["bear"] for i in s["news"]["items"]):
            warn.append("材料の強気/弱気が読み取れていない")
        if s["key"] == "levels" and not s["levels"]["groups"]:
            warn.append("節目の「割ったら/回復したら」が読み取れていない(本文のまま表示)")
    return warn
