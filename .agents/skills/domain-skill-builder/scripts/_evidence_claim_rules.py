"""Bilingual (EN/VI) claim-audit lexicons, comparator semantics, and entity/respectively binding helpers."""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Any

_VI_TRANS = str.maketrans(
    {
        ch: base
        for chars, base in (
            ("àáảãạăằắẳẵặâầấẩẫậ", "a"),
            ("èéẻẽẹêềếểễệ", "e"),
            ("ìíỉĩị", "i"),
            ("òóỏõọôồốổỗộơờớởỡợ", "o"),
            ("ùúủũụưừứửữự", "u"),
            ("ỳýỷỹỵ", "y"),
            ("đ", "d"),
        )
        for ch in chars
    }
)

# Exact-case SI scale map: m != M, u != m!
UNIT_SCALE: dict[str, tuple[str, float]] = {
    "uV": ("V", 1e-6), "mV": ("V", 1e-3), "V": ("V", 1.0), "kV": ("V", 1e3),
    "nA": ("A", 1e-9), "uA": ("A", 1e-6), "mA": ("A", 1e-3), "A": ("A", 1.0),
    "mOhm": ("Ohm", 1e-3), "Ohm": ("Ohm", 1.0), "kOhm": ("Ohm", 1e3), "MOhm": ("Ohm", 1e6), "GOhm": ("Ohm", 1e9),
    "mHz": ("Hz", 1e-3), "Hz": ("Hz", 1.0), "kHz": ("Hz", 1e3), "MHz": ("Hz", 1e6), "GHz": ("Hz", 1e9),
    "ps": ("s", 1e-12), "ns": ("s", 1e-9), "us": ("s", 1e-6), "ms": ("s", 1e-3), "s": ("s", 1.0),
    "%": ("%", 1.0),
}

NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9_.])(-?\d+(?:\.\d+)?)\s*(uV|mV|kV|V|nA|uA|mA|A|MHz|mHz|kHz|GHz|Hz|mOhm|kOhm|MOhm|GOhm|Ohm|ps|ns|us|ms|s)\b"
)

ATTR_WORDS = ("voltage", "current", "resistance", "frequency", "period", "power", "capacitance", "speed")
ENTITY_WORDS = frozenset({
    "gpio", "usb", "vdd", "vcc", "vin", "vout", "vref", "adc", "dac", "uart", "spi", "i2c",
    "clock", "clk", "pwm", "core", "cpu", "ram", "psram", "flash", "tx", "rx",
})

DESIGNATOR_RE = re.compile(
    r"\b(?:gpio_?\d+|pin_?\d+|ch_?\d+|vdd[a-z0-9_]*|vcc[a-z0-9_]*|vin\d*|vout\d*|"
    r"r\d+|c\d+|l\d+|u\d+|d\d+|q\d+|led\d+|uart\d+|spi\d+|i2c\d+|tim\d+|adc\d+|dac\d+|usb\d*)\b",
    re.I,
)
_LABELED_DESIG_RE = re.compile(
    r"\b(pin|chan|channel|kenh|port|cong|rail|nguon|node|nut|pad|terminal)\s+([a-z0-9_]+)\b",
    re.I,
)
_LABEL_PREFIX_NORM: dict[str, str] = {
    "pin": "pin", "chan": "pin",
    "channel": "ch", "kenh": "ch",
    "port": "port", "cong": "port",
    "rail": "rail", "nguon": "rail",
    "node": "node", "nut": "node",
    "pad": "pad", "terminal": "pad",
}
_BAD_LABEL_NAMES = frozenset({
    "max", "maximum", "min", "minimum", "nom", "nominal", "typical", "upper", "lower",
    "toi", "chi", "la", "is", "are", "was", "were", "co", "can", "must", "may", "at",
    "to", "of", "the", "va", "and", "or", "cho", "cua", "vao", "ra", "duoc", "khong",
    "cam", "ho", "tro", "muc", "dien", "ap", "voltage", "current", "chiu", "cap",
    "v", "mv", "kv", "a", "ma", "ua", "na", "ohm", "mohm", "kohm", "hz", "khz", "mhz",
})

BOUND_QUAL_RE = re.compile(
    r"\b(?:min(?:imum)?|max(?:imum)?|nom(?:inal)?|typical|upper|lower|toi\s+thieu|toi\s+da)\b",
    re.I,
)

# Ordered longest/most-specific patterns first so "not below" -> ge, "not exceed" -> le, etc.
_COMP_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ne", re.compile(r"(?:!=|\u2260|\b(?:not\s+equal(?:\s+to)?|khac)\b)\s*$", re.I)),
    ("le", re.compile(
        r"(?:<=|\u2264|\b(?:at\s+most|no\s+more\s+than|must\s+not\s+exceed|does\s+not\s+exceed|not\s+exceed|not\s+greater\s+than|"
        r"not\s+above|not\s+over|up\s+to|max(?:imum)?|upper\s+limit|"
        r"khong\s+(?:vuot\s+qua|qua|lon\s+hon|cao\s+hon|tren)|toi\s+da|nho\s+hon\s+hoac\s+bang|be\s+hon\s+hoac\s+bang|"
        r"chi\s+chiu\s+duoc|chiu\s+duoc\s+toi\s+da)\b)\s*$",
        re.I,
    )),
    ("ge", re.compile(
        r"(?:>=|\u2265|\b(?:at\s+least|no\s+less\s+than|not\s+below|not\s+under|not\s+less\s+than|not\s+lower\s+than|"
        r"min(?:imum)?|lower\s+limit|"
        r"khong\s+(?:duoi|nho\s+hon|be\s+hon|thap\s+hon)|it\s+nhat|toi\s+thieu|lon\s+hon\s+hoac\s+bang)\b)\s*$",
        re.I,
    )),
    ("lt", re.compile(
        r"(?:<(?!\s*=)|\b(?:strictly\s+(?:below|less\s+than)|below|under|less\s+than|lower\s+than|"
        r"duoi|nho\s+hon|be\s+hon|thap\s+hon)\b)\s*$",
        re.I,
    )),
    ("gt", re.compile(
        r"(?:>(?!\s*=)|\b(?:strictly\s+(?:above|greater\s+than)|above|over|greater\s+than|more\s+than|higher\s+than|"
        r"exceed(?:s|ing)?|tren|lon\s+hon|cao\s+hon|vuot(?:\s+qua)?)\b)\s*$",
        re.I,
    )),
    ("eq", re.compile(r"(?:==|=(?![=>])|\b(?:exact(?:ly)?|dung\s+bang|bang)\b)\s*$", re.I)),
    ("nom", re.compile(r"\b(?:nom(?:inal)?|typical|typ|danh\s+dinh)\b\s*$", re.I)),
)
_SUFFIX_EQ_RE = re.compile(
    r"^\s*(?:only|exclusively)\b(?!\s*(?:when|if|with|under|after|before|while|provided|assuming|through|via|behind|during)\b)",
    re.I,
)
_RESPECTIVELY_RE = re.compile(r"\b(?:respectively|lan\s+luot|tuong\s+ung)\b", re.I)

_COND_FOLLOW_RE = re.compile(
    r"^\s*(?:khi|neu|voi|trong\s+truong\s+hop|duoi\s+dieu\s+kien|sau\s+khi|truoc\s+khi|"
    r"only\s+(?:when|if|with|under|after|before|while|provided|assuming|through|via|behind|during)|"
    r"unless|except|tru\s+khi|ngoai\s+tru)\b",
    re.I,
)
_PROT_NOUN_PAT = (
    r"(?:level\s+shifter|series\s+resistor|current[- ]limiting\s+resistor|voltage\s+divider|"
    r"clamp(?:ing)?\s+diode|isolator|optocoupler|buffer|bms|fuse|"
    r"bo\s+chuyen\s+muc|mach\s+chuyen\s+muc|dien\s+tro\s+han\s+dong|cau\s+phan\s+ap|diode\s+kep|cau\s+chi)"
)
# Ordered from longest/negated to shorter/positive within each domain; matched spans are masked.
_STATE_POLARITY_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("power", "OFF", re.compile(
        r"\b(?:unpowered|power(?:ed)?[- ]off|de-?energized|no\s+power|without\s+power|supply\s+off|"
        r"mat\s+nguon|khong\s+co\s+nguon|ngat\s+nguon|tat\s+nguon|chua\s+cap\s+nguon|khong\s+cap\s+nguon)\b", re.I)),
    ("power", "ON", re.compile(
        r"\b(?:powered(?:\s+on)?|power[- ]on|energized|under\s+power|supply\s+on|with\s+power|"
        r"co\s+nguon|dang\s+co\s+nguon|cap\s+nguon|da\s+cap\s+nguon|bat\s+nguon)\b", re.I)),
    ("isolation", "UNISOLATED", re.compile(
        r"\b(?:unisolated|non-?isolated|not\s+isolated|directly\s+connected|"
        r"(?:khong|chua)\s+(?:duoc\s+)?cach\s+ly|(?:noi|ket\s+noi)\s+truc\s+tiep)\b", re.I)),
    ("isolation", "ISOLATED", re.compile(
        r"\b(?:(?:galvanically\s+|optically\s+)?isolated|(?:duoc\s+|co\s+)?cach\s+ly)\b", re.I)),
    ("connection", "DISCONNECTED", re.compile(
        r"\b(?:disconnected|unplugged|open[- ]circuit|ngat\s+ket\s+noi|thao\s+roi|ho\s+mach)\b", re.I)),
    ("connection", "CONNECTED", re.compile(
        r"\b(?:connected|plugged\s+in|wired|(?:da\s+)?ket\s+noi|noi\s+mach)\b", re.I)),
    ("enable", "DISABLED", re.compile(
        r"\b(?:disabled|inactive|turned\s+off|vo\s+hieu\s+hoa|khong\s+kich\s+hoat)\b", re.I)),
    ("enable", "ENABLED", re.compile(
        r"\b(?:enabled|active|turned\s+on|kich\s+hoat)\b", re.I)),
    ("protection", "NO_PROT", re.compile(
        rf"\b(?:without|no|lacking|khong\s+(?:co|can|dung)|thieu|bo\s+qua)\s+(?:a\s+|an\s+|the\s+)?{_PROT_NOUN_PAT}\b", re.I)),
    ("protection", "WITH_PROT", re.compile(
        rf"\b(?:(?:only\s+)?with|via|through|using|requires?|requiring|co|dung|qua|can\s+co|yeu\s+cau)\s+(?:a\s+|an\s+|the\s+)?{_PROT_NOUN_PAT}\b", re.I)),
    ("load", "NO_LOAD", re.compile(r"\b(?:unloaded|no\s+load|khong\s+tai)\b", re.I)),
    ("load", "UNDER_LOAD", re.compile(r"\b(?:under\s+(?:nominal\s+)?load|loaded|co\s+tai|mang\s+tai)\b", re.I)),
    ("grounding", "GROUNDED", re.compile(r"\b(?:grounded|noi\s+(?:dat|mass))\b", re.I)),
    ("grounding", "FLOATING", re.compile(r"\b(?:floating|tha\s+noi|de\s+troi)\b", re.I)),
)
_COND_NEG_RE = re.compile(
    r"\b(?:not|no|never|without|lacking|khong|chua|thieu|mat)\b", re.I
)
_COND_CONCEPT_MAP: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("concept:level_shifter", re.compile(r"\b(?:level\s+shifter|bo\s+chuyen\s+muc|mach\s+chuyen\s+muc)\b", re.I)),
    ("concept:isolated", re.compile(r"\b(?:isolated|cach\s+ly)\b", re.I)),
    ("concept:unpowered", re.compile(r"\b(?:unpowered|power\s+off|no\s+power|mat\s+nguon|ngat\s+nguon|tat\s+nguon|khong\s+co\s+nguon)\b", re.I)),
    ("concept:powered", re.compile(r"\b(?:powered|power\s+on|energized|co\s+nguon|cap\s+nguon|bat\s+nguon)\b", re.I)),
    ("concept:brownout", re.compile(r"\b(?:brownout|sut\s+ap)\b", re.I)),
    ("concept:series_resistor", re.compile(r"\b(?:series\s+resistor|current[- ]limiting\s+resistor|dien\s+tro\s+han\s+dong)\b", re.I)),
    ("concept:voltage_divider", re.compile(r"\b(?:voltage\s+divider|cau\s+phan\s+ap)\b", re.I)),
    ("concept:bms", re.compile(r"\bbms\b", re.I)),
)
_COND_BODY_PAT = r"([^;!\n]*?)(?=,?\s+\b(?:whereas|but|nhung)\b|[;!\n]|\.(?!\d)|$)"
_RESTRICTIVE_TRIGGER_RE = re.compile(
    r"\b(?:"
    r"only\s+(?:when|if|with|under|after|before|while|provided(?:\s+that)?|assuming|through|via|behind|during)|"
    r"provided(?:\s+that)?|as\s+long\s+as|on\s+condition\s+that|subject\s+to|"
    r"requires?|requiring|must\s+(?:use|have|be\s+used\s+with)|"
    r"chi\s+(?:khi|neu|voi|trong\s+truong\s+hop|duoi\s+dieu\s+kien|sau\s+khi|truoc\s+khi|thong\s+qua|qua)|"
    r"voi\s+dieu\s+kien(?:\s+la)?|mien\s+la|khi\s+va\s+chi\s+khi|(?:can|phai)\s+(?:co|dung)|yeu\s+cau(?:\s+co)?"
    rf")\b{_COND_BODY_PAT}",
    re.I,
)
_SPLIT_CHI_TRIGGER_RE = re.compile(
    rf"\bchi\b[^.;!\n]{{1,60}}?\b(khi|neu|voi|trong\s+truong\s+hop|duoi\s+dieu\s+kien|sau\s+khi|truoc\s+khi)\b{_COND_BODY_PAT}",
    re.I,
)
_EXCEPTION_TRIGGER_RE = re.compile(
    r"\b(?:"
    r"unless|except(?:\s+(?:when|if|for|under|during))?|excluding|other\s+than|"
    r"but\s+not(?:\s+(?:when|if|during|under))?|not\s+(?:during|when|if)|"
    r"tru\s+khi|ngoai\s+tru(?:\s+(?:khi|truong\s+hop))?|khong\s+ap\s+dung\s+(?:khi|cho)|"
    r"nhung\s+khong(?:\s+(?:khi|neu|trong))?"
    rf")\b{_COND_BODY_PAT}",
    re.I,
)
_PROT_ONLY_WITH_RE = re.compile(
    rf"\b(?:with|via|through|using)\s+(?:a\s+|an\s+|the\s+)?({_PROT_NOUN_PAT}[^;!\n]*?)(?=,?\s+\b(?:whereas|but|nhung)\b|[;!\n]|\.(?!\d)|$)",
    re.I,
)

NEG_TOKEN_RE = re.compile(
    r"\b(?:not|no|never|without|cannot|can't|mustn't|don't|lacks?|absent|disabled?|none|"
    r"unsafe|forbidden|prohibited|disallowed|avoid|unsupported|incompatible)\b|"
    r"\b(?:khong(?:\s+(?:co|ho\s+tro|duoc|chiu\s+duoc|cho\s+phep|an\s+toan))?|"
    r"chua|thieu|cam|nghiem\s+cam|tuyet\s+doi\s+(?:tranh|khong)|tranh|dung)\b",
    re.I,
)
AFFIRM_SAFE_RE = re.compile(
    r"(?<!not\s)(?<!no\s)(?<!without\s)\b(?:5v\s+ok|5v\s+tolerant|is\s+safe|safe\s+at|allowed|without\s+level\s+shifter)\b",
    re.I,
)
WARN_UNSAFE_RE = re.compile(
    r"\b(?:3\.3v\s+max|not\s+5v\s+tolerant|not\s+tolerant|no\s+safety|unsafe|hazard|forbidden|"
    r"prohibited|disallowed|must\s+use|requires?\s+level\s+shifter|damage|nguy\s+hiem|khong\s+an\s+toan)\b",
    re.I,
)

CONTENT_STOPWORDS = frozenset({
    "the", "is", "are", "was", "were", "has", "have", "had", "with", "without", "not", "no", "for", "and",
    "or", "that", "this", "from", "into", "across", "only", "can", "may", "all", "on", "in", "at", "to", "of",
    "must", "stay", "cho", "cua", "va", "la", "duoc", "khong", "chua", "thieu", "cam", "tranh", "dung",
    "tuyet", "doi", "chi", "co", "the", "muc", "ap",
})


def fold_vi(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").lower().translate(_VI_TRANS)


def normalize_units(text: str) -> str:
    return (text or "").replace("\u00b5", "u").replace("\u03bc", "u").replace("\u2126", "Ohm").replace("\u03a9", "Ohm")


def split_clauses(text: str) -> list[str]:
    norm = (text or "").replace("\r\n", "\n")
    raw_clauses = re.split(
        r"(?<!\d)\.(?!\d)|[;!\n]+|,\s+(?=[^\W\d_0-9]|\w)|,?\s+\b(?:and|but|while|whereas|và|nhưng)\b\s+",
        norm,
        flags=re.I | re.UNICODE,
    )
    return [c.strip() for c in raw_clauses if c and c.strip()]


def _split_sentences(text: str) -> list[str]:
    norm = (text or "").replace("\r\n", "\n")
    parts = re.split(r"(?<!\d)\.(?!\d)|[;!\n]+", norm)
    return [p.strip() for p in parts if p and p.strip()]


def extract_designators_in_order(text_fold: str) -> list[str]:
    hits: list[tuple[int, str]] = []
    for m in DESIGNATOR_RE.finditer(text_fold):
        tok = m.group(0).lower().replace("_", "")
        hits.append((m.start(), tok))
    for m in _LABELED_DESIG_RE.finditer(text_fold):
        kind = _LABEL_PREFIX_NORM.get(m.group(1).lower(), m.group(1).lower())
        name = m.group(2).lower().strip("_")
        if name and name not in _BAD_LABEL_NAMES:
            hits.append((m.start(), f"{kind}:{name}"))
    hits.sort(key=lambda x: x[0])
    out: list[str] = []
    for _, tok in hits:
        if tok not in out:
            out.append(tok)
    return out


def extract_relation(prefix_fold: str, suffix_fold: str) -> str:
    trimmed = prefix_fold.rstrip()
    # Strip trailing filler verbs/prepositions like "rated at", "to", "is", "stay" before comparator check
    trimmed_clean = re.sub(r"\b(?:is|are|be|stay|remain|rated\s+at|set\s+to|of|at|to|la)\s*$", "", trimmed).rstrip()
    cond_after = bool(_COND_FOLLOW_RE.search(suffix_fold))
    for candidate in (trimmed, trimmed_clean):
        for rel, pat in _COMP_PATTERNS:
            m = pat.search(candidate)
            if m:
                if cond_after and rel == "le" and re.fullmatch(r"chi\s+chiu\s+duoc", m.group(0).strip(), re.I):
                    continue
                return rel
    if _SUFFIX_EQ_RE.search(suffix_fold):
        return "eq"
    return "none"


def norm_bound_tok(tok: str) -> str:
    low = tok.lower().strip()
    if low.startswith("min") or low in ("lower", "toi thieu"):
        return "min"
    if low.startswith("max") or low in ("upper", "toi da"):
        return "max"
    return "nom"


def _extract_from_segment(seg_nfc: str, cl_idx: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    prev_end = 0
    for m in NUM_UNIT_RE.finditer(seg_nfc):
        val = float(m.group(1))
        raw_u = m.group(2)
        dim, mult = UNIT_SCALE[raw_u]
        win_start = max(prev_end, m.start() - 60)
        prefix_fold = fold_vi(seg_nfc[win_start : m.start()])
        suffix_fold = fold_vi(seg_nfc[m.end() : m.end() + 24])
        local_fold = prefix_fold + " " + fold_vi(m.group(0)) + " " + suffix_fold
        attrs = {aw for aw in ATTR_WORDS if aw in local_fold}
        ents = {w for w in re.findall(r"[a-z0-9_]+", local_fold) if w in ENTITY_WORDS}
        desigs = set(extract_designators_in_order(local_fold))
        bounds = {norm_bound_tok(b) for b in BOUND_QUAL_RE.findall(local_fold)}
        rel = extract_relation(prefix_fold, suffix_fold)
        if not bounds and rel in ("lt", "le"):
            bounds = {"max"}
        elif not bounds and rel in ("gt", "ge"):
            bounds = {"min"}
        out.append({
            "raw": m.group(0), "value": val, "unit": raw_u, "dim": dim,
            "si_value": val * mult, "attrs": attrs, "entities": ents,
            "designators": desigs, "bounds": bounds, "relation": rel,
            "clause_idx": cl_idx,
        })
        prev_end = m.end()
    for m in re.finditer(r"(-?\d+(?:\.\d+)?)\s*%", seg_nfc):
        tok = m.group(0)
        if not any(x["raw"] == tok and x["clause_idx"] == cl_idx for x in out):
            val = float(m.group(1))
            prefix_fold = fold_vi(seg_nfc[max(0, m.start() - 50) : m.start()])
            suffix_fold = fold_vi(seg_nfc[m.end() : m.end() + 20])
            rel = extract_relation(prefix_fold, suffix_fold)
            out.append({
                "raw": tok, "value": val, "unit": "%", "dim": "%", "si_value": val,
                "attrs": set(), "entities": set(), "designators": set(), "bounds": set(),
                "relation": rel, "clause_idx": cl_idx,
            })
    return out


def extract_quantities(text: str) -> list[dict[str, Any]]:
    norm = normalize_units(unicodedata.normalize("NFC", text or ""))
    out: list[dict[str, Any]] = []
    cl_counter = 0
    for sent in _split_sentences(norm):
        sent_fold = fold_vi(sent)
        if _RESPECTIVELY_RE.search(sent_fold):
            ordered_ents = extract_designators_in_order(sent_fold)
            qs = _extract_from_segment(sent, cl_counter)
            cl_counter += 1
            if len(ordered_ents) >= 2 and len(ordered_ents) == len(qs):
                for ent, q in zip(ordered_ents, qs):
                    q["designators"] = {ent}
                out.extend(qs)
                continue
        for clause in split_clauses(sent):
            out.extend(_extract_from_segment(clause, cl_counter))
            cl_counter += 1
    return out


def relations_conflict(s_rel: str, s_si: float, c_rel: str, c_si: float) -> bool:
    if s_rel in ("none", "nom") or c_rel in ("none", "nom"):
        return False
    upper = {"lt", "le"}
    lower = {"gt", "ge"}
    if (s_rel in upper and c_rel in lower) or (s_rel in lower and c_rel in upper):
        return True
    same_val = math.isclose(s_si, c_si, rel_tol=1e-6, abs_tol=1e-15)
    if same_val:
        if s_rel == "lt" and c_rel in ("le", "eq"):
            return True
        if s_rel == "gt" and c_rel in ("ge", "eq"):
            return True
        if s_rel == "eq" and c_rel in ("lt", "gt", "ne"):
            return True
        if s_rel == "ne" and c_rel != "ne":
            return True
        if c_rel == "ne" and s_rel != "ne":
            return True
    else:
        if s_rel in upper and c_rel in upper and c_si > s_si:
            return True
        if s_rel in upper and c_rel == "eq" and c_si > s_si:
            return True
        if s_rel in lower and c_rel in lower and c_si < s_si:
            return True
        if s_rel in lower and c_rel == "eq" and c_si < s_si:
            return True
    return False


def extract_state_polarities(text_fold: str) -> dict[str, set[str]]:
    """Extract opposing bilingual engineering states (power, isolation, protection, connection, load)."""
    buf = list(text_fold or "")
    out: dict[str, set[str]] = {}
    for domain, polarity, pat in _STATE_POLARITY_RULES:
        cur = "".join(buf)
        for m in pat.finditer(cur):
            out.setdefault(domain, set()).add(polarity)
            for idx in range(m.start(), m.end()):
                buf[idx] = " "
    return out


def _cond_tokens_and_concepts(span_fold: str) -> tuple[set[str], set[str]]:
    toks = {
        w for w in re.findall(r"[a-z0-9_]+", span_fold)
        if len(w) >= 2 and w not in CONTENT_STOPWORDS and w not in {"when", "with", "under", "during", "khi", "neu", "voi", "bo", "a", "an"}
    }
    concepts = {cname for cname, pat in _COND_CONCEPT_MAP if pat.search(span_fold)}
    return toks, concepts


def extract_conditions(text: str) -> list[dict[str, Any]]:
    """Extract restrictive preconditions and exception clauses from EN/VI text."""
    norm = normalize_units(fold_vi(text))
    found: list[tuple[int, int, str, str]] = []
    for kind, pat in (
        ("exception", _EXCEPTION_TRIGGER_RE),
        ("restrictive", _RESTRICTIVE_TRIGGER_RE),
        ("restrictive", _SPLIT_CHI_TRIGGER_RE),
        ("restrictive", _PROT_ONLY_WITH_RE),
    ):
        for m in pat.finditer(norm):
            body = m.group(m.lastindex or 0).strip(" ,:;.")
            if not body:
                continue
            if any(not (m.end() <= s or m.start() >= e) for s, e, _, _ in found):
                continue
            found.append((m.start(), m.end(), kind, body))
    found.sort(key=lambda x: x[0])
    out: list[dict[str, Any]] = []
    for start, end, kind, body in found:
        toks, concepts = _cond_tokens_and_concepts(body)
        if not toks and not concepts:
            continue
        states = extract_state_polarities(body)
        negated = bool(_COND_NEG_RE.search(body))
        out.append({
            "kind": kind,
            "span": body,
            # Keep the connective too ("only before" and "only after" differ).
            "clause": re.sub(r"^requir(?:es?|ing)\b", "require", " ".join(norm[start:end].split())),
            "tokens": toks,
            "concepts": concepts,
            "states": states,
            "negated": negated,
        })
    return out


def _conds_equivalent(sc: dict[str, Any], cc: dict[str, Any]) -> bool:
    """Only identical normalized restrictions justify automatic confirmation.

    A shared state, a matching concept, or a token majority cannot establish
    that all conjuncts were retained. Leave paraphrases for manual review.
    """
    return sc["kind"] == cc["kind"] and sc["clause"] == cc["clause"]


def _relevant_source_sentences(claim_text: str, source_text: str, quotes: list[str] | None) -> list[str]:
    sents = [s.strip() for s in re.split(r"(?<!\d)\.(?!\d)|[!\n]+", (source_text or "").replace("\r\n", "\n")) if s.strip()]
    if len(sents) <= 1:
        return sents
    cfold = fold_vi(claim_text)
    cdesigs = set(extract_designators_in_order(cfold))
    ctoks = {w for w in re.findall(r"[a-z0-9_]+", cfold) if len(w) >= 3 and w not in CONTENT_STOPWORDS}
    q_norms = [" ".join(fold_vi(q).split()) for q in (quotes or []) if q]
    matched: list[str] = []
    for i, sent in enumerate(sents):
        sfold = fold_vi(sent)
        s_norm = " ".join(sfold.split())
        if any(qn in s_norm for qn in q_norms):
            matched.append(sent)
            continue
        sdesigs = set(extract_designators_in_order(sfold))
        if cdesigs and (cdesigs & sdesigs):
            matched.append(sent)
            continue
        if not cdesigs:
            stoks = {w for w in re.findall(r"[a-z0-9_]+", sfold) if len(w) >= 3 and w not in CONTENT_STOPWORDS}
            if ctoks and stoks and len(ctoks & stoks) >= 2:
                matched.append(sent)
                continue
        if matched and re.match(r"^\s*(?:(?:note|chu\s+y|luu\s+y)\s*:\s*)?(?:only\s+(?:when|if|with)|unless|except|provided|chi\s+(?:khi|neu|voi)|tru\s+khi)\b", sfold):
            matched.append(sent)
    return matched or sents


def evaluate_conditions_and_states(
    claim_text: str,
    source_text: str,
    *,
    quotes: list[str] | None = None,
) -> tuple[str, str, str]:
    """Check state polarity inversions, condition conflicts, and dropped mandatory conditions/exceptions."""
    if not source_text.strip() or not claim_text.strip():
        return "OK", "", ""
    src_sents = _relevant_source_sentences(claim_text, source_text, quotes)
    src_scope = ". ".join(src_sents)
    src_states = extract_state_polarities(fold_vi(src_scope))
    clm_states = extract_state_polarities(fold_vi(claim_text))
    for dom, s_pols in src_states.items():
        c_pols = clm_states.get(dom)
        if c_pols and len(s_pols) == 1 and len(c_pols) == 1 and s_pols != c_pols:
            return "CONTRADICTED", "condition_state_inversion_check", f"State polarity inverted for {dom}: {sorted(c_pols)} vs source {sorted(s_pols)}"

    src_conds = extract_conditions(src_scope)
    if not src_conds:
        return "OK", "", ""
    clm_conds = extract_conditions(claim_text)
    clm_fold = fold_vi(claim_text)
    clm_toks, clm_concepts = _cond_tokens_and_concepts(clm_fold)

    for sc in src_conds:
        if sc["kind"] == "exception":
            has_exc = any(cc["kind"] == "exception" for cc in clm_conds)
            if not has_exc and ((sc["concepts"] & clm_concepts) or (sc["tokens"] and (sc["tokens"] <= clm_toks))):
                return "CONTRADICTED", "condition_polarity_conflict_check", f"Exception condition inverted/violated: '{sc['span'][:60]}'"
        for cc in clm_conds:
            for dom, s_pols in sc["states"].items():
                c_pols = cc["states"].get(dom)
                if c_pols and s_pols != c_pols and len(s_pols) == 1 and len(c_pols) == 1:
                    return "CONTRADICTED", "condition_polarity_conflict_check", f"Conflicting condition state for {dom}"
            if sc["kind"] == cc["kind"] and sc["negated"] != cc["negated"] and (
                (sc["concepts"] & cc["concepts"]) or (sc["tokens"] and cc["tokens"] and len(sc["tokens"] & cc["tokens"]) / len(sc["tokens"]) >= 0.5)
            ):
                return "CONTRADICTED", "condition_polarity_conflict_check", f"Condition polarity flipped around '{sc['span'][:60]}'"

    for sc in src_conds:
        if not any(_conds_equivalent(sc, cc) for cc in clm_conds):
            return "DROPPED", "dropped_mandatory_condition_check", f"Mandatory {sc['kind']} condition omitted: '{sc['span'][:80]}'"

    return "PRESERVED", "conditions_preserved", "Mandatory conditions and exception clauses preserved structurally"
