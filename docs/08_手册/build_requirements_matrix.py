"""Rebuild the dated traceability snapshot from the SRS and reviewed mappings."""
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import csv
import re

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
NS = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
OUTPUT = DOCS / '02_需求与追踪'
source = next(p for p in (OUTPUT / '需求规格说明书').glob('*需求规格说明书_V1.6.docx') if not p.name.startswith('~$'))
root = ET.fromstring(ZipFile(source).read('word/document.xml'))
requirements = {}
for row in root.findall('.//w:tbl/w:tr', NS):
    cells = [''.join(t.text or '' for t in c.findall('.//w:t', NS)) for c in row.findall('w:tc', NS)]
    if cells and re.fullmatch(r'(FR|NFR)-[A-Z]+-\d+', cells[0]):
        requirements[cells[0]] = cells[1:]

# ID | detailed-design sections | implementation | test mapping | evidence | status | gap
data = '''FR-KB-01|5.4、8.3|main.py；KnowledgeView.vue|ACL-008；test_api.py::test_kb_admin_edit_archive_and_historical_scope|E1|已实现/已有验证|检索参数由系统配置统一管理，不属于 FR-KB-01；可维护可编辑信息，只读不可修改
FR-KB-02|5.2、5.3|data_sources.py；DataSourcesView.vue|test_data_sources.py；test_data_source_config.py|E1|部分实现|已有五类部署配置快照导入；连接测试和同步策略管理未形成完整验收
FR-KB-03|5.2、5.4|ingestion.py、jobs.py；DocumentsView.vue|RAG-PARSE-017；test_api.py::test_document_stage_events_failure_retry_and_atomic_index|E1、E2|已实现/已有验证|单worker范围；多worker租约不在已验范围
FR-KB-04|4.6、5.5|rag.py、object_storage.py；DocumentView.vue|RAG-PARSE-001/018；test_api.py::test_original_versions_chunks_search_and_archive|E1、E2|已实现/已有验证|历史保留与生产清理策略需另定
FR-KB-05|4.5、5.5|main.py、search_index.py、admin_features.py|ACL-012；test_api.py::test_settings_validation_real_effect_and_reindex_version|E1、E2|已实现/已有验证|保留期结束后的历史清理尚需专项验证
FR-KB-06|5.5、9.3|main.py；DocumentsView.vue|test_remaining_issues.py::test_duplicate_cancel_reuse_and_new_version|E1、E2|部分实现/需求差异|需求要求取消、覆盖、新版本；实际为取消、复用、新版本，覆盖语义未验收
FR-KB-07|4.2～4.5|rag.py、retrieval_planner.py、local_models.py、search_index.py；SearchView.vue|test_retrieval_v08.py；test_semantic_v09.py；test_remaining_issues.py|E1、E2、E3|已实现/已有验证|固定公开库结果，不代表任意数据集质量
FR-QA-01|5.2～5.4|rag.py、html_text.py、pdf_ocr.py、media.py；DocumentsView.vue|RAG-PARSE-001～017；test_multiformat_v013.py；test_remaining_issues.py|E1、E2|已实现/已有验证|部分磁盘样本曾未落盘；不能把全部格式和复杂版面视为同等验收
FR-QA-02|4.2、5.6、8.3|main.py；ChatView.vue|QA-001/012/015；ACL-001～006；test_acl_matrix.py|E1|已实现/已有验证|持续保留撤权、跨库和会话范围回归
FR-QA-03|5.7、5.8|grounding.py、evidence_matching.py、answer_quality.py|QA-003～009；test_quality_v010.py；test_remaining_issues.py|E1、E2、E3|已实现/已有验证|实际模型为deepseek-flash；不能写成Kimi实机验收；仍有候选句被过滤
FR-QA-04|5.9|main.py、grounding.py；ChatView.vue|QA-001/006/010；test_api.py::test_verified_stream_cancel_retains_only_checked_units|E1|已实现/已有验证|首个已核验字符时延需独立测量
FR-QA-05|4.6、5.10|main.py、citation_images.py；DocumentView.vue|RAG-PARSE-018；QA-011/012；test_api.py::test_document_compact_window_locates_cited_chunk|E1、E2|已实现/已有验证|复杂版面精确坐标高亮仍需验收
FR-QA-06|5.10、11.3|main.py；ChatView.vue|QA-001/002/012；test_api.py::test_rag_stream_history_citations_export_feedback_and_refusal|E1|已实现/部分验证|会话核心流程有测试；重命名、删除及保留期处理需独立验收记录
FR-QA-07|5.10|chat_export.py、citation_images.py；ChatView.vue|QA-002/011；test_api.py::test_export_embeds_highlighted_original_page_without_links|E1|已实现/部分验证|需逐项核对导出时间及知识库范围字段，不仅检查文件可打开
FR-TP-01|6.2～6.4|template_docx.py、report_workflow.py；ReportsHome.vue|TPL-001～004；test_reports_v06.py::test_docx_structural_parse_versions_mapping_scope_original|E1|已实现/已有验证|生命周期另见TPL-006～011，不与报告编号混用
FR-TP-02|6.2、6.3|template_docx.py；ReportsHome.vue|TPL-001/005；test_reports_v06.py::test_docx_bad_zip_xml_entity_wrong_mapping_and_correction|E1|已实现/已有验证|复杂域、外链及不支持结构以警告为准
FR-RP-01|7.2、9.2|report_workflow.py、report_retrieval.py；ReportsHome.vue|RPT-001/016；TPL-011；test_template_lifecycle.py|E1|已实现/已有验证|真实模型完整报告链路需独立记录
FR-RP-02|7.2、7.3|report_retrieval.py、report_grounding.py、report_workflow.py|RPT-006～010/016；test_reports_v06.py；test_retrieval_v08.py|E1、E2|已实现/部分验证|分章与核验有模拟回归；问答32题结果不能替代真实报告章节覆盖验收
FR-RP-03|7.4|report_workflow.py、report_drafts.py；ReportsHome.vue|RPT-002～005/014；test_report_v013.py::test_candidate_accept_conflict|E1|已实现/已有验证|当前候选流程与旧版直接覆盖流程需区分
FR-RP-04|7.5|report_export.py、report_layout.py；ReportsHome.vue|RPT-001/006/013；test_report_v013.py::test_final_export_requires_release|E1、E2|已实现/部分验证|DOCX到LibreOffice PDF已有实测；Word客户端、复杂目录表格兼容未完整验收
FR-RP-05|7.4、7.5|report_workflow.py、store.py；ReportsHome.vue|RPT-002/008；test_api.py::test_report_draft_revision_confirmation_history_and_export|E1|部分实现/待补验证|已有版本、参数、发布快照；复制历史报告为新任务未找到独立实现及验收证据
FR-UI-01|8.2|main.py、store.py；LoginView.vue|ACL-001/003/007；test_api.py::test_auth_acl_roles_and_revocation|E1|部分实现|连续登录失败阈值锁定缺少持久状态、处理逻辑和测试
FR-UI-02|8.2、8.4|main.py；UsersView.vue|ACL-003/007；test_api.py::test_profile_password_and_reset|E1|已实现/已有验证|保留最后管理员保护与旧会话撤销测试
FR-UI-03|8.3、8.4|main.py；UsersView.vue|ACL-001～006/015；test_acl_matrix.py::test_permission_matrix|E1|已实现/已有验证|矩阵含13个参数化场景；前端菜单隐藏不替代服务端授权
FR-UI-04|8.4|main.py；ProfileView.vue|ACL-007；test_api.py::test_profile_password_and_reset；frontend/tests/profile-validation.test.mjs|E1、E4|已实现/已有验证|前端6项通过为报告记录，非完整浏览器端到端覆盖
FR-UI-05|4.6、5.5、7.5、11.3|object_storage.py、report_workflow.py；DocumentView.vue|RAG-PARSE-001/018；test_template_lifecycle.py；test_storage_upgrade.py|E1、E2|已实现/部分验证|原件版本与模板删除后引用有测试；生产保留清理生命周期尚未完整验证
FR-UI-06|8.6、9.1|main.py、admin_features.py、store.py|ACL-009/010；test_api.py::test_audit_composite_filters_pagination_time_and_sensitive_redaction|E1、E5|部分实现|关键审计已有；缺少贯通请求标识request_id，不能按完整需求验收
FR-UI-07|8.6|admin_features.py、audit_export.py、db_postgres.py；AuditView.vue|ACL-009～011；test_pg_sqlite_parity.py::test_audit_filters_against_real_postgres|E1、E2、E6|已实现/已有验证|PG审计不兼容已修复；旧用例说明需同步
FR-UI-08|8.6|settings.py、admin_features.py；SettingsView.vue|ACL-012；test_api.py::test_settings_validation_real_effect_and_reindex_version|E1、E5|部分实现|已有参数校验、修订号、409和审计；配置历史回滚缺失
FR-UI-09|8.5、10|jobs.py、worker.py、telemetry.py；OperationsView.vue|ACL-013/014；test_api.py::test_queue_wait_cancel_retry_and_bad_model_json|E1、E2|已实现/已有验证|当前单worker；长期负载与多worker恢复未验收
NFR-P-01|概要7；详细10|main.py、db_postgres.py|check_stack_acceptance.py；4并发40请求小样本|E2|未完成验收|现有4并发结果不能证明20用户管理API P95≤2秒
NFR-P-02|概要7；详细4、5.9|rag.py、grounding.py、telemetry.py|check_stack_acceptance.py；check_real_retrieval.py；check_real_answers.py|E2、E3|部分验证|整库单请求三模式P95为1.98/1.41/2.41秒；4并发混合7.56秒；缺首字符≤5秒测量，不含新改写和生成
NFR-P-03|5.2、5.4、10|main.py、ingestion.py、jobs.py|RAG-PARSE-017；ACL-013；test_api.py|E1|部分验证|代码限制100MB且有后台进度；需补100MB边界、并发上传与交互不阻塞专项
NFR-A-01|9.3、10、11.1|jobs.py、main.py、ingestion.py|RPT-003/004；RAG-PARSE-017；ACL-013|E1、E2|部分实现|重试、取消和冲突有回归；统一请求标识及完整故障幂等证据不足
NFR-S-01|8.2、11.2|main.py、store.py、settings.py；部署TLS|ACL-001/003/007/009；test_acl_matrix.py|E1、E5|部分验证|鉴权、散列、会话及脱敏有证据；TLS部署与全仓密钥扫描缺专项验收
NFR-S-02|4.2、4.5、8.3|rag.py、search_index.py、main.py|QA-015；test_semantic_v09.py::test_permissions_rechecked_after_neural_inference；test_acl_matrix.py|E1、E2|已实现/已有验证|保持神经推理后复查，覆盖授权变化窗口
NFR-S-03|5.3、11.2|main.py、template_docx.py、rag.py|RAG-PARSE-005/008；TPL-005；test_multiformat_v013.py|E1|部分验证|格式和恶意XML有测试；恶意文件安全扫描、解析进程权限及资源隔离缺验收
NFR-Q-01|12.1、12.2|backend/tests；frontend/tests|当前242项回归；需求逐条核对|E1、E4|未完成验收|241通过不等于P0完整覆盖；登录锁定等仍缺，未见核心代码行覆盖率≥70%报告
NFR-M-01|2、3.6、8.6|settings.py、store.py；migrate_postgres.py、migrate_originals.py|test_storage_upgrade.py；test_db_postgres_adapter.py；test_pg_sqlite_parity.py|E1、E6|部分验证|有模块和迁移实现；部署迁移及回退全过程需固定版本证据
NFR-O-01|8.6、9.1、10.3|telemetry.py、admin_features.py、store.py|ACL-009/014；test_api.py::test_model_probe_telemetry_and_storage_are_measured|E1、E2、E5|部分实现|有模型耗时及token记录；日志和错误未贯通request_id
NFR-C-01|2.1、7.5、12.1|frontend/src；report_export.py|浏览器页面烟测；DOCX/PDF实机转换|E2、E4|部分验证|缺Chrome/Edge明确版本对照及Microsoft Word客户端复杂排版验收
NFR-B-01|3.6、11.3；概要8|迁移校验脚本；数据库和对象存储运维流程|未找到恢复演练用例或完成报告|E5|未完成验收|迁移校验不等于备份恢复；需完成至少一次数据库和关键文件恢复演练'''

rows = []
for line in data.splitlines():
    rid, design, impl, tests, evidence, status, gap = line.split('|')
    req = requirements[rid]
    if rid.startswith('FR-'):
        priority, description, acceptance = req
    else:
        category, description = req
        priority, acceptance = category, description
    rows.append([rid, priority, description, acceptance, design, impl, tests, evidence, status, gap])
assert set(requirements) == {r[0] for r in rows}, 'Every normative requirement must be mapped exactly once'
assert len(rows) == len({r[0] for r in rows})

headers = ['需求编号', '优先级/类别', '需求正文', '验收标准', '详细设计章节', '实现位置', '测试用例/脚本', '证据编号', '当前结论', '缺口/验收边界']
csv_path = OUTPUT / '需求跟踪矩阵_V1.0_2026-11-23.csv'
with csv_path.open('w', newline='', encoding='utf-8-sig') as f:
    writer = csv.writer(f)
    writer.writerow(headers)
    writer.writerows(rows)

intro = '''# 知源RAG知识库管理系统需求双向跟踪矩阵 V1.0

编制日期：2026-11-23。状态：现状核对稿，待项目组评审；不是最终验收签字。

## 1. 基线与判定口径

- 需求基线：[软件需求规格说明书 V1.1](需求规格说明书/基于RAG的知识库管理系统_软件需求规格说明书_V1.1.docx)正文功能/非功能需求表，30条功能需求、12条非功能需求，共42条，逐条保留原编号及验收标准。完整原文见同目录CSV。
- 设计基线：[系统设计 V1.2](../03_系统设计/系统设计文档/基于RAG的知识库管理系统_软件系统设计文档_V1.2.docx)、[详细设计 V1.2](../03_系统设计/详细设计文档/基于RAG的知识库管理系统_软件详细设计文档_V1.2.docx)。矩阵章节默认指详细设计；“概要”指系统设计。
- 实现基线：编制时仓库HEAD为 `f2ab3ac`；README自述v0.12.0，测试计划使用v0.13.0，不能据此认定存在统一发布标签。本矩阵不重新命名产品版本。
- 测试依据以11月19—20日最终记录为主。此轮编制读取代码、文档、JUnit与已有结果，没有重新运行系统、调用真实模型或新做验收。
- “已实现/已有验证”表示对应核心功能存在且已有验证记录，仍受该行验收边界限制；“部分实现/验证”表示完整需求尚不能闭环；“未完成验收”不自动表示代码全部未实现。
- 实现位置中后端文件位于 `backend/app/`，Vue页面位于 `frontend/src/views/`；测试文件位于 `backend/tests/`，除非显式写其他目录。用例ID沿用[test-cases.md](../05_测试与验收/test-cases.md)，执行状态以最新证据为准。

## 2. 证据索引

| 编号 | 记录 | 可证明范围 |
| --- | --- | --- |
| E1 | [最终后端JUnit](../05_测试与验收/test-results/remaining-2026-11-19/regression-final.xml) | 242项：241通过、1跳过、0失败、0错误；主要为隔离数据库和模拟模型测试；历史`*_V02.py`未纳入当前回归 |
| E2 | [遗留问题修复与实机验收（续验至11月20日）](../05_测试与验收/测试报告与结果/remaining-2026-11-19.md) | 真实PostgreSQL/pgvector、MinIO、独立worker、OCR、音视频、模型及Office转换的限定场景；含原始结果链接 |
| E3 | [整库真实检索](../05_测试与验收/test-results/remaining-2026-11-19/real-postgres-corpus.json)、[真实生成](../05_测试与验收/test-results/remaining-2026-11-19/real-answers.json)、[逐题复核](../05_测试与验收/test-results/remaining-2026-11-19/answer-review.json) | 10来源、1461片段、32题（25可答/7边界）；来源命中不等于答案准确率；实际生成模型deepseek-flash |
| E4 | [首轮诊断及前端记录](../05_测试与验收/测试报告与结果/diagnosis-2026-11-19.md)、[最终生产构建日志](../05_测试与验收/test-results/remaining-2026-11-19/frontend-build.log) | 前端6项测试、页面烟测和构建；不等于完整浏览器端到端验收 |
| E5 | [详细设计 V1.2](../03_系统设计/详细设计文档/基于RAG的知识库管理系统_软件详细设计文档_V1.2.docx)已知缺口＋当前代码核对 | 登录锁定、配置回滚、请求标识、恢复和环境验收缺口；缺少证据不能记为通过 |
| E6 | [PostgreSQL专项JUnit](../05_测试与验收/test-results/remaining-2026-11-19/postgres-parity.xml) | 5项全部通过，包含真实PG审计筛选；不是5项都属于真实服务测试；E1跳过的PG专用项已在此执行 |

## 3. 需求—设计—实现—测试正向矩阵

原文、验收标准及所有映射可在[完整CSV](需求跟踪矩阵_V1.0_2026-11-23.csv)中筛选。下表为便于评审的精简展示。

'''
parts = [intro]
for title, prefix in [('知识库与检索', 'FR-KB-'), ('知识问答', 'FR-QA-'), ('模板库', 'FR-TP-'), ('报告生成', 'FR-RP-'), ('界面与系统管理', 'FR-UI-'), ('非功能需求', 'NFR-')]:
    parts += [f'### {title}\n\n', '| 需求编号 | 需求摘要 | 设计章节 | 实现位置 | 测试映射 | 证据 | 结论 | 缺口/边界 |\n', '| --- | --- | --- | --- | --- | --- | --- | --- |\n']
    for r in rows:
        if r[0].startswith(prefix):
            cells = [r[0], r[2], r[4], r[5], r[6], r[7], r[8], r[9]]
            parts.append('| ' + ' | '.join(c.replace('|', '\\|') for c in cells) + ' |\n')
    parts.append('\n')

parts.append('''## 4. 反向索引

以下按实现文件和测试文件生成反向引用，可从修改对象回查受影响需求。该表覆盖本矩阵已列出的映射，不宣称全仓每个文件/每条测试均已完成独立审查。

| 实现/测试对象 | 关联需求 |
| --- | --- |
''')
reverse = {}
for r in rows:
    for field in (r[5], r[6]):
        for obj in re.findall(r'[A-Za-z_][A-Za-z_0-9/.-]*\.(?:py|vue|mjs)', field):
            reverse.setdefault(obj, []).append(r[0])
for obj, ids in sorted(reverse.items()):
    parts.append(f"| `{obj}` | {', '.join(dict.fromkeys(ids))} |\n")
parts.append('''
## 5. 需要同步修订的编号与状态

1. 以SRS V1.1正文为准：用户及系统管理统一为FR-UI-01～09，模板单独为FR-TP-01/02。旧设计中的FR-UM-01～04对应FR-UI-01～04；FR-SY-01～05按语义分别对应FR-UI-05～09。此为本次语义映射，需项目组确认后修改原文档。
2. 知识库编号存在位移：当前连接器是FR-KB-02，流水线FR-KB-03，原件溯源FR-KB-04。旧设计“FR-KB-03连接器”等引用必须纠正。
3. 模板解析应追溯FR-TP-02，报告分章为FR-RP-02，编辑为FR-RP-03，导出为FR-RP-04；旧表FR-RP-01～07范围与当前正文不符，不能按编号直接对齐。
4. SRS验收场景AT-01/02/05/06仍引用旧编号，建议分别调整为：AT-01→FR-KB-01/03/04、FR-QA-01；AT-02→FR-UI-03、NFR-S-02；AT-05→FR-TP-01/02、FR-RP-01～04；AT-06→FR-UI-06/07/08。AT-03/04/07按原业务含义保留。
5. test-cases.md仍将RPT-011～015、QA-013、ACL-015等标为待补；当前已有相应测试与E1执行记录。ACL-011的PG不兼容问题已修复并有E6。应按本矩阵回写测试文档，不再沿用早期结论。
6. 扫描PDF、重复上传交互、真实音视频及S3 Range已有后续修复证据；设计中的旧缺口说明需更新。重复上传“覆盖”与“复用”仍有需求差异，不能直接关闭FR-KB-06。

## 6. 后续三周的闭环优先级

| 时间 | 工作项 | 关联需求 | 关闭证据 |
| --- | --- | --- | --- |
| 第1周 | 登录失败锁定；统一请求标识；确认去重覆盖/复用语义；统一正文与追踪编号 | FR-UI-01/06，FR-KB-06，NFR-A-01/O-01 | 需求/设计变更记录、对应代码与测试、统一版本标签 |
| 第2周 | 配置历史回滚；确认报告复制；真实报告逐章验收；20用户性能、首字符时延及覆盖率测量 | FR-UI-08，FR-RP-02/05，NFR-P-01/02/Q-01 | 独立用例、环境配置、原始数据、覆盖率报告 |
| 第3周 | 数据库及文件恢复演练；TLS与解析隔离检查；Chrome/Edge和Word兼容验收；最终回归 | NFR-B-01/S-01/S-03/C-01 | 恢复前后校验、部署检查、客户端版本和验收记录 |

每日构建时，需求变更、设计调整、代码提交、测试结果与本矩阵应关联到同一发布标签。每条缺口补充实际负责人、目标日期及证据后再关闭；此稿不虚构负责人或批准记录。当前缺口行未关闭前，不宣称P0需求100%验收通过。
''')
(OUTPUT / '需求跟踪矩阵_V1.0_2026-11-23.md').write_text(''.join(parts), encoding='utf-8')
print(f'Generated {len(rows)} requirements: {csv_path.name} and Markdown matrix')
