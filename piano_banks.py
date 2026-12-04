"""Local, content-addressed SF2 catalogue; sound banks are never session payloads."""
import hashlib
import re
import struct
from pathlib import Path

MAX_BANK_BYTES = 64 * 1024 * 1024


def validate_sf2(data: bytes) -> None:
    if not 12 <= len(data) <= MAX_BANK_BYTES:
        raise ValueError('SoundFont phải có kích thước dưới 64 MB.')
    if data[:4] != b'RIFF' or data[8:12] != b'sfbk' or struct.unpack_from('<I', data, 4)[0] + 8 != len(data):
        raise ValueError('File không phải SoundFont SF2 hợp lệ.')
    lists = set()
    offset = 12
    while offset + 8 <= len(data):
        size = struct.unpack_from('<I', data, offset + 4)[0]
        if offset + 8 + size > len(data):
            raise ValueError('SoundFont bị cắt thiếu dữ liệu.')
        if data[offset:offset + 4] == b'LIST' and size >= 4:
            lists.add(data[offset + 8:offset + 12])
        offset += 8 + size + size % 2
    if offset != len(data) or not {b'INFO', b'sdta', b'pdta'} <= lists:
        raise ValueError('SoundFont thiếu bảng âm thanh hoặc preset.')


class PianoBanks:
    def __init__(self, supplied: Path, imported: Path):
        self.supplied, self.imported = supplied, imported
        self._cache = {}

    def catalogue(self):
        found = {}
        for directory in (self.supplied, self.imported):
            for path in sorted(directory.glob('*.sf2')):
                # Do not let a symlink/junction expose files outside these roots.
                if path.resolve().parent != directory.resolve():
                    continue
                stat = path.stat()
                if stat.st_size > MAX_BANK_BYTES:
                    continue
                key = (str(path), stat.st_mtime_ns, stat.st_size)
                try:
                    if key not in self._cache:
                        data = path.read_bytes()
                        validate_sf2(data)
                        self._cache[key] = hashlib.sha256(data).hexdigest()
                    digest = self._cache[key]
                except (OSError, ValueError):
                    continue
                found.setdefault(digest, {'id': digest, 'name': path.stem, 'size': stat.st_size, '_path': path})
        return found

    def list(self):
        return [{k: v for k, v in item.items() if k != '_path'} for item in self.catalogue().values()]

    def file(self, bank_id):
        if not re.fullmatch(r'[a-f0-9]{64}', bank_id):
            raise FileNotFoundError('Không tìm thấy SoundFont đã lưu. Hãy chọn lại file SF2.')
        item = self.catalogue().get(bank_id)
        if not item:
            raise FileNotFoundError('Không tìm thấy SoundFont đã lưu. Hãy chọn lại file SF2.')
        return item['_path']

    def import_bank(self, data, filename):
        validate_sf2(data)
        digest = hashlib.sha256(data).hexdigest()
        self.imported.mkdir(parents=True, exist_ok=True)
        path = self.imported / f'{digest}.sf2'
        if not path.exists():
            path.write_bytes(data)
        return {'id': digest, 'name': Path(filename or 'Piano.sf2').stem, 'size': len(data)}
