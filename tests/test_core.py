import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from PIL import Image
from understudy2.core import Project, adjust, transform, print_image, export_pdf, load_image


class CoreTests(unittest.TestCase):
    def test_threshold(self):
        im = Image.new("RGB", (2, 1))
        im.putdata([(60, 60, 60), (190, 190, 190)])
        self.assertEqual(
            [adjust(im, 128).getpixel((x, 0)) for x in range(2)],
            [(0, 0, 0), (255, 255, 255)],
        )

    def test_undo_redo(self):
        p = Project()
        p.change(Image.new("RGB", (2, 2), "white"))
        p.change(transform(p.stencil, "invert"))
        self.assertEqual(p.stencil.getpixel((0, 0)), (0, 0, 0))
        p.undo()
        self.assertEqual(p.stencil.getpixel((0, 0)), (255, 255, 255))
        p.redo()
        self.assertEqual(p.stencil.getpixel((0, 0)), (0, 0, 0))

    def test_print_dimensions(self):
        self.assertEqual(
            print_image(Image.new("RGB", (100, 200)), 4, 6).size, (1200, 1800)
        )

    def test_project_roundtrip(self):
        with TemporaryDirectory() as d:
            p = Project(
                "Banjo",
                Image.new("RGB", (3, 4), "red"),
                Image.new("RGB", (2, 3), "black"),
            )
            path = Path(d) / "test.understudy"
            p.save(path)
            q = Project.read(path)
            self.assertEqual(q.name, p.name)
            self.assertEqual(q.photo.tobytes(), p.photo.tobytes())
            self.assertEqual(q.stencil.tobytes(), p.stencil.tobytes())
            pdf = Path(d) / "test.pdf"
            export_pdf(q.stencil, pdf, 4, 6)
            self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))

    def test_alpha_white(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "transparent.png"
            Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(path)
            self.assertEqual(load_image(path).getpixel((0, 0)), (255, 255, 255))

    def test_crop_empty(self):
        im = Image.new("RGB", (10, 10), "white")
        self.assertEqual(transform(im, "crop").size, im.size)


if __name__ == "__main__":
    unittest.main()
