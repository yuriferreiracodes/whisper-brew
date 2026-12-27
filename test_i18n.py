import string
import unittest

import i18n


class TranslationTests(unittest.TestCase):
    def test_every_text_has_all_languages_and_the_same_fields(self):
        for key, texts in i18n.TEXT.items():
            with self.subTest(key=key):
                self.assertEqual(len(texts), len(i18n.LANGUAGES))
                self.assertTrue(all(texts))
                fields = [{f for _, f, _, _ in string.Formatter().parse(x) if f} for x in texts]
                self.assertTrue(all(f == fields[0] for f in fields))

    def test_switches_language(self):
        self.addCleanup(i18n.set_language, "en")
        for code, expected in (("en", "Quit"), ("pt", "Sair"), ("es", "Salir")):
            i18n.set_language(code)
            self.assertEqual(i18n.t("quit"), expected)
        self.assertIn("F8", i18n.t("idle", key="F8"))
        i18n.set_language("auto")
        self.assertIn(i18n.current_language(), i18n.LANGUAGES)


if __name__ == "__main__":
    unittest.main()
