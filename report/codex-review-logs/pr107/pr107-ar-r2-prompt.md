# 审查任务：八票总体实现 r1 修正复验（pr107-ar2，收敛轮）

你是一名严苛的数据库/静态网站审稿人，同时承担对抗性与完整性核查。r1 仲裁后有效问题 13 项，已全部修复。请只复验这些修复是否正确落地、是否引入新错误，并确认终态。

## 审查对象

- 工作树：当前目录（相对基线为未提交修复集）。
- r1 审查对象：PR #107 / `origin/restore/pr105` = `8ce9391e539d761dcf95bed105cd0856f0ff2f00`。
- 基线：`origin/main` = `72cd2be1c1d5e99dbaa6af4baa08f768c93898bb`。
- 修复基线：`git diff origin/restore/pr105` 之后的当前工作树。
- 冻结 artifact：`data-v1.2@dd49d8e65ac1d45d7c30f93e450ceac50595572c`。

## r1 有效问题与修复清单

1. AR-1：#104 family/channel external-reference 计数未按 scope 过滤；现在 `subject_xrefs` 与 `scope` join。
2. AR-2：#104 `review_state` 只是“有 Evidence”；现在统计 scope 内是否存在非 `UNREVIEWED` Evidence。
3. AR-3：review 分母漏 `STRUCTURE` Evidence；现在加入 `STRUCTURE` subject，review total 1129。
4. AR-4：residue coverage 只看 `FUNCTIONAL_SITE`；现在统计实际 mapped residue role。
5. AR-5：structure 页未显示 linked Constructs/experiments；现在渲染 traversal Constructs 与 experiments。
6. AR-6：title-derived variant 输出断链；现在按 `page_key in variant_pages` 判断是否渲染链接。
7. AR-7：fresh-load schema transition 0.8→0.7；现在最终 0.8 写入延迟到全部迁移后，manifest 迁移链不降级。
8. AR-8：#103 conversion `unit_as_reported` 缺失；loader 从 `REPORTED UNIT IS <UNIT>` 恢复。
9. AR-9：bioactivity 用 curated pair 冒充 as-reported；现在输出 `null + explicit unavailable disclosure`。
10. AR-10：Data-layer inventory 不完整；加入 `unmapped_measurement.value/unit`，inventory 15→17。
11. AR-11/NR-2：站点页面无 Data layer；card/parameter/coverage/analysis 页面渲染，EN/ZH 均有标签。
12. AR-12/NR-1：#98 follow-up issue 缺失；已创建 GitHub #108 并在 ADR/loader mapping 链接。
13. AR-13：unresolved disclosure 使用 authoritative 文案；新增专用 `UNRESOLVED_EVIDENCE_DISCLOSURE`。
14. AR-14：文档 schema/count 失真；loader mapping 更新 v0.8，README 计数更新 987 typed links。

## 必须执行的本地复验

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q \
  tests/test_loader.py::test_full_load_conservation \
  tests/test_loader.py::test_repository_artifact_reflects_final_schema \
  tests/test_coverage_issue104.py \
  tests/test_structure_function_issue100.py \
  tests/test_data_layers.py \
  tests/test_compound_relationships_issue103.py
```

补充只读检查：

```bash
python - <<'PY'
import json
m=json.load(open('db/load-manifest.json'))
print(m['schema_version'], m['counts']['data_layer_inventory'])
print(m['counts']['evidence_item'], m['counts']['external_reference'])
PY
```

以及 `site/templates/*.html` 与 `_data/*.json` 的 Data layer 渲染核对。

## 不报清单

- 本地工作树未提交这一事实；r2 审查的就是该修复集。
- PR #105 merge/revert 历史与 CI 历史失败。
- 沙箱导致的 preview socket/secret-scan uv 网络限制。
- 矩阵 local 态因临时干净快照缺 `v1.0.0-data` tag 导致 18 skips；这是验证环境条件，不是代码缺陷。
- 已由 r1 仲裁裁决为不成立或部分成立的原始表述差异。

## 报告纪律

- 只报实质问题；每条注明位置、依据、建议修法。
- 不重复已关闭且无变化的问题。
- 最后输出「## 总结论 问题总数： N」。
