import unittest
from pathlib import Path
from trading_lab.acquire_histdata import DownloadForm, FIELDS, acquire


class AcquireTests(unittest.TestCase):
    def test_only_download_form_selected(self):
        p = DownloadForm()
        p.feed('<form id="other"><input type="hidden" name="tk" value="wrong"></form>'
               '<form id="file_down" action="/get.php">' + ''.join(f'<input type="hidden" name="{k}" value="fake">' for k in FIELDS) + '</form>')
        p.validate()
        self.assertEqual(p.fields['tk'], 'fake')

    def test_unexpected_form_rejected(self):
        p = DownloadForm()
        p.feed('<form id="file_down" action="https://example.com/"></form>')
        with self.assertRaises(ValueError):
            p.validate()

    def test_invalid_month_rejected_before_connection(self):
        with self.assertRaises(ValueError):
            acquire(2016, 13, Path('unused.zip'))


if __name__ == '__main__':
    unittest.main()
