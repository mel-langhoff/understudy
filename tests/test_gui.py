import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import unittest
from PIL import Image
from PySide6.QtWidgets import QApplication
from understudy2.app import Window
from understudy2.core import Project


class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_tabs_and_editing(self):
        w = Window(demo=False)
        a = w.current()
        a.project.change(Image.new("RGB", (10, 10), "white"))
        a.sync()
        a.operation("invert")
        self.assertEqual(a.project.stencil.getpixel((0, 0)), (0, 0, 0))
        b = w.new_project()
        self.assertIsNone(b.project.stencil)
        self.assertEqual(w.tabs.count(), 2)
        a.undo()
        self.assertEqual(a.project.stencil.getpixel((0, 0)), (255, 255, 255))
        w.deleteLater()

    def test_blank_start_and_layer_preview(self):
        w = Window(demo=False)
        self.assertIsNone(w.current().project.photo)
        w.current().project.change(Image.new("RGB", (36, 48), "black"))
        w.current().sync()
        w.send_layer()
        self.assertEqual(w.stack.currentIndex(), 1)
        w.lab.blank()
        self.assertEqual(len(w.lab.layers), 2)
        w.lab.list.setCurrentRow(1)
        w.lab.move(-1)
        self.assertTrue(w.lab.layers[0][0].startswith("Blank"))
        w.lab.remove()
        self.assertEqual(len(w.lab.layers), 1)
        w.deleteLater()


if __name__ == "__main__":
    unittest.main()
