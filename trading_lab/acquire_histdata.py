"""Download one openly offered HistData XAUUSD monthly tick archive for local research."""
from __future__ import annotations

import argparse
import hashlib
import http.cookiejar
import json
import tempfile
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path


FIELDS = {'tk', 'date', 'datemonth', 'platform', 'timeframe', 'fxpair'}
HOST = 'www.histdata.com'
MAX_BYTES = 500 * 1024 * 1024


class DownloadForm(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active = False
        self.action = None
        self.fields = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form' and a.get('id') == 'file_down':
            self.active = True
            self.action = a.get('action')
        elif self.active and tag == 'input' and a.get('type') == 'hidden':
            if a.get('name') in FIELDS:
                self.fields[a['name']] = a.get('value', '')

    def handle_endtag(self, tag):
        if tag == 'form':
            self.active = False

    def validate(self):
        if self.action != '/get.php' or set(self.fields) != FIELDS or not all(self.fields.values()):
            raise ValueError('HistData download form changed or is incomplete; use official manual export')


class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme != 'https' or parsed.hostname != HOST:
            raise ValueError('unexpected download redirect; stop and review the official website')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def acquire(year: int, month: int, destination: Path) -> dict:
    if not 2009 <= year <= datetime.now(timezone.utc).year or not 1 <= month <= 12:
        raise ValueError('invalid year/month for XAUUSD archive')
    if destination.exists() or destination.suffix.lower() != '.zip':
        raise ValueError('destination must be a new .zip file')
    url = f'https://{HOST}/download-free-forex-historical-data/?/ascii/tick-data-quotes/xauusd/{year}/{month}'
    opener = urllib.request.build_opener(SameHostRedirect(), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    with opener.open(url, timeout=30) as response:
        parser = DownloadForm()
        parser.feed(response.read(2_000_000).decode('utf-8'))
    parser.validate()
    req = urllib.request.Request(urllib.parse.urljoin(url, parser.action),
                                 data=urllib.parse.urlencode(parser.fields).encode(), headers={'Referer': url})
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        archive_path = Path(temp) / 'download.zip'
        size = 0
        with opener.open(req, timeout=60) as response, archive_path.open('wb') as file:
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError('archive exceeds download size limit')
                file.write(chunk)
        with zipfile.ZipFile(archive_path) as archive:
            names = [entry.filename for entry in archive.infolist() if not entry.is_dir() and entry.filename.lower().endswith('.csv')]
            expected = f'DAT_ASCII_XAUUSD_T_{year}{month:02d}.csv'
            if names != [expected]:
                raise ValueError('unexpected archive contents; verify format manually')
        if destination.exists():
            raise FileExistsError(destination)
        with archive_path.open('rb') as file:
            digest = hashlib.file_digest(file, 'sha256').hexdigest()
        archive_path.rename(destination)
    return {'source_url': url, 'filename': destination.name, 'bytes': size, 'sha256': digest,
            'downloaded_at_utc': datetime.now(timezone.utc).isoformat(), 'rights_note': 'Public free download; local use only; redistribution rights not established'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--year', type=int, required=True)
    p.add_argument('--month', type=int, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--confirm-local-research', action='store_true', required=True, help='Confirm you will respect data terms and not redistribute without permission')
    args = p.parse_args()
    print(json.dumps(acquire(args.year, args.month, args.out), indent=2))


if __name__ == '__main__':
    main()
