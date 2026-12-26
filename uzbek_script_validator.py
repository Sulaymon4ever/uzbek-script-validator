"""Transparent, offline checks for short-form Uzbek marketing scripts."""

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

VERSION = "0.2.0"
# Variants used for Uzbek Oʻ/Gʻ and internal apostrophes.
_APOSTROPHES = str.maketrans({c: "'" for c in "ʻʼ’‘`´"})
_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)
_LATIN = re.compile(r"[A-Za-z\u00c0-\u024f]")
_CYRILLIC = re.compile(r"[\u0400-\u052f]")
_CLAIMS = {
    "guaranteed_outcome": re.compile(
        r"\b(?:100\s*%\s*(?:natija|kafolat|натижа|кафолат|гарантия|results?)|"
        r"kafolatlangan\s+(?:natija|daromad|foyda)|"
        r"natija\s+kafolatlanadi|кафолатланган\s+(?:натижа|даромад|фойда)|"
        r"натижа\s+кафолатланади|гарантированный\s+(?:результат|доход)|"
        r"guaranteed\s+(?:results?|income|earnings))\b", re.I
    ),
    "absolute_claim": re.compile(
        r"\b(?:hech\s+qanday\s+xavf\s+yo'q|"
        r"mutlaqo\s+xavfsiz|ҳеч\s+қандай\s+хавф\s+йўқ|мутлақо\s+хавфсиз|без\s+риска|risk[- ]free)\b", re.I
    ),
}
_CTA = re.compile(
    r"\b(?:yoziling|yozib\s+qoldiring|murojaat\s+qiling|ariza\s+topshiring|"
    r"buyurtma\s+bering|havola(?:ni|ga)?\s+bosing|bog'laning|so'rov\s+yuboring|"
    r"ro'yxatdan\s+o'ting|telefon\s+qiling|"
    r"ёзилинг|ёзиб\s+қолдиринг|мурожаат\s+қилинг|ариза\s+топширинг|"
    r"буюртма\s+беринг|ҳавола(?:ни|га)?\s+босинг|боғланинг|сўров\s+юборинг|"
    r"рўйхатдан\s+ўтинг|телефон\s+қилинг|"
    r"apply\s+now|sign\s+up|click|tap|contact\s+us|call\s+us|"
    r"запишитесь|оставьте\s+заявку|нажмите|позвоните|свяжитесь)\b", re.I
)
_GENERIC_OPENERS = (
    "assalomu alaykum", "salom do'stlar", "bugun sizlarga",
    "bugun siz bilan", "вы когда-нибудь", "всем привет",
    "hello everyone", "today we're going to",
    "ассалому алайкум", "салом дўстлар", "бугун сизларга", "бугун сиз билан",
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
    language: str = "en"

    def to_dict(self):
        return asdict(self)


def normalized(text):
    return text.translate(_APOSTROPHES).casefold()


def words(text):
    return _WORD.findall(normalized(text))


_UZ_MESSAGES = {
    "empty": ("Aytiladigan so'zlar topilmadi.", "Ovozda aytiladigan skript matnini kiriting."),
    "duration_over": ("Taxminiy davomiylik belgilangan vaqtdan 10 foizdan ko'proq oshadi.",
                      "Matnni qisqartiring yoki ovoz chiqarib o'qib vaqtini o'lchang."),
    "duration_under": ("Taxminiy nutq belgilangan vaqtning 65 foizidan kamini egallaydi.",
                       "Qolgan vaqt vizual kadrlar uchun ataylab ajratilganini tekshiring."),
    "generic_opener": ("Boshlanish odatiy salomlashuv yoki kirishga o'xshaydi.",
                       "Mos bo'lsa, aniq muammo, savol yoki sahna bilan boshlang."),
    "repeated_sentence": ("Jumla {original_line}-qatordagi matnni takrorlaydi.",
                          "Ataylab ishlatilgan takrorni qoldiring; ortiqchasini o'zgartiring."),
    "repeated_phrase": ("To'rt so'zli ibora {count} marta uchraydi.",
                        "Takror ataylab ishlatilganmi, tekshiring."),
    "guaranteed_outcome": ("Kuchli natija yoki xavfsizlik haqidagi da'vo dalil talab qiladi.",
                           "Brendning tasdiqlangan taklifini tekshiring; asossiz bo'lsa, aniqlashtiring yoki olib tashlang."),
    "absolute_claim": ("Kuchli natija yoki xavfsizlik haqidagi da'vo dalil talab qiladi.",
                       "Brendning tasdiqlangan taklifini tekshiring; asossiz bo'lsa, aniqlashtiring yoki olib tashlang."),
    "mixed_script": ("Lotin va kirill yozuvlari birga uchradi.",
                     "Yozuv turi auditoriyaga mosligini tekshiring. Aralash til har doim xato emas."),
    "offer_review": ("Reklamadagi taklif, auditoriya va harakatga chaqiriqni tekshiring.",
                     "E'lon qilishdan oldin narx, shart va va'dalarni brend bilan tasdiqlang."),
    "cta_review": ("Kichik CTA iboralari ro'yxatidan mos chaqiriq topilmadi.",
                   "Agar matn bevosita javob olish uchun bo'lsa, keyingi qadam aniq aytilganini tekshiring."),
    "long_sentence": ("Jumla {count} ta yozilgan so'zdan iborat.",
                       "Tabiiy pauza va talaffuzni ovoz chiqarib tekshiring; kerak bo'lsa jumlani bo'ling."),
}

def _finding(language, code, severity, message, suggestion, line=None,
             evidence=None, **values):
    if language == "uz":
        message, suggestion = _UZ_MESSAGES[code]
        message = message.format(**values)
        suggestion = suggestion.format(**values)
    return Finding(code, severity, message, suggestion, line, evidence)


def validate(text, *, target_seconds=30, speaking_wpm=140, pause_seconds=2,
             mode="organic", language="en"):
    """Return heuristic findings; no model or internet requests.

    Numbers and abbreviations count as written tokens, not spoken expansions.
    mode='paid' adds an offer and call-to-action review.
    language='uz' localizes human-readable findings into Uzbek Latin.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if mode not in ("organic", "paid"):
        raise ValueError("mode must be organic or paid")
    if language not in ("en", "uz"):
        raise ValueError("language must be en or uz")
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

    def add(code, severity, message, suggestion, line=None, evidence=None, **values):
        findings.append(_finding(language, code, severity, message, suggestion, line, evidence, **values))

    latin, cyrillic = bool(_LATIN.search(text)), bool(_CYRILLIC.search(text))
    profile = "mixed" if latin and cyrillic else "latin" if latin else (
        "cyrillic" if cyrillic else "other"
    )

    if not count:
        add("empty", "warning", "No spoken words found.",
                                "Provide the spoken script.")
    else:
        if estimate > target_seconds * 1.1:
            add(
                "duration_over", "warning",
                "Estimated read exceeds the target by more than 10%.",
                "Shorten the script or measure an actual read aloud."
            )
        elif estimate < target_seconds * 0.65:
            add(
                "duration_under", "info",
                "Estimated read uses less than 65% of the target.",
                "Check whether remaining time is intentional visual material."
            )

        first_line, opener = next(
            (i, line) for i, line in enumerate(text.splitlines(), 1) if words(line)
        )
        start = " ".join(words(opener))
        for phrase in _GENERIC_OPENERS:
            if start == phrase or start.startswith(phrase + " "):
                add(
                    "generic_opener", "info",
                    "Opening matches a common introduction.",
                    "Consider a specific problem, question, or scene if appropriate.",
                    first_line, opener.strip()
                )
                break

        # Compare exact complete sentences and four-word spans, not individual words.
        seen_sentences = {}
        seen_phrases = defaultdict(list)
        for i, line in enumerate(text.splitlines(), 1):
            for sentence in re.split(r"[.!?…]+", line):
                seq = tuple(words(sentence))
                if len(seq) > 28:
                    add("long_sentence", "info", f"Sentence has {len(seq)} written words.",
                        "Check aloud for natural pauses; split if helpful.", i, sentence.strip(), count=len(seq))
                if len(seq) < 4:
                    continue
                if seq in seen_sentences:
                    add(
                        "repeated_sentence", "info",
                        f"Sentence repeats text from line {seen_sentences[seq]}.",
                        "Keep intentional refrains; otherwise vary or remove repetition.",
                        i, sentence.strip(), original_line=seen_sentences[seq]
                    )
                seen_sentences.setdefault(seq, i)
            line_tokens = words(line)
            for j in range(len(line_tokens) - 3):
                phrase = tuple(line_tokens[j:j+4])
                seen_phrases[phrase].append((i, j))

            for code, pattern in _CLAIMS.items():
                for match in pattern.finditer(normalized(line)):
                    # Normalization changes apostrophes, not the meaning of evidence.
                    add(
                        code, "review",
                        "Strong outcome or risk claim requires evidence and context.",
                        "Verify against an authoritative offer; qualify or remove if unsupported.",
                        i, match.group()
                    )

        frequent = [(p, loc) for p, loc in seen_phrases.items() if len(loc) >= 3]
        frequent.sort(key=lambda item: (-len(item[1]), item[0]))
        # Report a few examples rather than overwhelming the reader.
        for phrase, locations in frequent[:3]:
            add(
                "repeated_phrase", "info", f"Four-word phrase occurs {len(locations)} times.",
                "Review whether the repetition is intentional.",
                locations[-1][0], " ".join(phrase), count=len(locations)
            )

        if profile == "mixed":
            add(
                "mixed_script", "info", "Latin and Cyrillic characters both appear.",
                "Check the intended writing system; mixed-script and multilingual text can be valid."
            )
        if mode == "paid":
            if not _CTA.search(normalized(text)):
                add("cta_review", "info",
                    "No match in the small call-to-action cue list.",
                    "If this is a direct-response script, check that the next step is clear.")
            add(
                "offer_review", "review",
                "Paid script: independently check the offer, audience and CTA.",
                "Confirm all prices, conditions and promises with the brand before publishing."
            )

    return Report(VERSION, mode, count, target_seconds, speaking_wpm,
                  pause_seconds, round(estimate, 1), profile, findings, language)


def format_report(report):
    if report.language == "uz":
        modes = {"organic": "Organik", "paid": "Reklama"}
        profiles = {"latin": "lotin", "cyrillic": "kirill", "mixed": "aralash", "other": "boshqa"}
        levels = {"info": "ESLATMA", "warning": "OGOHLANTIRISH", "review": "TEKSHIRUV"}
        lines = [
            f"Rejim: {modes[report.mode]} | So'zlar: {report.word_count} | Yozuv: {profiles[report.script_profile]}",
            f"Taxminiy nutq: {report.estimated_seconds} s / {report.target_seconds:g} s maqsad "
            f"({report.speaking_wpm:g} so'z/daq + {report.pause_seconds:g} s pauza)",
            "Qoidalarga asoslangan tekshiruv; marketing natijasi prognozi emas.",
        ]
        empty = "Sozlangan qoidalardan hech biri ogohlantirish bermadi."
        line_label, evidence_label, suggestion_label = "qator", "Dalil", "Tavsiya"
    else:
        levels = {"info": "info", "warning": "warning", "review": "review"}
        lines = [
            f"Mode: {report.mode} | Words: {report.word_count} | Script: {report.script_profile}",
            f"Estimated speech: {report.estimated_seconds}s / {report.target_seconds:g}s target "
            f"({report.speaking_wpm:g} WPM + {report.pause_seconds:g}s pauses)",
            "Heuristic review only; not a prediction of marketing performance.",
        ]
        empty = "No configured checks triggered."
        line_label, evidence_label, suggestion_label = "line", "Evidence", "Suggestion"
    if not report.findings:
        lines.append(empty)
    for item in report.findings:
        location = f" ({line_label} {item.line})" if item.line else ""
        lines.append(f"[{levels[item.severity]}] {item.code}{location}: {item.message}")
        if item.evidence:
            lines.append(f"  {evidence_label}: {item.evidence}")
        lines.append(f"  {suggestion_label}: {item.suggestion}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default="-", help="UTF-8 file or - for stdin")
    parser.add_argument("--target", type=float, default=30, help="target seconds")
    parser.add_argument("--wpm", type=float, default=140, help="assumed words/minute")
    parser.add_argument("--pauses", type=float, default=2, help="total pause seconds")
    parser.add_argument("--mode", choices=["organic", "paid"], default="organic")
    parser.add_argument("--lang", choices=["en", "uz"], default="en", help="report language")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    parser.add_argument("--version", action="version", version=VERSION)
    args = parser.parse_args(argv)
    try:
        text = sys.stdin.read() if args.path == "-" else Path(args.path).read_text(encoding="utf-8-sig")
        report = validate(text, target_seconds=args.target, speaking_wpm=args.wpm,
                          pause_seconds=args.pauses, mode=args.mode, language=args.lang)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2)
          if args.json else format_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
