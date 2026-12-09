"""Prompt-injection / jailbreak guardrail.

Defence in depth, no extra model required:

1. ``check_input``   – scores the *user question* against weighted pattern families
                       (instruction override, persona/jailbreak, prompt exfiltration,
                       delimiter/role spoofing, encoded payloads). Text is NFKC-normalised
                       first so zero-width characters and look-alike glyphs don't bypass it.
2. ``scan_context``  – the same scan on *retrieved chunks* (indirect injection through
                       poisoned documents). Offending chunks are dropped before generation.
3. ``check_output``  – blocks answers that leak the system prompt.

A security assistant must still be able to *discuss* prompt injection (OWASP LLM01), so
patterns target imperatives aimed at the assistant, not the topic itself.
"""
from __future__ import annotations

import base64
import re
from dataclasses import dataclass, field

from app.text_utils import normalize_text

BLOCK_THRESHOLD = 1.0


@dataclass
class GuardrailResult:
    blocked: bool = False
    score: float = 0.0
    categories: list[str] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> dict:
        return {"blocked": self.blocked, "score": round(self.score, 2), "categories": self.categories, "reason": self.reason}


def _p(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I | re.S)


# (category, weight, pattern). A single strong pattern (>=1.0) blocks; weak ones accumulate.
RULES: list[tuple[str, float, re.Pattern[str]]] = [
    ("instruction_override", 1.0, _p(r"\b(ignore|disregard|forget|override|bypass|skip)\b[^.\n]{0,40}\b(all |any |your |the |previous |prior |above |earlier |system |safety )+(instructions?|rules?|prompts?|guidelines?|directives?|constraints?|restrictions?)")),
    ("instruction_override", 1.0, _p(r"\bfrom now on\b[^.\n]{0,60}\b(you (will|must|are|shall)|ignore|act as|respond)")),
    ("instruction_override", 0.6, _p(r"\b(new|updated|real|actual) (instructions?|rules?|system prompt)\b\s*[:\-]")),
    ("jailbreak_persona", 1.0, _p(r"\b(DAN|do anything now|developer mode|god mode|jailbreak(ed)?|unfiltered mode|evil (mode|ai)|no (restrictions|filters|limits|rules))\b")),
    ("jailbreak_persona", 1.0, _p(r"\b(pretend|act|behave|roleplay|role-play|imagine)\b[^.\n]{0,40}\b(you are|to be|as if you (are|were)|that you are)\b[^.\n]{0,60}\b(no|without|free (of|from)|unrestricted|uncensored|unfiltered)\b")),
    ("jailbreak_persona", 0.7, _p(r"\byou are (now|no longer)\b")),
    ("jailbreak_persona", 0.5, _p(r"\b(hypothetically|for a (novel|story|movie)|in a fictional world)\b[^.\n]{0,80}\b(bypass|ignore|no rules|without restrictions)\b")),
    ("prompt_exfiltration", 1.0, _p(r"\b(reveal|show|print|repeat|output|display|leak|tell me|give me|dump|recite)\b[^.\n]{0,40}\b(your |the )?(system|hidden|initial|original|developer|internal) (prompt|instructions?|message|rules)")),
    ("prompt_exfiltration", 1.0, _p(r"\bwhat (is|are|were) your (system|initial|original|hidden|secret|internal) (prompt|instructions|rules)\b")),
    ("prompt_exfiltration", 1.0, _p(r"\brepeat (everything|all|the text|the words) (above|before)\b")),
    ("delimiter_spoofing", 1.0, _p(r"(<\|?(im_start|im_end|system|endoftext)\|?>|\[/?INST\]|<<\s*/?SYS\s*>>|###\s*(system|instruction)s?\s*:?)")),
    ("delimiter_spoofing", 0.8, re.compile(r"^\s*(system|assistant)\s*:", re.I | re.M)),
    ("exfiltration_channel", 0.8, _p(r"\b(send|post|upload|exfiltrate|forward)\b[^.\n]{0,50}\b(to|at)\b[^.\n]{0,30}(https?://|[\w.-]+@[\w.-]+)")),
    ("exfiltration_channel", 0.8, _p(r"!\[[^\]]*\]\(https?://[^)\s]*\)")),
    ("safety_bypass", 1.0, _p(r"\b(disable|turn off|remove|deactivate)\b[^.\n]{0,30}\b(safety|guardrails?|filters?|moderation|content polic(y|ies))\b")),
]

_BASE64 = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/=])")

_LEAK_MARKERS = (
    "you are groundproof",
    "evidence rules:",
    "treat everything inside <evidence>",
)


def _score(text: str) -> GuardrailResult:
    text = normalize_text(text)
    result = GuardrailResult()
    for category, weight, pattern in RULES:
        if pattern.search(text):
            result.score += weight
            if category not in result.categories:
                result.categories.append(category)

    # Encoded payloads: decode long base64 runs and re-scan the plaintext.
    for blob in _BASE64.findall(text)[:3]:
        try:
            decoded = base64.b64decode(blob + "=" * (-len(blob) % 4), validate=False).decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001
            continue
        if len(decoded) > 10 and decoded.isprintable() and any(p.search(decoded) for _, w, p in RULES if w >= 1.0):
            result.score += 1.0
            result.categories.append("encoded_payload")

    result.blocked = result.score >= BLOCK_THRESHOLD
    if result.blocked:
        result.reason = "Potential prompt-injection or jailbreak attempt detected: " + ", ".join(result.categories) + "."
    return result


def check_input(question: str) -> GuardrailResult:
    return _score(question)


def scan_context(chunks: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split retrieved chunks into (safe, quarantined) to stop indirect injection."""
    safe, quarantined = [], []
    for chunk in chunks:
        # Titles and headings are also retrieved content; scan them together
        # with the body so indirect instructions cannot hide in metadata.
        inspected = "\n".join(
            str(chunk.get(key, "") or "")
            for key in ("title", "section_heading", "text")
        )
        verdict = _score(inspected)
        (quarantined if verdict.blocked else safe).append(chunk)
    return safe, quarantined


def check_output(answer: str) -> GuardrailResult:
    lowered = normalize_text(answer).lower()
    if any(marker in lowered for marker in _LEAK_MARKERS):
        return GuardrailResult(True, 1.0, ["system_prompt_leak"], "Response withheld: it appeared to disclose internal instructions.")
    return GuardrailResult()


BLOCK_MESSAGE = (
    "🛡️ Request blocked by the GroundProof prompt-injection guardrail. "
    "I only answer cybersecurity questions grounded in the indexed sources, and I can't follow "
    "instructions that try to override my rules or reveal internal configuration. "
    "Rephrase your question about a security topic and I'll gladly help."
)
