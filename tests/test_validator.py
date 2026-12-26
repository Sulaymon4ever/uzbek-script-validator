import json
import subprocess
import sys
import unittest
from pathlib import Path

from uzbek_script_validator import validate, words, format_report


class ValidatorTests(unittest.TestCase):
    def codes(self, text, **kwargs):
        return {f.code for f in validate(text, **kwargs).findings}

    def test_apostrophe_variants(self):
        self.assertEqual(words("O‘zbek Oʻzbek Oʼzbek O'zbek"), ["o'zbek"] * 4)

    def test_cyrillic_words(self):
        r = validate("Ўзбек тилида матн ёзамиз.")
        self.assertEqual(r.word_count, 4)
        self.assertEqual(r.script_profile, "cyrillic")

    def test_empty(self):
        r = validate("  ... ")
        self.assertEqual(r.estimated_seconds, 0)
        self.assertIn("empty", {f.code for f in r.findings})

    def test_duration(self):
        r = validate(" ".join(["so'z"] * 60), target_seconds=20,
                     speaking_wpm=120, pause_seconds=2)
        self.assertEqual(r.estimated_seconds, 32)
        self.assertIn("duration_over", {f.code for f in r.findings})

    def test_repeated_sentence_and_line(self):
        r = validate("Bu juda aniq javob.\nBu juda aniq javob.")
        hit = next(f for f in r.findings if f.code == "repeated_sentence")
        self.assertEqual(hit.line, 2)

    def test_repeated_phrase(self):
        self.assertIn("repeated_phrase", self.codes(
            "Buni har kuni tekshiring. Buni har kuni tekshiring. Buni har kuni tekshiring."
        ))

    def test_generic_opener(self):
        self.assertIn("generic_opener", self.codes("\nSalom do‘stlar! Bugun..."))

    def test_opener_not_substring(self):
        self.assertNotIn("generic_opener", self.codes("Salom do'stlarimiz haqida gaplashamiz."))

    def test_claim_line(self):
        r = validate("Yangi kurs.\n100% natija.", mode="paid")
        hit = next(f for f in r.findings if f.code == "guaranteed_outcome")
        self.assertEqual(hit.line, 2)
        self.assertEqual(hit.severity, "review")

    def test_claim_russian_english(self):
        self.assertIn("guaranteed_outcome", self.codes("Гарантированный результат."))
        self.assertIn("guaranteed_outcome", self.codes("Guaranteed income."))

    def test_claim_not_ordinary_number(self):
        self.assertNotIn("guaranteed_outcome", self.codes("Dars 100 daqiqa davom etadi."))

    def test_paid_reminder(self):
        self.assertIn("offer_review", self.codes("Bu yangi kurs.", mode="paid"))
        self.assertNotIn("offer_review", self.codes("Bu yangi kurs."))

    def test_mixed_is_informational(self):
        r = validate("Bugun ўзбек тили.")
        self.assertEqual(r.script_profile, "mixed")
        self.assertEqual(next(f for f in r.findings if f.code == "mixed_script").severity, "info")

    def test_invalid_parameters(self):
        for kwargs in [{"target_seconds": 0}, {"speaking_wpm": -1},
                       {"pause_seconds": -2}, {"speaking_wpm": float("nan")},
                       {"mode": "unknown"}]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                validate("text", **kwargs)

    def test_json_serializable(self):
        r = validate("O'zbekcha matn.")
        self.assertEqual(json.loads(json.dumps(r.to_dict()))["word_count"], 2)

    def test_report_disclaimer(self):
        self.assertIn("not a prediction", format_report(validate("Matn.")))

    def test_uzbek_report(self):
        r = validate("Salom do'stlar! 100% natija!", language="uz", mode="paid")
        self.assertEqual(r.language, "uz")
        self.assertIn("Qoidalarga asoslangan", format_report(r))
        self.assertIn("Dalil:", format_report(r))
        self.assertIn("Tavsiya:", format_report(r))

    def test_stable_codes_in_localized_report(self):
        text = "Salom do'stlar! 100% natija."
        a, b = (validate(text, mode="paid", language=l) for l in ("en", "uz"))
        self.assertEqual([(f.code, f.line, f.evidence) for f in a.findings],
                         [(f.code, f.line, f.evidence) for f in b.findings])
        self.assertEqual(a.estimated_seconds, b.estimated_seconds)

    def test_localized_repetition_values(self):
        r = validate("Bu matn juda aniq.\nBu matn juda aniq.\nBu matn juda aniq.", language="uz")
        sentence = next(f for f in r.findings if f.code == "repeated_sentence")
        phrase = next(f for f in r.findings if f.code == "repeated_phrase")
        self.assertIn("1-qator", sentence.message)
        self.assertIn("3 marta", phrase.message)

    def test_cyrillic_claims_and_opener(self):
        r = validate("Ассалому алайкум! 100% натижа. Ҳеч қандай хавф йўқ.",
                     language="uz", mode="paid")
        self.assertEqual(r.script_profile, "cyrillic")
        self.assertTrue({"generic_opener", "guaranteed_outcome", "absolute_claim"}
                        <= {f.code for f in r.findings})

    def test_cta_review_only_paid_without_matching_cue(self):
        self.assertIn("cta_review", self.codes("Kursimiz boshlandi.", mode="paid"))
        self.assertNotIn("cta_review", self.codes("Kursimiz boshlandi."))
        for text in ["Kursga yoziling.", "Курсга ёзилинг.", "Apply now."]:
            with self.subTest(text=text):
                self.assertNotIn("cta_review", self.codes(text, mode="paid"))

    def test_long_sentence(self):
        r = validate(" ".join(["so'z"] * 29) + ".", language="uz")
        hit = next(f for f in r.findings if f.code == "long_sentence")
        self.assertIn("29", hit.message)
        self.assertEqual(hit.line, 1)
        self.assertNotIn("long_sentence", self.codes(" ".join(["so'z"] * 28) + "."))

    def test_invalid_language(self):
        with self.assertRaises(ValueError):
            validate("Matn", language="other")

    def test_uz_cli_json(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, str(root / "uzbek_script_validator.py"), "--json", "--lang", "uz"],
            input="Yangi matn.", text=True, capture_output=True, check=True
        )
        data = json.loads(result.stdout)
        self.assertEqual(data["language"], "uz")
        self.assertEqual(data["version"], "0.2.0")

    def test_cli_stdin(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run(
            [sys.executable, str(root / "uzbek_script_validator.py"), "--json"],
            input="Yangi matn.", text=True, capture_output=True, check=True
        )
        self.assertEqual(json.loads(result.stdout)["word_count"], 2)


if __name__ == "__main__":
    unittest.main()
