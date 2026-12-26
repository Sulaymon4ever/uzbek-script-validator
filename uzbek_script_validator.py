"""Transparent, offline checks for short-form Uzbek marketing scripts."""

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = "0.1.0"
# Variants used for Uzbek Oʻ/Gʻ and internal apostrophes.
_APOSTROPHES = str.maketrans({c: "'" for c in "ʻʼ’‘`´"})
_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)
_LATIN = re.compile(r"[A-Za-z\u00c0-\u024f]")
_CYRILLIC = re.compile(r"[\u0400-\u052f]")
_CLAIMS = {
    "guaranteed_outcome": re.compile(
        r"\b(?:100\s*%\s*(?:natija|kafolat|гарантия|result)|"
        r"kafolatlangan\s+(?:natija|daromad|foyda)|"
        r"natija\s+kafolatlanadi|гарантированный\s+(?:результат|доход)|"
        r"guaranteed\s+(?:results?|income|earnings))\b", re.I
    ),
    "absolute_claim": re.compile(
        r"\b(?:hech\s+qanday\s+xavf\s+yo'q|"
        r"mutlaqo\s+xavfsiz|без\s+риска|risk[- ]free)\b", re.I
    ),
}
_GENERIC_OPENERS = (
    "assalomu alaykum", "salom do'stlar", "bugun sizlarga",
    "bugun siz bilan", "вы когда-нибудь", "всем привет",
    "hello everyone", "today we're going to",
)


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    message: str
    suggestion: str
    line: int | None = None
    evidence: str | None = None


@dataclass(frozen=True)
class Report:
    version: str
    mode: str
    word_count: int
    target_seconds: float
    speaking_wpm: float
    pause_seconds: float
    estimated_seconds: float
    script_profile: str
    findings: list[Finding]

    def to_dict(self):
        return asdict(self)


def normalized(text):
    return text.translate(_APOSTROPHES).casefold()


def words(text):
    return _WORD.findall(normalized(text))


def validate(text, *, target_seconds=30, speaking_wpm=140, pause_seconds=2,
             mode="organic"):
    """Return heuristic findings; no model, translations, or internet requests.

    Numbers and abbreviations count as written tokens, not spoken expansions.
    mode='paid' adds an informational reminder to verify offer and audience.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if mode not in ("organic", "paid"):
        raise ValueError("mode must be organic or paid")
    if not all(math.isfinite(x) for x in (
        target_seconds, speaking_wpm, pause_seconds
    )):
        raise ValueError("timing values must be finite")
    if target_seconds <= 0 or speaking_wpm <= 0 or pause_seconds < 0:
        raise ValueError("target and WPM must be positive; pauses nonnegative")

    tokens = words(text)
    count = len(tokens)
    estimate = count * 60 / speaking_wpm + pause_seconds if count else 0.0
    findings = []
    latin, cyrillic = bool(_LATIN.search(text)), bool(_CYRILLIC.search(text))
    profile = "mixed" if latin and cyrillic else "latin" if latin else (
        "cyrillic" if cyrillic else "other"
    )

    if not count:
        findings.append(Finding("empty", "warning", "No spoken words found.",
                                "Provide the spoken script."))
    else:
        if estimate > target_seconds * 1.1:
            findings.append(Finding(
                "duration_over", "warning",
                "Estimated read exceeds the target by more than 10%.",
                "Shorten the script or measure an actual read aloud."
            ))
        elif estimate < target_seconds * 0.65:
            findings.append(Finding(
                "duration_under", "info",
                "Estimated read uses less than 65% of the target.",
                "Check whether remaining time is intentional visual material."
            ))

        first_line, opener = next(
            (i, line) for i, line in enumerate(text.splitlines(), 1) if words(line)
        )
        start = " ".join(words(opener))
        for phrase in _GENERIC_OPENERS:
            if start == phrase or start.startswith(phrase + " "):
                findings.append(Finding(
                    "generic_opener", "info",
                    "Opening matches a common introduction.",
                    "Consider a specific problem, question, or scene if appropriate.",
                    first_line, opener.strip()
                ))
                break

        # Compare exact complete sentences and four-word spans, not individual words.
        seen_sentences = {}
        seen_phrases = defaultdict(list)
        for i, line in enumerate(text.splitlines(), 1):
            for sentence in re.split(r"[.!?…]+", line):
                seq = tuple(words(sentence))
                if len(seq) < 4:
                    continue
                if seq in seen_sentences:
                    findings.append(Finding(
                        "repeated_sentence", "info",
                        f"Sentence repeats text from line {seen_sentences[seq]}.",
                        "Keep intentional refrains; otherwise vary or remove repetition.",
                        i, sentence.strip()
                    ))
                seen_sentences.setdefault(seq, i)
            line_tokens = words(line)
            for j in range(len(line_tokens) - 3):
                phrase = tuple(line_tokens[j:j+4])
                seen_phrases[phrase].append((i, j))

            for code, pattern in _CLAIMS.items():
                for match in pattern.finditer(normalized(line)):
                    # Normalization changes apostrophes, not the meaning of evidence.
                    findings.append(Finding(
                        code, "review",
                        "Strong outcome or risk claim requires evidence and context.",
                        "Verify against an authoritative offer; qualify or remove if unsupported.",
                        i, match.group()
                    ))

        frequent = [(p, loc) for p, loc in seen_phrases.items() if len(loc) >= 3]
        frequent.sort(key=lambda item: (-len(item[1]), item[0]))
        # Report a few examples rather than overwhelming the reader.
        for phrase, locations in frequent[:3]:
            findings.append(Finding(
                "repeated_phrase", "info", f"Four-word phrase occurs {len(locations)} times.",
                "Review whether the repetition is intentional.",
                locations[-1][0], " ".join(phrase)
            ))

        if profile == "mixed":
            findings.append(Finding(
                "mixed_script", "info", "Latin and Cyrillic characters both appear.",
                "Check the intended writing system; mixed-script and multilingual text can be valid."
            ))
        if mode == "paid":
            findings.append(Finding(
                "offer_review", "review",
                "Paid script: independently check the offer, audience and CTA.",
                "Confirm all prices, conditions and promises with the brand before publishing."
            ))

    return Report(VERSION, mode, count, target_seconds, speaking_wpm,
                  pause_seconds, round(estimate, 1), profile, findings)


def format_report(report):
    lines = [
        f"Mode: {report.mode} | Words: {report.word_count} | Script: {report.script_profile}",
        f"Estimated speech: {report.estimated_seconds}s / {report.target_seconds:g}s target "
        f"({report.speaking_wpm:g} WPM + {report.pause_seconds:g}s pauses)",
        "Heuristic review only; not a prediction of marketing performance.",
    ]
    if not report.findings:
        lines.append("No configured checks triggered.")
    for item in report.findings:
        location = f" (line {item.line})" if item.line else ""
        lines.append(f"[{item.severity}] {item.code}{location}: {item.message}")
        if item.evidence:
            lines.append(f"  Evidence: {item.evidence}")
        lines.append(f"  Suggestion: {item.suggestion}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default="-", help="UTF-8 file or - for stdin")
    parser.add_argument("--target", type=float, default=30, help="target seconds")
    parser.add_argument("--wpm", type=float, default=140, help="assumed words/minute")
    parser.add_argument("--pauses", type=float, default=2, help="total pause seconds")
    parser.add_argument("--mode", choices=["organic", "paid"], default="organic")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    try:
        text = sys.stdin.read() if args.path == "-" else Path(args.path).read_text(encoding="utf-8-sig")
        report = validate(text, target_seconds=args.target, speaking_wpm=args.wpm,
                          pause_seconds=args.pauses, mode=args.mode)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
          if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
