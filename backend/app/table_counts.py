"""Exact, scoped spreadsheet counts with original row citations.

Only handles an unambiguous column + exact cell value question. All other
questions retain normal RAG; retrieved top-K rows are never treated as totals.
"""
import hashlib
import re
import unicodedata
import zipfile
from . import store, object_storage, evidence_matching


def normalize(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str('' if value is None else value))).strip('？?。')


def _column_key(value):
    # Treat the optional day suffix in a leading dotted date as query wording.
    return re.sub(r'^(\d{1,2}\.\d{1,2})日(?!\d)', r'\1', normalize(value))


def answer(question, kb_ids):
    match = re.fullmatch(r'(.+?)(?:有多少人|有几人|多少人|几人)([^？?。]+)[？?。]?', normalize(question))
    if not match or not kb_ids:
        return None
    column, value = match.groups()
    # Additional predicates, negation, dates or prose must not become cell filters.
    if not column or len(value) > 20 or any(x in value for x in ('不', '未', '没', '和', '或', '且')):
        return None
    column_key = _column_key(column)
    marks = ','.join('?' for _ in kb_ids)
    documents = store.rows(f"""SELECT d.* FROM documents d
        WHERE d.knowledge_base_id IN ({marks}) AND d.deleted=0 AND d.status='ready'
        AND d.file_type='xlsx' AND d.id=(SELECT MAX(d2.id) FROM documents d2
          WHERE d2.name=d.name AND d2.knowledge_base_id=d.knowledge_base_id
          AND d2.deleted=0 AND d2.status='ready')""", kb_ids)
    candidates = []
    matching_documents = 0
    for doc in documents:
        # A header must exist in the indexed original, not in an LLM rewrite.
        chunks = store.rows('SELECT * FROM chunks WHERE document_id=? ORDER BY ordinal', (doc['id'],))
        if not any(_column_key(cell) == column_key for c in chunks for cell in c['text'].split(' | ')):
            continue
        matching_documents += 1
        if matching_documents > 1:
            return None
        try:
            result = _scan(doc, chunks, column_key, value)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            return None
        if result:
            candidates.extend(result)
    # Multiple sheets/files with the same event need clarification, not addition.
    if len(candidates) != 1:
        return None
    return candidates[0]


def _scan(doc, chunks, column_key, value):
    from openpyxl import load_workbook
    if not object_storage.exists(doc):
        return []
    by_section = {c['section']: c for c in chunks}
    results = []
    with object_storage.local_path(doc) as path:
        # Formula cells cannot supply a trustworthy count without recalculation.
        workbook = load_workbook(path, read_only=True, data_only=False)
        try:
            for sheet in workbook:
                if sheet.max_row > 100000 or sheet.max_column > 1000:
                    return []
                rows = list(sheet.iter_rows(values_only=True))
                headers = []
                for i, row in enumerate(rows):
                    keys = [_column_key(v) for v in row]
                    if column_key in keys and '姓名' in keys:
                        headers.append((i, keys))
                if not headers:
                    continue
                if len(headers) != 1:
                    return []
                index, keys = headers[0]
                if keys.count(column_key) != 1 or keys.count('姓名') != 1:
                    return []
                col, person = keys.index(column_key), keys.index('姓名')
                column = normalize(rows[index][col])
                selected = []; names = set(); scanned = 0
                for number, row in enumerate(rows[index + 1:], index + 2):
                    name, cell = normalize(row[person]), normalize(row[col])
                    if not name:
                        if cell:
                            return []
                        continue
                    if name in names or name.startswith('=') or cell.startswith('=') or name in {'合计', '总计', '姓名'}:
                        return []
                    names.add(name); scanned += 1
                    if cell == value:
                        selected.append(number)
                # Keep each contributing row independently reviewable in citations.
                if len(selected) > 18:
                    return []
                numbers = [index + 1, *selected]
                evidence = []
                for number in numbers:
                    chunk = by_section.get(f'{sheet.title} / 行 {number}')
                    raw = ' | '.join(str(v) for v in rows[number - 1] if v is not None)
                    if not chunk or chunk['text'] != raw:
                        return []
                    evidence.append({**chunk, 'chunk_id': chunk['id'], 'name': doc['name'],
                        'version': doc['version'], 'file_type': doc['file_type'],
                        'knowledge_base_id': doc['knowledge_base_id'], 'relevance': 1,
                        'source': f"{doc['name']} · {chunk['section']} · {doc['version']}"})
                text = f'{column}中标记为“{value}”的共有 {len(selected)} 人。' + ''.join(f'[{i}]' for i in range(1, len(evidence) + 1))
                quotes = [{'reference': i, **evidence_matching.locate(c['text'], c['text'])}
                          for i, c in enumerate(evidence, 1)]
                proof = {'operation': 'count_rows', 'document_id': doc['id'], 'document_sha256': doc['sha256'],
                         'sheet': sheet.title, 'column': column, 'value': value,
                         'header_row': index + 1, 'matched_rows': selected, 'scanned_people': scanned,
                         'count': len(selected)}
                check = {'claim_id': 1, 'text': text, 'sha256': hashlib.sha256(text.encode()).hexdigest(),
                         'references': list(range(1, len(evidence) + 1)), 'status': 'supported',
                         'reason_code': 'supported', 'reason': '完整扫描原表，按指定列精确匹配并计数',
                         'policy': 'spreadsheet-exact-count-v1', 'quotes': quotes, 'calculation': proof}
                results.append({'text': text, 'evidence': evidence, 'check': check})
        finally:
            workbook.close()
    return results
