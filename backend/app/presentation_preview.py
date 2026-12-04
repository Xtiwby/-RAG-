"""Render Office originals as PDFs for the document viewer."""

import os
import hashlib
import json
import shutil
import signal
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from threading import BoundedSemaphore, Lock

from fastapi import HTTPException

from . import object_storage, store


POWERPOINT_TYPES = {'ppt', 'pptx'}
LEGACY_OFFICE_TYPES = {'doc': 'docx', 'xls': 'xlsx'}
_slots = BoundedSemaphore(2)
_preview_locks = [Lock() for _ in range(32)]
_profile_settings = '''<?xml version="1.0" encoding="UTF-8"?>
<oor:items xmlns:oor="http://openoffice.org/2001/registry">
  <item oor:path="/org.openoffice.Office.Common/Security/Scripting">
    <prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>
  </item>
</oor:items>'''


def _soffice():
    configured = os.getenv('RAG_SOFFICE_PATH', '').strip()
    if configured:
        return shutil.which(configured)

    if os.name == 'nt':
        portable = Path(__file__).resolve().parents[1] / '.model-tools' / 'libreoffice'
        roots = [portable, portable / 'LibreOffice']
        roots.extend(Path(value) / 'LibreOffice' for key in
                     ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)')
                     if (value := os.environ.get(key)))
        for root in roots:
            candidate = root / 'program' / 'soffice.com'
            if candidate.is_file():
                return str(candidate)
        return shutil.which('soffice.com') or shutil.which('soffice.exe')

    return shutil.which('soffice') or shutil.which('libreoffice')


def _convert_office(executable, staged, target):
    """Convert one staged legacy Office file; the caller verifies the output file."""
    options = ({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt'
               else {'start_new_session': True})
    result = subprocess.run(
        [executable, '--headless', '--norestore', '--convert-to', target,
         '--outdir', str(staged.parent), str(staged)],
        cwd=str(staged.parent), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, timeout=120, **options)
    return result.returncode


@contextmanager
def legacy_office(path, suffix):
    """Yield a converted modern Office file for a .doc or .xls original."""
    target = LEGACY_OFFICE_TYPES[suffix]
    executable = _soffice()
    if not executable:
        raise ValueError('旧版 Office 文件需要安装 LibreOffice，或在 backend/.env 设置 RAG_SOFFICE_PATH')
    with tempfile.TemporaryDirectory(prefix='rag-legacy-') as folder:
        staged = Path(folder) / ('original.' + suffix)
        staged.write_bytes(Path(path).read_bytes())
        code = _convert_office(executable, staged, target)
        converted = staged.with_suffix('.' + target)
        if code != 0 or not converted.is_file():
            raise ValueError('旧版 Office 文件转换失败，请用 Office 另存为 ' + target + ' 后重新上传')
        yield converted, target


def _convert(command, workdir):
    options = ({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt'
               else {'start_new_session': True})
    with subprocess.Popen(command, cwd=workdir, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          **options) as process:
        try:
            return process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            # The console launcher starts another process to render the file.
            if os.name == 'nt':
                taskkill = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32' / 'taskkill.exe'
                try:
                    subprocess.run([str(taskkill), '/PID', str(process.pid), '/T', '/F'],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW, timeout=5)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                if process.poll() is None:
                    process.kill()
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            raise


def render_word(document):
    return _cached_render(document, {'doc', 'docx'}, 'Word 文档', 'word')


def render_spreadsheet(document):
    return _cached_render(document, {'xls', 'xlsx'}, 'Excel 表格', 'spreadsheet')


def render(document):
    return _cached_render(document, POWERPOINT_TYPES, '幻灯片', 'presentation')


def _cached_render(document, supported_types, label, kind):
    # Access control remains in the route, before any cache lookup.
    if document['file_type'] not in supported_types:
        raise HTTPException(415, f'此接口只支持 {label}预览。')
    if not object_storage.exists(document):
        raise HTTPException(404, f'找不到原始{label}文件。')
    identity = {key: document.get(key) for key in
                ('id', 'sha256', 'file_type', 'path', 'storage_backend',
                 'storage_bucket', 'object_key', 'object_version_id')}
    if document.get('storage_backend') != 's3':
        stat = Path(document['path']).stat()
        identity['stat'] = (stat.st_size, stat.st_mtime_ns)
    key = hashlib.sha256((kind + '-pdf-v1:' + json.dumps(identity, sort_keys=True)).encode()).hexdigest()
    cache = store.DATA / (kind + '-previews')
    target = cache / (key + '.pdf')
    # Striped locks bound memory and let simultaneous requests reuse one result.
    with _preview_locks[int(key[:8], 16) % len(_preview_locks)]:
        if target.is_file():
            data = target.read_bytes()
            if data.startswith(b'%PDF-'):
                return data
        data = _render(document, supported_types, label)
        cache.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=cache, suffix='.tmp', delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
            os.replace(temporary, target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return data


def _render(document, supported_types, label):
    if document['file_type'] not in supported_types:
        raise HTTPException(415, f'此接口只支持 {label}预览。')
    if not object_storage.exists(document):
        raise HTTPException(404, f'找不到原始{label}文件。')
    executable = _soffice()
    if not executable:
        raise HTTPException(503, f'{label}预览需要后端安装 LibreOffice。可先下载原文件查看。')
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, f'{label}预览正在处理其他文件，请稍后重试。')

    try:
        with tempfile.TemporaryDirectory(prefix='rag-slide-preview-') as directory:
            workdir = Path(directory).resolve()
            profile = workdir / 'profile'
            (profile / 'user').mkdir(parents=True)
            (profile / 'user' / 'registrymodifications.xcu').write_text(_profile_settings, encoding='utf-8')
            source = workdir / ('slides.' + document['file_type'])
            with object_storage.local_path(document) as original:
                shutil.copyfile(original, source)

            output = workdir / 'slides.pdf'
            pdf_filter = 'pdf:impress_pdf_Export:{"ExportHiddenSlides":{"type":"boolean","value":"true"}}'
            if document['file_type'] in {'doc', 'docx'}:
                pdf_filter = 'pdf:writer_pdf_Export'
            elif document['file_type'] in {'xls', 'xlsx'}:
                pdf_filter = 'pdf:calc_pdf_Export'
            command = [executable, '-env:UserInstallation=' + profile.as_uri(),
                       '--headless', '--norestore', '--convert-to', pdf_filter,
                       '--outdir', str(workdir), str(source)]
            if _convert(command, workdir) or not output.is_file():
                raise HTTPException(422, f'无法生成{label}预览，文件可能已加密或损坏。')
            if output.stat().st_size > 100 * 1024 * 1024:
                raise HTTPException(422, f'{label}预览过大，请下载原文件查看。')
            data = output.read_bytes()
            if not data.startswith(b'%PDF-'):
                raise HTTPException(422, f'生成的{label}预览无法读取。')
            return data
    except subprocess.TimeoutExpired:
        raise HTTPException(504, f'生成{label}预览超时，请重试。') from None
    except FileNotFoundError:
        raise HTTPException(503, f'原文件或{label}转换器暂不可用，请重试。') from None
    except OSError:
        raise HTTPException(503, f'{label}预览暂不可用，请重试。') from None
    finally:
        _slots.release()
