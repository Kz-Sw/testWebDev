#!/usr/bin/env python3
"""txt2mdx v2 — 縦書きエッセイ下書き (.txt) を Astro 用 TateContent (.mdx) に変換する。

使い方:
  python3 txt2mdx.py draft.txt --check
  python3 txt2mdx.py draft.txt --frontmatter za-1.mdx -o preview.mdx
  python3 txt2mdx.py draft.txt --numeric --check     # 数字の注マーカーを使う旧式ドラフト用

ドラフト側構文 (.txt):
  %% key: value            → frontmatter に追加（テンプレートの同名キーより優先）
  ((key))                  → 注マーカー（出現順に番号化）。注の定義は @key・本文
  @key・本文               → 注の定義（新方式）
  @key[+N]・本文           → 注の直前に Spacer len={N} を入れ、本文の位置に縦に合わせる
  三[+N]・本文             → 同じ（漢数字の注。--numeric 指定時）
  一・本文 / 二.・本文      → 注の定義（旧方式。--numeric 指定時のみ （一） 等の引用を認識）
  [{漢字|ルビ}] / 漢字[{ルビ}] → ルビ
  漢字（﹅﹅）              → 圏点（点の数だけ直前の文字を強調）
  〔ひらがな〕（﹅﹅）        → 圏点（基字を明示）
  ~'本能に従うべき'~        → 圏点（中の文字すべてに点）
  {*章題*}                 → <div class="chapter">
  #### 〜 ####             → <blockquote class="quote">（一行でも複数行でも可）
  :: 漢文行                 → <span class="kanbun">（送り＝直後のカタカナ、返り点＝レ・一二三四五）
                              連続する :: 行（間の空行を含む）は 1 つの span にまとまる。
                              ほかの行が来たところで閉じる
                              複数字をまとめる場合: [司馬牛憂|ヘテ||7]
                              同じ行に [{読み|ルビ}] と {{rule:N}} を書ける（1 行に収める）
  [漢字|送り|返り|位置]      → 漢文の明示形（位置は省略可）
  {{sp:N}} / {{rule:N}}    → <Spacer len={N} /> / <Rule len={N} />
  [+N]                     → 単独行で <Spacer len={N} />（注の [+N] と同じ書き方）
  ＊＊＊ / ***             → 場面転換 <Spacer len={8} />
  [img:path|alt|幅|位置]    → <Img ... />
  {{audio}}                → 音声プレイヤーブロック。src は frontmatter の audio.src から取る
  {{audio:/path.mp3}}      → 同上（パスを直接指定）
  ~~…~~                    → <span class="small">…</span>
  **強調**                 → <strong>強調</strong>
  >> で始まる段落          → <p class="gothic">
  ! で始まる段落           → <p>（字下げなし）
  空行区切りの段落          → <p class="indent">…<br />…</p>
  < で始まる行             → 生 HTML / JSX としてそのまま出力（1行）
  <<< 〜 >>>               → 間の行をすべて生の HTML / JSX として出力（複数行・カスタムレイアウト用）
  :::split top 65          → 上の半分を 65%（縦書きでは grid の列＝上下方向）
  :::split bottom 35       → 下の半分を 35%
  :::split 65              → top 65 と同じ
  :::split 3:2             → 上:下 = 3:2
  :::split                 → 比率は CSS の既定値
  :::split 〜 === 〜 :::   → half-split ブロック。=== の前後が左右（上下）の半分。
                              英字を含む場合は horizontal クラスを付ける（横書き）
  行末の \\               → 改行せず次の行と連結（ルビが行をまたぐ場合に使う）
  [Intro] 等の歌詞ブロック   → 出力から除外（空行まで）
  ※… / #Notes…            → ドラフト専用として除外
  #End                     → この行以降はドラフトメモとして無視

.mdx 側の構文（<TateContent> 内で手書きした要素を残す）:
  {/* pin */} … {/* /pin */}  → この間の行は再生成時も保持される（変換が上書きしない）
    例:
      {/* pin */}
      <Spacer len={10} />
      <div class="chapter">第二章</div>
      {/* /pin */}
    配置: pin は直前の生成行（錨）の直後に入る。錨の文言が変わった場合は
          前の固定位置の後に配置し、警告を出す。
    注意: pin は対で書く／pin の中に pin を入れない／<TateContent> の内側に書く。
    半割り（half-split）も pin の中に丸ごと入れる。

--check は対応表と問題を報告して終了する。変換漏れ（\\x01 が残る）がある場合は書き出さない。
"""

import argparse
import hashlib
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

DIGITS = "〇一二三四五六七八九"
KAN = r"[一二三四五六七八九十百〇]"
NOTE_HDR = re.compile(rf"^({KAN}+)(?:\[\+?(\d+(?:\.\d+)?)\])?\s*[.．]?\s*・\s*(.*)$")
ENTRY_KEY = re.compile(r"^@([A-Za-z0-9_一-鿿]+)(?:\[\+?(\d+(?:\.\d+)?)\])?\s*・?\s*(.*)$")
KEY_MARK = re.compile(r"\(\(([A-Za-z0-9_一-鿿]+)\)\)")
NUM_MARKER = re.compile(r"[（(]((?:\*?\d+\*?)|(?:[一二三四五六七八九十百〇]+))[）)]")
CHAPTER = re.compile(r"^\{\*(.+)\*\}$")
META = re.compile(r"^%%\s*([A-Za-z_][\w.]*)\s*:\s*(.*)$")
LYRIC = re.compile(r"^\[[^\]{}|:]+\]$")
SCENE = re.compile(r"^(?:＊{3}|\*{3})$")
SP = re.compile(r"^\{\{sp:([\d.]+)\}\}$")
RULE = re.compile(r"^\{\{rule:([\d.]+)\}\}$")
RULE_INLINE = re.compile(r"\{\{rule:([\d.]+)\}\}")
SP_PLUS = re.compile(r"^\[\+(\d+(?:\.\d+)?)\]$")
IMG = re.compile(r"^\[img:([^|\]]+)(?:\|([^|\]]*))?(?:\|([^|\]]*))?(?:\|([^|\]]*))?\]$")
RUBY_IN = re.compile(r"\[\{([^|}\]]+)\|([^}\]]+)\}\]")
RUBY_OUT = re.compile(r"([一-鿿々ー]+)\[\{([^}\]]+)\}\]")
BOUTEN = re.compile(r"([ぁ-ゖァ-ヶ一-鿿々ー]+)（([﹅﹆﹇﹈]+)）")
BOUTEN_EXPLICIT = re.compile(r"〔([^〔〕\n]+)〕（([﹅﹆﹇﹈]+)）")
BOUTEN_WRAP = re.compile(r"~'([^'\n]+)'~")
BOLD = re.compile(r"\*\*(.+?)\*\*")
SMALL = re.compile(r"~~(.+?)~~")
KBRACKET = re.compile(r"\[([^|{\[\]]+)\|([^|\[\]]*)(?:\|([^|\[\]]*))?(?:\|([^|\[\]]*))?\]")
FM_KEY = re.compile(r"^([A-Za-z_]\w*)\s*:")
MARKS = "レ一二三四五"
KANBUN_PARTICLES = "乎也矣哉焉耳"
PLACE = "\x01"

# テンプレート frontmatter から引き継がないキー（作品固有の識別情報・音声・画像）
FM_DROP = {"pubDate", "number", "heroTitle", "enTitle", "author", "enAuthor",
           "heroMedia", "audio", "description", "tags", "category", "draft", "title"}

DEFS = """export const Rule = ({ len = 5 }) => (
  <span class="rule" style={{ height: `${len}em` }}></span>
);

export const Spacer = ({ len = 5 }) => (
  <span class="spacer" style={{ width: `${len}em` }}></span>
);

export const K = ({ children, kaeri, okuri, len = 1 }) => {
  const isStacked = kaeri && kaeri.length > 1;
  return (
    <span class="kanbun-char">
      {children}
      {okuri && (
        <span class="okuri" style={{ top: `${len * 1.1}em` }}>{okuri}</span>
      )}
      {kaeri && (
        <span class={`kaeri${isStacked ? ' kaeri-stacked' : ''}`}>{kaeri}</span>
      )}
    </span>
  );
};"""

IMG_DEF = """export const Img = ({ src, alt = "", width = "100%", height = "auto", position = "center center", transform = "scale(1.0 1.0)", fit = "cover", margin = "0" }) => (
  <span class="mdx-img" style={{ width, height, transform, margin }}>
    <img src={src} alt={alt} style={{ objectFit: fit, objectPosition: position }} />
  </span>
);"""


POST_TEMPLATE = """%% title:
%% number:
%% pubDate:
%% author:
%% enAuthor:
%% heroTitle:
%% enTitle:
%% description:
%% category:
%% tags:
%% heroMedia.url:
%% heroMedia.alt:
%% audio.src:
%% draft: true

{*第一章*}

本文をここに書く。
"""


# ---------------------------------------------------------------- 数値変換

def kan(n: int) -> str:
    return "".join(DIGITS[int(d)] for d in str(n))


def kan_to_int(s: str) -> int:
    """一三=13（桁式）と 十五=15（進位式）の両方に対応。旧装飾（*1, 14*）も受理。"""
    s = s.replace("*", "")
    if s.isdigit():
        return int(s)
    total, cur = 0, 0
    for c in s:
        if c == "十":
            total += (cur or 1) * 10
            cur = 0
        elif c == "百":
            total += (cur or 1) * 100
            cur = 0
        elif c == "〇":
            cur = cur * 10
        else:
            cur = cur * 10 + DIGITS.index(c)
    return total + cur


def _is_kan(c):
    return bool(c) and ("\u4e00" <= c <= "\u9fff" or c == "々")


def _is_kata(c):
    return bool(c) and "\u30a1" <= c <= "\u30f6"


def q(s: str) -> str:
    return s.replace('"', "&quot;")


# ---------------------------------------------------------------- 注の分離

def read_sections(lines):
    """(title_lines, body_lines, entries, extras) に分割する。"""
    first_blank = next((i for i, l in enumerate(lines) if not l.strip()), len(lines))
    title = lines[:first_blank]
    rest = lines[first_blank:]

    hdr = [i for i, l in enumerate(rest) if NOTE_HDR.match(l) or ENTRY_KEY.match(l)]
    if not hdr:
        return title, rest, [], []

    body = rest[:hdr[0]]
    entries, extras = [], []
    cur = None
    for l in rest[hdr[0]:]:
        s = l.strip()
        # 歌詞ブロックの見出し（[Intro] 等）。ルビ [{…}] とは区別する
        if l.startswith(("※", "#Notes")) or LYRIC.match(s):
            extras.append(l)
            cur = None
            continue
        m = NOTE_HDR.match(l)
        e = ENTRY_KEY.match(l)
        if m:
            cur = {"num": kan_to_int(m.group(1)), "offset": m.group(2), "lines": [m.group(3)]}
            entries.append(cur)
        elif e:
            cur = {"key": e.group(1), "offset": e.group(2), "lines": [e.group(3)]}
            entries.append(cur)
        elif cur is not None:
            cur["lines"].append(l)
        elif s:
            extras.append(l)
    extras = [l for l in extras if l.strip()]
    return title, body, entries, extras


def renumber_keys(body, entries):
    """((key)) を出現順に番号化。再引用は最初の番号を引き継ぐ。"""
    new_body = list(body)
    key_num, order = {}, []

    def sub(m):
        k = m.group(1)
        if k not in key_num:
            key_num[k] = len(key_num) + 1
            order.append(k)
        return f"{PLACE}{key_num[k]}{PLACE}"

    for i, l in enumerate(new_body):
        new_body[i] = KEY_MARK.sub(sub, l)
    return new_body, order


def collect_markers(body):
    out = []
    for i, l in enumerate(body):
        for m in NUM_MARKER.finditer(l):
            out.append({"line": i, "raw": m.group(1), "value": kan_to_int(m.group(1))})
    return out


def renumber(body, markers):
    """数字マーカーを出現順に振り直し、プレースホルダに置き換える。"""
    new_body = list(body)
    val_num, mapping = {}, []
    for mk in markers:
        v = mk["value"]
        if v not in val_num:
            val_num[v] = len(val_num) + 1
        pos = val_num[v]
        pat = re.compile(r"[（(]" + re.escape(mk["raw"]) + r"[）)]")
        replaced = False
        for i, l in enumerate(new_body):
            if pat.search(l):
                new_body[i] = pat.sub(f"{PLACE}{pos}{PLACE}", l, count=1)
                replaced = True
                break
        mapping.append({"pos": pos, "old": mk["raw"], "line": mk["line"] + 1, "replaced": replaced})
    return new_body, mapping


# ---------------------------------------------------------------- インライン変換

def escape_braces(text: str) -> str:
    """MDX の JSX テキスト中で式として解釈される { } を文字列リテラルに退避する。"""
    return re.sub(r"[{}]", lambda m: "{'" + m.group(0) + "'}", text)


def ruby_only(text: str) -> str:
    text = RUBY_IN.sub(lambda m: f"<ruby>{m.group(1)}<rt>{m.group(2)}</rt></ruby>", text)
    text = RUBY_OUT.sub(lambda m: f"<ruby>{m.group(1)}<rt>{m.group(2)}</rt></ruby>", text)
    return text


def note_spans(text):
    """漢文行など ruby 変換を通らない行の注マーカーを span に変換する。"""
    return re.sub(rf"{PLACE}(\d+){PLACE}",
                  lambda m: f'<span class="note">（{kan(int(m.group(1)))}）</span>', text)


def bouten_sub(m):
    """点の数だけ直前の文字を強調する。前の部分は通常の文字として残す。"""
    base, dots = m.group(1), m.group(2)
    n = len(dots)
    if len(base) > n:
        head, tail = base[:-n], base[-n:]
    else:
        head, tail = "", base
    return f'{head}<ruby class="bouten">{tail}<rt>{dots}</rt></ruby>'


def convert_inline(text):
    text = BOLD.sub(r"<strong>\1</strong>", text)
    text = SMALL.sub(r'<span class="small">\1</span>', text)
    text = BOUTEN_WRAP.sub(lambda m: f'<ruby class="bouten">{m.group(1)}<rt>{"﹅" * len(m.group(1))}</rt></ruby>', text)
    text = BOUTEN_EXPLICIT.sub(lambda m: f'<ruby class="bouten">{m.group(1)}<rt>{m.group(2)}</rt></ruby>', text)
    text = BOUTEN.sub(bouten_sub, text)
    text = ruby_only(text)
    text = re.sub(rf"([ぁ-んァ-ヶ一-鿿々ー]){PLACE}(\d+){PLACE}",
                  lambda m: f'<ruby class="nt">{m.group(1)}<rt>（{kan(int(m.group(2)))}）</rt></ruby>',
                  text)
    text = re.sub(rf"{PLACE}(\d+){PLACE}",
                  lambda m: f'<span class="note">（{kan(int(m.group(1)))}）</span>', text)
    return escape_braces(text)


# ---------------------------------------------------------------- 漢文

def k_elem(kanji, okuri, kaeri, len_):
    attrs = []
    if okuri:
        attrs.append(f'okuri="{q(okuri)}"')
    if kaeri:
        attrs.append(f'kaeri="{q(kaeri)}"')
    if len_ is not None:
        attrs.append(f"len={{{len_}}}")
    joined = (" " + " ".join(attrs)) if attrs else ""
    return f"<K{joined}>{kanji}</K>"


def convert_kanbun(text):
    """:: 行の本文を <K> 要素列に変換する。ルビは呼び出し側で ruby_only 済み。"""
    out = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == "[":
            m = KBRACKET.match(text, i)
            if m:
                len_ = (m.group(4) or "").strip()
                if len_ and not re.fullmatch(r"\d+(?:\.\d+)?", len_):
                    print(f"⚠ 漢文の位置指定が数値ではありません: {len_}")
                    len_ = ""
                out.append(k_elem(m.group(1), (m.group(2) or "").strip(),
                                  (m.group(3) or "").strip(), len_ or None))
                i = m.end()
                continue
        if _is_kan(c):
            j = i + 1
            while j < n and _is_kan(text[j]) and text[j] not in KANBUN_PARTICLES:
                j += 1
            if j < n and _is_kata(text[j]):
                k = j + 1
                while k < n and _is_kata(text[k]):
                    k += 1
                krun = text[j:k]
                okuri, kaeri = krun, ""
                if krun.endswith("レ"):
                    okuri, kaeri = krun[:-1], "レ"
                p = k
                while p < n and text[p] in MARKS:
                    kaeri += text[p]
                    p += 1
                out.append(k_elem(text[i:j], okuri, kaeri, None))
                i = p
                continue
            # 送り仮名なし。末尾の返り点（一二三四五）を分離する
            t = j
            while t > i and text[t - 1] in MARKS:
                t -= 1
            if i < t < j:
                nxt = text[j] if j < n else ""
                if j >= n or (not _is_kan(nxt) and not _is_kata(nxt)) or nxt in KANBUN_PARTICLES:
                    out.append(k_elem(text[i:t], "", text[t:j], None))
                    i = j
                    continue
            out.append(text[i:j])
            i = j
            continue
        out.append(c)
        i += 1
    return "".join(out)


# ---------------------------------------------------------------- 本文

def img_tag(m):
    src, alt, width, pos = (g or "" for g in m.groups())
    attrs = [f'src="{q(src)}"']
    if alt:
        attrs.append(f'alt="{q(alt)}"')
    if width:
        attrs.append(f'width="{q(width)}"')
    if pos:
        attrs.append(f'position="{q(pos)}"')
    return f"<Img {' '.join(attrs)} />"


def fm_nested(text, top, sub):
    """frontmatter の top:\n  sub: 値 から値を読む（引用符は外す）。"""
    if not text:
        return ""
    m = re.search(rf"^{top}:\s*\n((?:[ \t]+.*\n?)*)", text, re.M)
    if not m:
        return ""
    for l in m.group(1).splitlines():
        sm = re.match(rf"^\s+{sub}:\s*(.*)$", l)
        if sm:
            return sm.group(1).strip().strip("\"'")
    return ""


AUDIO_RE = re.compile(r"^\{\{audio(?::([^}]+))?\}\}$")


def audio_lines(src, ind):
    """既存の音声プレイヤーと同じ形のブロック。src は frontmatter の audio.src から取る。"""
    title = (r"title={`<span class='title-main'>${heroTitle}</span>"
             r"<span class='title-author'>${author}</span>`}>")
    return [
        f'{ind}<div class="post-audio">',
        f'{ind}  <div class="audio-title">音声版</div>',
        f'{ind}  <tate-audio',
        f'{ind}    src="{q(src)}"',
        f'{ind}    style="--author-shift: 5em"',
        f'{ind}    {title}',
        f'{ind}  </tate-audio>',
        f'{ind}</div>',
    ]


SPLIT_OPEN = re.compile(r"^:::split(?:\s+(.+?))?\s*$")


def split_columns(spec):
    """:::split の比率 → grid-template-columns（縦書きでは列が上下方向になる）。
    top 65    → 上 65%（'65% 1fr'）
    bottom 35 → 下 35%（'1fr 35%'）
    65        → top 65 と同じ
    3:2       → 上:下 = 3:2（'3fr 2fr'）
    解釈できなければ None。"""
    if not spec:
        return None
    parts = spec.split()
    side = "top"
    if parts and parts[0] in ("top", "bottom"):
        side = parts[0]
        parts = parts[1:]
    if len(parts) != 1:
        print(f"⚠ :::split の比率を解釈できません: {spec}（例: top 65 / bottom 35 / 3:2）")
        return None
    v = parts[0]
    if re.fullmatch(r"\d+(?:\.\d+)?", v):
        return f"{v}% 1fr" if side == "top" else f"1fr {v}%"
    m = re.fullmatch(r"(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)", v)
    if m and side == "top":
        return f"{m.group(1)}fr {m.group(2)}fr"
    print(f"⚠ :::split の比率を解釈できません: {spec}（例: top 65 / bottom 35 / 3:2）")
    return None


def render_split(halves, ind, spec=None):
    """:::split → <div class="half-split">。上半分は half-top、下半分は half-bottom。
    英字を含む半分には horizontal クラスを付ける。< 行と [img:…] はそのまま出力する。"""
    cols = split_columns(spec)
    if cols:
        out = [f'{ind}<div class="half-split" style={{{{ gridTemplateColumns: "{cols}" }}}}>']
    else:
        out = [f'{ind}<div class="half-split">']
    names = ["half-top", "half-bottom"]
    for k, h in enumerate(halves):
        name = names[k] if k < len(names) else "half-part"
        text_lines = [l for l in h if l.strip() and not l.strip().startswith("<") and not IMG.match(l.strip())]
        cls = f"{name} horizontal" if is_horizontal("\n".join(text_lines)) else name
        out.append(f'{ind}  <div class="{cls}">')
        out.append(f'{ind}    <div class="half-inner">')
        pcls = "" if "horizontal" in cls else ' class="indent"'  # 本文と同じ段落クラス（縦書きのみ）
        para = []
        for line in h + [""]:
            t = line.strip()
            im = IMG.match(t) if t else None
            if t.startswith("<") or im or not t:
                if para:
                    out.append(f'{ind}    <p{pcls}>{"<br />".join(para)}</p>')
                    para = []
                if t.startswith("<"):
                    out.append(f"{ind}    {t}")
                elif im:
                    out.append(f"{ind}    {img_tag(im)}")
                continue
            para.append(convert_inline(t))
        if para:
            out.append(f'{ind}      <p{pcls}>{"<br />".join(para)}</p>')
        out.append(f"{ind}    </div>")
        out.append(f"{ind}  </div>")
    out.append(f"{ind}</div>")
    return out


def convert_body(body, audio_src=""):
    out = []
    in_quote = False
    block = []
    st = {"cls": "indent"}
    lyric = False
    raw_mode = False
    raw_start = None
    kbgrp = {"open": False, "pending": 0}  # 連続する :: 行を 1 つの kanbun span にまとめる
    split = None  # :::split ブロックの内容（halves のリスト）
    split_spec = None  # :::split の比率指定（例: 65 / 3:2）

    def ind():
        return "  " if in_quote else "    "

    def flush():
        if not block:
            return
        if block[-1].endswith("\\"):
            block[-1] = block[-1][:-1]
        joined = "<br />".join(convert_inline(x) for x in block)
        cls = st["cls"]
        if cls is None:
            out.append(f"{ind()}<p>{joined}</p>")
        else:
            out.append(f'{ind()}<p class="{cls}">{joined}</p>')
        block.clear()
        st["cls"] = "indent"

    def add(x):
        x = x.strip()
        if block and block[-1].endswith("\\"):
            # 行末の \ は改行なしで次の行に続ける（ルビが行をまたいでも変換される）
            block[-1] = block[-1][:-1] + x
            return
        if not block:
            st["cls"] = "indent"
            if x.startswith(">>"):
                st["cls"] = "gothic"
                x = x[2:]
            elif x.startswith("!"):
                st["cls"] = None
                x = x[1:]
        block.append(x)

    for ln_no, raw in enumerate(body, start=1):
        s = raw.strip()
        if raw_mode:
            if s == ">>>":
                raw_mode = False
            else:
                out.append(raw.rstrip())
            continue
        if split is not None:
            if s == ":::":
                out.extend(render_split(split, ind(), split_spec))
                split = None
            elif s == "===":
                split.append([])
            else:
                t = raw.strip()
                if t.startswith("####"):
                    t = t[4:].strip()
                if t.endswith("####"):
                    t = t[:-4].strip()
                split[-1].append(t)
            continue
        sp_open = SPLIT_OPEN.match(s)
        if sp_open:
            flush()
            split = [[]]
            split_spec = sp_open.group(1)
            continue
        if kbgrp["open"] and s and not s.startswith("::"):
            out.append(ind() + "</span>")
            kbgrp["open"] = False
            kbgrp["pending"] = 0
        if s == "<<<":
            flush()
            raw_mode = True
            raw_start = ln_no
            continue
        if lyric:
            if not s:
                lyric = False
            continue
        im = IMG.match(s)
        if im:
            flush()
            out.append(ind() + img_tag(im))
            continue
        spp = SP_PLUS.match(s)
        if spp:
            flush()
            out.append(f"{ind()}<Spacer len={{{spp.group(1)}}} />")
            continue
        if LYRIC.match(s):
            flush()
            lyric = True
            continue
        if s.startswith(("※", "#Notes")):
            continue
        if in_quote and s.endswith("####") and not s.startswith("####"):
            # 本文の末尾に閉じ記号がある行: 本文 ####
            text_part = s[:-4].strip()
            if text_part:
                add(text_part)
            flush()
            out.append("  </blockquote>")
            in_quote = False
            continue
        if s.startswith("####"):
            flush()
            inner = s.strip("#").strip()
            if len(s) > 8 and s.endswith("####") and inner:
                # 一行形式: #### 本文 ####
                out.append(f'  <blockquote class="quote">{convert_inline(inner)}</blockquote>')
            elif not in_quote:
                out.append('  <blockquote class="quote">')
                in_quote = True
                if inner:
                    add(inner)
            else:
                if inner:
                    add(inner)
                flush()
                out.append("  </blockquote>")
                in_quote = False
            continue
        if not s:
            flush()
            if kbgrp["open"]:
                kbgrp["pending"] += 1
            continue
        if s.startswith("::"):
            flush()
            i = ind()
            kb = RULE_INLINE.sub(lambda m: f"\x02{m.group(1)}\x02", s[2:])
            kb = note_spans(convert_kanbun(ruby_only(kb)))
            kb = re.sub(r"\x02([\d.]+)\x02", lambda m: f"<Rule len={{{m.group(1)}}} />", kb)
            if not kbgrp["open"]:
                out.append(f'{i}<span class="kanbun">')
                kbgrp["open"] = True
            out.extend([""] * kbgrp["pending"])
            kbgrp["pending"] = 0
            out.append(f"{i}  {kb}")
            continue
        if s.startswith("<"):
            flush()
            out.append(ind() + s)
            continue
        m = CHAPTER.match(s)
        if m:
            flush()
            out.append(f'{ind()}<div class="chapter">{convert_inline(m.group(1))}</div>')
            continue
        if SCENE.match(s):
            flush()
            out.append(f"{ind()}<Spacer len={{8}} />")
            continue
        am = AUDIO_RE.match(s)
        if am:
            flush()
            src = am.group(1) or audio_src
            if not src:
                print("⚠ {{audio}}: audio.src が未設定です（frontmatter の audio.src を入れてください）")
            out.extend(audio_lines(src, ind()))
            continue
        sp = SP.match(s)
        if sp:
            flush()
            out.append(f"{ind()}<Spacer len={{{sp.group(1)}}} />")
            continue
        rl = RULE.match(s)
        if rl:
            flush()
            out.append(f"{ind()}<Rule len={{{rl.group(1)}}} />")
            continue
        add(raw)
    flush()
    if kbgrp["open"]:
        out.append(f"{ind()}</span>")
    if raw_mode:
        print(f"⚠ <<< が {raw_start} 行目で閉じられていません（>>> が必要）")
    if in_quote:
        out.append("  </blockquote>")
    return out


def is_horizontal(text):
    """英字を一文字でも含む注は横書きにする（日英混在も横書き）。"""
    return bool(re.search(r"[A-Za-z]", text))


def render(entries, order_idx):
    """注を出力する。｜より後ろは番号にホバーしたときだけ表示される全文になる。"""
    out = ['<Fragment slot="notes">']
    for idx in order_idx:
        e = entries[idx]
        raw = "\n".join(l.strip() for l in e["lines"] if l.strip())
        short, sep, full = raw.partition("｜")
        short_html = convert_inline(short.strip())
        num = f'<strong>{kan(e["num"])}</strong>'
        en = is_horizontal(raw)
        p_cls = "note-0 note-en" if en else "note-0"
        if sep and full.strip():
            full_html = convert_inline(full.strip())
            tip_cls = "tip tip-en" if en else "tip"
            num = f'<span class="note-tip">{num}<span class="{tip_cls}">{full_html}</span></span>'
        if e.get("offset"):
            out.append(f'  <Spacer len={{{e["offset"]}}} />')
        out.append(f'  <p class="{p_cls}">{num}<span class="k-t">・</span> {short_html}</p>')
    out.append("</Fragment>")
    return out


# ---------------------------------------------------------------- frontmatter / 組み立て

def extract_fm_lines(path):
    text = Path(path).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    m = re.match(r"^---\n(.*?)\n---[ \t]*(?:\n|$)", text, re.S)
    if not m:
        sys.exit(f"⚠ --frontmatter: frontmatter が見つかりません: {path}")
    return m.group(1).split("\n")


FM_REQUIRED = ["title", "number", "pubDate", "author", "enAuthor", "heroTitle", "enTitle",
               "description", "category", "tags", "heroMedia.url", "heroMedia.alt",
               "audio.src", "draft"]


def yaml_value(v):
    v = str(v)
    if v == "":
        return '""'
    if v.startswith(("[", "{")) or v in ("true", "false") or re.fullmatch(r"-?\d+(\.\d+)?", v) \
            or re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return v
    if v[0] in "\"'":
        return v
    return '"' + v.replace('"', '\\"') + '"'


def build_fm(tpl, meta, report):
    """必須キーは空欄スロットとして必ず出力する。tpl はレイアウト用（offsetMedia・customCSS 等）のみ引き継ぐ。"""
    data = {k: "" for k in FM_REQUIRED}
    data["draft"] = "true"
    data.update(meta)
    if not str(data.get("tags", "")).strip():
        data["tags"] = "[]"

    missing = sorted(k for k in FM_REQUIRED if k != "draft" and not str(data.get(k, "")).strip())
    if missing:
        report.append("⚠ 空欄のまま（後で入力）: " + ", ".join(missing))

    out = {}
    for k, v in data.items():
        if "." in k:
            top, sub = k.split(".", 1)
            out.setdefault(top, {})
            out[top][sub] = v
        else:
            out[k] = v

    lines = []
    for k, v in out.items():
        if isinstance(v, dict):
            lines.append(f"{k}:")
            for sk, sv in v.items():
                lines.append(f"  {sk}: {yaml_value(sv)}")
        else:
            lines.append(f"{k}: {yaml_value(v)}")

    if tpl:
        blocks = []
        for l in tpl:
            m = FM_KEY.match(l)
            if m:
                blocks.append((m.group(1), [l]))
            elif blocks:
                blocks[-1][1].append(l)
        kept = []
        for key, blk in blocks:
            if key in FM_DROP or key in out:
                continue
            kept.extend(blk)
        lines.extend(kept)

    while lines and not lines[-1].strip():
        lines.pop()
    return "---\n" + "\n".join(lines) + "\n---"


def build_md(fm_text, body_md, notes_md):
    uses_img = any("<Img" in l for l in body_md)
    parts = [fm_text,
             "import TateContent from '../../components/TateContent.astro';",
             "",  # 空白行で ESM チャンクを区切る
             DEFS,
             ""]
    if uses_img:
        parts += [IMG_DEF, ""]
    parts += ["<TateContent>", *body_md, *notes_md, "</TateContent>"]
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------- 安全確認・レイアウト保持

K_RE = re.compile(r"<K((?:\s[^>]*)?)>([^<]*)</K>")
SP_RE = re.compile(r"<(Spacer|Rule) len=\{([\d.]+)\} />")
LEN_RE = re.compile(r"len=\{([\d.]+)\}")
MARK_RE = re.compile(r"^\{/\* txt2mdx generated ([0-9a-f]{16}) \*/\}$\n?", re.M)


def normalize(text):
    """レイアウト値（len）と生成マーカーを除いた内容。ハッシュ比較の対象。"""
    lines = [l for l in text.split("\n") if not l.startswith("{/* txt2mdx generated")]
    return LEN_RE.sub("len={_}", "\n".join(lines))


def get_block(text):
    a = text.find("<TateContent>")
    b = text.find("</TateContent>")
    if a < 0 or b < 0:
        return None
    return text[a:b + len("</TateContent>")]


def block_marker(block):
    h = hashlib.sha256(normalize(block).encode("utf-8")).hexdigest()[:16]
    return f"{{/* txt2mdx generated {h} */}}"


def stamp(mdx):
    """新規生成ファイル用: </TateContent> の直後にマーカーを付ける。"""
    return mdx.rstrip("\n") + "\n" + block_marker(get_block(mdx)) + "\n"


PIN_OPEN = "{/* pin */}"
PIN_CLOSE = "{/* /pin */}"


def strip_pins(block):
    """pin で囲まれた手書き部分を除く。ハッシュは生成部分だけで比較する。"""
    out, inside = [], False
    for l in block.split("\n"):
        t = l.strip()
        if t == PIN_OPEN:
            inside = True
            continue
        if t == PIN_CLOSE:
            inside = False
            continue
        if not inside:
            out.append(l)
    return "\n".join(out)


def parse_pins(old_block):
    """既存ブロックから pin を取り出す。各 pin は直前の生成行を錨（anchor）とする。"""
    pins, anchor, lines, i = [], None, old_block.split("\n"), 0
    while i < len(lines):
        t = lines[i].strip()
        if t == PIN_OPEN:
            content, j = [], i + 1
            while j < len(lines) and lines[j].strip() != PIN_CLOSE:
                content.append(lines[j])
                j += 1
            pins.append({"anchor": anchor, "lines": content})
            i = j + 1
            continue
        if t and t not in ("<TateContent>", "</TateContent>") and not t.startswith("{/* txt2mdx"):
            anchor = normalize(t).strip()
        i += 1
    return pins


def place_pins(gen_lines, pins, report):
    norm = [normalize(l).strip() for l in gen_lines]
    inserts, cursor = {}, -1
    for pin in pins:
        if pin["anchor"] is None:
            idx = -1
        else:
            idx = next((k for k in range(cursor + 1, len(gen_lines)) if norm[k] == pin["anchor"]), None)
            if idx is None:
                report.append(f"⚠ pin の錨（直前の行）が見つからず、前の固定位置の後に配置: {pin['anchor'][:40]}")
                idx = cursor
            else:
                cursor = idx
        inserts.setdefault(idx, []).extend([PIN_OPEN, *pin["lines"], PIN_CLOSE])
    out = list(inserts.get(-1, []))
    for k, l in enumerate(gen_lines):
        out.append(l)
        out.extend(inserts.get(k, []))
    return out


def existing_state(text):
    block = get_block(text)
    m = MARK_RE.search(text)
    if block is None or not m:
        return "unmarked"
    h = hashlib.sha256(normalize(strip_pins(block)).encode("utf-8")).hexdigest()[:16]
    return "clean" if h == m.group(1) else "edited"


def def_chunks():
    chunks = {}
    for c in re.split(r"\n\n(?=export const )", DEFS):
        chunks[re.match(r"export const (\w+)", c).group(1)] = c
    chunks["Img"] = IMG_DEF
    return chunks


def needed_defs(uses_img):
    return ["Rule", "Spacer", "K"] + (["Img"] if uses_img else [])


def missing_defs(old_text, uses_img):
    head = old_text[:old_text.find("<TateContent>")] if "<TateContent>" in old_text else old_text
    return [n for n in needed_defs(uses_img) if not re.search(rf"export const {n}\s*=", head)]


def splice_block(old_text, body_md, notes_md, uses_img, report):
    """<TateContent> ブロックだけを差し替える。frontmatter と import/export、pin は保持する。"""
    a = old_text.index("<TateContent>")
    b = old_text.index("</TateContent>") + len("</TateContent>")
    head, tail = old_text[:a], old_text[b:]
    pins = parse_pins(old_text[a:b])
    tail = MARK_RE.sub("", tail).strip("\n")

    add = [def_chunks()[n] for n in missing_defs(old_text, uses_img)]
    if add:
        head = head.rstrip("\n") + "\n\n" + "\n\n".join(add) + "\n\n"

    gen = body_md + notes_md
    pure = "<TateContent>\n" + "\n".join(gen) + "\n</TateContent>"
    lines = place_pins(gen, pins, report) if pins else gen
    if pins:
        report.append(f"手書きの pin を {len(pins)} 個保持")
    block = "<TateContent>\n" + "\n".join(lines) + "\n</TateContent>"
    out = head + block + "\n" + block_marker(pure)
    if tail:
        out += "\n" + tail
    return out + "\n"


def fill_k_defaults(lines):
    """len 未指定の漢文（送り仮名あり）に既定値 2 を付ける。レイアウト引き継ぎの後に呼ぶ。"""
    def f(m):
        attrs = m.group(1)
        if LEN_RE.search(attrs) or 'okuri="' not in attrs:
            return m.group(0)
        return f"<K{attrs} len={{2}}>{m.group(2)}</K>"
    return [K_RE.sub(f, l) for l in lines]


def apply_layout(body_md, old_text, report):
    """既存 .mdx から Spacer/Rule の長さと漢文の len を引き継ぐ。
    漢文は漢字の並びで対応づける（差分が出た箇所は要確認として報告）。"""
    body = "\n".join(body_md)
    old_text = strip_pins(old_text)  # 手書き pin 内の要素は生成要素と対応づけない

    old_k = []
    for m in K_RE.finditer(old_text):
        lm = LEN_RE.search(m.group(1))
        old_k.append((m.group(2), lm.group(1) if lm else None))
    new_k_txt = [m.group(2) for m in K_RE.finditer(body)]

    sm = SequenceMatcher(None, [t for t, _ in old_k], new_k_txt, autojunk=False)
    lens, review = {}, 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag in ("equal", "replace"):
            for k in range(min(i2 - i1, j2 - j1)):
                lens[j1 + k] = old_k[i1 + k][1]
                if tag == "replace":
                    review += 1
    new_count = len(new_k_txt)
    if new_count != len(lens):
        report.append(f"漢文 {new_count - len(lens)} 個は既定の len を使用（要確認）")
    if review:
        report.append(f"漢字が変わった漢文 {review} 個は前の len を引き継ぎ（要確認）")

    idx = [0]

    def sub_k(m):
        i = idx[0]
        idx[0] += 1
        val = lens.get(i)
        if val is None or LEN_RE.search(m.group(1)):
            return m.group(0)  # 明示指定（.txt の len）は常に優先
        attrs = m.group(1)
        attrs = LEN_RE.sub(f"len={{{val}}}", attrs) if LEN_RE.search(attrs) else attrs + f" len={{{val}}}"
        return f"<K{attrs}>{m.group(2)}</K>"

    body = K_RE.sub(sub_k, body)

    return body.split("\n")


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="縦書き .txt → Astro TateContent .mdx 変換 (v2)")
    ap.add_argument("input", nargs="?")
    ap.add_argument("--new", metavar="SLUG", help="テンプレートから SLUG.txt を作成する")
    ap.add_argument("-o", "--out")
    ap.add_argument("--force", action="store_true", help="-o 出力先が既存でも上書きする（入力は常に拒否）")
    ap.add_argument("--frontmatter", help="レイアウト設定を引き継ぐ元 .mdx（作品固有のキーは引き継がない）")
    ap.add_argument("--numeric", action="store_true", help="数字の注マーカー（（一）（*4）等）を認識する")
    ap.add_argument("--check", action="store_true", help="変換せず対応表と問題のみ報告")
    ap.add_argument("--rebuild", action="store_true",
                    help="既存ファイルの frontmatter も含めて全体を作り直す")
    ap.add_argument("--keep-layout", action="store_true",
                    help="既存 .mdx の Spacer/Rule 長さと漢文の len を引き継ぐ")
    args = ap.parse_args()

    if args.new:
        target = Path(f"{args.new}.txt")
        if target.exists() and not args.force:
            sys.exit(f"⚠ 既に存在します: {target}（上書きするには --force）")
        target.write_text(POST_TEMPLATE, encoding="utf-8")
        print(f"作成: {target}")
        return
    if not args.input:
        ap.error("入力ファイルを指定してください（または --new SLUG）")

    src = Path(args.input).read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    lines = src.splitlines()
    report = []

    end_i = next((i for i, l in enumerate(lines) if l.startswith("#End")), None)
    if end_i is not None:
        report.append(f"#End 以降のドラフトメモを無視: {len(lines) - end_i - 1} 行")
        lines = lines[:end_i]

    meta, kept = {}, []
    for l in lines:
        m = META.match(l)
        if m:
            meta[m.group(1)] = m.group(2).strip()
        else:
            kept.append(l)

    title, body, entries, extras = read_sections(kept)
    if extras:
        report.append(f"除外したドラフト専用行: {len(extras)} 行（※メモ / #Notes / 歌詞ブロック）")

    ordered_idx = []
    mapping = None
    if any("key" in e for e in entries):
        new_body, order = renumber_keys(body, entries)
        by_key = {e["key"]: i for i, e in enumerate(entries) if "key" in e}
        for pos, key in enumerate(order, start=1):
            i = by_key.get(key)
            if i is None:
                report.append(f"⚠ 注リストにキー {key} の定義がありません")
                continue
            entries[i]["num"] = pos
            ordered_idx.append(i)
        orphans = [entries[i]["key"] for i in range(len(entries))
                   if "key" in entries[i] and i not in ordered_idx]
        if orphans:
            report.append(f"⚠ 本文から引用されていない注（孤児）: {', '.join(orphans)}")
        if any("num" in e and "key" not in e for e in entries):
            report.append("⚠ 数字の注リスト（一・）は ((key)) 方式では出力されません。--numeric を検討")
        report.append(f"注: {len(order)} 種（((key)) 方式）")
        offs = [f'{entries[i]["key"]} +{entries[i]["offset"]}' for i in ordered_idx if entries[i].get("offset")]
        if offs:
            report.append("注オフセット: " + ", ".join(offs))
    elif args.numeric:
        markers = collect_markers(body)
        new_body, mapping = renumber(body, markers)
        vals = [m["value"] for m in markers]
        cited = []
        for v in vals:
            if v not in cited:
                cited.append(v)
        for pos, v in enumerate(cited, start=1):
            i = next((k for k, e in enumerate(entries) if e.get("num") == v), None)
            if i is None:
                report.append(f"⚠ 注リストに番号 {kan(v)} の項目がありません")
                continue
            entries[i]["num"] = pos
            ordered_idx.append(i)
        orphans = [kan(e["num"]) for i, e in enumerate(entries) if "num" in e and i not in ordered_idx]
        if orphans:
            report.append(f"⚠ 本文から引用されていない注（孤児）: {', '.join(orphans)}")
        dup = sorted({v for v in vals if vals.count(v) > 1})
        if dup:
            report.append(f"同一注の再引用: {', '.join(kan(v) for v in dup)}（問題なければ無視）")
        report.append(f"注マーカー: {len(markers)} 個 / 注リスト: {len(entries)} 件")
    else:
        new_body = body
        if NUM_MARKER.search("\n".join(body)):
            report.append("⚠ 数字の注マーカーがありますが --numeric 未指定のため注として扱いません")
        if entries:
            report.append(f"⚠ 注リスト {len(entries)} 件に対応する引用マーカーがありません")

    out_path = Path(args.out) if args.out else None
    old_text = out_path.read_text(encoding="utf-8") if out_path and out_path.exists() else None
    audio_src = fm_nested(old_text, "audio", "src") if old_text else meta.get("audio.src", "")
    body_md = convert_body(new_body, audio_src)
    notes_md = render(entries, ordered_idx)
    if args.keep_layout and old_text:
        body_md = apply_layout(body_md, old_text, report)
    body_md = fill_k_defaults(body_md)
    update_mode = old_text is not None and not args.rebuild
    if update_mode:
        if meta:
            report.append("%% の frontmatter は既存 .mdx では無視（frontmatter は .mdx で直接編集）")
        if args.frontmatter:
            report.append("--frontmatter は既存 .mdx では無視（--rebuild で全体を作り直し時のみ有効）")
        uses_img = any("<Img" in l for l in body_md)
        if "<TateContent>" not in old_text or "</TateContent>" not in old_text:
            sys.exit("⚠ 既存ファイルに <TateContent> ブロックがありません（--rebuild で作り直し）")
        missing = missing_defs(old_text, uses_img)
        if missing:
            report.append("不足していた定義を追加: " + ", ".join(missing))
        mdx = splice_block(old_text, body_md, notes_md, uses_img, report)
    else:
        if old_text is not None and PIN_OPEN in old_text:
            report.append("⚠ --rebuild のため既存ファイルの pin は引き継がれません")
        fm_text = build_fm(extract_fm_lines(args.frontmatter) if args.frontmatter else None, meta, report)
        mdx = stamp(build_md(fm_text, body_md, notes_md))

    leftover = mdx.count(PLACE)
    print("=== 変換報告 ===")
    for l in report:
        print(l)
    if title:
        print("タイトルブロック（参考・自動出力なし）: " + " / ".join(title))
    if mapping is not None:
        print("--- 数字注マーカーの対応（旧 → 新） ---")
        for m in mapping:
            flag = "" if m["replaced"] else "  ⚠置換未実施"
            print(f"  （{kan(m['pos'])}） ← ({m['old']})  [txt {m['line']} 行目]{flag}")
    if leftover:
        print(f"⚠ 注マーカーの変換漏れ {leftover} 箇所（:: 行や < 行に注マーカーがないか確認）")

    if args.check:
        if old_text is not None:
            print(f"既存 .mdx の状態: {existing_state(old_text)}")
        print("--- check モード: ファイルは書き換えていません ---")
        return
    if leftover:
        sys.exit("⚠ 変換漏れがあるため書き出しを中止しました")
    if old_text is not None and not args.force:
        state = existing_state(old_text)
        if state == "edited":
            sys.exit("⚠ 既存 .mdx の <TateContent> 内に手による変更があります。"
                     "変更を .txt に反映するか、--force で上書きしてください")
        if state == "unmarked":
            sys.exit("⚠ 既存 .mdx は変換ツールの出力ではありません（--force で上書き可）")

    if args.out:
        out_path = Path(args.out)
        if out_path.resolve() == Path(args.input).resolve():
            sys.exit(f"⚠ 出力先が入力ファイル自身です: {args.out}")
        out_path.write_text(mdx, encoding="utf-8")
        print(f"--- 出力: {args.out} ---")
    else:
        print(mdx)


if __name__ == "__main__":
    main()