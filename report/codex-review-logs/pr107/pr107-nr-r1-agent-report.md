# PR #107 non-adversarial completeness review (nr-r1)

## 审查对象与边界

- **分支/提交**：`origin/restore/pr105` = `8ce9391e539d761dcf95bed105cd0856f0ff2f00`。
- **基线**：`origin/main` = `72cd2be1c1d5e99dbaa6af4baa08f768c93898bb`。
- **审查范围**：`git diff origin/main...origin/restore/pr105` 与 Issues #97–#104 的验收标准。
- **工作区状态处理**：本地工作树存在未提交文件（含 `scripts/read-suite-pin.py`、`tests/suite-signatures.json` 等）。按任务要求，不把这些本地状态当作缺陷；分支真实内容通过 `git archive origin/restore/pr105` 解包到 `/tmp/pr107-nr-r1.uVOcXO` 后审查和测试。
- **GitHub issue 获取**：#97–#104 的标题与正文通过 `gh api repos/Lilong-Dong-Lab/maicdb-code/issues/<n>` 取得。#98 要求的“独立开放后续 issue”无法用后续查询完成二次核验（第一次列出请求网络 EOF，第二次请求被审批系统拒绝）；但分支内所有文档、manifest、测试和 review log 均无该后续 issue 的编号、标题或链接。本报告据此将其作为缺失发现，并明确该结论的核验边界。

## 已执行验证

- 八票聚焦测试：
  `python -m pytest -q tests/test_evidence.py tests/test_evidence_issue98.py tests/test_constructs_issue99.py tests/test_structure_function_issue100.py tests/test_external_references.py tests/test_data_layers.py tests/test_compound_relationships_issue103.py tests/test_coverage_issue104.py`
  → **67 passed**。
- 站点/query/导出相关聚焦测试：
  `python -m pytest -q tests/test_query.py tests/test_site_build.py tests/test_site_pages.py tests/test_site_parameters.py tests/test_site_downloads.py tests/test_loader.py::test_repository_artifact_reflects_final_schema`
  → **77 passed**。
- #102 页面专项：`tests/test_data_layers.py::test_site_payloads_and_pages_carry_data_layer` → **1 passed**。
- Suite pin 静态检查：`bash scripts/check-suite-matrix.sh --pins` → **pins OK**。
- 全量测试在解包目录中执行过一次：435 passed、27 skipped、4 failed。4 个失败均由当前沙箱限制触发（socket 创建被拒绝；`uv` 无法创建/访问缓存，随后依赖环境也受网络/权限影响），不是分支实现缺陷，因此不计入问题数。
- 分支 artifact 只读 SQL 复核：
  - Evidence：三 fact family 覆盖 960/137/28，field parity 1125 行，unresolved 0。
  - Construct：52 constructs、142 variant links、200 experiment links。
  - Structure-function：4 residues、4 variant locations、4 structure Evidence subjects。
  - Semantic external references：987 links；2 个 applicable version 缺失并被 disclosure 覆盖。
  - Data layer：3 vocabulary rows、15 inventory rows。
  - Compound-channel relationships：73 rows、0 conflicts。
  - Coverage totals：12 channels、7 families、12 ortholog groups、216 publications、960 experiments、137 bioactivities、28 unmapped measurements、86 compounds、135 variants、12 structures、1129 Evidence items、987 external references。

## 逐票核对结果

### #97 Evidence provenance spine — biophysics

基本落地。`EvidenceItem`/`EvidenceSubject` 提供 stable `maicdb_id`、claim、source、publication、quote、location、controlled type/confidence、curator note、review state、review timestamp，并采用多对多 subject links。迁移幂等，真实 artifact 中 960 条 biophysics 实验全部覆盖，`PIEZO1-EX-00005 → MAIC:EV:00409` 可追踪。query、channel 页和 CLI 均通过共享 resolution path 输出 normalized Evidence；公开 payload 未发现 `editorial_history` 或其他 vault-only 历史字段。

### #98 Evidence parity and authority cutover

功能主体落地，但有一个流程/追溯缺口：

1. 三 fact family 均迁移并有真实 artifact parity 测试；`evidence_unresolved = 0`。
2. `normalized_evidence()` 是最高查询出口的共享路径；site payload 与 export 复用同一 payload。
3. Legacy evidence columns 仍保留为 compatibility bridge，manifest 与文档均如此披露。
4. **未找到 #98 要求创建并链接的独立开放后续 issue**。分支文档只写“legacy columns remain as a compatibility bridge”，没有 issue 编号或链接；无法证明这个 deferred obligation 已进入 issue tracker。见问题 1。

### #99 Construct-mediated experiment linkage

基本落地。Construct 表达 channel background、structure、variant set、tags、truncations、mutation set、expression design 和 notes；`construct_variant` 与 `experiment_construct` 均为多对多链接，且唯一约束防重。旧 direct variant/structure links 被 Construct 迁移替代并保留为 compatibility bridge；compound 仍在 experiment condition 侧，未进入 Construct。实验行 payload 输出 Construct traversal，channel 页渲染 Construct 与 variants，Construct/variant 页提供双向遍历；真实 artifact 覆盖 52/142/200。

### #100 Structure-function mapping and static structure pages

基本落地。`structure_residue` 支持 UniProt/PDB numbering，`structure_variant_location` 同时提供 `uniprot_residue_id` 与 `pdb_residue_id` 映射；当前数据因缺少 SIFTS 映射，PDB 坐标保持显式 NULL。construction mutation 是 `Structure.mutation` 的一等字段，并来自 PDB title 的显式来源。query、variant/structure 静态页、下载 artifact 和测试链路完整；站点双语各渲染 12 个 structure 页，无交互 3D viewer。

### #101 Semantic external-reference matrix

基本落地。`external_reference_record` 携带 resource、external id、controlled relationship、URL 和 explicit/null version semantics；五个 typed subject link tables 均有 referential integrity 和 relationship-inclusive uniqueness。旧 polymorphic surface 变为 compatibility view。query、export、channel/compound/variant/structure/experiment/parameter 页面与全局五类 reference 页面均落地。真实 artifact 中 2 个 applicable version 缺失并有 `legacy_version_disclosed` 披露。

### #102 Native data-layer marking

数据层、inventory、query/export/JSON payload 均落地，但站点最终呈现存在缺口：

1. `data_layer` vocabulary 为 source-reported/curated/computed，且 15 项 inventory 均有 surface、field、layer 和 auditable rule。
2. `channel_card`、`bioactivity_card`、`provenance`、`parameter_comparison`、analysis payload、CSV/JSON export 均携带分类。
3. **站点 HTML 模板没有任何 `data_layer`/`data_layers` 渲染**。`rg` 检查 `site/templates/*.html` 为空；页面测试只断言 JSON payload 含字段和 HTML 文件存在，没有断言 HTML 呈现 Data layer。#102 AC 明确要求“site pages” carry the Data layer，因此这是 payload 到最终页面的中间态缺口。见问题 2。

### #103 Compound-channel relationships and parameter provenance

主体落地。Relationship 表记录 role、direction、assay context、concentration-response semantics 和 conflict/unclassified disclosure；legacy `compound.compound_type` 保留为 convenience/migration field。真实 artifact 生成 73 条 relationship、0 conflict。query/export/bioactivity/channel/parameter 页面输出 relationship 和 conversion/Evidence provenance。参数 conversion 输出采用每行 `parameter_provenance`，aggregate 输出明确说明 per-row provenance 在 channel card。缺失 source unit 的历史参数会显式输出 `unit_as_reported: null` 和 conversion disclosure，未发现静默重算；bioactivity payload 的 as-reported 值与 normalized 值相同，这与当前 frozen source 无单独 as-reported 字段的事实一致。

### #104 Coverage statistics surface

基本落地。Coverage 明确记录 no-core-schema-change；totals、coverage、linkage、review 四类指标均计算 whole/family/channel 三层 scope。family 页面按 family 内 channel 分组，analysis/home/channel 页面均有入口或摘要。Census snapshot 有完整 coverage track，真实 artifact 的 totals/review/linkage 测试通过。channel 页当前只显示该 channel 的 Evidence/external-reference 总数，这是 #104 “relevant channel pages”的窄呈现而非完全 coverage 表，但已存在 channel-specific scope 和可跟踪入口，不作为实质缺口。

## 实质问题

### 问题 1（MINOR）：#98 要求的独立开放后续 issue 缺失，无法追溯 legacy evidence columns 的移除义务

- **位置**：分支内 `docs/adr/0007-evidence-construct-xref-statistics.md:13-18`、`docs/loader-mapping.md:15-18`、`db/load-manifest.json` disclosures、`src/maicdb/evidence.py:47-48` 均只声明 legacy evidence columns remain as a compatibility bridge；全分支检索未发现 follow-up issue 编号/链接。
- **依据**：Issue #98 AC：“Legacy evidence columns remain only as a compatibility bridge, and this ticket creates and links a separate open follow-up issue for their safe removal after downstream compatibility is proven.”
- **影响**：功能与兼容语义已落地，但 deferred obligation 没有独立开放 issue 可追踪，后续可能被误当作永久兼容状态而不是待移除字段。
- **建议修法**：创建一个独立开放 issue（标题应明确 safe removal of legacy evidence columns），正文列出三张 fact 表的 legacy evidence 字段、移除前置条件（downstream compatibility、export 消费者、site/CLI parity）和回滚策略；在 #98 的实现/PR 描述或 ADR/loader mapping 的相应段落链接该 issue。若该 issue 已存在于 GitHub 但未纳入分支文档，请把 issue 链接写入上述权威文档，并补充测试或文档 guard 防止链接漂移。
- **核验限制**：由于后续 GitHub 查询一次网络失败、一次审批系统拒绝，本项不能确认 tracker 中是否已有未链接 issue；但按“creates and links”验收，分支权威文档无链接已经构成实现缺口。

### 问题 2（MAJOR）：Data layer 只进入 JSON payload，未渲染到任何站点页面

- **位置**：
  - `site/templates/card.html:4-210`、`site/templates/parameter.html:1-...`、`site/templates/analysis.html`、`site/templates/coverage.html` 等全部站点模板中均无 `data_layer`/`data_layers` 渲染。
  - `tests/test_data_layers.py:185-204` 的页面验收只检查 `_data/channels/*.json`、`_data/parameters/*.json`、`_data/analysis/audit.json` 中的字段，最后仅断言 `parameters/p50/index.html` 文件存在，未检查 HTML 内容。
  - `src/maicdb/query.py:660-664`、`src/maicdb/query.py:756`、`src/maicdb/analysis/site_payloads.py` 已把分类注入 payload；缺的是最终 HTML surface。
- **依据**：Issue #102 AC：“Query payloads, site pages, and all existing exports carry the Data layer for every in-scope value-bearing output.”
- **影响**：站点是用户判断 source-reported/curated/computed 的主要公开出口。当前用户可见 HTML 页面不显示任何 Data layer，JSON payload 中的分类无法在站点上被发现；这正是任务指定的“字段加入 query 但页面未渲染”的中间态。
- **建议修法**：
  1. 在 `card.html` 的参数行和 bioactivity 行渲染 `data_layers`（至少 value/unit/as-reported 分类）。
  2. 在 `parameter.html` 的每行或表头披露 aggregate statistics 的 `data_layer`（现有行级 payload 是 comparison 的 computed classification）。
  3. 在 analysis/coverage 页面渲染 analysis payload 的 `data_layer`，并保留 no-core-schema-change disclosure。
  4. 为 EN/ZH locale 增加对应 UI 文案；更新 `tests/test_data_layers.py`，把断言从 JSON 字段推进到两个 locale 的 HTML 内容，并覆盖 channel、parameter、bioactivity、analysis/coverage 页面。

## 未计为问题的检查结论

- **#97/#98 schema-version 记录**：单个 migration helper 的 `before/after` 不完整（#97 仅返回 before；#99 在 fresh load 中出现 0.8→0.7 的 helper contract 记录），但 loader 在 fresh load 开始即写入 final `SCHEMA_VERSION=0.8.0`，artifact 测试断言最终版本与 manifest 一致，且 `test_loader.py::test_repository_artifact_reflects_final_schema` 明确解释 fresh-load helper 记录不代表 final artifact 版本。按该 repo 的新鲜装载契约，不作为缺陷报告。
- **#100 PDB residue coordinates 为 NULL**：这是 SIFTS 数据缺失的显式状态，有 schema 支持、disclosure 和测试，不是实现缺失。
- **#101 2 个 applicable external versions 为 NULL**：为 legacy 数据缺失，`legacy_version_disclosed` 明确标记，有 artifact 测试。
- **#103 source unit 缺失的历史参数**：payload 显式为 null 并披露 conversion provenance，不是静静重算；没有证据表明可从 frozen source 恢复这些 unit。
- **#104 channel 页的 coverage 摘要较窄**：channel-specific scope、analysis coverage 页和相关测试已存在，未发现遗漏整类指标。
- **全量测试中的 4 个失败**：均为沙箱 socket/cache/network 权限问题；八票聚焦测试和相关站点/query 测试均通过。

## 结论

八张票的主数据模型、迁移、真实 artifact 覆盖、查询/导出和大部分页面出口已经整体落地；集中缺口是 #98 的 deferred obligation 没有可追踪 issue，以及 #102 的 Data layer 停在 JSON payload 层、没有进入用户可见站点页面。

## 总结论 问题总数： 2
