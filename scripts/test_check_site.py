import tempfile
import unittest
from pathlib import Path

from check_site import check_site

VALID_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
VALID_JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 32


def build_valid_site(root: Path) -> None:
    (root / "CNAME").write_text("sinopepress.com\n", encoding="utf-8")
    (root / ".nojekyll").write_text("", encoding="utf-8")
    (root / "assets").mkdir(parents=True, exist_ok=True)
    (root / "assets" / "seal.jpg").write_bytes(VALID_JPG)
    (root / "book").mkdir(parents=True, exist_ok=True)
    (root / "book" / "cover.png").write_bytes(VALID_PNG)

    (root / "index.html").write_text(
        """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Sinope Press</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Vintage-illustrated picture books.">
  <meta property="og:title" content="Sinope Press">
  <meta property="og:description" content="Vintage-illustrated picture books.">
  <meta property="og:image" content="https://sinopepress.com/assets/seal.jpg">
  <script defer data-domain="sinopepress.com" src="https://lh.sinopepress.com/js/lighthouse.js"></script>
</head>
<body>
  <a class="card" href="book/">Book</a>
  <details id="privacy"><summary>Privacy</summary><p>hello@sinopepress.com</p></details>
</body>
</html>
""",
        encoding="utf-8",
    )

    (root / "book" / "index.html").write_text(
        """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Book — Sinope Press</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="A cautionary bedtime book.">
  <meta property="og:title" content="Book">
  <meta property="og:description" content="A cautionary bedtime book.">
  <meta property="og:image" content="https://sinopepress.com/book/cover.png">
  <script defer data-domain="sinopepress.com" src="https://lh.sinopepress.com/js/lighthouse.js"></script>
</head>
<body>
  <img src="cover.png" alt="Book cover">
  <form data-endpoint="https://lh.sinopepress.com/api/waitlist" data-site-id="sinopepress.com" data-book-id="book">
    <input type="email" name="email">
  </form>
  <details id="privacy"><summary>Privacy</summary><p>hello@sinopepress.com</p></details>
  <script>var u = "utm_source";</script>
</body>
</html>
""",
        encoding="utf-8",
    )


class TestCheckSite(unittest.TestCase):
    def test_valid_site_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_site(root)
            self.assertEqual(check_site(root), [])

    def test_catches_missing_cname_and_nojekyll(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_site(root)
            (root / "CNAME").unlink()
            (root / ".nojekyll").unlink()
            errs = check_site(root)
            self.assertTrue(any("CNAME" in e for e in errs))
            self.assertTrue(any(".nojekyll" in e for e in errs))

    def test_catches_mismatched_png_magic_bytes_and_oversized_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_site(root)
            (root / "book" / "cover.png").write_bytes(VALID_JPG)
            errs = check_site(root)
            self.assertTrue(any("magic header" in e for e in errs))

            (root / "book" / "cover.png").write_bytes(VALID_PNG + b"\x00" * (3 * 1024 * 1024 + 10))
            errs = check_site(root)
            self.assertTrue(any("3.00 MiB" in e for e in errs))

    def test_catches_broken_asset_missing_alt_and_mixed_content(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_site(root)
            page = root / "book" / "index.html"
            page.write_text(
                page.read_text(encoding="utf-8").replace(
                    '<img src="cover.png" alt="Book cover">',
                    '<img src="missing.png" alt=""><a href="http://example.com">x</a>',
                ),
                encoding="utf-8",
            )
            errs = check_site(root)
            self.assertTrue(any("missing descriptive alt text" in e for e in errs))
            self.assertTrue(any("broken local image src" in e for e in errs))
            self.assertTrue(any("insecure http://" in e for e in errs))

    def test_catches_missing_privacy_waitlist_and_placeholder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_valid_site(root)
            page = root / "book" / "index.html"
            text = page.read_text(encoding="utf-8")
            text = text.replace('id="privacy"', 'id="other"').replace("utm_source", "none")
            text = text.replace("</body>", "<p>Lorem ipsum dolor</p></body>")
            page.write_text(text, encoding="utf-8")
            errs = check_site(root)
            self.assertTrue(any('id="privacy"' in e for e in errs))
            self.assertTrue(any("utm_source" in e for e in errs))
            self.assertTrue(any("placeholder" in e for e in errs))


if __name__ == "__main__":
    unittest.main()
