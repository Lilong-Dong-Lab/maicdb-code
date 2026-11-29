# PR #107 r2 收敛复验（#97–#104）

## 审查对象

- 修复集：当前工作树相对 `origin/restore/pr105` 的未提交修复。
- r1 基线：`origin/restore/pr105` = `8ce9391e539d761dcf95bed105cd0856f0ff2f00`。
- 对比基线：`origin/main` = `72cd2be1c1d5e99dbaa6af4baa08f768c93898bb`。
- 冻结 artifact：`data-v1.2@dd49d8e65ac1d45d7c30f93e450ceac50595572c`。

## 执行的验证

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q \
  tests/test_loader.py::test_full_load_conservation \
  tests/test_loader.py::test_repository_artifact_reflects_final_schema \
  tests/test_coverage_issue104.py \
  tests/test_structure_function_issue100.py \
  tests/test_data_layers.py \
  tests/test_compound_relationships_issue103.py
```

结果：`32 passed, 1 skipped`。

补充执行：

- `tests/test_census.py`：`13 passed`。
- `sqlite3 db/maicdb.sqlite` 只读查询：`PRAGMA integrity_check` = `ok`，schema = `0.8.0`，`data_layer_inventory` = 17，`evidence_item` = 1129，`external_reference` = 987，`compound_channel_relationship` = 73。
- `site/templates/{card,parameter,coverage,analysis}.html`：Data layer 均有渲染；EN/ZH 字典均有 `data_layer_label`。
- 文档链接：`docs/adr/0007-evidence-construct-xref-statistics.md` 与 `docs/loader-mapping.md` 均链接 #108。

## r1 修复复核

1. #104 external-reference scope：SQL 已按 scope join；census 中 family/channel 不再泄漏全局 987。
2. #104 review-state coverage：当前 artifact 全部为 `UNREVIEWED`，channel/family review_state 为 0，符合定义。
3. review 分母：whole/PIEZO scope total 为 1129/178，包含 4 条 structure Evidence。
4. residue map：whole/PIEZO scope residue maps 为 1，mapped residues 为 4。
5. structure traversal：模板渲染 Constructs 与 experiments。
6. title-derived variant：使用 `page_key in variant_pages` 判断链接。
7. schema transition：迁移链为 empty→0.7、0.7→0.7、0.7→0.8，最终 schema 0.8。
8. conversion source unit：loader 从 `REPORTED UNIT IS <UNIT>` 恢复 `unit_as_reported`。
9. bioactivity as-reported：不再复制 curated pair，显式输出 unavailable disclosure。
10. data-layer inventory：17 项，包含 `unmapped_measurement.value/unit`。
11. site Data layer：card/parameter/coverage/analysis 页面渲染。
12. #98 follow-up：本地文档链接 #108；GitHub API 在沙箱内不可达，无法在线复核 state。
13. unresolved disclosure：使用专用 `UNRESOLVED_EVIDENCE_DISCLOSURE`。
14. 文档计数/schema：loader mapping v0.8，README 987 typed external references。

## 新问题

无。

保留说明：r2 在当前环境无法在线访问 GitHub #108 的 open/closed state；这不是代码缺陷，提交前需用 `gh issue view 108` 复核一次。

## 总结论 问题总数： 0
