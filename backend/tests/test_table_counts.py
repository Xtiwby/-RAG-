import io
import pytest
from openpyxl import Workbook
from test_api import client, admin, application_lifespan, kb, finish_upload, create_member, events
from app import table_counts, rag, store


def upload_table(headers, kid, rows, filename='出勤.xlsx'):
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    stream = io.BytesIO()
    workbook.save(stream)
    response = client.post('/api/documents', headers=headers, data={'knowledge_base_id':kid},
                           files={'file':(filename, stream.getvalue())})
    assert response.status_code == 201
    return finish_upload(headers, response.json())


@pytest.mark.parametrize('query', ['12.4团日活动有多少人请假', '12.4日团日活动有多少人请假'])
def test_full_sheet_count_ignores_topk_and_keeps_row_evidence(admin, monkeypatch, query):
    kid = kb(admin)
    rows = [['姓名','性别','12.4团日活动','12.5团日活动']]
    rows += [[f'同学{i}',None,'请假' if i in {1,7,15,19,24} else None,'请假'] for i in range(27)]
    doc = upload_table(admin,kid,rows)
    def no_model(*args, **kwargs):
        raise AssertionError('exact spreadsheet count must not call model or retrieval')
    monkeypatch.setattr(rag,'llm_config',no_model)
    monkeypatch.setattr(rag,'retrieve',no_model)
    output = events(client.post('/api/qa/stream',headers=admin,
                    json={'query':query,'knowledge_base_ids':[kid],'top_k':1}))
    text = ''.join(e.get('content','') for e in output if e['type']=='token')
    assert '5 人' in text
    meta = next(e for e in output if e['type']=='meta')
    assert len(meta['citations']) == 6
    assert {c['document_id'] for c in meta['citations']} == {doc['id']}
    proof = meta['pipeline']['table_count']['calculation']
    assert proof['column'] == '12.4团日活动'
    assert proof['scanned_people'] == 27
    assert proof['matched_rows'] == [3,9,17,21,26]
    assert next(e for e in output if e['type']=='done')
    assert table_counts.answer('12.4团日活动有多少人请假', [kid+999]) is None
    assert table_counts.answer('12.4团日活动有多少女生请假', [kid]) is None
    assert table_counts.answer('12.4团日活动有多少人没请假', [kid]) is None
    assert table_counts.answer('12.3团日活动有多少人请假', [kid]) is None
    assert table_counts.answer('12.3日团日活动有多少人请假', [kid]) is None
    _, other = create_member(admin)
    assert client.post('/api/qa/stream',headers=other,
                       json={'query':'12.4团日活动有多少人请假','knowledge_base_ids':[kid]}).status_code == 403


@pytest.mark.parametrize('rows', [
    [['姓名','12.4团日活动'],['甲','请假'],['甲','请假']],
    [['姓名','12.4团日活动'],['甲','=1+1']],
    [['姓名','12.4团日活动'],['甲','请假'],[None,'请假']],
    [['姓名','12.4团日活动','12.4日团日活动'],['甲','请假',None]],
])
def test_ambiguous_rows_do_not_publish_counts(admin, rows):
    kid = kb(admin)
    upload_table(admin,kid,rows)
    assert table_counts.answer('12.4团日活动有多少人请假',[kid]) is None


def test_multiple_files_are_not_added_and_zero_is_explicit(admin):
    kid = kb(admin)
    doc = upload_table(admin,kid,[['姓名','12.4团日活动'],['甲',None]])
    result = table_counts.answer('12.4团日活动有多少人请假',[kid])
    assert result['check']['calculation']['count'] == 0
    upload_table(admin,kid,[['姓名','12.4团日活动'],['乙','请假']],filename='另一班.xlsx')
    assert table_counts.answer('12.4团日活动有多少人请假',[kid]) is None
    store.execute('UPDATE documents SET deleted=1 WHERE id=?',(doc['id'],))
    assert table_counts.answer('12.4团日活动有多少人请假',[kid])['check']['calculation']['count'] == 1
