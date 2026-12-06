"""Generic bilingual/focused-retrieval regressions; no web-set answers in code."""
import asyncio
import json
import pytest
from test_api import client,admin,application_lifespan,kb,upload,configured,save_config,create_member,wait_job,fake_model
from test_api import events,finish_upload,make_pptx,response_text
from app import ingestion,rag,retrieval_planner,report_retrieval,search_index,store,settings

def enable(admin):
    save_config(admin,lambda cfg:cfg['retrieval'].update(cross_language=True))

@pytest.fixture(autouse=True)
def clear_plans():
    retrieval_planner._cache.clear()
    yield
    retrieval_planner._cache.clear()


def test_retrieval_performance_defaults(monkeypatch):
    from app import search_index
    monkeypatch.delenv('RAG_QUERY_REWRITE_WAIT_SECONDS',raising=False)
    monkeypatch.delenv('RAG_SEARCH_CANDIDATE_MIN',raising=False)
    monkeypatch.delenv('RAG_SEARCH_CANDIDATE_MULTIPLIER',raising=False)
    monkeypatch.delenv('RAG_HNSW_EF_SEARCH',raising=False)
    assert retrieval_planner.rewrite_wait_seconds()==.2
    assert search_index.candidate_limit(6)==120
    assert search_index.hnsw_ef_search()==96

def test_search_keeps_previous_ready_version_until_replacement_is_ready(admin):
    kid = kb(admin)
    original = upload(admin, kid, name='manual.txt', text='混合检索采用关键词和向量排名融合。')
    replacement = ingestion.create_document(kid, 'manual.txt', 'txt', 'text', '')
    body = {'query': '混合检索', 'knowledge_base_ids': [kid], 'mode': 'keyword'}

    def search_document_ids():
        response = client.post('/api/search', headers=admin, json=body)
        assert response.status_code == 200, response.text
        return {item['document_id'] for item in response.json()['results']}

    for status in ('uploading', 'processing', 'parse_failed'):
        store.execute('UPDATE documents SET status=? WHERE id=?', (status, replacement))
        assert search_document_ids() == {original['id']}, status

    rag.index_units(replacement, [
        {'page': None, 'section': '正文', 'text': '混合检索采用改版后的排名融合策略。'}
    ])
    assert search_document_ids() == {replacement}

@pytest.mark.parametrize('mode',['vector','keyword','hybrid'])
def test_chinese_question_retrieves_english_fact_without_answer_leak(admin,configured,monkeypatch,mode):
    enable(admin);kid=kb(admin)
    doc=upload(admin,kid,name='english-manual.txt',text='The Orion controller uses a ceramic heat sink for passive cooling. The manual describes thermal dissipation without any moving fan. This design requires unobstructed ventilation around the enclosure.')
    calls=[]
    async def translator(messages,max_tokens=None):
        data=json.loads(messages[-1]['content']);calls.append(data)
        assert 'retrieval_queries_schema' in data and 'evidence_json' not in data
        assert 'ceramic' not in json.dumps(data)  # no gold answer or corpus sent
        yield json.dumps({'chinese':'Orion控制器如何散热？','english':'How does the Orion controller dissipate heat?','subquestions':[]})
    monkeypatch.setattr(rag,'llm_stream',translator)
    body={'query':'Orion控制器如何散热？','mode':mode,'knowledge_base_ids':[kid]}
    response=client.post('/api/search',headers=admin,json=body)
    assert response.status_code==200,response.text
    result=response.json();assert doc['id'] in {d['document_id'] for d in result['results']}
    assert result['pipeline']['embedding']==('not-used' if mode=='keyword' else 'local-tfidf')
    assert result['pipeline']['query_expansion']['status']=='expanded'
    assert result['results'][0]['text'] in store.one('SELECT content FROM documents WHERE id=?',(doc['id'],))['content']
    assert client.post('/api/search',headers=admin,json=body).json()['pipeline']['query_expansion']['cache']=='hit'
    assert len(calls)==1


def test_bilingual_numeric_maintenance_question_keeps_its_own_candidate_coverage(admin,configured,monkeypatch):
    enable(admin);kid=kb(admin)
    wanted=upload(admin,kid,name='maintenance.txt',text=(
        'If the engine oil life is less than 15%, the maintenance reminder appears on the driver interface.'))
    upload(admin,kid,name='unrelated.txt',text='Vehicle navigation settings depend on the installed equipment configuration.')
    async def translator(messages,max_tokens=None):
        yield json.dumps({'chinese':'发动机机油寿命低于多少时显示保养提醒？',
            'english':'At what engine oil life percentage will the maintenance reminder be displayed?',
            'subquestions':[]})
    monkeypatch.setattr(rag,'llm_stream',translator)
    response=client.post('/api/search',headers=admin,json={
        'query':'发动机机油寿命低于多少时显示保养提醒？','mode':'hybrid','knowledge_base_ids':[kid],
    })
    assert response.status_code==200,response.text
    result=response.json()
    assert result['results'][0]['document_id']==wanted['id']
    assert result['results'][0]['matched_queries'][0]['informative_coverage']>=.5
    assert '15%' in result['results'][0]['text']

def test_rewrite_cache_scope_and_failure_are_explicit(admin,configured,monkeypatch):
    enable(admin);kid=kb(admin);other=kb(admin)
    text='The Orion controller uses passive cooling through an external heat sink. The product engineering manual describes an installation with unobstructed ventilation and heat dissipation.'
    upload(admin,kid,text=text);upload(admin,other,text=text)
    calls=[]
    async def bad(messages,max_tokens=None):calls.append(1);yield '{not valid json'
    monkeypatch.setattr(rag,'llm_stream',bad)
    body={'query':'Orion控制器散热说明','knowledge_base_ids':[kid]}
    response=client.post('/api/search',headers=admin,json=body).json()
    assert response['pipeline']['query_expansion']['status']=='degraded'
    assert response['pipeline']['query_expansion']['warnings']
    assert not retrieval_planner._cache  # no permanently cached failures
    user,headers=create_member(admin)
    denied=client.post('/api/search',headers=headers,json=body)
    assert denied.status_code==403 and len(calls)==1  # ACL before paid rewrite
    async def good(messages,max_tokens=None):
        calls.append(1);yield json.dumps({'chinese':'Orion散热','english':'Orion heat dissipation','subquestions':[]})
    monkeypatch.setattr(rag,'llm_stream',good)
    client.post('/api/search',headers=admin,json=body)
    client.post('/api/search',headers=admin,json={**body,'knowledge_base_ids':[other]})
    assert len(calls)==3

def test_compound_question_covers_both_subtopics_and_latest_authorized_versions(admin,configured,monkeypatch):
    enable(admin);kid=kb(admin)
    a=upload(admin,kid,name='controller.txt',text='The Orion controller cools the enclosure using a ceramic heat sink and unobstructed ventilation. No moving fan is required for its passive thermal dissipation system.')
    b=upload(admin,kid,name='sensor.txt',text='The Vega sensor measures relative humidity using a calibrated capacitance probe. Its product manual describes the calibration procedure and environmental operating conditions for accurate measurements.')
    hidden=kb(admin);upload(admin,hidden,name='hidden.txt',text='The Orion controller and the Vega sensor are secret hidden material and must never enter another knowledge scope. They measure temperature with an unrelated method.')
    async def translator(messages,max_tokens=None):
        yield json.dumps({'chinese':'Orion如何散热及Vega测量什么？','english':'How does Orion dissipate heat and what does Vega measure?',
            'subquestions':[{'chinese':'Orion如何散热？','english':'How does Orion dissipate heat?'},
                            {'chinese':'Vega测量什么？','english':'What does the Vega sensor measure?'}]})
    monkeypatch.setattr(rag,'llm_stream',translator)
    response=client.post('/api/search',headers=admin,json={'query':'Orion如何散热及Vega测量什么？','knowledge_base_ids':[kid],'top_k':2}).json()
    assert {d['document_id'] for d in response['results']}=={a['id'],b['id']}
    assert all(response['pipeline']['part_coverage'].values())
    new=upload(admin,kid,name='controller.txt',text='The Orion controller cools its enclosure with a ceramic heat sink and has a revised manual describing the passive thermal dissipation and the required ventilation distance for installation.')
    result=client.post('/api/search',headers=admin,json={'query':'Orion如何散热及Vega测量什么？','knowledge_base_ids':[kid],'top_k':5}).json()
    assert a['id'] not in {d['document_id'] for d in result['results']}
    assert new['id'] in {d['document_id'] for d in result['results']}


def test_qa_splits_explicit_topics_without_paying_for_query_rewrite(admin, configured, monkeypatch):
    kid = kb(admin)
    a = upload(admin, kid, name='Atlas.txt', text='Atlas 控制器用陶瓷散热片进行被动散热。')
    b = upload(admin, kid, name='Vega.txt', text='Vega 传感器用电容探头测量环境湿度。')
    hidden = kb(admin)
    upload(admin, hidden, name='Vega.txt', text='Vega 传感器用气压探头测量环境压力。')
    model_calls = []

    async def no_supported_answer(messages, max_tokens=None):
        request=json.loads(messages[-1]['content'])
        model_calls.append(request)
        if 'answer_schema' in request:
            yield json.dumps({'claims':[],'insufficient':True},ensure_ascii=False)
        else:
            yield '当前知识库证据不足。'

    monkeypatch.setattr(rag, 'llm_stream', no_supported_answer)
    response = client.post('/api/qa/stream', headers=admin, json={
        'query': 'Atlas 控制器如何散热？Vega 传感器如何测量湿度？',
        'knowledge_base_ids': [kid],
        'top_k': 2,
    })
    assert response.status_code == 200
    meta = json.loads(response.text.splitlines()[0].removeprefix('data: '))
    assert meta['pipeline']['query_expansion']['local_split']
    assert {row['document_id'] for row in meta['citations']} == {a['id'], b['id']}
    assert len(model_calls) == 1 and 'evidence_json' in model_calls[0]


@pytest.mark.parametrize('indexed',[False,True])
def test_chinese_qa_waits_for_rewrite_to_cite_a_short_english_slide(admin,configured,monkeypatch,indexed):
    enable(admin)
    kid=kb(admin)
    uploaded=client.post('/api/documents',headers=admin,data={'knowledge_base_id':kid},
                         files={'file':('controller.pptx',make_pptx(('Power supply: 24 V','Cooling: Ceramic heat sink')))})
    assert uploaded.status_code==201,uploaded.text
    doc=finish_upload(admin,uploaded.json())
    assert doc['status']=='ready'
    if indexed:
        slide=store.one('SELECT id,text FROM chunks WHERE document_id=? AND page=1',(doc['id'],))
        async def candidates(queries,*args):
            return ({slide['id']} if any(q['language']=='en' for q in queries) else set()),{}
        monkeypatch.setattr(search_index,'ready',lambda mode:True)
        monkeypatch.setattr(search_index,'language_samples',lambda ids:[{**slide,'file_type':'pptx'}])
        monkeypatch.setattr(search_index,'candidates',candidates)

    calls=[]
    monkeypatch.setattr(retrieval_planner,'rewrite_wait_seconds',lambda:.05)
    monkeypatch.setenv('RAG_QA_VERIFICATION_MODE','citation-first')
    async def model(messages,max_tokens=None):
        request=json.loads(messages[-1]['content'])
        if 'retrieval_queries_schema' in request:
            calls.append(request['question'])
            await asyncio.sleep(.25)
            yield json.dumps({'chinese':'采用什么散热方案？','english':'What is the cooling method?','subquestions':[]})
        else:
            evidence=request['evidence_json'][0]
            assert evidence['page']==1 and 'Ceramic heat sink' in evidence['text']
            ref=evidence['reference']
            yield json.dumps({'claims':[{'text':'采用陶瓷散热片。','references':[ref],
                              'quotes':[{'reference':ref,'quote':'Ceramic heat sink'}]}],'insufficient':False})
    monkeypatch.setattr(rag,'llm_stream',model)
    output=events(client.post('/api/qa/stream',headers=admin,json={
        'query':'采用什么散热方案？','knowledge_base_ids':[kid],'mode':'hybrid',
    }))
    assert calls==['采用什么散热方案?']
    assert '采用陶瓷散热片' in response_text(output)
    assert output[0]['pipeline']['query_expansion']['status']=='expanded'
    assert output[0]['citations'][0]['document_id']==doc['id']
    assert output[0]['citations'][0]['page']==1


def test_empty_retrieval_reports_rewrite_timeout_without_disabling_gates(admin,configured,monkeypatch):
    enable(admin);save_config(admin,lambda cfg:cfg['retrieval'].update(query_rewrite_timeout_seconds=2))
    kid=kb(admin);upload(admin,kid,text='The Orion technical manual describes a calibrated measurement system using a ceramic controller and passive thermal cooling for the sensor enclosure during normal operation.')
    async def blocked(messages,max_tokens=None):
        await asyncio.sleep(4);yield '{}'
    monkeypatch.setattr(rag,'llm_stream',blocked)
    response=client.post('/api/search',headers=admin,json={'query':'不存在的中文量子水稻','knowledge_base_ids':[kid]}).json()
    assert response['pipeline']['query_expansion']['status']=='degraded'
    assert response['results']==[]

@pytest.mark.parametrize('path',['/api/search','/api/qa/stream'])
def test_revocation_during_rewrite_never_returns_evidence(admin,configured,monkeypatch,path):
    enable(admin);kid=kb(admin)
    upload(admin,kid,text='The Orion controller technical manual describes passive cooling using an external heat sink. The hardware requires unobstructed ventilation around the enclosure to dissipate heat during normal operation.')
    user,headers=create_member(admin)
    client.put(f"/api/users/{user['id']}/grants",headers=admin,json={'grants':[{'knowledge_base_id':kid,'access':'read'}]})
    before=store.one('SELECT COUNT(*) n FROM conversations')['n']
    async def revoke(messages,max_tokens=None):
        store.execute('DELETE FROM kb_grants WHERE user_id=? AND kb_id=?',(user['id'],kid))
        yield json.dumps({'chinese':'Orion散热','english':'Orion heat dissipation','subquestions':[]})
    monkeypatch.setattr(rag,'llm_stream',revoke)
    response=client.post(path,headers=headers,json={'query':'Orion散热说明','knowledge_base_ids':[kid]})
    assert response.status_code==403
    assert 'heat sink' not in response.text
    assert store.one('SELECT COUNT(*) n FROM conversations')['n']==before

def test_report_preflight_and_regeneration_share_section_focus(admin,configured,monkeypatch):
    kid=kb(admin)
    upload_doc=upload(admin,kid,name='upload.txt',text='UploadFile只负责接收客户端上传的文件。文件上传过程不等于完成后续图像识别，文件接收使用内存与磁盘暂存机制。')
    optical=upload(admin,kid,name='optical.txt',text='Lumen解析器只提取文档已有文字层，不会识别扫描图像中的文字。扫描件只有图像时需要独立视觉识别步骤，不能把解析文字层当作图像识别。')
    seen=[];original=report_retrieval.retrieve_section
    async def observe(*args,**kwargs):
        result=await original(*args,**kwargs);seen.append(result[1]);return result
    monkeypatch.setattr(report_retrieval,'retrieve_section',observe)
    monkeypatch.setattr(rag,'llm_stream',fake_model)
    template=client.post('/api/report-templates',headers=admin,json={'blueprint':{'name':'接入报告','purpose':'文档接入',
        'sections':[{'title':'文件接收','instructions':'说明UploadFile'},
                    {'title':'Lumen解析器与视觉识别边界','instructions':'区分文字层与扫描图像'}]},'knowledge_base_ids':[kid],'lifecycle':'published'}).json()['id']
    params={'title':'文件上传与接收机制报告','template_id':template,'knowledge_base_id':kid,'workflow_version':1,'mode':'keyword',
        'requirements':'UploadFile文件接收上传内存磁盘，'+('只写两句，每句引用，不编造。'*30)}
    preflight=client.post('/api/reports/preflight',headers=admin,json=params).json()
    assert preflight['mode']=='keyword'
    assert all(attempt['retrieval']['mode']=='keyword' for sec in preflight['sections'] for attempt in sec['retrieval']['attempts'])
    second=preflight['sections'][1]
    assert optical['id'] in {e['document_id'] for e in second['evidence']}
    assert second['retrieval']['policy']=='section-focus-v4'
    focused=second['retrieval']['attempts'][0]['query']
    assert 'UploadFile' not in focused and '两句' not in focused
    generation={**params,'preflight_id':preflight['preflight_id'],'allow_missing':True}
    assert client.post('/api/report-tasks',headers=admin,json={**generation,'mode':'hybrid'}).status_code==409
    created=client.post('/api/report-tasks',headers=admin,json=generation).json()
    wait_job(admin,created['job_id'])
    report=client.get(f"/api/reports/{created['id']}",headers=admin).json()
    assert len(report['sections'])==1
    assert report['sections'][0]['title']=='全文正文'
    cited={e['document_id'] for e in report['sections'][0]['citations']}
    assert {upload_doc['id'],optical['id']} <= cited
    assert any(attempt['query']==focused for snapshot in seen for attempt in snapshot['attempts'])


def test_imported_template_notes_focus_section_without_global_topic_bleed(monkeypatch):
    structure={'body_order':['a','b','c','d'], 'blocks':[
        {'id':'a','type':'heading','text':'2 基准测试脚本与模型规模'},
        {'id':'b','type':'paragraph','text':'来源定位：原作业第 2-4 页；对应题目：benchmarking_script。'},
        {'id':'c','type':'paragraph','text':'本节覆盖：模型规模表与基准计时方法。'},
        {'id':'d','type':'heading','text':'3 Nsight Systems 性能剖析'}]}
    hint=report_retrieval.template_section_hint(structure,'a')
    assert 'benchmarking_script' in hint and '模型规模表' in hint
    scoped=report_retrieval.scoped_requirements('逐章写实验要求。重点说明 flash_forward 的 Triton 实现。',
        '2 基准测试脚本与模型规模',hint)
    assert '逐章' in scoped and 'flash_forward' not in scoped
    assert 'flash_forward' in report_retrieval.scoped_requirements('重点说明 flash_forward。',
        '7 FlashAttention 前向','对应题目：flash_forward')
    calls=[]
    async def fake_retrieve(query,ids,**kwargs):
        calls.append((query,kwargs))
        return [{'text':'已命中原文'}],{}
    monkeypatch.setattr(rag,'retrieve',fake_retrieve)
    asyncio.run(report_retrieval.retrieve_section(1,{'title':'2 基准测试脚本与模型规模','block_id':'a'},
        template_structure=structure))
    assert 'benchmarking_script' in calls[0][0] and calls[0][1]['expand_queries'] is False


@pytest.mark.parametrize('explicit_mode', [True, False])
def test_keyword_with_local_embedding_still_translates_in_mixed_corpus(admin, configured, monkeypatch, explicit_mode):
    enable(admin)
    kid = kb(admin)
    wanted = upload(admin,kid,name='LICENSE.txt',text=(
        'Redistribution and use in source and binary forms, with or without '
        'modification, are permitted provided that the following conditions are met.'))
    upload(admin,kid,name='车辆手册.txt',text='修改设置之后仍然允许使用车辆系统，重新打开使用许可，代码显示在仪表盘。')
    other = kb(admin)
    hidden = upload(admin,other,name='hidden-license.txt',text=(
        'Redistribution and use in source and binary forms, with or without modification, are permitted.'))
    save_config(admin, lambda cfg: (cfg['embedding'].update(provider='local',model='BAAI/bge-m3'),
                                   cfg['retrieval'].update(mode='keyword', rerank=False),
                                   cfg['answer_quality'].update(enabled=False)))
    chinese = '修改之后，是否仍然允许以源代码和二进制形式重新分发和使用？'
    english = 'Is redistribution and use in source and binary forms permitted even after modification?'
    calls = []
    async def translator(messages, max_tokens=None):
        data = json.loads(messages[-1]['content'])
        if 'answer_schema' in data:
            ref = next(e for e in data['evidence_json'] if e['document']=='LICENSE.txt')
            yield json.dumps({'claims':[{'text':'修改后仍允许以源代码和二进制形式重新分发和使用，但须满足所列条件。',
                              'references':[ref['reference']], 'quotes':[{'reference':ref['reference'],'quote':ref['text']}]}],
                              'insufficient':False})
            return
        assert 'retrieval_queries_schema' in data
        assert 'evidence_json' not in data
        calls.append(data['question'])
        yield json.dumps({'chinese':chinese,'english':english,'subquestions':[]})
    monkeypatch.setattr(rag,'llm_stream',translator)
    params = {'knowledge_base_ids':[kid], 'rerank':False}
    if explicit_mode:
        params['mode'] = 'keyword'
    chinese_result = client.post('/api/search',headers=admin,json={**params,'query':chinese}).json()
    english_result = client.post('/api/search',headers=admin,json={**params,'query':english}).json()
    for result in (chinese_result, english_result):
        assert wanted['id'] in {c['document_id'] for c in result['results']}
        assert hidden['id'] not in {c['document_id'] for c in result['results']}
        assert result['pipeline']['embedding'] == 'not-used'
        assert result['pipeline']['query_expansion']['status'] == 'expanded'
    assert rag.preprocess(chinese) in calls
    repeated = client.post('/api/search',headers=admin,json={**params,'query':chinese}).json()
    assert repeated['pipeline']['query_expansion']['cache'] == 'hit'
    assert len(calls) == 2

    from test_api import events, response_text
    monkeypatch.setenv('RAG_QA_VERIFICATION_MODE','citation-first')
    output = events(client.post('/api/qa/stream',headers=admin,json={**params,'query':chinese}))
    assert '修改后仍允许' in response_text(output)
    assert '证据不足' not in response_text(output)
    checks = [c for e in output if e['type']=='verification' for c in e['checks']]
    assert checks and all(c['status']=='supported' for c in checks)
