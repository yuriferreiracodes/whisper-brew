import unittest

import clipboard

CF_DIB = 8
IMAGE = ((40).to_bytes(4, "little") + (2).to_bytes(4, "little") * 2 + b"\x01\x00\x20\x00" + bytes(24)
         + b"\x10\x80\xf0\xff" * 4)


class ClipboardTests(unittest.TestCase):
    """These tests use the real clipboard and put its content back."""

    def setUp(self):
        self.addCleanup(clipboard.replace, clipboard.snapshot())

    def test_text_round_trip(self):
        for text in ("ação 😀\r\nlinha 2", "x" * 100_000):
            clipboard.set_text(text)
            self.assertEqual(clipboard.get_text(), text)

    def test_restores_an_image_after_a_paste(self):
        clipboard.replace([(CF_DIB, IMAGE)])
        old = clipboard.snapshot()
        clipboard.set_text("dictated")
        self.assertNotIn(CF_DIB, dict(clipboard.snapshot()))
        clipboard.replace(old)
        self.assertEqual(dict(clipboard.snapshot())[CF_DIB][:len(IMAGE)], IMAGE)
        self.assertEqual(clipboard.get_text(), "")

    def test_restores_an_empty_clipboard(self):
        clipboard.replace([])
        self.assertEqual(clipboard.snapshot(), [])

    def test_dictated_text_is_marked_as_private(self):
        private = {fmt for fmt, _ in clipboard._PRIVATE}
        self.assertEqual(len(private), 3)
        clipboard.set_text("dictated")
        self.assertLessEqual(private, set(dict(clipboard.snapshot())))
        clipboard.set_text("public", private=False)
        self.assertFalse(private & set(dict(clipboard.snapshot())))


if __name__ == "__main__":
    unittest.main()
