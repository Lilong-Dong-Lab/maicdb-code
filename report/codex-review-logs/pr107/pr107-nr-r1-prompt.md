# 审查任务：八票总体实现完整性核查（pr107-nr1，non-adversarial）

你是一名细致的数据库/静态网站编辑，任务是**核查八张票总体实现是否完整落地**：逐条比对验收标准与实现，找遗漏和失同步，不争论措辞。

## 背景

- 审查对象：PR #107 分支 `origin/restore/pr105` 的总体实现，对应 GitHub Issues #97–#104。
- 基线：`origin/main`（72cd2be1c1d5e99dbaa6af4baa08f768c93898bb）。
- 审查 diff：`git diff origin/main...origin/restore/pr105`。
- 注意：工作区可能缺少 `scripts/read-suite-pin.py` 或 `tests/suite-signatures.json`；请使用 `git show origin/restore/pr105:<path>` 审查分支真实内容，不要把本地未提交状态当成缺陷。

## 完整性核查维度

1. 逐票验收链：用 Issues #97–#104 的 AC 对照 schema、migration、query、site、export、census、测试和文档。
2. 遗漏扫描：Evidence、Construct、Structure-function、External references、Data layer、Compound-channel relationship、Parameter provenance、Coverage 是否在所有要求出口出现。
3. 交叉一致：中英文页面、JSON payload、模板、SQLite/SQL、README/docs、load manifest、CI pins 是否同步。
4. 结构完整性：页面计数、subject types、coverage scopes、census keys、测试覆盖是否完整。
5. 中间态：字段加入 query 但页面未渲染；模型 authoritative 但旧字段未披露；测试存在但最终 artifact 未验证。

## 重点验收映射

- #97/#98：三类 fact family 全 Evidence 覆盖、字段 parity、统一 resolution path、public review state、无 vault-only history。
- #99：experiment↔Construct↔variant 双向遍历；compound 仍为 condition；旧 direct link 为 compatibility。
- #100：residue/variant location/construction mutation/Evidence/遍历；无交互 3D viewer。
- #101：typed subject link tables、relationship+identifier uniqueness、版本适用性、参数页聚合。
- #102：value-bearing inventory 三分类、分析输出 computed、排除边界、query/site/export。
- #103：role/direction/assay/concentration-response；as-reported、conversion、Evidence；与 #102 inventory 衔接。
- #104：whole/family/channel 四类统计、deterministic/census/cross-foot、首页/analysis/channel 页。

## 报告纪律

- 只报实质问题；每条注明位置、依据（issue AC 或基线对应处）、建议修法。
- 不报：本地未提交状态；PR 历史 merge/revert；CI 历史失败；生成物临时差异；措辞偏好。
- 最后输出「## 总结论 问题总数： N」。
