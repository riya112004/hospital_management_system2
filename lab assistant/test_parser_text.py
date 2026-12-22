import unittest

from report_analyzer.parser_text import parse_text_report


class FreeTextParserTests(unittest.TestCase):
    def test_long_prose_after_number_is_not_treated_as_a_unit(self):
        report = parse_text_report(
            "Fig. 1. Illustration of the treatment responses of the "
            "image-driven analyses across multiple sample cases"
        )

        self.assertEqual(report.results, [])


if __name__ == "__main__":
    unittest.main()
