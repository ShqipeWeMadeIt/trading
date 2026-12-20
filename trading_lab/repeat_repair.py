"""Explicit, hash-bound verification/removal of a repeated contiguous HistData CSV block."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RepeatRepair:
    source_sha256: str
    first_row: int
    length: int

    def __post_init__(self):
        if (not isinstance(self.source_sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', self.source_sha256)
                or type(self.first_row) is not int or self.first_row < 1
                or type(self.length) is not int or not 2 <= self.length <= 100_000):
            raise ValueError('invalid hash-bound repeated block specification')


def load_repairs(path: Path) -> dict[str, RepeatRepair]:
    def no_duplicate_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate key in repair specification')
            result[key] = value
        return result
    content = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=no_duplicate_keys)
    if not isinstance(content, dict) or not content:
        raise ValueError('repair specification must map archive names to repairs')
    result = {}
    for name, spec in content.items():
        if not re.fullmatch(r'histdata-xauusd-\d{4}-\d{2}\.zip', name) or not isinstance(spec, dict):
            raise ValueError('expected a monthly HistData archive filename and repair object')
        if set(spec) != {'source_sha256', 'first_row', 'length'}:
            raise ValueError('unexpected or missing repair field')
        result[name] = RepeatRepair(**spec)
    return result


def checked_rows(reader, repair: RepeatRepair):
    """Keep first block, skip second only if full original CSV field sequences match exactly.

    This is transactional at the ingestion layer: an error anywhere prevents publication.
    Caller must verify the archive hash before and after consuming this generator.
    """
    first, size = repair.first_row, repair.length
    saved = []
    verified = 0
    for number, row in enumerate(reader, 1):
        if first <= number < first + size:
            saved.append(row)
            if len(saved) == size and (not saved[0] or not saved[-1] or saved[-1][0] <= saved[0][0]):
                raise ValueError('specified block does not contain a timestamp advance')
        elif first + size <= number < first + 2 * size:
            if len(saved) != size or row != saved[number - first - size]:
                raise ValueError('specified repeated block differs in original CSV fields or order')
            verified += 1
            continue
        yield number, row
    if verified != size:
        raise ValueError('specified repeated block is truncated or absent')
