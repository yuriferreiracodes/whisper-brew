import os
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import wizard  # noqa: E402
from settings import DEFAULTS  # noqa: E402


class Bridge(QObject):
    state_changed = Signal(str)


class RepairTests(unittest.TestCase):
    def setUp(self):
        self.qt = QApplication.instance() or QApplication([])
        self.app = Mock(settings=dict(DEFAULTS), **{"label.return_value": ""})
        self.model = Mock(size=1000, **{"is_ready.return_value": True})
        for name, value in (("choose", lambda _: self.model), ("download", Mock())):
            patcher = patch.object(wizard.models, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def wait_for(self, window, step):
        end = time.monotonic() + 3
        while window.step != step:
            self.assertLess(time.monotonic(), end, f"Still in {window.step}")
            self.qt.processEvents()
            time.sleep(0.005)

    def test_a_damaged_model_is_downloaded_again(self):
        window = wizard.Wizard(self.app, Bridge(), [], repair=True)
        self.assertEqual(window.pages.currentIndex(), window.MODEL)
        self.wait_for(window, "broken")
        wizard.models.download.assert_not_called()  # Only after the user agrees
        self.app.load_model.return_value = True
        window.advance()
        self.wait_for(window, "ready")
        wizard.models.download.assert_called_once()

    def test_closing_the_repair_keeps_the_app_open(self):
        window = wizard.Wizard(self.app, Bridge(), [], repair=True)
        self.wait_for(window, "broken")
        closed = Mock()
        window.finished.connect(closed)
        window.close()
        closed.assert_called_once()
        self.app.quit.assert_not_called()

    def test_a_model_that_does_not_load_can_be_downloaded_again(self):
        self.app.load_model.return_value = False
        window = wizard.Wizard(self.app, Bridge(), [])
        window.go(window.MODEL)
        self.wait_for(window, "broken")
        self.assertTrue(window.next.isEnabled())
        self.app.load_model.return_value = True
        window.advance()
        self.wait_for(window, "ready")
        wizard.models.download.assert_called_once()


if __name__ == "__main__":
    unittest.main()
