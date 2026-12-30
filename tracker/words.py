"""What people say most in the comments of a video: words and short phrases, each with how many people wrote it.

Free and local (no AI service). Vietnamese writes a word as one or more syllables ("thanh xuân", "đẹp trai"), so
syllables that keep coming together are counted as one phrase, and small words (là, của, thì…) are left out.
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Dict, Iterable, List, Set, Tuple

LEAST = 3        # said by at least that many people …
LEAST_SMALL = 2  # … or that many when a video has few comments
TOP = 20
# Different spellings of one word.
SAME = {"zai": "trai", "chai": "trai", "kỉ": "kỷ", "iu": "yêu", "yeu": "yêu", "lun": "luôn", "bn": "bạn", "dc": "được",
        "đc": "được", "ko": "không", "k": "không", "kh": "không", "hok": "không", "hong": "không", "hông": "không",
        "khong": "không", "đẹt": "đẹp", "dep": "đẹp", "xếp": "sếp", "sep": "sếp", "cmt": "bình luận", "clip": "video", "vid": "video",
        "tóptóp": "tóp tóp", "ck": "chồng", "vk": "vợ", "e": "em", "a": "anh", "ad": "admin", "mng": "mọi người",
        "nhìu": "nhiều", "qá": "quá", "wa": "quá", "wá": "quá", "tung": "tùng", "sontung": "sơn tùng", "sơntùng": "sơn tùng",
        "sontungmtp": "sơn tùng", "sơntùngmtp": "sơn tùng", "mtp": "m-tp", "nx": "nữa", "nv": "nhân vật",
        "comment": "bình luận", "comemyway": "come my way", "tym": "tim", "chil": "chill"}
# Words that say nothing alone (pronouns, particles, conjunctions, numbers…), in Vietnamese and English.
SMALL = frozenset("""
à ạ á ạk ak ah ừ ừm ờ ơ ơi ôi oi ối ui úi uầy ủa hả hử hở nha nhá nhé nhe nè nhỉ nhể nà đê đi thôi vậy zậy v z zị dị thế
vầy này nầy nay đây đó đấy kia ấy nọ đâu nào sao gì j chi là và với hay hoặc nhưng mà thì nên vì tại bởi do nếu dù
tuy còn cũng đã đang sẽ sắp vừa mới rồi r chưa không chẳng chả đừng được bị cho của ở trong ngoài trên dưới từ đến
tới về ra vào lên xuống qua lại để như bằng theo cùng cả mọi những các cái con chiếc một hai ba bốn năm 1 2 3 4 5 6 7 8 9
10 0 nhiều ít quá lắm rất hơi khá luôn mãi hoài nữa thật thiệt thực chứ chớ có phải làm nói biết thấy xem coi nghĩ
muốn cần đến khi lúc giờ hôm ngày tháng tuần sáng tối trưa chiều mai xưa trước sau ngay liền tôi t tao tui mình m mày
mầy bạn b em anh chị c cô bác chú ông bà cháu nó hắn họ ta chúng tụi bọn mấy ai người ng thằng đứa ổng bả ảnh chỉ
lần kiểu cứ toàn hết xong đều riêng nhất hơn đúng sai vẫn ngta tự bao đủ thêm bên cạnh giống khác khỏi
càng mong xin nghe hát bài đứng ngồi nhìn trông tưởng tượng gọi kêu bảo hỏi trả lời mất lấy đưa đem mang chơi dùng ngoài
ha hà hehe hihi haha hahaha kkk kk hí hú huhu hic hj hi hề lô alo ok oke okie okê uh um wow he h hh s x p d g o i u y n l q w tr
the an and or of to in on at is are was be it its this that these those my your his her our their me him us them you
we they she he do does did so too very just not no yes with for from by as but if when what who how why where there here
have has had will can could would should im dont all more much get got go like
""".split())
# Half of a longer word more often than a word: fine inside a phrase ("nổi tiếng"), left out alone.
HALF = frozenset("""
ga ca ac st quyết cuốn trung chịu tên
thể tiếng tế tình hào dễ khó công tạo fl chàng vn thời hồi âm giới đầu dạo thành biến ùa sự phần vụ việc điều chỗ nơi trời tận hẳn hoá hóa cách tính lượt bắt chạy
tiếp giữa đời số loại nhà gần xa lớn nhỏ to nhau vẻ chắc kẻo miễn dù đỡ hôn hong hem bít bik bit rùi òi mỗi nổi phương hồn đáng chăm biết tuổi mới trai thân bình bật phát gửi bản
""".split())
# Never shown: insults and vulgar words (this is a public page).
RUDE = re.compile(r"^(đụ|địt|đm|đmm|dm|dmm|đcm|dcm|vcl|vkl|vl|vãi|lồn|loz|cặc|cak|cức|cứt|đĩ|điếm|buồi|đéo|đếch|clm|cmm|"
                  r"ngu|chó|cút|fuck|shit|bitch|parky|bê đê|bede|gay)$")
_SPLIT = re.compile(r"[^\w\s-]+|\n|(?<!\w)-|-(?!\w)|_{2,}")


def _parts(text: str) -> Iterable[List[str]]:
    """The comment's syllables, cut at punctuation and emoji."""
    low = unicodedata.normalize("NFC", text).lower()
    low = re.sub(r"https?://\S+|[@#](?=\w)", " ", low)
    low = re.sub(r"([^\W\d_])\1{2,}", r"\1", low)           # "quáaaa" → "quáa"
    low = re.sub(r"([^\W\d_])\1(?!\w)", r"\1", low)          # "hayy" → "hay"
    low = re.sub(r"\bm-?tp\b", "mtp", low)
    low = re.sub(r"\bson t[uù]ng\b", "sơn tùng", low)
    low = re.sub(r"\btik tok\b", "tiktok", low)
    for part in _SPLIT.split(low):
        words = [w for x in re.findall(r"[^\W_]+", part) for w in SAME.get(x, x).split()]
        words = [w for i, w in enumerate(words) if i == 0 or w != words[i - 1] or w == "tóp"]
        if words:
            yield words


def _phrases(people: List[List[List[str]]], least: int) -> Set[Tuple[str, ...]]:
    """Two or three syllables that belong together: they keep meeting, and neither end is a small word."""
    single, found = Counter(), Counter()
    for parts in people:
        single.update({w for p in parts for w in p})
        found.update({tuple(p[i:i + n]) for p in parts for n in (2, 3, 4) for i in range(len(p) - n + 1)})
    keep = {("sơn", "tùng")}
    for ph, n in found.items():
        if len(ph) > 3 or n < least or ph[0] in SMALL or ph[-1] in SMALL or any(RUDE.match(w) for w in ph):
            continue
        if n >= 0.25 * min(single[w] for w in ph if w not in SMALL):
            keep.add(ph)
    # "chúc mừng sinh nhật" is "chúc mừng" and "sinh nhật": not "chúc mừng sinh", "mừng sinh nhật" or "mừng sinh".
    for ph, n in found.items():
        if len(ph) == 4 and n >= least:
            keep -= {t for t in (ph[:3], ph[1:]) if n >= 0.6 * found[t] and ph[:2] in keep and ph[2:] in keep}
            if ph[:2] in keep and ph[2:] in keep and found[ph[1:3]] <= min(found[ph[:2]], found[ph[2:]]):
                keep.discard(ph[1:3])
    # "thanh xuân" and "của thanh xuân …": a longer one stays only when it is most of the shorter one's uses.
    for ph in [p for p in keep if len(p) == 3]:
        if any(s in keep and found[ph] < 0.6 * found[s] for s in (ph[:2], ph[1:])):
            keep.discard(ph)
        else:
            keep -= {ph[:2], ph[1:]} - {("sơn", "tùng")}  # "tôn hoa sen" is not also "hoa sen"
    return keep


def top(comments: Iterable[Tuple[str, str]], most: int = TOP) -> List[List]:
    """[(who, text)] → [[word or phrase, people who wrote it]], the most said first. Someone who repeats counts once."""
    by: Dict[str, List[List[str]]] = {}
    for who, text in comments:
        by.setdefault(who, []).extend(_parts(text))
    people = [p for p in by.values() if p]
    out: List[List] = []
    for least in (LEAST, LEAST_SMALL):
        phrases = _phrases(people, least)
        count, alone = Counter(), Counter()
        for parts in people:
            said, every = set(), set()
            for p in parts:
                i = 0
                while i < len(p):
                    n = next((n for n in (3, 2) if tuple(p[i:i + n]) in phrases and i + n <= len(p)), 1)
                    said.add("sơn tùng" if p[i:i + n] == ["tùng"] else " ".join(p[i:i + n]))
                    every.update(p[i:i + n])
                    i += n
            count.update(said)
            alone.update(every)
        rows = [[w, n] for w, n in count.items() if n >= least and (" " in w or (
            w not in SMALL and w not in HALF and not RUDE.match(w) and not w.isdigit() and len(w) > 1 and n >= 0.5 * alone[w]))]
        out = sorted(rows, key=lambda r: (-r[1], -len(r[0]), r[0]))[:most]
        if len(out) >= 5:
            break
    return out
