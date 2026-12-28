"""How a post talks about Sơn Tùng M-TP himself: praise, criticism, neither, or not clear.

Judged from the caption and hashtags only, with word lists: no AI service, no key, no cost. Likes and views play no
part — a clip that mocks him is negative however popular it is. Whatever the words do not settle (irony, praise and
criticism together, a caption without words) is "unknown", never guessed. The owner can correct any
tag on the private page (tags.py).
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Tuple

POSITIVE, NEUTRAL, NEGATIVE, UNKNOWN = "positive", "neutral", "negative", "unknown"

_VERY = r"(?:quá|vãi|quãi|ghê|thế|vậy|lắm|thật|thiệt|dữ|xỉu|vô cùng|cực|cực kỳ|kinh|điên|đét)"
_SHOW = r"(?:hát|diễn|biểu diễn|trình diễn|nhạc|giọng|giọng hát|live|vũ đạo|nhảy|rap|bài này|sân khấu|mv|trang phục|outfit)"

PRAISE = [
    r"đỉnh", r"đỉnh cao", r"tuyệt vời", r"tuyệt đỉnh", r"xuất sắc", r"xịn", r"đẳng cấp", r"thiên tài", r"huyền thoại", r"vĩ đại",
    r"tài năng", r"cháy", r"cảm xúc", r"nổi da gà", r"tự hào", r"đáng yêu", r"dễ thương", r"cute", r"tinh tế",
    r"cuốn", r"mê (?:anh|sếp|tùng|sơn tùng|idol|quá|lắm|xỉu)", r"bùng nổ", r"đỉnh nóc", r"kịch trần", r"nhà vua", r"ông hoàng", r"hoàng tử", r"goat", r"peak", r"slay", r"ngầu",
    r"đẹp trai", r"đẹp giai", r"đẹp " + _VERY, r"(?:quá|siêu) đẹp", r"visual", r"hay " + _VERY, r"(?:quá|siêu|cực) hay",
    r"(?:hát|diễn|nhạc|làm thơ) (?:\w+ )?hay", r"(?:là|đúng là) thần", r"thần thái", r"sung quá", r"yêu (?:anh|sếp|tùng|sơn tùng|idol)",
    r"thương (?:anh|sếp|tùng) " + _VERY, r"on top", r"never disappoints?", r"hết chê", r"không chê vào đâu được",
    r"chống flop", r"(?:vẫn|thấy|nghe|đều|rất) (?:thấy )?hay(?!\s*\w)", r"king", r"siêu hit", r"bắt tai", r"nên thơ",
    r"không hổ danh", r"dát vàng lỗ tai", r"xứng đáng (?:để )?chờ đợi", r"anti[ .]?fan (?:\w+ )?(?:sao|câm|nín|tức|khóc)[\w ]*", r"amazing", r"love",
]
# Said of him or his show, these are criticism by themselves (or tell of a controversy around him).
CRITICISM = [
    r"lố lăng", r"lố bịch", r"quá lố", r"lố " + _VERY, r"(?:chỉ biết|chỉ|toàn|có mỗi|biết mỗi) (?:\w+ )?(?:hú hét|gào thét|la hét|hét|gào)",
    r"hát nhép", r"hát phô", r"lạc giọng", r"chênh phô",
    r"đạo nhạc", r"đạo nhái", r"đạo ý tưởng", r"đạo beat", r"ăn cắp", r"copy nhạc", r"tẩy chay", r"phản cảm", r"thảm họa", r"thảm hoạ",
    r"thất vọng", r"hết thời", r"xuống cấp", r"tụt dốc", r"xuống dốc", r"mất chất", r"ảo tưởng", r"chảnh", r"ngạo mạn", r"kiêu ngạo",
    r"coi thường (?:fan|khán giả)", r"vô ơn", r"vô duyên", r"nhảm nhí", r"rẻ tiền", r"dở tệ", r"dở ẹc", r"tệ hại", r"quá tệ", r"tệ " + _VERY,
    r"bóc phốt", r"dính phốt", r"dính scandal", r"gây tranh cãi", r"tranh cãi", r"ném đá", r"chỉ trích", r"lên án",
    r"quay lưng", r"ghét (?:anh|sếp|tùng|sơn tùng|ông|thằng)", r"không biết hát", r"chẳng biết hát", r"hát như (?:đọc|nói|gào|hét|khóc)",
    _SHOW + r" (?:\w+ ){0,3}?(?:dở|tệ|chán|nhạt|nhạt nhẽo|kém|yếu|xấu|nhảm|vô hồn|khó nghe|ồn ào)", r"overrated", r"cringe",
]
# Often said in jest or about something else: worth a look, not a verdict.
DOUBTFUL = [r"lố", r"dở", r"tệ", r"chán", r"nhạt", r"kém", r"flop", r"lỗ(?! tai)", r"lỗ vốn", r"ế show", r"hú hét", r"gào thét", r"la hét", r"nhép",
            r"phẫn nộ", r"bức xúc", r"xúc phạm", r"ra vẻ", r"làm màu", r"trốn tránh", r"farming", r"phốt", r"scandal", r"drama", r"chê", r"anti", r"anti[ .]?fan", r"ghét",
            r"hate", r"xấu", r"nhái"]
BAD_TAGS = ("taychay", "antisontung", "antimtp", "daonhac", "hatnhep", "lolang", "phot", "bocphot")

_NOT = re.compile(r"(?:^|\s)(?:không|ko|hông|chẳng|chả|chưa|đâu|đừng|đâu có|never|not|no)(?:\s+\w+){0,2}\s*$")
_NOT_INSIDE = re.compile(r"\s(?:không|ko|hông|chẳng|chả|chưa)\s")
_ANTI = re.compile(r"(?<!\w)anti[ .]?fans?(?!\w)")
_LAUGH = re.compile(r"[🤣😂😆😹🙃🤡]|=\)|:\)\)|\bk{2,}\b|\b(?:haha|hihi|hehe|hề hề)")


def _any(words: List[str]):
    return re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(sorted(words, key=len, reverse=True)))


_PRAISE, _CRITICISM, _DOUBTFUL = _any(PRAISE), _any(CRITICISM), _any(DOUBTFUL)


def _fold(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFD", s.replace("đ", "d")))


def _found(rx, text: str) -> Tuple[List[str], List[str]]:
    """The words found, and those said with a "not" just before them."""
    yes, no = [], []
    for m in rx.finditer(text):
        if _NOT_INSIDE.search(m.group(0)):
            no.append(m.group(0))
        elif _NOT.search(text[:m.start()]):
            no.append("không " + m.group(0))
        else:
            yes.append(m.group(0))
    return list(dict.fromkeys(yes)), list(dict.fromkeys(no))


def judge(caption: str) -> Dict:
    """{"is": positive | neutral | negative | unknown, "why": the words that decided it}"""
    low = unicodedata.normalize("NFC", caption or "").lower()
    tags = [t for t in re.findall(r"#(\w+)", low) if any(b in _fold(t) for b in BAD_TAGS)]
    text = re.sub(r"[#@]\w+", " ", low)
    text = re.sub(r"(\w)\1{2,}", r"\1", text)      # "quáaaa" → "quá"
    text = re.sub(r"([^\W\d_])\1(?!\w)", r"\1", text)  # "hayy" → "hay"
    text = re.sub(r"\s+", " ", re.sub(r"[-–_*\"“”'’]", " ", text))
    good, not_good = _found(_PRAISE, text)
    bad, not_bad = _found(_CRITICISM, text)
    bad += ["#" + t for t in tags]
    if bad and (good or not_bad):
        return {"is": UNKNOWN, "why": "vừa khen vừa chê: " + ", ".join(good + bad)}
    if bad and _ANTI.search(text):  # often quotes them to defend him
        return {"is": UNKNOWN, "why": "nhắc lời anti-fan: " + ", ".join(bad)}
    if bad:
        return {"is": NEGATIVE, "why": ", ".join(bad)}
    if good or not_bad:
        return {"is": POSITIVE, "why": ", ".join(good or not_bad)}
    doubt = _found(_DOUBTFUL, text)[0]
    if doubt or not_good:
        return {"is": UNKNOWN, "why": ", ".join(doubt or not_good)}
    if not re.search(r"[^\W\d_]{2,}", text):
        return {"is": UNKNOWN, "why": "caption không có chữ"}
    if _LAUGH.search(text):
        return {"is": UNKNOWN, "why": "giọng đùa"}
    return {"is": NEUTRAL, "why": ""}
