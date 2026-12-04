"""Word preview access, conversion and failure regressions."""
import io
import zipfile
import pytest

from test_api import client, admin, application_lifespan, kb, finish_upload, create_member
from app import presentation_preview


def test_word_preview_preserves_original_and_checks_access(admin, monkeypatch):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Word 原文</w:t></w:r></w:p></w:body></w:document>')
    original = data.getvalue()
    uploaded = client.post('/api/documents', headers=admin,
                           data={'knowledge_base_id': kb(admin)},
                           files={'file': ('原文.docx', original)})
    assert uploaded.status_code == 201
    document_id = finish_upload(admin, uploaded.json())['id']
    url = f'/api/documents/{document_id}'
    _, other = create_member(admin)
    assert client.get(url + '/word-preview', headers=other).status_code == 403
    assert client.get(url + '/word-preview').status_code == 401

    conversions = []

    def convert(command, directory):
        conversions.append(command)
        assert (directory / 'slides.docx').read_bytes() == original
        assert command[command.index('--convert-to') + 1] == 'pdf:writer_pdf_Export'
        assert any(arg.startswith('-env:UserInstallation=') for arg in command)
        (directory / 'slides.pdf').write_bytes(b'%PDF-1.7\nword-preview')
        return 0

    monkeypatch.setattr(presentation_preview, '_soffice', lambda: 'test-converter')
    monkeypatch.setattr(presentation_preview, '_convert', convert)
    preview = client.get(url + '/word-preview', headers=admin)
    assert preview.status_code == 200
    assert preview.headers['content-type'] == 'application/pdf'
    assert preview.headers['cache-control'] == 'private, no-store'
    assert preview.content == b'%PDF-1.7\nword-preview'
    assert client.get(url + '/word-preview', headers=admin).content == preview.content
    assert len(conversions) == 1
    assert client.get(url + '/word-preview', headers=other).status_code == 403
    assert client.get(url + '/original', headers=admin).content == original
    assert client.get(url + '/presentation-preview', headers=admin).status_code == 415
    for cached in (presentation_preview.store.DATA / 'word-previews').glob('*.pdf'):
        cached.unlink()
    monkeypatch.setattr(presentation_preview, '_convert', lambda *args: 1)
    assert client.get(url + '/word-preview', headers=admin).status_code == 422
    monkeypatch.setattr(presentation_preview, '_soffice', lambda: None)
    unavailable = client.get(url + '/word-preview', headers=admin)
    assert unavailable.status_code == 503
    assert 'LibreOffice' in unavailable.json()['detail']


@pytest.mark.parametrize('file_type', ['docx', 'ppt', 'pptx', 'xls', 'xlsx'])
def test_word_cache_invalidates_and_coalesces(tmp_path, monkeypatch, file_type):
    from concurrent.futures import ThreadPoolExecutor
    import time

    monkeypatch.setattr(presentation_preview.store, 'DATA', tmp_path)
    source = tmp_path / ('source.' + file_type)
    preview = (presentation_preview.render_word if file_type == 'docx' else
               presentation_preview.render_spreadsheet if file_type in {'xls', 'xlsx'} else presentation_preview.render)
    kind = 'word' if file_type == 'docx' else 'spreadsheet' if file_type in {'xls', 'xlsx'} else 'presentation'
    source.write_bytes(b'original')
    document = {'id': 1, 'file_type': file_type, 'path': str(source), 'sha256': 'first'}
    calls = []

    def render(*args):
        calls.append(1)
        time.sleep(.05)
        return b'%PDF-1.7\npreview'

    monkeypatch.setattr(presentation_preview, '_render', render)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: preview(document), range(4)))
    assert all(result == results[0] for result in results)
    assert len(calls) == 1
    document['sha256'] = 'second'
    preview(document)
    assert len(calls) == 2
    source.write_bytes(b'changed original')
    preview(document)
    assert len(calls) == 3
    for cached in (tmp_path / (kind + '-previews')).glob('*.pdf'):
        cached.write_bytes(b'corrupted')
    preview(document)
    assert len(calls) == 4


def test_spreadsheet_preview_access_cache_and_original(admin, monkeypatch):
    from openpyxl import Workbook
    workbook = Workbook()
    workbook.active.append(['中文标题', 123])
    workbook.create_sheet('第二张表').append(['第二张表内容'])
    stream = io.BytesIO()
    workbook.save(stream)
    original = stream.getvalue()
    response = client.post('/api/documents', headers=admin,
                           data={'knowledge_base_id': kb(admin)},
                           files={'file': ('原文.xlsx', original)})
    assert response.status_code == 201
    document_id = finish_upload(admin, response.json())['id']
    url = f'/api/documents/{document_id}'
    _, other = create_member(admin)
    assert client.get(url + '/spreadsheet-preview', headers=other).status_code == 403
    assert client.get(url + '/spreadsheet-preview').status_code == 401
    calls = []

    def convert(command, directory):
        calls.append(command)
        assert (directory / 'slides.xlsx').read_bytes() == original
        assert command[command.index('--convert-to') + 1] == 'pdf:calc_pdf_Export'
        (directory / 'slides.pdf').write_bytes(b'%PDF-1.7\nspreadsheet-preview')
        return 0

    monkeypatch.setattr(presentation_preview, '_soffice', lambda: 'test-converter')
    monkeypatch.setattr(presentation_preview, '_convert', convert)
    preview = client.get(url + '/spreadsheet-preview', headers=admin)
    assert preview.status_code == 200
    assert preview.headers['content-type'] == 'application/pdf'
    assert preview.headers['cache-control'] == 'private, no-store'
    assert client.get(url + '/spreadsheet-preview', headers=admin).content == preview.content
    assert len(calls) == 1
    assert client.get(url + '/spreadsheet-preview', headers=other).status_code == 403
    assert client.get(url + '/original', headers=admin).content == original
    assert client.get(url + '/word-preview', headers=admin).status_code == 415
