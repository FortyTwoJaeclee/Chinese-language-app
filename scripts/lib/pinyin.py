"""Pinyin helpers. ``pinyin_plain`` must stay identical to ``pwa/js/search.js``."""

from __future__ import annotations

import re
import unicodedata

_NON_AZ = re.compile(r"[^a-z]")
_COMBINING = re.compile(r"[̀-ͯ]")


def pinyin_plain(s: str) -> str:
    """§2.4: NFC+lower → ü/u: → v → NFD strip marks → keep [a-z]."""
    if not s:
        return ""
    t = unicodedata.normalize("NFC", s).lower()
    t = t.replace("u:", "v")
    for ch in "üǖǘǚǜ":
        t = t.replace(ch, "v")
    t = unicodedata.normalize("NFD", t)
    t = _COMBINING.sub("", t)
    return _NON_AZ.sub("", t)


_TONE_MARKS = {
    "a": "āáǎà", "e": "ēéěè", "i": "īíǐì", "o": "ōóǒò", "u": "ūúǔù", "v": "ǖǘǚǜ",
}
_SYL_RE = re.compile(r"([a-zA-Zü:]+)([1-5])")


def _mark_syllable(syl: str, tone: int) -> str:
    s = syl.replace("u:", "v").replace("ü", "v")
    low = s.lower()
    if tone == 5 or tone == 0:
        return s.replace("v", "ü")
    idx = -1
    if "a" in low:
        idx = low.index("a")
    elif "e" in low:
        idx = low.index("e")
    elif "ou" in low:
        idx = low.index("o")
    else:
        for i in range(len(low) - 1, -1, -1):
            if low[i] in "iouv":
                idx = i
                break
    if idx < 0:
        return s
    vowel = low[idx]
    marked = _TONE_MARKS[vowel][tone - 1]
    if s[idx].isupper():
        marked = marked.upper()
    out = s[:idx] + marked + s[idx + 1:]
    return out.replace("v", "ü").replace("V", "Ü")


def numeric_to_marks(numeric: str) -> str:
    """Convert ``ni3 hao3`` → ``nǐ hǎo`` (used for WARN-level checks only)."""
    return _SYL_RE.sub(lambda m: _mark_syllable(m.group(1), int(m.group(2))), numeric)


def marks_to_numeric(marked: str) -> str:
    """Convert a tone-marked syllable to numeric form: ``diǎn`` → ``dian3``, ``lǜ`` → ``lv4``.

    For multi-syllable input the letters are concatenated and the last tone mark wins
    (only used for single-syllable readings in practice).
    """
    t = unicodedata.normalize("NFC", marked).lower()
    for src, mark in (("ǖ", "\u0304"), ("ǘ", "\u0301"), ("ǚ", "\u030c"), ("ǜ", "\u0300")):
        t = t.replace(src, "v" + mark)
    t = t.replace("ü", "v").replace("u:", "v")
    tone = 5
    base = []
    for ch in unicodedata.normalize("NFD", t):
        o = ord(ch)
        if o == 0x0304:
            tone = 1
        elif o == 0x0301:
            tone = 2
        elif o == 0x030C:
            tone = 3
        elif o == 0x0300:
            tone = 4
        elif "a" <= ch <= "z":
            base.append(ch)
    return "".join(base) + str(tone)


# Syllable inventory (CC-CEDICT, u: → v) used to segment joined pinyin such as ``àiqíng``.
SYLLABLES = frozenset("""
a ai an ang ao ba bai ban bang bao bei ben beng bi bian biang biao bie bin bing bo bu ca cai can cang cao ce cen
ceng cha chai chan chang chao che chen cheng chi chong chou chu chua chuai chuan chuang chui chun chuo ci cong cou
cu cuan cui cun cuo da dai dan dang dao de dei den deng di dia dian diao die ding diu dong dou du duan dui dun duo
e ei en eng er fa fan fang fei fen feng fo fou fu ga gai gan gang gao ge gei gen geng gong gou gu gua guai guan
guang gui gun guo ha hai han hang hao he hei hen heng hong hou hu hua huai huan huang hui hun huo ji jia jian jiang
jiao jie jin jing jiong jiu ju juan jue jun ka kai kan kang kao ke kei ken keng kong kou ku kua kuai kuan kuang kui
kun kuo la lai lan lang lao le lei leng li lia lian liang liao lie lin ling liu lo long lou lu luan lun luo lv lve
ma mai man mang mao me mei men meng mi mian miao mie min ming miu mo mou mu na nai nan nang nao ne nei nen neng ni
nian niang niao nie nin ning niu nong nou nu nuan nun nuo nv nve o ou pa pai pan pang pao pei pen peng pi pian piao
pie pin ping po pou pu qi qia qian qiang qiao qie qin qing qiong qiu qu quan que qun r ran rang rao re ren reng ri
rong rou ru rua ruan rui run ruo sa sai san sang sao se sei sen seng sha shai shan shang shao she shei shen sheng
shi shou shu shua shuai shuan shuang shui shun shuo si song sou su suan sui sun suo ta tai tan tang tao te tei teng
ti tian tiao tie ting tong tou tu tuan tui tun tuo wa wai wan wang wei wen weng wo wu xi xia xian xiang xiao xie xin
xing xiong xiu xu xuan xue xun ya yan yang yao ye yi yin ying yo yong you yu yuan yue yun za zai zan zang zao ze zei
zen zeng zha zhai zhan zhang zhao zhe zhei zhen zheng zhi zhong zhou zhu zhua zhuai zhuan zhuang zhui zhun zhuo zi
zong zou zu zuan zui zun zuo ng n m hm hng
""".split())

_TONE_OF = {"̄": 1, "́": 2, "̌": 3, "̀": 4}


def _decompose(token: str):
    """Return [(letter, tone_or_0)] for a tone-marked token (ü → v)."""
    t = unicodedata.normalize("NFC", token).lower().replace("u:", "v")
    for src, mark in (("ǖ", "̄"), ("ǘ", "́"), ("ǚ", "̌"), ("ǜ", "̀")):
        t = t.replace(src, "v" + mark)
    t = t.replace("ü", "v")
    out = []
    for ch in unicodedata.normalize("NFD", t):
        if ch in _TONE_OF and out:
            out[-1] = (out[-1][0], _TONE_OF[ch])
        elif "a" <= ch <= "z":
            out.append((ch, 0))
    return out


def segment_pinyin(marked: str, n_syllables: int = 0):
    """Segment tone-marked pinyin into numeric syllables: ``àiqíng`` → ``['ai4', 'qing2']``.

    Prefers a segmentation with exactly ``n_syllables`` syllables when given. Returns None on failure.
    """
    letters = []
    for tok in re.split(r"[\s'’\-·]+", marked or ""):
        letters += _decompose(tok) + [(" ", 0)]
    # DP over positions; boundaries forced at spaces/apostrophes.
    groups, cur = [], []
    for ch, tone in letters:
        if ch == " ":
            if cur:
                groups.append(cur)
            cur = []
        else:
            cur.append((ch, tone))
    if cur:
        groups.append(cur)

    def seg_group(g):
        s = "".join(c for c, _ in g)
        n = len(s)
        memo = {}

        def rec(i):
            if i == n:
                return [[]]
            if i in memo:
                return memo[i]
            outs = []
            for j in range(min(n, i + 6), i, -1):
                if s[i:j] in SYLLABLES:
                    for rest in rec(j):
                        outs.append([(i, j)] + rest)
                        if len(outs) > 32:
                            break
            memo[i] = outs
            return outs

        segs = []
        for spans in rec(0):
            sy = []
            for i, j in spans:
                tone = next((t for _, t in g[i:j] if t), 5)
                sy.append(f"{s[i:j]}{tone}")
            segs.append(sy)
        return segs

    combos = [[]]
    for g in groups:
        opts = seg_group(g)
        if not opts:
            return None
        combos = [c + o for c in combos for o in opts][:256]
    if not combos:
        return None
    if n_syllables:
        exact = [c for c in combos if len(c) == n_syllables]
        if exact:
            return exact[0]
    best = min(combos, key=len)
    return best
