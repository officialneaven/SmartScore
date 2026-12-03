"""Lyrics reader API and local separator entry-point regression."""
import io
import sys
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
import server


class AutomaticUploadTest(unittest.TestCase):
    def setUp(self):self.client=TestClient(server.app,base_url='http://localhost');self.addCleanup(self.client.close)

    def post(self,name,data):return self.client.post('/api/lyrics/read',files={'file':(name,data)})

    def test_utf8_and_pdf_text_preview(self):
        text='[Verse 1]\nEm sẽ hát'
        r=self.post('lyrics.md',text.encode('utf-8-sig'));self.assertEqual(r.status_code,200);self.assertEqual(r.json()['text'],text)
        writer=PdfWriter();page=writer.add_blank_page(width=300,height=200)
        font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
        page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):font})})
        content=DecodedStreamObject();content.set_data(b'BT /F1 12 Tf 20 100 Td (Em se hat) Tj ET')
        page[NameObject('/Contents')]=content;buffer=io.BytesIO();writer.write(buffer)
        r=self.post('lyrics.pdf',buffer.getvalue());self.assertEqual(r.status_code,200);self.assertIn('Em se hat',r.json()['text'])

    def test_blank_encrypted_broken_and_oversize_reject(self):
        writer=PdfWriter();writer.add_blank_page(width=100,height=100);buffer=io.BytesIO();writer.write(buffer)
        for name,data in [('scan.pdf',buffer.getvalue()),('empty.txt',b'  '),('bad.pdf',b'%PDF-bad'),('huge.txt',b'x'*(10*1024*1024+1))]:
            with self.subTest(name=name):self.assertEqual(self.post(name,data).status_code,422)
        writer.encrypt('secret');buffer=io.BytesIO();writer.write(buffer);self.assertEqual(self.post('locked.pdf',buffer.getvalue()).status_code,422)

    def test_separator_uses_current_python_instead_of_broken_windows_launcher(self):
        with patch.object(server.importlib.util,'find_spec',return_value=object()):
            cmd=server.separator_cmd()
        self.assertEqual(cmd[:2],[sys.executable,'-c']);self.assertIn('audio_separator.utils.cli',cmd[2])


if __name__=='__main__':unittest.main()
