import struct
import tempfile
import unittest
from pathlib import Path
from piano_banks import PianoBanks, validate_sf2


def envelope():
    body=b'sfbk'+b''.join(b'LIST'+struct.pack('<I',4)+kind for kind in (b'INFO',b'sdta',b'pdta'))
    return b'RIFF'+struct.pack('<I',len(body))+body


class PianoBanksTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name);self.bank=PianoBanks(root/'supplied',root/'imported')

    def test_import_addressed_by_content_never_by_supplied_path(self):
        raw=envelope();item=self.bank.import_bank(raw,'../../outside.sf2')
        self.assertEqual(self.bank.file(item['id']).read_bytes(),raw)
        self.assertEqual(self.bank.file(item['id']).parent,self.bank.imported)
        self.assertNotIn('_path',self.bank.list()[0])
        self.bank.import_bank(raw,'another.sf2');self.assertEqual(len(self.bank.list()),1)

    def test_missing_path_and_path_traversal_are_rejected(self):
        for item in ('../outside.sf2','a'*64,'A'*64,''):
            with self.assertRaises(FileNotFoundError):self.bank.file(item)

    def test_invalid_or_truncated_import_creates_nothing(self):
        for raw in (b'bad',envelope()[:-1],envelope()+b'bad',b'RIFF'+struct.pack('<I',4)+b'sfbk'):
            with self.assertRaises(ValueError):self.bank.import_bank(raw,'bad.sf2')
        self.assertFalse(self.bank.imported.exists())

    def test_catalogue_skips_invalid_bank_and_invalidates_changed_content(self):
        self.bank.supplied.mkdir();p=self.bank.supplied/'local.sf2';p.write_bytes(envelope())
        self.assertEqual(len(self.bank.list()),1)
        p.write_bytes(b'invalid');self.assertEqual(self.bank.list(),[])


if __name__=='__main__':unittest.main()
