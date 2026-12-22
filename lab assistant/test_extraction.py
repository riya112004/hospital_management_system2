import unittest
from unittest.mock import patch

from extraction import ExtractionError, extract_file


class PdfExtractionTests(unittest.TestCase):
    def test_invalid_pdf_raises_extraction_error(self):
        with self.assertRaisesRegex(ExtractionError, "PDF"):
            extract_file(b"%PDF-corrupt", "report.pdf")

    def test_invalid_pdf_without_pymupdf_raises_extraction_error(self):
        with patch("extraction.fitz", None):
            with self.assertRaisesRegex(ExtractionError, "PDF"):
                extract_file(b"%PDF-corrupt", "report.pdf")


if __name__ == "__main__":
    unittest.main()
