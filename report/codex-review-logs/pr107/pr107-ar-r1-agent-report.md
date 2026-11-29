# PR #107 总体对抗性审查（#97–#104）

## 审查对象

- 审查分支：`origin/restore/pr105`
- 审查 commit：`8ce9391e539d761dcf95bed105cd0856f0ff2f00`
- 基线：`origin/main`（`72cd2be1c1d5e99dbaa6af4baa08f768c93898bb`）
- 审查方式：只读审查；结论均来自 `git show origin/restore/pr105:...` 或该 ref 导出的快照。
- 本地工作区未提交文件、PR #105 merge/revert 历史、CI 历史失败和本地预览生成物未纳入审查。

## 复核方式

- 从审查 ref 导出干净快照：`/tmp/pr107-ar-r1.M1B8lV`
- 快照 artifact：`/tmp/pr107-ar-r1.M1B8lV/db/maicdb.sqlite`
- 用 `db/maicdb.sql` 重建 `/tmp/pr107-reload.sqlite`，`PRAGMA integrity_check` 结果为 `ok`。
- 审查 issue：#97–#104 的验收条件与冻结 artifact 行为。

## 问题清单

### 1. #104 family/channel external-reference 计数未按 scope 过滤

- 位置：`src/maicdb/analysis/coverage.py:35`、`src/maicdb/analysis/coverage.py:61`、`src/maicdb/analysis/coverage.py:93`
- AC 依据：#104 要求 family/channel filtering works；external references 的 totals 与 coverage 必须按相应 scope 计算。
- 证据：`_TOTALS_SQL` 将 `{xref_union}` 放入 `subject_xrefs(channel_id)`，但第 61 行直接 `COUNT(*) FROM subject_xrefs`，未与 `scope` 相交；`_COVERAGE_SQL` 第 93–95 行也从全库 xref union 取 channel，而不是限定 `scope.channel_id`。artifact 中 compatibility view 为 987 条 subject link，family/channel slice 的 totals `external_references` 也均为 987。
- 影响：任一 family/channel scope 的 external-reference totals 均错误显示全库 987；coverage 可能被 scope 外 channel 影响。
- 建议：`subject_xrefs` 先与 `scope(channel_id)` 相交；coverage 的 `xrefs` 也限定到当前 `channels` CTE。为避免重复计数语义不明，明确 totals 是否表示 subject-reference links、coverage 是否表示 channel 覆盖，并在展示文案/测试中固定该定义。

### 2. #104 `review_state` coverage 指标不是 review state

- 位置：`src/maicdb/analysis/coverage.py:105`
- AC 依据：#104 要求 coverage metrics cover review state。
- 证据：第 105–107 行的计算与第 101 行 `evidence_links` 完全等价，仅重用了 `evidence` channel 集合；SQL 未读取 `evidence_item.review_state`。
- 影响：该指标只能表示“有 Evidence 的 channel 数”，不能表示 review state 覆盖。
- 建议：明确定义 channel-level review-state coverage（例如有 `REVIEWED`/`ACCEPTED` Evidence 的 channel 数，或全部 Evidence 均处于已审阅状态的 channel 数），再按该定义读取 `review_state`，并补充与 totals review 分布不同的测试数据。

### 3. #104 review 统计漏掉 structure Evidence

- 位置：`src/maicdb/analysis/coverage.py:141`
- AC 依据：#104 要求 review metrics cover Evidence items；totals 也要求覆盖 Evidence items。
- 证据：`_REVIEW_SQL` 的 `channel_subjects` 只包含 `BIOACTIVITY`、`UNMAPPED_MEASUREMENT`、`BIOPHYSICS_EXPERIMENT` 三类 fact family。artifact 中 `evidence_item=1129`，其中 4 个 Evidence 的 subject type 是 `STRUCTURE`；按当前 SQL 统计 total 为 1125。
- 影响：同一 payload 的 totals 显示 1129，review 显示 1125；scope 内真实存在的 structure Evidence 未被 review-state 统计覆盖。
- 建议：将 `STRUCTURE` subject 加入 review SQL，或如果该指标刻意只覆盖 fact-family Evidence，则明确命名并在 totals 中使用相同分母。

### 4. #104 residue map coverage 恒为 0，口径与指标名不一致

- 位置：`src/maicdb/analysis/coverage.py:88`
- AC 依据：#104 要求 coverage metrics cover residue maps。
- 证据：`residues` CTE 只接受 `residue_role='FUNCTIONAL_SITE'`。artifact 中 4 条 `structure_residue` 全部是 `CONSTRUCTION_MUTATION`，因此各 scope 的 `residue_maps` 均为 0。
- 影响：虽然 artifact 已有 4 条 mapped residue，结构映射覆盖仍显示为零，无法反映 #100 已实现的 construction mutation mapping。
- 建议：如果指标名为 residue maps，统计实际映射 residue/location 的 channel 覆盖；如果业务定义确为 functional sites，则拆分 `functional_sites` 与 `residue_maps` 两个指标并明确展示口径。

### 5. #100 structure 页面未显示 linked Constructs 与 related experiments

- 位置：`site/templates/structure.html:30`
- AC 依据：#100 要求 static structure pages list ... linked Constructs, related experiments。
- 证据：`structure_function_page()` payload 已包含 `constructs` 与 `experiments`，但 `site/templates/structure.html` 仅渲染 residues 与 variant traversal，未渲染这两个字段。
- 影响：静态页面缺少 AC 明确要求的 Construct 与 experiment 关系。
- 建议：在 structure 页面新增 Constructs 和 experiments 区块，遍历 payload 中的 `constructs`、`experiments` 字段，并添加对应模板/fixture 测试。

### 6. #100 structure 页面生成两个不存在的 variant 页面链接

- 位置：`site/templates/structure.html:36`
- AC 依据：#100 要求 variant and experiment pages link to structure-function pages；静态站点不能向研究者提供断链。
- 证据：`site/build.py` 只在 Construct 遍历中生成 variant 页面。title-derived `A1988V`、`E756del` 没有 Construct，但 structure traversal 仍渲染 `/variants/<variant>/` 链接；快照 site 输出中不存在这两个目标页面。
- 影响：两个 structure 页面链接解析为 404。
- 建议：仅为实际存在静态页面的 variant 渲染链接，或为所有 traversal variant（包括 title-derived variant）生成 variant 页面，并用站点链接完整性测试覆盖。

### 7. #99/#100 schema transition 记录错误：0.8.0 → 0.7.0

- 位置：`src/maicdb/constructs.py:86`
- AC 依据：#99/#100 均要求 schema migration increments/validates the recorded before/after version transition。
- 证据：loader 先把 schema version 写为 `0.8.0`，随后调用 Construct migration；`CONSTRUCT_SCHEMA_VERSION` 为 `0.7.0`，`_record_schema_transition()` 无条件降级。`db/load-manifest.json` 记录 `schema_version_before="0.8.0"`、`schema_version_after="0.7.0"`；最终 `db_meta.schema_version="0.8.0"` 来自后续 compound relationship migration。
- 影响：manifest 声称一次 0.8.0 → 0.7.0 的“迁移”，既不是实际演进方向，也不是每个阶段的真实 before/after；单独执行 Construct migration 还会把 schema 降级。
- 建议：每个 migration 的常量按实际目标版本排序递增；或由 loader 统一记录一次性最终 transition，不让阶段 migration 各自改写版本。至少在 `ensure_construct_schema()` 与 `_record_schema_transition()` 中验证旧版本严格小于新版本。

### 8. #103 biophysics conversion rows 的 as-reported unit 全部缺失

- 位置：`src/maicdb/query.py:577`
- AC 依据：#103 要求 every normalized parameter records as-reported value, as-reported unit, conversion provenance, and supporting Evidence item where conversion occurs。
- 证据：artifact 中 104 条 `extractor_note` 含 `REPORTED UNIT IS ...` 的 conversion row，`unit_as_reported` 全部为 NULL；`_conversion_provenance()` 在该情况下输出 `converted <value> <empty-unit> to <value> <normalized-unit>`。#102 的 inventory 也包含 `channel_card.unit_as_reported`，但当前 artifact 未提供该字段值。
- 影响：conversion provenance 无法还原 source-reported unit，固定单位参数更是依赖空 source unit。
- 建议：loader 在 conversion hook 中从 `REPORTED UNIT IS <UNIT>` 或 `unit_db` 固化 `unit_as_reported`；查询层拒绝在声称 conversion 时缺失 source unit，或输出显式缺失披露。同时补足 conversion-row artifact 测试。

### 9. #103 bioactivity provenance 伪造 as-reported 值与 conversion provenance

- 位置：`src/maicdb/query.py:757`
- AC 依据：#103 要求 as-reported value、as-reported unit、conversion provenance 与 Evidence 支撑。
- 证据：第 758–760 行直接把 curated `activity_value`/`activity_units` 复制为 `activity_value_as_reported`/`activity_units_as_reported`，并固定写 `conversion: "none; source units retained"`。schema 中没有独立的 source-reported activity 单元格，无法证明 as-reported pair 与 curated pair 不同或相同。
- 影响：查询输出把 curated 值伪装成 source-reported 值；对不能证明“无转换”的行声称 source units retained。
- 建议：要么在 schema/loader 中固化独立 source-reported activity pair，要么明确输出 source pair unavailable，不得用 curated 值填充 as-reported 字段；仅在确有 source pair 时生成 no-conversion 或 conversion statement。

### 10. #102 Data-layer inventory 不完整

- 位置：`src/maicdb/data_layers.py:62`
- AC 依据：#102 要求 documented inventory enumerates the in-scope value-bearing scientific fields；#103 要求新增或变更的 conversion value 进入该 inventory。
- 证据：artifact 中 `data_layer_inventory=15`。inventory 未覆盖明显的 value-bearing scientific outputs，包括 `unmapped_measurement.value/unit`、`bioactivity.pchembl`（若作为存储或查询输出）、多类 biophysics 环境数值（temperature、pH、holding potential 等）以及 relationship 的浓度响应数值类输出。
- 影响：无法证明“every in-scope value-bearing scientific output”被枚举；排除边界未被显式记录。
- 建议：建立系统性 sweep（按表/查询/site/export surface 列出所有数值输出），逐项加入 inventory 或写入明确的 out-of-scope 理由；至少补齐本审查列出的遗漏项或说明其被排除的依据。

### 11. #102 site 页面未显示 Data layer

- 位置：`site/templates/card.html`、`site/templates/parameter.html`、`site/templates/coverage.html`、`site/templates/analysis.html`
- AC 依据：#102 要求 query payloads, site pages, and all existing exports carry the Data layer。
- 证据：query/export JSON payload 已有 `data_layers`/`data_layer` 字段，但上述模板搜索不到 `data_layer` 或 Data layer 展示；#104 coverage payload 也没有模板化 Data layer。
- 影响：site pages 不满足 AC，且用户无法在页面中区分 source-reported、curated、computed。
- 建议：在 card、parameter、coverage、analysis 等输出页面渲染对应 Data layer 字段；为 query payload 与模板建立 parity 测试。

### 12. #98 未创建并链接 legacy evidence fields 安全移除的独立 open issue

- 位置：GitHub issue tracker 与相关文档
- AC 依据：#98 明确要求 “this ticket creates and links a separate open follow-up issue for their safe removal after downstream compatibility is proven.”
- 证据：`gh issue list --state open --limit 100` 只返回 #104、#103、#102、#101、#100、#99、#98、#96 等既有 issue，没有独立 follow-up issue；分支文档/变更中未发现链接。
- 影响：legacy evidence columns 的 removal contract 缺失，后续无法证明 downstream compatibility。
- 建议：创建一个独立 open issue，明确下游兼容性证明条件、允许移除的 legacy 字段清单、分阶段移除/验收计划，并在 #98 或本 PR 的文档/说明中链接。

### 13. #98 unresolved Evidence disclosure 使用错误文案

- 位置：`src/maicdb/query.py:681`、`src/maicdb/query.py:767`、`src/maicdb/query.py:1079`
- AC 依据：#98 要求 unresolved records explicitly counted and disclosed instead of silently hidden。
- 证据：当 missing Evidence 时，代码写入 `AUTHORITATIVE_EVIDENCE_DISCLOSURE`，即 all fact families have authoritative Evidence 的声明；这不能描述 unresolved record。
- 影响：输出在存在 missing Evidence 时声称已全部 authoritative，语义错误。
- 建议：引入独立的 `UNRESOLVED_EVIDENCE_DISCLOSURE`，说明该 record 无 Evidence、数量/来源如何披露；仅当 coverage 为 100% 时才使用 authoritative disclosure。

### 14. 文档版本与 external-reference 计数失真

- 位置：`docs/loader-mapping.md:3`、`db/README.md:49`
- AC 依据：#98–#104 要求迁移记录、freeze artifact 与发布文档一致；#104 要求 no count is transcribed without a pinned source。
- 证据：`docs/loader-mapping.md` 仍写 “schema v0.5 IMPLEMENTED”，artifact `db_meta.schema_version` 为 `0.8.0`；`db/README.md` 写 “27 semantic external references”，而 compatibility view/semantic matrix实际有 987 条 subject-reference links。
- 影响：文档无法反映发布 artifact 的真实 schema version 与 external-reference 规模。
- 建议：从 artifact/manifest 生成或校对文档计数，明确 987 是 subject-reference links 还是其他统计口径，并同步 schema status。

## 修复建议

1. 先修正 schema version 编排与 `AUTHORITATIVE_EVIDENCE_DISCLOSURE` 语义，避免 provenance/transition 记录继续失真。
2. 对 #103 conversion 与 as-reported pair 补齐 loader 数据，随后让 #102 inventory 覆盖新增字段。
3. 重写 coverage SQL：所有 totals/coverage/linkage/review 子查询都先与 `scope(channel_id)` 相交，并用 cross-foot tests 固定定义。
4. 补齐 structure 页面、Data layer 展示和站点链接完整性测试。
5. 为 #98 创建独立 open follow-up issue 并链接；同步文档中的 schema/version/count 状态。

## 总结论 问题总数： 14
