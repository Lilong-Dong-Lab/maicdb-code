# PR #107 双审仲裁（r1）

## 审查对象与证据边界

- **分支/提交**：`origin/restore/pr105` = `8ce9391e539d761dcf95bed105cd0856f0ff2f00`。
- **对比基线**：`origin/main` = `72cd2be1c1d5e99dbaa6af4baa08f768c93898bb`。
- **仲裁输入**：
  - `report/codex-review-logs/pr107/pr107-ar-r1-agent-report.md`（14 项）
  - `report/codex-review-logs/pr107/pr107-nr-r1-agent-report.md`（2 项）
- **仲裁方式**：只读核对 GitHub Issues #98–#104 原文、分支 `origin/restore/pr105` 源码与测试、冻结 artifact `db/maicdb.sqlite` / `db/load-manifest.json`、以及一次 GitHub issue 全量列表查询。仓库代码未作修改。
- **术语约定**：
  - **成立**：事实成立且不违反既有项目契约。
  - **误报**：事实不成立，或虽有行为但不构成对验收条件/项目契约的缺陷。
  - **与已有项目契约冲突**：事实成立，但审查建议或判定会破坏已在测试/文档中固化的既有契约。

## AR 发现逐项仲裁

### AR-1. #104 family/channel external-reference 计数未按 scope 过滤 — **成立，MAJOR**

- **事实**：成立。`_TOTALS_SQL` 定义 `subject_xrefs` 后直接 `COUNT(*) FROM subject_xrefs`；`_COVERAGE_SQL` / `_LINKAGE_SQL` 同样未将其与 `scope` 相交。冻结 artifact 中 987 条 typed reference links 全部出现在 every family/channel 的 `totals.external_references` 与 `linkage.subjects_to_external_references` 中。
- **契约判定**：Issue #104 明确要求 “Every metric is computed for whole database, each family, and each channel” 且 “family and channel filtering works”。该发现不与 fresh-load 或统计契约冲突。
- **最小修复**：让 semantic xref union 与 `scope(channel_id)` 相交；channel coverage 继续计算 channels-with-reference，totals/linkage 需要固定为 links 或 subjects 的明确定义。最小修复应先修正 scope join，并把 cross-foot fixture 扩展到两个 channel 以暴露全库泄漏。
- **优先级**：MAJOR（统计输出错误且肉眼可见）。

### AR-2. #104 `review_state` coverage 指标不是 review state — **成立，MAJOR**

- **事实**：成立。`coverage.review_state` 的 SQL 与 `coverage.evidence_links` 完全同义，均只判断 channel 是否有 Evidence，没有读取 `evidence_item.review_state`。冻结 artifact 中该 coverage 对 whole/family/channel 全为 100%。
- **契约判定**：Issue #104 明确要求 “Coverage metrics cover … review state”；不是所有 Evidence 均已审阅。
- **最小修复**：定义并实现 review-state coverage（最小口径可为“scope 内有至少一条非 `UNREVIEWED` Evidence 的 channel 数”，或按业务要求定义为全部 Evidence 已审阅），并加一个包含 reviewed/unreviewed 混合 Evidence 的 fixture 防止指标再次退化为 Evidence-link coverage。
- **优先级**：MAJOR（指标名与语义不符，会误导审阅状态覆盖）。

### AR-3. #104 review 统计漏掉 structure Evidence — **成立，MINOR**

- **事实**：成立。artifact 中 `evidence_item` 共 1129，其中 4 条 subject 为 `STRUCTURE`；`_REVIEW_SQL` 只纳入三个 fact family，输出 total 1125。测试也把 1125 固化。
- **契约判定**：Issue #104 要求 totals 覆盖 Evidence items、review metrics 覆盖 Evidence items；没有仅限 fact-family Evidence 的排除契约。
- **最小修复**：在 review population 中加入 `STRUCTURE` subject，或者把指标显式命名为 fact-family review 并在 UI/payload/test 中说明分母。由于 AC 未授权缩小口径，直接纳入 STRUCTURE 是最小一致修复。
- **优先级**：MINOR（真实差异 4/1129，但会造成 totals 与 review 分母不一致）。

### AR-4. #104 residue map coverage 恒为 0，口径与指标名不一致 — **成立，MINOR**

- **事实**：成立。artifact 中 `structure_residue` 4 条，全部为 `CONSTRUCTION_MUTATION`；coverage 只统计 `FUNCTIONAL_SITE`，因此 whole/family/channel 的 `residue_maps` 均为 0， linkage 的 `structures_to_functional_residues` 也为 0。
- **契约判定**：Issue #100 已把 construction mutation 作为一等映射落地，Issue #104 要求 residue maps coverage。现有测试没有固定“residue maps 只等于 functional sites”的契约，不能凭指标名扩大排除边界。
- **最小修复**：将 residue-map coverage 的分母限定为实际 mapped residue/location，不再限定 role 为 `FUNCTIONAL_SITE`；如业务确需 functional sites 指标，则另增 `functional_sites` 指标并保留 `residue_maps` 的通用口径。
- **优先级**：MINOR（当前数据下恒 0，但未直接破坏外键/装载，只是统计语义失真）。

### AR-5. #100 structure 页面未显示 linked Constructs 与 related experiments — **成立，MAJOR**

- **事实**：成立。`structure_function_page()` payload 的每个 traversal 含 `constructs` 和 `experiments`，但 `site/templates/structure.html` 只渲染 variant、support、residues、Evidence，不渲染这两个字段。
- **契约判定**：Issue #100 AC 原文明确要求 static structure pages list “… linked Constructs, related experiments …”。测试只断言 payload，未覆盖页面；不能把 payload 等同于 page。
- **最小修复**：在 `structure.html` 每个 traversal 下渲染 `constructs[].maicdb_id` 与 `experiments[].maicdb_id`（可链接到既有 construct/experiment 页面或先作为文本输出），并更新 fixture/site 模板测试。为最小变更，不必改变 payload 结构。
- **优先级**：MAJOR（AC 明确要求且用户可见缺失）。

### AR-6. #100 structure 页面生成不存在的 variant 页面链接 — **成立，MINOR**

- **事实**：事实范围需修正：不是两个 variant，而是三个 page traversal IDs 对应两个 title-derived variant（`MAIC:VR:00134`、`MAIC:VR:00135`）。在 EN/ZH 两个 locale 中共产生 6 个 404 href。`site/build.py` 只为 Construct 遍历到的 variant 写页面，structure payload 却为 title-derived location 渲染链接。
- **契约判定**：Issue #100 要求 variant/experiment pages link to structure-function pages where relationships exist，静态站点提供断链违背基本站点契约；现有测试没有固化断链行为。
- **最小修复**：只在目标 variant JSON/page 存在时渲染链接；或让 site build 也为 title-derived traversal variant 生成页面。前者改动最小且不扩大站点实体集合。
- **优先级**：MINOR（范围小且只在特定 title-derived structure 页出现，但用户可见 404）。

### AR-7. #99/#100 schema transition 记录错误：0.8.0 → 0.7.0 — **成立，MINOR**

- **事实**：manifest 中确实存在 `construct_migration.schema_version_before="0.8.0"`、`schema_version_after="0.7.0"`，随后 structure migration 又记录 `0.7.0 → 0.7.0`，最后 relationship migration 记录 `0.7.0 → 0.8.0`。
- **与 NR 的分歧仲裁**：NR 依据 `tests/test_loader.py::test_repository_artifact_reflects_final_schema` 认为 fresh-load helper records 不代表 final artifact version，因此不报。该测试确实固化了 fresh-load 契约：fresh load 先写入 final `SCHEMA_VERSION=0.8.0`，migration helper 的 before/after 描述 helper contract。因此，仅凭 `0.8.0 → 0.7.0` 判定“final artifact schema transition 错误”是过度结论，不能按 MAJOR 处理。
- **为何仍成立**：Issue #99/#100 的 AC 原文均要求 migration “increments the schema version and validates the recorded before/after version transition”。在公开 manifest 中出现 final-version 降级记录，即使 loader 最终恢复 0.8.0，也没有满足“increments”和“validates”的记录语义。fresh-load 契约只能解释 helper 的输入环境，不能把公开 manifest 的降级记录变成有效 transition。
- **最小修复**：不重排各 helper 的目标版本，也不禁止 fresh-load 预写 final version。在 loader 汇总 manifest 时为 fresh-load stage 生成显式 disclosure（说明这些是 helper contracts，不是 artifact transition），并让 stage transition helper 在 fresh-load 场景返回 `schema_version_before=0.8.0`、`schema_version_after=0.8.0` 或省略公开 transition 字段；保留 final artifact `0.8.0` 断言。更小的替代方案是单测强制 fresh-load manifest 不出现 `<` version transition。
- **优先级**：MINOR（final schema 正确且已有测试保护，但公开 provenance 记录存在语义缺陷）。

### AR-8. #103 biophysics conversion rows 的 as-reported unit 全部缺失 — **成立，MAJOR**

- **事实**：成立，但计数需精确：artifact 有 104 条 `extractor_note` 含 `REPORTED UNIT IS ...`，这些行的 `unit_as_reported` 全为 NULL；不是 manifest 的 105 条（105 条为整体 pre-authorized conversion 计数）。查询层对这些行输出 `unit_as_reported: null`，并把 conversion provenance 写成 `converted 6.2 to 372000.0 ms`，无法恢复 source unit。
- **契约判定**：Issue #103 明确要求 every normalized parameter records as-reported value、as-reported unit、conversion provenance。显式 null 只披露缺失，不满足“records as-reported unit”。不过，data-layer inventory 规则称 `unit_as_reported` 是 serialized from frozen source；当前数据把 source unit 放在 `extractor_note`，因此提取修复不与契约冲突。
- **最小修复**：在 loader 已经识别 conversion 的同一处解析 `REPORTED UNIT IS <UNIT>` 并写入 `unit_as_reported`；对固定单位参数，如果 frozen source 没有独立 unit，则必须显式披露 unavailable，而不是生成空 source unit 的 conversion statement。补一个 conversion artifact fixture（至少 `ASIC-00029` 6.2 min → 372000 ms）。
- **优先级**：MAJOR（直接违反参数 provenance AC，且当前公开输出无法还原 source unit）。

### AR-9. #103 bioactivity provenance 伪造 as-reported 值与 conversion provenance — **成立，MAJOR**

- **事实**：成立。schema/loader 只有 curated `activity_value`/`activity_units`，没有独立 source-reported activity pair；查询层把 curated pair 原样复制为 `activity_value_as_reported`/`activity_units_as_reported`，并固定写 `none; source units retained`。
- **契约冲突分析**：这里存在一个局部既有契约：`data_layer_inventory` 对 `bioactivity_card.activity_value_as_reported` 的 rule 明确写“falling back to the curated activity value when no distinct source cell exists”。因此，不能说该 fallback 是未披露的静默行为；AR 报告忽略了这个契约。但它不能豁免 #103 AC：AC 要求 source-reported pair 与 conversion provenance，而“用 curated pair 冒充 source pair”仍是无证据来源声明。项目契约只授权标注 fallback，不授权声称“source units retained”。
- **最小修复**：不把 curated pair 写入 `*_as_reported`。最小输出为 `activity_value_as_reported: null`、`activity_units_as_reported: null`，conversion 为“source-reported activity pair unavailable; curated value retained”；同步更新 inventory rule，避免继续把 fallback 字段标为 source-reported。若后续能在 frozen source 中找到原始 pair，再作为独立字段固化。
- **优先级**：MAJOR（provenance 语义错误，且 inventory 将 fallback 标成 source-reported）。

### AR-10. #102 Data-layer inventory 不完整 — **部分成立，MINOR**

- **成立部分**：inventory 只有 15 项，未包含若干公开 value-bearing scientific outputs。可直接证实的例子包括 `unmapped_measurement.value/unit`（28/22 条非空）和 site/query 输出的多类 biophysics 环境数值；若某个数值只在内部表存在而不进入任何 query/site/export surface，是否 in-scope 需要按 AC 的“输出”定义判断，不能仅凭表字段定罪。
- **修正**：`bioactivity.pchembl` 当前 artifact 全为 NULL，且报告中未证明它进入 site/query/export 的 value-bearing surface；不能作为已证实遗漏。
- **契约判定**：Issue #102 要求 documented inventory enumerates the in-scope value-bearing scientific fields and analysis outputs，并对 incidental counts/metadata 显式 out-of-scope。现有测试只覆盖三个 layer 与若干 selected outputs，没有系统性 sweep/exclusion list，因此完整性缺口成立。
- **最小修复**：按公开 surface 建立最小 inventory sweep：channel_card、parameter、bioactivity、provenance、analysis/site payloads、CSV/JSON exports。先补 `unmapped_measurement.value/unit` 和已公开输出的环境数值；对不进入公开输出的字段写明确 out-of-scope 规则。不要为 `pchembl` 这类当前无值且未公开的表字段扩大改动。
- **优先级**：MINOR（contract 缺口明确，但现有主要数值输出已有 15 项覆盖，不是全量未实现）。

### AR-11. #102 site 页面未显示 Data layer — **成立，MAJOR**

- **事实**：成立。query/export/JSON payload 有 `data_layer`/`data_layers`，但全部 `site/templates/*.html` 均无相关渲染；`test_site_payloads_and_pages_carry_data_layer` 只检查 JSON 字段和 HTML 文件存在，未检查 HTML 内容。
- **契约判定**：Issue #102 AC 明确要求 “Query payloads, site pages, and all existing exports carry the Data layer”。这与 NR-2 完全一致。
- **最小修复**：先在 card/parameter/bioactivity 页面渲染每个 in-scope 数值的 layer 标记，再在 analysis/coverage 页面渲染 payload 的 aggregate `data_layer`。测试从 JSON 字段推进到两个 locale 的 HTML 内容断言。避免一次性重构所有页面结构。
- **优先级**：MAJOR（用户可见的公开验收面未满足）。

### AR-12. #98 未创建并链接 legacy evidence fields 安全移除的独立 open issue — **成立，MINOR**

- **事实**：成立。GitHub 全量 issue 列表（all states，本仓库当前共 1–104 号）没有 #98 要求的独立 follow-up issue；分支文档也只写 legacy columns remain compatibility bridge，没有链接。因此这不存在 NR 所述“可能已创建但未链接”的情况；该 issue 既不存在，也未链接。
- **契约判定**：Issue #98 AC 原文明确要求 “this ticket creates and links a separate open follow-up issue”。该流程义务未被满足。
- **最小修复**：创建一个独立 open issue，标题明确 safe removal of legacy evidence columns；正文列出三张 fact 表的 legacy evidence 字段、下游兼容性证明条件、移除/回滚验收计划。在 #98 或 PR 描述及权威文档（ADR 或 loader mapping）中链接该 issue。
- **优先级**：MINOR（功能本身可用，但 deferred obligation 不可追溯）。

### AR-13. #98 unresolved Evidence disclosure 使用错误文案 — **成立，MINOR**

- **事实**：成立。当 `normalized_evidence()` 返回空列表时，`channel_card`、`bioactivity_card`、`provenance` 会给 `unresolved_evidence_disclosure` 赋 `AUTHORITATIVE_EVIDENCE_DISCLOSURE`。该文案声称“所有 fact families 均解析 normalized Evidence”，不能描述 unresolved 单行。
- **契约冲突分析**：loader 在 artifact 全覆盖后附加 authoritative disclosure，这是全局披露；测试只断言有 Evidence 的 artifact 行不含该 disclosure。没有项目契约授权在单行 unresolved 时使用全局 authoritative 文案。
- **最小修复**：新增 `UNRESOLVED_EVIDENCE_DISCLOSURE`（例如“This record has no normalized Evidence link and is explicitly counted as unresolved; legacy evidence columns are not authoritative.”），仅在 evidence list 为空时使用；保留全局 authoritative disclosure 的现有用途。
- **优先级**：MINOR（当前 frozen artifact unresolved 为 0，主要影响未来/fixture 数据；但语义错误明确）。

### AR-14. 文档版本与 external-reference 计数失真 — **成立，MINOR**

- **事实**：成立。`docs/loader-mapping.md` 状态行仍写 `schema v0.5 IMPLEMENTED`；artifact 与 `db/README.md` 的正式 schema 描述为 v0.8。`db/README.md` 写 “27 semantic external references”，而 compatibility view/typed links 共 987 条；27 不是 987 的任何明显去重口径（当前 distinct resource+external id 为 215，typed link rows 为 987）。
- **契约判定**：Issue #104 要求 no count is transcribed without a pinned source；项目规则也要求 README/transcript 与 artifact 一致。该发现不与 fresh-load 契约冲突。
- **最小修复**：把 loader-mapping 状态改为 v0.8 或说明其为历史版本；将 27 更新为 987 typed semantic external-reference links，或若本意是 27 个独立 semantic reference records，必须给出推导 SQL/口径并命名准确。最小修正是直接使用 manifest 已固化的 987 links 口径。
- **优先级**：MINOR（文档失真，不影响 artifact 本身）。

## NR 发现逐项仲裁

### NR-1. #98 独立开放后续 issue 缺失 — **成立，MINOR**

- 与 AR-12 同一发现。
- **补充仲裁**：NR 因网络限制不能确认 tracker 是否已有未链接 issue；本次仲裁通过 all-state issue 列表完成核验。结论是：独立 follow-up issue 不存在，分支也没有链接。因此“可能存在但未链接”的保留不再必要。
- **最小修复/优先级**：同 AR-12（创建、正文定义移除条件与计划、链接；MINOR）。

### NR-2. Data layer 只进入 JSON payload，未渲染到任何站点页面 — **成立，MAJOR**

- 与 AR-11 同一发现。
- **补充仲裁**：NR 的定位准确：不是 query/export 未实现，而是 payload 到 HTML 的中间态缺口。测试也只验证 `_data/*.json` 与一个 HTML 文件存在。AR/NR 建议合并为一项修复，避免重复计票。
- **最小修复/优先级**：同 AR-11（渲染 channel/parameter/bioactivity/analysis-coverage HTML 并测试；MAJOR）。

## 裁定汇总

| 发现 | 主题 | 裁定 | 重复 | 优先级 |
|---|---|---|---|---|
| AR-1 | #104 external-reference scope | 成立 | — | MAJOR |
| AR-2 | #104 review-state coverage | 成立 | — | MAJOR |
| AR-3 | #104 review 漏 structure Evidence | 成立 | — | MINOR |
| AR-4 | #104 residue map coverage | 成立 | — | MINOR |
| AR-5 | #100 structure 页缺 Constructs/experiments | 成立 | — | MAJOR |
| AR-6 | #100 structure 页 variant 断链 | 成立（计数修正为 2 个 variant/6 个 locale href） | — | MINOR |
| AR-7 | #99/#100 schema transition 0.8→0.7 | 成立，但不采纳 AR 的“final artifact 错误”扩大解释 | — | MINOR |
| AR-8 | #103 conversion source unit 缺失 | 成立（conversion marker 为 104，不是 105） | — | MAJOR |
| AR-9 | #103 bioactivity as-reported 伪造 | 成立，且注意 inventory 已显式 fallback 但仍违反 #103 | — | MAJOR |
| AR-10 | #102 inventory 不完整 | 部分成立 | — | MINOR |
| AR-11 | #102 site 页无 Data layer | 成立 | = NR-2 | MAJOR |
| AR-12 | #98 后续 issue 缺失 | 成立 | = NR-1 | MINOR |
| AR-13 | #98 unresolved disclosure 文案错误 | 成立 | — | MINOR |
| AR-14 | 文档 schema/count 失真 | 成立 | — | MINOR |
| NR-1 | #98 后续 issue 缺失 | 成立 | = AR-12 | MINOR |
| NR-2 | #102 site 页无 Data layer | 成立 | = AR-11 | MAJOR |

## 修复顺序建议

1. **MAJOR 统计/页面缺口**：修正 #104 xref scope、review-state coverage、structure 页 Constructs/experiments、#102 HTML Data layer。
2. **MAJOR provenance**：固化 conversion `unit_as_reported`；停止用 curated bioactivity pair 冒充 source pair。
3. **MINOR provenance/transition**：修正 fresh-load manifest transition 语义、unresolved disclosure 文案、structure Evidence review 分母。
4. **MINOR 站点/文档/流程**：修复 title-derived variant 断链、补 #98 follow-up issue、更新文档 schema/count、系统化并补齐 data-layer inventory。

## 仲裁结论 有效问题数： 13
