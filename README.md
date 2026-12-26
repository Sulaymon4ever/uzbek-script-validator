# Uzbek Script Validator

A small, open-source Python toolkit for reviewing short-form marketing and
social-media scripts. Built with Uzbek-speaking creators and agencies in mind,
including audiences in Central Asia.

The toolkit provides transparent, offline heuristics rather than
unverifiable AI performance scores. It is separate from the proprietary
Second Sulaymon platform.

## Features

- Speech duration estimate with adjustable words per minute and pause allowance.
- Uzbek Latin apostrophe normalization and Unicode-aware token counting.
- Cyrillic and mixed-writing-system detection; mixing is not treated as an error.
- Common opening, repeated sentence, and repeated phrase review.
- Selected strong outcome and risk claims in Uzbek Latin, Uzbek Cyrillic, Russian, and English flagged for manual verification.
- Separate organic and paid review modes; paid mode adds offer and call-to-action review.
- Long sentence review (more than 28 written words).
- English and Uzbek Latin report messages with stable JSON identifiers.
- Line-level evidence where available, human-readable suggestions and JSON output.
- No account, API key, external library, or network connection required.

## Quick start

Requires Python 3.10 or newer. Clone or download this repository, then run:

```bash
python uzbek_script_validator.py examples/organic_uz.txt --target 25 --wpm 140
python uzbek_script_validator.py examples/paid_uz.txt --mode paid --lang uz
python uzbek_script_validator.py examples/paid_uz.txt --mode paid --json --lang uz
```

Install from the checked-out source (a PyPI release is not claimed):

```bash
python -m pip install .
uzbek-script-validator examples/paid_uz.txt --mode paid --lang uz
```

Read from standard input:

```bash
echo "Bugun yangi narsani o'rganamiz." | python uzbek_script_validator.py -
```

Use as a Python module:

```python
from uzbek_script_validator import validate

report = validate("O'zbekcha matn.", target_seconds=25, mode="organic", language="uz")
print(report.estimated_seconds)
print(report.to_dict())
```

## Checks and limitations

The default speech estimate is written tokens / 140 WPM × 60, plus 2 seconds
for pauses. Set your own assumption using `--wpm` and `--pauses`.
Numbers, symbols, English terms and abbreviations may take different amounts
of time to speak, so confirm duration with a real read aloud.

The claim and opener checks use small, auditable rule lists. They may miss
important issues or surface intentional wording. Claims flagged for review
are not automatically false. Paid mode does not know your brand's offer.
This tool does not validate grammar, factual accuracy, legal compliance,
cultural nuance, virality, retention or audience response. It cannot guarantee
marketing results. Human review is essential.

Report messages default to English; use `--lang uz` for Uzbek Latin. Claim
and CTA matching use small phrase lists for Uzbek Latin, Uzbek Cyrillic,
Russian, and English. A missing CTA cue does not prove that a script has no
CTA. A long sentence flag is informational, not a grammar verdict. JSON
codes and evidence remain the same across languages. No external API is used.

## Test

```bash
python -m unittest discover -s tests -v
```

## O'zbekcha qisqacha

Uzbek Script Validator — Reels, Shorts va reklama matnlarini dastlabki
tekshirish uchun ochiq kodli vosita. U yozilgan so'zlar asosida taxminiy
davomiylikni hisoblaydi, takrorlarni va ayrim kuchli va'dalarni ko'rsatadi.
Matnning muvaffaqiyatini kafolatlamaydi. Internet yoki AI kaliti kerak emas.

```bash
python uzbek_script_validator.py examples/paid_uz.txt --mode paid --lang uz
```

`--target` — vaqt (soniya), `--wpm` — daqiqada taxminiy so'zlar soni,
`--pauses` — jami pauza (soniya). Hisobotni dasturga uzatish uchun
`--json` parametridan foydalaning.

## Contributions

Useful contributions include additional validated Uzbek Latin and Cyrillic rules,
reproducible examples, better spoken-number handling, and
tests using anonymized or synthetic scripts. Please do not share private brand
data, credentials, or copyrighted scripts without permission.

## License

MIT.
