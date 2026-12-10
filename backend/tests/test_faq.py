"""FAQ knowledge base lifecycle, ACL, routing and chat integration tests."""
import io

from openpyxl import Workbook

from test_api import application_lifespan, admin, client, configured, create_member, events, kb, response_text, save_config, upload
from app import local_models, rag, store


def create_faq(headers, kid, chunk_id, question='检查发动机机油前需要做什么？'):
    response = client.post('/api/faqs', headers=headers, json={
        'knowledge_base_id': kid,
        'standard_question': question,
        'standard_answer': '车辆应停在平坦地面，关闭发动机并等待数分钟后读取机油尺。',
        'variants': ['什么时候可以看机油尺？', '查机油前要熄火吗？'],
        'keywords': ['机油', '机油尺', '熄火', '等待'],
        'category': '车辆保养',
        'evidence_chunk_ids': [chunk_id],
    })
    assert response.status_code == 201, response.text
    return response.json()


def test_faq_lifecycle_version_acl_and_three_retrieval_modes(admin, monkeypatch):
    kid = kb(admin, 'FAQ 车辆知识库')
    doc = upload(admin, kid, name='机油检查.md', text='# 发动机机油检查\n\n车辆应停在平坦地面，关闭发动机并等待数分钟后读取机油尺。')
    item = create_faq(admin, kid, doc['chunks'][0]['id'])
    assert item['status'] == 'draft' and item['version'] == 1

    published = client.post(f"/api/faqs/{item['id']}/lifecycle", headers=admin, json={'status': 'published'})
    assert published.status_code == 200, published.text
    assert published.json()['status'] == 'published'

    result = client.post('/api/faqs/search', headers=admin, json={
        'query': '什么时候可以看机油尺？', 'mode': 'hybrid', 'knowledge_base_ids': [kid], 'rerank': True,
    })
    assert result.status_code == 200, result.text
    payload = result.json()
    assert payload['route'] == 'high'
    assert payload['results'][0]['id'] == item['id']
    assert payload['results'][0]['citations'][0]['chunk_id'] == doc['chunks'][0]['id']
    for mode in ('keyword', 'vector', 'hybrid'):
        response = client.post('/api/faqs/search', headers=admin, json={
            'query': '什么时候可以看机油尺？', 'mode': mode, 'knowledge_base_ids': [kid], 'rerank': True,
        })
        assert response.status_code == 200 and response.json()['results'][0]['id'] == item['id']

    paraphrase = client.post('/api/faqs/search', headers=admin, json={
        'query': '检查机油前要等待多久，为什么？', 'mode': 'hybrid',
        'knowledge_base_ids': [kid], 'rerank': True,
    }).json()
    assert paraphrase['route'] == 'high'
    assert paraphrase['pipeline']['keyword_hits'] >= 2

    monkeypatch.setenv('RAG_FAQ_HIGH_THRESHOLD', '0.9999')
    monkeypatch.setenv('RAG_FAQ_MEDIUM_THRESHOLD', '0.80')
    assert client.post('/api/faqs/search', headers=admin, json={
        'query': '什么时候可以看机油尺？', 'mode': 'hybrid', 'knowledge_base_ids': [kid],
    }).json()['route'] == 'medium'
    assert client.post('/api/faqs/search', headers=admin, json={
        'query': '量子纠缠卫星通信协议', 'mode': 'hybrid', 'knowledge_base_ids': [kid],
    }).json()['route'] == 'low'

    user, member = create_member(admin)
    assert item['id'] not in {row['id'] for row in client.get('/api/faqs?include_all=true', headers=member).json()}
    client.put(f"/api/users/{user['id']}/grants", headers=admin,
               json={'grants': [{'knowledge_base_id': kid, 'access': 'read'}]})
    visible = client.get(f'/api/faqs?knowledge_base_id={kid}', headers=member)
    assert visible.status_code == 200 and visible.json()[0]['id'] == item['id']
    forbidden = client.patch(f"/api/faqs/{item['id']}", headers=member, json={
        'knowledge_base_id': kid, 'standard_question': '篡改', 'standard_answer': '不允许', 'evidence_chunk_ids': [doc['chunks'][0]['id']],
    })
    assert forbidden.status_code == 403

    version = client.post(f"/api/faqs/{item['id']}/versions", headers=admin)
    assert version.status_code == 201, version.text
    assert version.json()['version'] == 2 and version.json()['status'] == 'draft'
    assert client.patch(f"/api/faqs/{item['id']}", headers=admin, json={
        'knowledge_base_id': kid, 'standard_question': '不能直接改已发布版本', 'standard_answer': '不应成功',
        'evidence_chunk_ids': [doc['chunks'][0]['id']],
    }).status_code == 409


def test_high_confidence_faq_answers_without_calling_document_rag_or_kimi(admin, monkeypatch):
    kid = kb(admin, 'FAQ 直答知识库')
    doc = upload(admin, kid, name='轮胎压力.md', text='# 轮胎检查\n\n轮胎压力应在冷车状态下按车辆制造商标注值检查。')
    item = create_faq(admin, kid, doc['chunks'][0]['id'], '轮胎压力应该在什么状态下检查？')
    client.patch(f"/api/faqs/{item['id']}", headers=admin, json={
        'knowledge_base_id': kid,
        'standard_question': '轮胎压力应该在什么状态下检查？',
        'standard_answer': '轮胎压力应在冷车状态下按车辆制造商标注值检查。',
        'variants': ['什么时候测胎压？'], 'keywords': ['轮胎', '胎压', '冷车'],
        'category': '轮胎', 'evidence_chunk_ids': [doc['chunks'][0]['id']],
        'expected_updated_at': item['updated_at'],
    })
    client.post(f"/api/faqs/{item['id']}/lifecycle", headers=admin, json={'status': 'published'})

    async def forbidden_retrieve(*_args, **_kwargs):
        raise AssertionError('高置信 FAQ 不应调用文档 RAG')
    async def forbidden_model(*_args, **_kwargs):
        raise AssertionError('高置信 FAQ 不应调用 Kimi')
        yield
    monkeypatch.setattr(rag, 'retrieve', forbidden_retrieve)
    monkeypatch.setattr(rag, 'llm_stream', forbidden_model)

    stream = events(client.post('/api/qa/stream', headers=admin, json={
        'query': '轮胎压力应该在什么状态下检查？', 'mode': 'hybrid', 'knowledge_base_ids': [kid],
    }))
    answer = response_text(stream)
    assert '冷车状态' in answer and '[1]' in answer
    meta = next(event for event in stream if event['type'] == 'meta')
    assert meta['pipeline']['source'] == 'faq'
    feedback_id = meta['pipeline']['faq_feedback_id']
    done = next(event for event in stream if event['type'] == 'done')
    assert done['timings']['total_ms'] >= 0
    assert client.post(f'/api/faqs/feedback/{feedback_id}', headers=admin,
                       json={'helpful': True, 'reason': '标准答案正确'}).status_code == 200
    assert store.one('SELECT helpful FROM faq_feedback WHERE id=?', (feedback_id,))['helpful'] == 1


def test_faq_embedding_failure_preserves_exact_match_and_skips_retry_in_qa(admin, configured, monkeypatch):
    kid = kb(admin)
    doc = upload(admin, kid, text='车辆应停在平坦地面，关闭发动机并等待数分钟后读取机油尺。')
    item = create_faq(admin, kid, doc['chunks'][0]['id'])
    assert client.post(f"/api/faqs/{item['id']}/lifecycle", headers=admin, json={'status': 'published'}).status_code == 200
    save_config(admin, lambda cfg: (cfg['embedding'].update(provider='local', model='BAAI/bge-m3'),
                                   cfg['reranking'].update(provider='local'),
                                   cfg['retrieval'].update(cross_language=False)))
    calls = []

    def unavailable(config, texts, pairs):
        calls.append(pairs)
        raise TimeoutError

    monkeypatch.setattr(local_models, '_infer', unavailable)
    body = {'mode': 'hybrid', 'knowledge_base_ids': [kid]}
    exact = events(client.post('/api/qa/stream', headers=admin, json={**body, 'query': '什么时候可以看机油尺？'}))
    exact_meta = next(event for event in exact if event['type'] == 'meta')
    assert exact_meta['pipeline']['source'] == 'faq'
    assert exact_meta['pipeline']['local_model_fallback']['stage'] == 'embedding'
    assert '关闭发动机' in response_text(exact)

    unrelated = events(client.post('/api/qa/stream', headers=admin, json={**body, 'query': '机油能作为卫星通信电源吗？'}))
    unrelated_meta = next(event for event in unrelated if event['type'] == 'meta')
    assert unrelated_meta['pipeline']['source'] == 'document-rag'
    assert unrelated_meta['pipeline']['effective_mode'] == 'keyword'
    assert unrelated_meta['citations'] == []
    assert '证据不足' in response_text(unrelated)
    assert calls == [False, False]


def test_faq_publish_requires_traceable_evidence(admin):
    kid = kb(admin, 'FAQ 证据约束')
    draft = client.post('/api/faqs', headers=admin, json={
        'knowledge_base_id': kid, 'standard_question': '没有证据可以发布吗？',
        'standard_answer': '不可以。', 'variants': [], 'keywords': [], 'category': '规则', 'evidence_chunk_ids': [],
    })
    assert draft.status_code == 201
    publish = client.post(f"/api/faqs/{draft.json()['id']}/lifecycle", headers=admin, json={'status': 'published'})
    assert publish.status_code == 422 and '来源证据' in publish.text


def test_faq_delete_removes_entire_version_family_and_related_data(admin):
    kid = kb(admin, 'FAQ 删除知识库')
    doc = upload(admin, kid, name='删除测试.md', text='# 删除测试\n\n问答对删除时应清理全部版本和关联数据。')
    item = create_faq(admin, kid, doc['chunks'][0]['id'], '删除问答对时会清理什么？')
    client.post(f"/api/faqs/{item['id']}/lifecycle", headers=admin, json={'status': 'published'})
    version_response = client.post(f"/api/faqs/{item['id']}/versions", headers=admin)
    assert version_response.status_code == 201, version_response.text
    version = version_response.json()

    admin_id = store.one("SELECT id FROM users WHERE username='admin'")['id']
    store.execute('''INSERT INTO faq_feedback(faq_id,faq_version,user_id,query,retrieval_mode,score,latency_ms,created_at)
        VALUES(?,?,?,?,?,?,?,?)''', (item['id'], 1, admin_id, '删除测试', 'hybrid', 1.0, 1, store.now()))

    _, member = create_member(admin)
    assert client.delete(f"/api/faqs/{item['id']}", headers=member).status_code == 403

    deleted = client.delete(f"/api/faqs/{version['id']}", headers=admin)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()['deleted_versions'] == 2
    assert client.get(f"/api/faqs/{item['id']}", headers=admin).status_code == 404
    assert client.get(f"/api/faqs/{version['id']}", headers=admin).status_code == 404
    assert store.one('SELECT COUNT(*) n FROM faq_variants WHERE faq_id IN (?,?)',
                     (item['id'], version['id']))['n'] == 0
    assert store.one('SELECT COUNT(*) n FROM faq_feedback WHERE faq_id IN (?,?)',
                     (item['id'], version['id']))['n'] == 0


def test_faq_csv_import_preflight_is_atomic_and_detects_duplicate_rows(admin):
    kid = kb(admin, 'FAQ 批量导入')
    doc = upload(admin, kid, name='批量导入证据.md', text='# 保养\n\n制动液应按车辆说明书规定周期检查。')
    chunk_id = doc['chunks'][0]['id']
    invalid = ('标准问题,标准答案,相似问法,关键词,分类,证据片段ID\n'
               f'制动液何时检查？,按车辆说明书规定周期检查。,多久检查制动液,制动液|周期,保养,{chunk_id}\n'
               f'制动液何时检查？,重复问题不应导入。,另一问法,制动液,保养,{chunk_id}\n')
    preview = client.post('/api/faqs/import', headers=admin,
                          data={'knowledge_base_id': kid, 'commit': 'false'},
                          files={'file': ('faqs.csv', invalid.encode('utf-8-sig'), 'text/csv')})
    assert preview.status_code == 200, preview.text
    assert preview.json()['valid'] is False
    assert '重复' in ''.join(preview.json()['rows'][1]['errors'])

    rejected = client.post('/api/faqs/import', headers=admin,
                           data={'knowledge_base_id': kid, 'commit': 'true'},
                           files={'file': ('faqs.csv', invalid.encode('utf-8-sig'), 'text/csv')})
    assert rejected.status_code == 200 and rejected.json()['committed'] is False
    assert store.one('SELECT COUNT(*) n FROM faq_items WHERE knowledge_base_id=?', (kid,))['n'] == 0

    valid = ('标准问题,标准答案,相似问法,关键词,分类,证据片段ID\n'
             f'制动液何时检查？,按车辆说明书规定周期检查。,多久检查制动液,制动液|周期,保养,{chunk_id}\n'
             f'轮胎何时检查？,应在冷车状态下检查。,什么时候测胎压,轮胎|冷车,保养,{chunk_id}\n')
    committed = client.post('/api/faqs/import', headers=admin,
                            data={'knowledge_base_id': kid, 'commit': 'true'},
                            files={'file': ('faqs.csv', valid.encode('utf-8-sig'), 'text/csv')})
    assert committed.status_code == 200, committed.text
    assert committed.json()['committed'] is True and len(committed.json()['created']) == 2
    assert store.one('SELECT COUNT(*) n FROM faq_items WHERE knowledge_base_id=?', (kid,))['n'] == 2


def test_faq_edit_validation_rejects_duplicate_question_and_stale_revision(admin):
    kid = kb(admin, 'FAQ 编辑校验')
    doc = upload(admin, kid, name='编辑校验证据.md', text='# 校验\n\n检查机油和轮胎。')
    chunk_id = doc['chunks'][0]['id']
    first = create_faq(admin, kid, chunk_id, '如何检查机油？')
    second = create_faq(admin, kid, chunk_id, '如何检查轮胎？')
    duplicate = client.patch(f"/api/faqs/{second['id']}", headers=admin, json={
        'knowledge_base_id': kid, 'standard_question': ' 如何 检查机油？ ',
        'standard_answer': '重复问题不应保存。', 'variants': [], 'keywords': [],
        'evidence_chunk_ids': [chunk_id], 'expected_updated_at': second['updated_at'],
    })
    assert duplicate.status_code == 422
    assert '已存在相同' in duplicate.text

    stale = client.patch(f"/api/faqs/{first['id']}", headers=admin, json={
        'knowledge_base_id': kid, 'standard_question': first['standard_question'],
        'standard_answer': first['standard_answer'], 'variants': [], 'keywords': [],
        'evidence_chunk_ids': [chunk_id], 'expected_updated_at': '2000-01-01T00:00:00',
    })
    assert stale.status_code == 409 and '其他人修改' in stale.text


def test_faq_xlsx_import_preflight(admin):
    kid = kb(admin, 'FAQ XLSX 导入')
    doc = upload(admin, kid, name='XLSX证据.md', text='# 冷却液\n\n冷却液液位应在发动机冷却后检查。')
    book = Workbook()
    sheet = book.active
    sheet.append(['标准问题', '标准答案', '相似问法', '关键词', '分类', '证据片段ID'])
    sheet.append(['何时检查冷却液？', '发动机冷却后检查。', '冷却液什么时候看？', '冷却液|冷车', '保养', doc['chunks'][0]['id']])
    content = io.BytesIO()
    book.save(content)
    response = client.post('/api/faqs/import', headers=admin,
                           data={'knowledge_base_id': kid, 'commit': 'false'},
                           files={'file': ('faqs.xlsx', content.getvalue(),
                                           'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
    assert response.status_code == 200, response.text
    assert response.json()['valid'] is True and response.json()['total'] == 1
