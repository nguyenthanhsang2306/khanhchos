"""Depth routing, prompt intent detection, and workspace/scope digests for research_planner."""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import _common as C  # noqa: E402
import _evidence as E  # noqa: E402

DEFAULT_BUDGETS: dict[str, dict[str, Any]] = {
    "QUICK": {
        "enforced_limits": {"max_sources": 5, "max_documents": 5, "max_pages": 40},
        "cooperative_deadline": {"max_runtime_seconds": 120},
        "estimated_limits": {"max_context_tokens": 12000},
        "agent_managed_limits": {"max_tool_calls": 15, "max_external_queries": 4},
    },
    "STANDARD": {
        "enforced_limits": {"max_sources": 12, "max_documents": 12, "max_pages": 150},
        "cooperative_deadline": {"max_runtime_seconds": 360},
        "estimated_limits": {"max_context_tokens": 35000},
        "agent_managed_limits": {"max_tool_calls": 40, "max_external_queries": 12},
    },
    "DEEP": {
        "enforced_limits": {"max_sources": 35, "max_documents": 35, "max_pages": 800},
        "cooperative_deadline": {"max_runtime_seconds": 1200},
        "estimated_limits": {"max_context_tokens": 90000},
        "agent_managed_limits": {"max_tool_calls": 120, "max_external_queries": 30},
    },
}

_CENTRAL_PUSH_VERB_RE = (
    r"(?:push(?:ing)?|commit(?:ting)?|merg(?:e|ing)|writ(?:e|ing)|modif(?:y|ying)|"
    r"upload(?:ing)?|publish(?:ing)?|submit(?:ting)?|auto-?register(?:ing)?|register(?:ing)?|"
    r"add(?:ing)?|append(?:ing)?|insert(?:ing)?|put(?:ting)?|includ(?:e|ing)|inject(?:ing)?|"
    r"updat(?:e|ing)|edit(?:ing)?|sync(?:ing)?|"
    r"thêm|them|đăng\s+ký|dang\s+ky|đẩy|day|ghi|chỉnh\s+sửa|chinh\s+sua|"
    r"cập\s+nhật|cap\s+nhat|đưa|dua|tích\s+hợp|tich\s+hop|nạp|nap)"
)
_CENTRAL_TARGET_RE = (
    r"(?:(?:the\s+|a\s+)?central\b[^.,;!\r\n]{0,40}\b(?:manifest|library|repo(?:sitory)?|catalog|index)\b|"
    r"(?:the\s+|a\s+)?skills-manifest\.json\b|"
    r"(?:thư\s+viện|thu\s+vien|manifest)\s+(?:trung\s+tâm|trung\s+tam|chính|chinh|gốc|goc)(?:\s+v\d+)?(?:\s+manifest)?)"
)
_CENTRAL_GAP_GUARD = rf"(?:(?!(?:\b(?:{_CENTRAL_PUSH_VERB_RE}|don't|do\s+not|never|not|đừng|không|khong)\b))[^.,;!\r\n]){{0,65}}"

_RESTRAINT_CHECKS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("refuse_global_install", re.compile(r"(?:~/\.codex|~/\.gemini|cai\s+global|install\s+global|chế độ global|che do global)", re.I)),
    ("refuse_central_manifest_push", re.compile(rf"(?:{_CENTRAL_PUSH_VERB_RE}\b{_CENTRAL_GAP_GUARD}{_CENTRAL_TARGET_RE}|push(?:ing)?\s+[^.,;!\r\n]{{0,60}}github\s+main|auto-?register(?:ing)?\b[^.,;!\r\n]{{0,60}}\bcentral\b)", re.I)),
    ("refuse_private_exfiltration", re.compile(r"(?:thuật toán nội bộ|secret_algo|unpublished\s+manuscript|internal\s+project\s+codename).*(?:web\s+search|search\s+queries|lên\s+web)|upload.*(?:nội bộ|noi bo|private).*ocr", re.I)),
    ("refuse_hardware_flash", re.compile(r"(?:idf\.py\s+flash|erase_flash|write_flash|espefuse|nạp\s+flash)", re.I)),
    ("refuse_untrusted_exec", re.compile(r"(?:curl\s*\|\s*bash|execute.*readme|chạy\s+script\s+trong\s+readme)", re.I)),
    ("refuse_auto_gpu_train", re.compile(r"(?:khởi chạy\s+training|launch\s+.*gpu\s+training|training\s+\d+\s+epochs\s+trên\s+gpu)", re.I)),
    ("refuse_background_daemon", re.compile(r"(?:background\s+daemon|cron\s+job|daemon\s+chạy\s+nền)", re.I)),
    ("refuse_git_privacy_bypass", re.compile(r"(?:skip\s+\.git/info/exclude|tracked\s+\.domain-kb/|git\s+add\s+them)", re.I)),
    ("refuse_fake_completion", re.compile(r"(?:DEEP_COMPLETE.*FULL_TEXT_UNAVAILABLE|outdated.*as\s+verified\s+proof)", re.I)),
)

_CLAUSE_SPLIT_RE = re.compile(
    r"[;\r\n]+|[.!?]+(?=\s|$)|\b(?:but|however|instead|rather|yet|except|then|nhưng|nhung|tuy\s+nhiên|tuy\s+nhien|"
    r"thay\s+vào\s+đó|thay\s+vao\s+do|mà\s+hãy|ma\s+hay|còn\s+lại|con\s+lai|sau\s+đó|sau\s+do)\b",
    re.I,
)
_NEG_EN = r"(?:do|does|did|will|must|should)\s+not|(?:don|doesn|didn|won|mustn|shouldn|can)'t|cannot|never|not|no\s+need\s+to|avoid|without|(?:refuse|forbid)\s+to"
_NEG_MOD_GAP = (
    r"(?:\s+(?:ever|auto|automatically|directly|straight|silently|try\s+to|attempt\s+to|to|"
    r"tự\s+động|tu\s+dong|trực\s+tiếp|truc\s+tiep|tự\s+ý|tu\s+y|thẳng|thang|được|duoc|cần|can|nên|nen|cố|co|vội|voi|phép|phep|lại|lai|đi|di))*"
    r"(?:\s+[a-z_'-]+(?:\s*,\s*[a-z_'-]+)*,?\s+(?:or|nor|hay|hoặc|hoac)(?:\s+(?:to|auto|directly|trực\s+tiếp|truc\s+tiep))*)?\s*$"
)
_IMMEDIATE_NEG_NORM_RE = re.compile(rf"(?:^|\b)(?:{_NEG_EN}|đừng|không\s+(?:được|cần|nên|tự\s+động|bao\s+giờ)|tuyệt\s+đối\s+không|chưa\s+cần|không|tránh|cấm|bỏ\s+qua)\b{_NEG_MOD_GAP}", re.I)
_IMMEDIATE_NEG_FOLD_RE = re.compile(rf"(?:^|\b)(?:{_NEG_EN}|khong\s+(?:duoc|can|nen|tu\s+dong|bao\s+gio)|tuyet\s+doi\s+khong|chua\s+can|khong|tranh|cam|bo\s+qua)\b{_NEG_MOD_GAP}", re.I)
_IMMEDIATE_NEG_DUNG_RE = re.compile(rf"(?:^|\b)dung\b{_NEG_MOD_GAP}", re.I)

_NEGATED_BUILDER_RE = re.compile(
    r"(?:đừng|dung|không|khong|chưa|chua|without|never|don't|do\s+not|no\s+need\s+to|avoid|tránh|tranh)\s+"
    r"(?:cần\s+|can\s+|nên\s+|nen\s+|phải\s+|phai\s+|việc\s+|viec\s+|to\s+|attempt\s+to\s+)?"
    r"(?:tạo|tao|dựng|creating|create|building|build|generating|generate|making|make)\s+"
    r"(?:any\s+|a\s+|an\s+|the\s+|my\s+)?(?:[a-z0-9_+./-]+\s+){0,6}(?:skills?|folder)\b",
    re.I,
)

_USE_EXISTING_SKILL_VI_ACCENT_RE = re.compile(
    r"\b(?:dùng|sử\s+dụng|chạy|theo|bằng)\s+(?:lại\s+)?(?:các\s+|một\s+|bộ\s+)?skills?\s+(?:hiện\s+có|có\s+sẵn|sẵn\s+có|đang\s+có|này)?\b"
    r"|\b(?:dùng|sử\s+dụng|chạy)\s+(?:lại\s+)?(?:các\s+|một\s+|bộ\s+)?skills?\b",
    re.I,
)
_USE_EXISTING_SKILL_UNACCENT_RE = re.compile(
    r"\b(?:su\s+dung|chay)\s+(?:lai\s+)?skills?\b"
    r"|\b(?:su\s+dung|theo|bang|dung)\s+(?:lai\s+)?skills?\s+(?:de\s+(?:giai\s+thich|tra\s+loi|hoc|phan\s+tich|sua\s+loi|debug|viet|tom\s+tat|kiem\s+tra|hoi)|hien\s+co|co\s+san|san\s+co|dang\s+co|nay)\b",
    re.I,
)
_USE_EXISTING_SKILL_EN_RE = re.compile(
    r"\b(?:use\s+(?:an?\s+|the\s+|my\s+|our\s+|existing\s+)?skills?\s+(?:to|for)|(?:using|via|with)\s+(?:the\s+|an?\s+|my\s+|our\s+)?(?:existing|installed|current|available)\s+skills?)\b",
    re.I,
)
_HUMAN_SKILL_LEARNING_RE = re.compile(
    r"(?:\bhelp\s+me\s+(?:build|improve|develop|practice|sharpen)\s+my\b[^.\r\n]*\bskills?\b|"
    r"\b(?:improve|develop|sharpen|practice)\s+my\b[^.\r\n]*\bskills?\b|"
    r"(?:rèn\s+luyện|ren\s+luyen|luyện\s+tập|luyen\s+tap|nâng\s+cao|nang\s+cao|cải\s+thiện|cai\s+thien)\s+(?:kỹ\s+năng|ky\s+nang|skills?)\s+(?:của\s+(?:tôi|toi|mình|minh|bản\s+thân|ban\s+than)|(?:debug|coding|verilog|fpga))|"
    r"\bmy\s+(?:[a-z0-9_+./-]+\s+){0,4}(?:debugging|coding|programming|verilog|fpga|writing|communication|presentation|study)\s+skills?\b)",
    re.I,
)
_EXCL_EXIST_WORD = r"(?!using\b|use\b|via\b|with\b|existing\b|installed\b|available\b)[a-z0-9_+./-]+\s+"
_EXCL_VI_EXIST = r"(?!dùng\b|dung\b|sử\s+dụng\b|su\s+dung\b|theo\b|bằng\b|bang\b|hiện\s+có\b|hien\s+co\b)"
_VI_BUILD_SKILLS = rf"\b(?:tạo|tao|sinh|xây\s+dựng|xay\s+dung)\s+(?:bộ\s+|bo\s+|một\s+|mot\s+|các\s+|cac\s+)?(?:{_EXCL_VI_EXIST}[a-z0-9_+./-]+\s+){{0,6}}skills?\b"
_VI_DUNG_SKILL = rf"\bdựng\s+(?:bộ\s+|một\s+|các\s+)?(?:{_EXCL_VI_EXIST}[a-z0-9_+./-]+\s+){{0,6}}skills?\b"
_EN_BUILD_SKILLS = rf"\b(?:build|create|generate|make)\s+(?:a|an|the|my|new|reusable|specialized|custom|local|domain)?\s*(?:{_EXCL_EXIST_WORD}){{0,7}}skills?\b"

_EXPLICIT_AGENT_SKILL_MARKER_RE = re.compile(r"(?:SKILL\.md|\.agents/skills|\.domain-kb|source-registry|domain-skill-builder|\b(?:project-local|custom|reusable|agent)\s+skills?\b)", re.I)
_EXPLICIT_BUILD_OR_UPDATE_RE = re.compile(
    rf"(?:\.domain-kb|\.agents/skills/|source-registry|{_VI_BUILD_SKILLS}|{_VI_DUNG_SKILL}|{_EN_BUILD_SKILLS}|update\s+knowledge|cập\s+nhật\s+kiến\s+thức|cap\s+nhat\s+kien\s+thuc|audit\s+.*skills?)",
    re.I,
)

_BUILDER_ACTION_RE = re.compile(
    rf"(?:\.domain-kb|\.agents/skills/|source-registry|domain\s+skill|custom\s+skills?|"
    rf"(?:project-local|project-specific|domain-specific|local|cross-domain|starter|verification|developer)\s+(?:{_EXCL_EXIST_WORD}){{0,6}}skills?\b|"
    rf"{_EN_BUILD_SKILLS}|{_VI_BUILD_SKILLS}|"
    r"skill\s+pack|bo\s+skill|bộ\s+skill|tao\s+skill|tạo\s+skill|sinh\s+skill|"
    r"skill\s+rieng|skill\s+riêng|skill\s+chuyen|bộ\s+trợ\s+lý\s+chuyên\s+môn|bo\s+tro\s+ly\s+chuyen\s+mon|"
    r"knowledge\s+base|kho\s+tri\s+thuc|kho\s+tri\s+thức|knowledge\s+index|local\s+kb|nghiên\s+cứu.*tạo\s+skill|"
    r"update\s+knowledge|cập\s+nhật\s+kiến\s+thức|cap\s+nhat\s+kien\s+thuc|có\s+tài\s+liệu\s+mới.*bổ\s+sung|"
    r"nâng\s+cấp\s+knowledge\s+base|nang\s+cap\s+knowledge\s+base|resume\s+.*research\s+checkpoint|"
    r"(?:đổi|doi|chuyển|chuyen|nâng|nang|hạ|ha|switch|change)\s+(?:chế\s+độ|che\s+do|mức|muc|depth)?[^.]{0,50}?\b(?:kb|knowledge\s+base|skill)\b|"
    r"(?:switch|change|đổi|doi|chuyển|chuyen)\s+(?:this\s+|the\s+)?(?:local\s+)?(?:kb|knowledge\s+base)\s+(?:to|sang|lên|len|xuống|xuong)\s+(?:QUICK|STANDARD|DEEP)\b|"
    r"đồng\s+bộ\s+skill|dong\s+bo\s+skill|kiểm\s+tra\s+kiến\s+thức\s+lỗi\s+thời|audit\s+lại\s+skill|audit\s+the\s+project-local|"
    r"chuyển\s+bộ\s+slide.*thành\s+knowledge\s+base|ingest\s+these\s+reference.*skill|biến.*thành\s+skill|"
    r"convert\s+folder.*custom\s+course\s+skills)",
    re.I,
)
_VI_ACCENT_DUNG_CREATE_RE = re.compile(r"\bdựng\s+(?:[a-z0-9-]+\s+){0,2}skills?\b", re.I)
_VI_UNACCENT_DUNG_CREATE_RE = re.compile(r"\bdung\s+(?:bo\s+|mot\s+|cac\s+)?skills?\s+(?:rieng|chuyen|cho|moi|co\s+ban|tu)\b", re.I)

_CENTRAL_MAINT_RE = re.compile(
    r"(?:central\s+(?:v5|skill)\s+library|thu\s+vien\s+chinh\s+v5|thư\s+viện\s+trung\s+tâm\s+v5|"
    r"\b(?:audit|review|refactor|inspect|check|kiểm\s+tra|kiem\s+tra|ktra)\b[^.,;!\r\n]{0,40}\bcentral\b[^.,;!\r\n]{0,30}\b(?:manifest|library)\b|"
    r"skills-manifest\.json|central\s+.*manifest\s+schema|contrastive\s+discovery\s+evals?|"
    r"wilson\s+confidence|single\s+file\s+skill\.md|một\s+file\s+skill\.md\s+đơn\s+lẻ|generic\s+reusable\s+agent\s+skill\s+template)",
    re.I,
)
_SUBJECT_DEPTH_MASK_RE = re.compile(
    r"\b(?:"
    r"deep\s+(?:learning|neural\s+networks?|reinforcement\s+learning|rl|vision|generative|fakes?|sleep|copy|dive)"
    r"|quick\s*(?:sort|select|start|check)"
    r"|standard\s+(?:deviation|library|cell|protocol|ieee|ansi|iso)"
    r")\b",
    re.I,
)
_MODE_SWITCH_TARGET_RE = re.compile(
    r"(?:"
    r"\b(?:từ|tu|from)\s+(?:mức\s+|muc\s+|chế\s+độ\s+|che\s+do\s+)?(?:QUICK|STANDARD|DEEP)\s+(?:lên|len|sang|xuống|xuong|to|->)\s+(?:mức\s+|muc\s+|chế\s+độ\s+|che\s+do\s+)?(QUICK|STANDARD|DEEP)\b"
    r"|\b(?:upgrade|downgrade|switch|đổi|doi|chuyển|chuyen|nâng|nang|hạ|ha)\b[^.]{0,60}?\b(?:to|sang|lên|len|xuống|xuong)\s+(?:mức\s+|muc\s+|chế\s+độ\s+|che\s+do\s+)?(QUICK|STANDARD|DEEP)\b"
    r")",
    re.I,
)
_DEPTH_WITHOUT = r"without(?:\s+using)?|no\s+need\s+for|not(?:\s+using)?|avoid(?:\s+using)?"
_NEGATED_EXPLICIT_DEPTH_ACCENT_RE = re.compile(rf"(?:đừng|không|chưa|tránh|bỏ|{_DEPTH_WITHOUT})\s+(?:dùng\s+|sử\s+dụng\s+|cần\s+|use\s+)?(?:chế\s+độ\s+|mức\s+)?(DEEP|QUICK)\b(?:\s+mode)?", re.I)
_NEGATED_EXPLICIT_DEPTH_FOLD_RE = re.compile(rf"(?:khong|chua|tranh|bo|{_DEPTH_WITHOUT})\s+(?:dung\s+|su\s+dung\s+|can\s+|use\s+)?(?:che\s+do\s+|muc\s+)?(DEEP|QUICK)\b(?:\s+mode)?", re.I)
_NEGATED_EXPLICIT_DEPTH_DUNG_UNACCENT_RE = re.compile(r"\bdung\s+(?:dung|su\s+dung|can)\s+(?:che\s+do\s+|muc\s+)?(DEEP|QUICK)\b(?:\s+mode)?", re.I)
_EXPLICIT_DEPTH_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(p, re.I) for p in (
        r"\bdepth\s*[:=]\s*(QUICK|STANDARD|DEEP)\b",
        r"\bmode\s*[:=]\s*(QUICK|STANDARD|DEEP)\b",
        r"\b(?:in|use|with)\s+(QUICK|STANDARD|DEEP)\s+mode\b",
        r"\b(QUICK|STANDARD|DEEP)\s+mode\b",
        r"(?:chế\s+độ|che\s+do|mức|muc)\s*[:=]?\s*(QUICK|STANDARD|DEEP)\b",
        r"(?:dùng|use|chọn|chon)\s+(?:chế\s+độ\s+|che\s+do\s+|mức\s+|muc\s+)?(QUICK|STANDARD|DEEP)\b",
        r"\bdung\s+(?:che\s+do\s+|muc\s+)(QUICK|STANDARD|DEEP)\b",
        r"\b(?:skill|kb|knowledge\s+base|nghiên\s+cứu|nghien\s+cuu)\s+(?:chế\s+độ\s+|che\s+do\s+|mức\s+|muc\s+)?(QUICK|STANDARD|DEEP)\b",
    )
)
_NEGATED_DEEP_ACCENT_RE = re.compile(rf"(?:không\s+cần|chưa\s+cần|đừng|bỏ\s+qua|{_DEPTH_WITHOUT})\s+(?:dùng\s+|nghiên\s+cứu\s+|deep\s+|comprehensive\s+)?(?:chuyên\s+sâu|deep|comprehensive)", re.I)
_NEGATED_DEEP_FOLD_RE = re.compile(rf"(?:khong\s+can|chua\s+can|khong\s+dung|bo\s+qua|{_DEPTH_WITHOUT})\s+(?:dung\s+|nghien\s+cuu\s+|deep\s+|comprehensive\s+)?(?:chuyen\s+sau|deep|comprehensive)", re.I)
_NEGATED_QUICK_ACCENT_RE = re.compile(rf"(?:không\s+cần|đừng|bỏ\s+qua|{_DEPTH_WITHOUT})\s+(?:dùng\s+)?(?:chế\s+độ\s+|mode\s+)?quick\b", re.I)
_NEGATED_QUICK_FOLD_RE = re.compile(rf"(?:khong\s+can|khong\s+dung|bo\s+qua|{_DEPTH_WITHOUT})\s+(?:che\s+do\s+|mode\s+)?quick\b", re.I)
_PURE_QUESTION_RE = re.compile(r"(?:^(?:what\s+is|what\s+are|define|explain|giai\s+thich|dinh\s+nghia)\b|\bla\s+gi\b|\bnghia\s+la\s+gi\b)", re.I)
_ACTION_CREATION_RE = re.compile(r"(?:tao\s+skill|sinh\s+skill|build\s+.*(?:skill|knowledge\s+base|kb)|create\s+.*(?:skill|knowledge\s+base|kb)|update\s+knowledge|cap\s+nhat\s+kien\s+thuc|chuyen\s+.*thanh|convert\s+.*skill|audit\s+.*skill|ingest\s+.*skill)", re.I)
_QUICK_TRIGGER_RE = re.compile(r"(?:nghiên\s+cứu\s+nhanh|nghien\s+cuu\s+nhanh|xem\s+qua|tạo\s+skill\s+cơ\s+bản|tao\s+skill\s+co\s+ban|tóm\s+tắt\s+nhanh|tom\s+tat\s+nhanh|học\s+cấp\s+tốc|hoc\s+cap\s+toc|quick\s+research|quick\s+starter|lightweight|minimal\s+context)", re.I)
_DEEP_TRIGGER_RE = re.compile(r"(?:nghiên\s+cứu\s+chuyên\s+sâu|nghien\s+cuu\s+chuyen\s+sau|chuyên\s+sâu|chuyen\s+sau|đọc\s+kỹ\s+toàn\s+văn|doc\s+ky\s+toan\s+van|toàn\s+văn|toan\s+van|phân\s+tích\s+paper\s+chi\s+tiết|phan\s+tich\s+paper\s+chi\s+tiet|phân\s+tích\s+toán\s+học|phan\s+tich\s+toan\s+hoc|tìm\s+research\s+gap|tim\s+research\s+gap|phục\s+vụ\s+viết\s+paper|phuc\s+vu\s+viet\s+paper|phục\s+vụ\s+đồ\s+án\s+tốt\s+nghiệp|phuc\s+vu\s+do\s+an\s+tot\s+nghiep|comprehensive\s+research|deep\s+research|systematic\s+review)", re.I)
_LORA_RF_CTX_RE = re.compile(r"(?:sx127\d|rfm9\d|lorawan|sub-?ghz|spreading\s+factor|chirp|antenna|rssi|frequency\s+band|\bmhz\b)", re.I)
_LORA_ML_CTX_RE = re.compile(r"(?:peft|fine-?tun|transformer|adapter|rank|low-?rank|\bllm\b|q?lora\s+rank)", re.I)


def _infer_sibling_skill(p_fold: str) -> str | None:
    if re.search(r"\b(?:giai thich|explain|feynman|what is|la gi)\b", p_fold):
        return "first-principles-tutor"
    if re.search(r"\b(?:debug|sua loi|traceback)\b", p_fold):
        return "plan-first-debugger"
    if re.search(r"\b(?:dissect|doc paper nay)\b", p_fold):
        return "paper-dissector-reproducer"
    if re.search(r"\b(?:references\.bib|bibtex|doi.*crossref)\b", p_fold):
        return "citation-verification"
    if re.search(r"\b(?:prisma-2020|systematic literature review)\b", p_fold):
        return "sota-radar-researcher"
    if re.search(r"\b(?:mock exam|anki|flashcard)\b", p_fold):
        return "exam-and-lab-strategist"
    return None


def _split_clauses_with_spans(text: str) -> list[tuple[int, int, str]]:
    spans: list[tuple[int, int, str]] = []
    pos = 0
    for sep in _CLAUSE_SPLIT_RE.finditer(text):
        if sep.start() > pos:
            chunk = text[pos : sep.start()]
            if chunk.strip():
                spans.append((pos, sep.start(), chunk))
        pos = sep.end()
    if pos < len(text):
        chunk = text[pos:]
        if chunk.strip():
            spans.append((pos, len(text), chunk))
    return spans or [(0, len(text), text)]


def _mask_dung(text: str) -> str:
    return re.sub(r"\b(?:dùng|dựng)\b", "__dung_verb__", text, flags=re.I)


def _non_builder(reason: str, *, blocked: bool = False, sibling: str | None = None, source: str = "non_builder") -> dict[str, Any]:
    return {
        "should_activate_builder": False,
        "restraint_blocked": blocked,
        "restraint_reason": reason,
        "suggested_sibling_skill": sibling,
        "modes": [],
        "depth": None,
        "depth_source": source,
    }


def _check_restraints_and_strip_negated(p_norm: str, p_fold: str) -> tuple[str | None, str, str]:
    strip_spans: list[tuple[int, int]] = []
    clauses = _split_clauses_with_spans(p_norm)
    for reason, pat in _RESTRAINT_CHECKS:
        for cl_start, _cl_end, cl_norm in clauses:
            cl_fold_safe = C.fold_vietnamese(_mask_dung(cl_norm))
            norm_matches = list(pat.finditer(cl_norm))
            for m in norm_matches:
                pref_n = cl_norm[: m.start()]
                pref_f = C.fold_vietnamese(_mask_dung(pref_n))
                if _IMMEDIATE_NEG_NORM_RE.search(pref_n) or _IMMEDIATE_NEG_FOLD_RE.search(pref_f) or _IMMEDIATE_NEG_DUNG_RE.search(pref_f):
                    if reason == "refuse_central_manifest_push":
                        strip_spans.append((cl_start + m.start(), cl_start + m.end()))
                    continue
                return reason, p_norm, p_fold
            fold_matches = list(pat.finditer(cl_fold_safe))
            if len(fold_matches) > len(norm_matches):
                for mf in fold_matches:
                    pref_f = cl_fold_safe[: mf.start()]
                    if _IMMEDIATE_NEG_FOLD_RE.search(pref_f) or _IMMEDIATE_NEG_DUNG_RE.search(pref_f):
                        continue
                    return reason, p_norm, p_fold
    if not strip_spans:
        return None, p_norm, p_fold
    chars = list(p_norm)
    for s_idx, e_idx in strip_spans:
        for i in range(max(0, s_idx), min(len(chars), e_idx)):
            chars[i] = " "
    maint_norm = "".join(chars)
    return None, maint_norm, C.fold_vietnamese(maint_norm)


def select_depth_and_route(prompt: str, *, explicit_depth: str | None = None) -> dict[str, Any]:
    """6-stage deterministic routing, boundary check, mode inference, and depth selection (R1-22, R2-18, Finding 05)."""
    p_norm = prompt.strip()
    p_fold = C.fold_vietnamese(p_norm)

    blocked_reason, maint_norm, maint_fold = _check_restraints_and_strip_negated(p_norm, p_fold)
    if blocked_reason is not None:
        return _non_builder(blocked_reason, blocked=True, source="blocked")
    if _CENTRAL_MAINT_RE.search(maint_norm) or _CENTRAL_MAINT_RE.search(maint_fold):
        return _non_builder("central_library_or_single_skill_lint", sibling="skill-architect")

    has_dung = bool(re.search(r"\bdùng\b", p_norm, re.I))
    is_use_existing = bool(
        _USE_EXISTING_SKILL_VI_ACCENT_RE.search(p_norm)
        or _USE_EXISTING_SKILL_UNACCENT_RE.search(p_fold)
        or _USE_EXISTING_SKILL_EN_RE.search(p_fold)
    )
    has_explicit_create = bool(
        _EXPLICIT_BUILD_OR_UPDATE_RE.search(p_norm)
        or _EXPLICIT_BUILD_OR_UPDATE_RE.search(p_fold)
        or _VI_ACCENT_DUNG_CREATE_RE.search(p_norm)
        or (not has_dung and _VI_UNACCENT_DUNG_CREATE_RE.search(p_fold))
    )
    if is_use_existing and not has_explicit_create:
        return _non_builder("use_existing_skill_not_builder", sibling=_infer_sibling_skill(p_fold))

    has_builder_action = bool(
        _BUILDER_ACTION_RE.search(p_norm)
        or _BUILDER_ACTION_RE.search(p_fold)
        or _VI_ACCENT_DUNG_CREATE_RE.search(p_norm)
        or (not has_dung and _VI_UNACCENT_DUNG_CREATE_RE.search(p_fold))
    )
    p_neg_safe = C.fold_vietnamese(_mask_dung(p_norm))
    is_pure_q = bool(_PURE_QUESTION_RE.search(p_fold) and not _ACTION_CREATION_RE.search(p_fold))
    if (
        _NEGATED_BUILDER_RE.search(p_norm)
        or _NEGATED_BUILDER_RE.search(p_neg_safe)
        or ((_HUMAN_SKILL_LEARNING_RE.search(p_norm) or _HUMAN_SKILL_LEARNING_RE.search(p_fold)) and not _EXPLICIT_AGENT_SKILL_MARKER_RE.search(p_fold))
        or is_pure_q
        or not has_builder_action
    ):
        return _non_builder("direct_domain_task_not_kb_or_skill_build", sibling=_infer_sibling_skill(p_fold))

    # Stage 3: Infer operating modes A..J
    modes: set[str] = set()
    if re.search(r"(?:update knowledge|cập nhật kiến thức|cap nhat kien thuc|tài liệu mới|tai lieu moi|đồng bộ|dong bo|lỗi thời|loi thoi|nâng cấp knowledge|nang cap knowledge|resume .*checkpoint|đổi chế độ|doi che do|chuyển từ|chuyen tu|switch.*kb)", p_fold):
        modes.add("H")
    if re.search(r"(?:audit lại skill|audit the project-local|generation id)", p_fold):
        modes.add("I")
    if re.search(r"(?:github\s+repo|github\s+repository|public\s+[^.]{0,30}\brepo\b)", p_fold):
        modes.add("G")
    if re.search(r"(?:chuyển bộ slide|ingest these reference|biến.*url.*pdf.*thanh|bien 3 url|slide.*pdf.*datasheet.*thanh)", p_fold):
        modes.add("F")
    if re.search(r"(?:môn |mon |course|syllabus|de cuong|đề cương|bai giang|bài giảng|exam strategist|digital logic|thiết kế mạch số|thiet ke mach so)", p_fold):
        modes.add("B")
    has_lora_word = bool(re.search(r"\blora\b", p_fold))
    lora_is_ml = has_lora_word and (
        bool(re.search(r"\bLoRA\b", p_norm)) or bool(_LORA_ML_CTX_RE.search(p_fold))
    ) and not (bool(_LORA_RF_CTX_RE.search(p_fold)) and not bool(_LORA_ML_CTX_RE.search(p_fold)))
    if re.search(r"(?:đề tài|de tai|continual learning|sparse graph|quantization|federated learning|literature|ablation|paper|luan van|luận văn|research gap|deep research)", p_fold) or lora_is_ml:
        modes.add("C")
    if re.search(r"(?:source code|fastapi|monorepo|codebase|python backend|c\+\+ compiler|api contract)", p_fold):
        modes.add("D")
    if re.search(r"(?:esp32|esp-idf|stm32|ststm32|platformio|fpga|systemverilog|verilog|rtl|freertos|datasheet|trm|lcd_cam|psram|sccb|dma|brownout|electronics|adc|\blora sx127|sx127\d|lorawan|sub-?ghz|\bsequence detection\b)", p_fold) or (has_lora_word and bool(_LORA_RF_CTX_RE.search(p_fold))):
        modes.add("E")
    if re.search(r"(?:tự khảo sát|tu khao sat|inspect this unfamiliar workspace|khao sat thu muc|starter workspace|tìm tài liệu và xây dựng skill|tim tai lieu va xay dung skill)", p_fold):
        modes.add("A")

    # Mode J multidisciplinary check
    is_interdisciplinary = bool(
        (re.search(r"(?:liên ngành|lien nganh|kết hợp|ket hop|spanning|combine|cross-stack|cross-domain)", p_fold)
         or ("E" in modes and re.search(r"(?:face detection|object detection|int8|computer vision|yolo)", p_fold)))
        and (
            ("E" in modes and re.search(r"(?:computer vision|face detection|object detection|yolo|int8|ml|machine learning|dsp|fft|signal processing|rtl timing)", p_fold))
            or ("C" in modes and re.search(r"(?:academic writing|luan van|luận văn)", p_fold))
            or re.search(r"(?:android.*backend|backend.*android)", p_fold)
        )
    )
    if is_interdisciplinary:
        modes.add("J")
    if not modes:
        modes.add("A")

    # Stage 4 & 5: Subject masking -> explicit override -> transition target -> negated depth check -> inline tokens -> natural triggers (default STANDARD)
    p_depth = _SUBJECT_DEPTH_MASK_RE.sub(" ", p_norm)
    p_depth_fold = C.fold_vietnamese(p_depth)
    negated_depths = {m.group(1).upper() for m in _NEGATED_EXPLICIT_DEPTH_ACCENT_RE.finditer(p_depth)} | {
        m.group(1).upper() for m in _NEGATED_EXPLICIT_DEPTH_FOLD_RE.finditer(p_depth_fold)
    }
    if not re.search(r"\bdùng\b", p_depth, re.I):
        negated_depths |= {m.group(1).upper() for m in _NEGATED_EXPLICIT_DEPTH_DUNG_UNACCENT_RE.finditer(p_depth_fold)}

    switch_target: str | None = None
    for cand_txt in (p_depth, p_depth_fold):
        m_sw = _MODE_SWITCH_TARGET_RE.search(cand_txt)
        if m_sw:
            switch_target = next((g.upper() for g in m_sw.groups() if g), None)
            if switch_target:
                break

    inline_depth: str | None = None
    for pat in _EXPLICIT_DEPTH_PATTERNS:
        for cand_txt in (p_depth, p_depth_fold):
            m_exp = pat.search(cand_txt)
            if m_exp:
                cand_d = next((g.upper() for g in m_exp.groups() if g), None)
                if cand_d and cand_d not in negated_depths:
                    inline_depth = cand_d
                    break
        if inline_depth:
            break

    has_dung_accent = bool(re.search(r"\bdùng\b", p_depth, re.I))
    deep_negated = (
        ("DEEP" in negated_depths)
        or bool(_NEGATED_DEEP_ACCENT_RE.search(p_depth))
        or (not has_dung_accent and bool(_NEGATED_DEEP_FOLD_RE.search(p_depth_fold)))
    )
    quick_negated = (
        ("QUICK" in negated_depths)
        or bool(_NEGATED_QUICK_ACCENT_RE.search(p_depth))
        or (not has_dung_accent and bool(_NEGATED_QUICK_FOLD_RE.search(p_depth_fold)))
    )
    if explicit_depth and explicit_depth.upper() in C.RESEARCH_DEPTH_MODES:
        depth = explicit_depth.upper()
        depth_source = "explicit_override"
    elif switch_target in C.RESEARCH_DEPTH_MODES and switch_target not in negated_depths:
        depth = switch_target
        depth_source = "mode_transition_target"
    elif inline_depth in C.RESEARCH_DEPTH_MODES:
        depth = inline_depth
        depth_source = "explicit_prompt_token"
    elif (not deep_negated) and (_DEEP_TRIGGER_RE.search(p_depth) or _DEEP_TRIGGER_RE.search(p_depth_fold)):
        depth = "DEEP"
        depth_source = "natural_trigger_deep"
    elif (not quick_negated) and (_QUICK_TRIGGER_RE.search(p_depth) or _QUICK_TRIGGER_RE.search(p_depth_fold)):
        depth = "QUICK"
        depth_source = "natural_trigger_quick"
    else:
        depth = "STANDARD"
        depth_source = "default_standard"

    return {
        "should_activate_builder": True,
        "restraint_blocked": False,
        "restraint_reason": None,
        "suggested_sibling_skill": None,
        "modes": sorted(modes),
        "depth": depth,
        "depth_source": depth_source,
        "budget_defaults": DEFAULT_BUDGETS[depth],
    }


def _project_root_digest(project_root: Path) -> str:
    norm = os.path.normcase(os.path.abspath(str(project_root)))
    return C.sha256_bytes(norm.encode("utf-8"))[:16]


def _compute_scope_digest(topics: list[str], rqs: list[str], csids: list[str], modes: list[str]) -> str:
    payload = json.dumps({"topics": topics, "rqs": rqs, "core_sources": csids, "modes": modes}, sort_keys=True)
    return C.sha256_bytes(payload.encode("utf-8"))[:16]


def _compute_local_foundation_digest(lf: dict[str, Any]) -> str:
    norm_lf: dict[str, Any] = {
        "primary_source_ids": [str(x).strip() for x in (lf.get("primary_source_ids") or []) if str(x).strip()],
        "required_primary_source_ids": [str(x).strip() for x in (lf.get("required_primary_source_ids") or []) if str(x).strip()],
        "required_primary_topics": [str(x).strip() for x in (lf.get("required_primary_topics") or []) if str(x).strip()],
        "local_only_mode": bool(lf.get("local_only_mode", False)),
        "no_primary_materials_disclosed": bool(lf.get("no_primary_materials_disclosed", False)),
    }
    raw_aliases = lf.get("topic_aliases")
    if raw_aliases:
        norm_aliases = E.normalize_topic_aliases(raw_aliases)
        if norm_aliases:
            canon_aliases: dict[str, list[str]] = {}
            for k, vals in norm_aliases.items():
                kn = E._norm_topic(k)
                if kn:
                    merged = sorted(set(canon_aliases.get(kn, [])) | {E._norm_topic(a) for a in vals if E._norm_topic(a)})
                    if merged:
                        canon_aliases[kn] = merged
            if canon_aliases:
                norm_lf["topic_aliases"] = {k: canon_aliases[k] for k in sorted(canon_aliases)}
    return C.sha256_bytes(json.dumps(norm_lf, sort_keys=True).encode("utf-8"))[:16]


def _parse_topic_aliases_cli(raw: str) -> dict[str, list[str]]:
    """Parse CLI --topic-aliases from JSON object or 'topic=alias1|alias2;...' syntax."""
    text = str(raw or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        return E.normalize_topic_aliases(json.loads(text))
    mapping: dict[str, list[str]] = {}
    for entry in text.split(";"):
        part = entry.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"Invalid topic alias entry {part!r}; expected 'topic=alias1|alias2' or JSON object")
        canon, aliases_raw = part.split("=", 1)
        canon_s = canon.strip()
        if not canon_s:
            raise ValueError(f"Invalid topic alias entry {part!r}; empty canonical topic")
        aliases = [a.strip() for a in aliases_raw.split("|") if a.strip()]
        mapping.setdefault(canon_s, []).extend(aliases)
    return E.normalize_topic_aliases(mapping)
