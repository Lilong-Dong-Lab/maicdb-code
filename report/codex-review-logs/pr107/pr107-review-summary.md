# PR #107 双审循环记录（#97–#104 总体实现）

审查对象：八票总体实现，PR #107 / `origin/restore/pr105` 相对 `origin/main` 的最终修复集。轮次：r1 报 13 项有效问题 → r2 收敛轮 0 项。

## 问题与修正映射

| 轮次 | 来源 | 问题 | 修正 |
|---|---|---|---|
| r1 | AR-1 | coverage xref 未按 scope 过滤 | `subject_xrefs` 与 scope join |
| r1 | AR-2 | review_state 语义错误 | 统计非 UNREVIEWED Evidence 覆盖 |
| r1 | AR-3 | review 分母漏 structure Evidence | 加入 STRUCTURE subject |
| r1 | AR-4 | residue map 口径错误 | 统计实际 mapped residue role |
| r1 | AR-5 | structure 页缺 Constructs/experiments | 渲染 traversal 数据 |
| r1 | AR-6 | structure 页 variant 断链 | 按 `variant_pages` 判断 |
| r1 | AR-7 | fresh-load schema 降级记录 | 最终 0.8 延迟写入 |
| r1 | AR-8 | conversion source unit 缺失 | 从 REPORTED UNIT hook 恢复 |
| r1 | AR-9 | as-reported bioactivity 伪造 | 输出 null + explicit disclosure |
| r1 | AR-10 | data-layer inventory 不完整 | 增加 unmapped value/unit，17 项 |
| r1 | AR-11/NR-2 | site 页面无 Data layer | 多模板与双 locale 渲染 |
| r1 | AR-12/NR-1 | #98 follow-up issue 缺失 | 创建 #108 并链接文档 |
| r1 | AR-13 | unresolved disclosure 错误 | 专用 disclosure 常量 |
| r1 | AR-14 | 文档 schema/count 失真 | 更新 v0.8 与 987 links |

## 收敛轮结论（问题总数 0）

- r2 聚焦验证：`32 passed, 1 skipped`。
- census：`13 passed`。
- lint：`ruff 0.17.3 check .` 通过。
- 站点相关测试：80 项通过。
- 冻结 artifact：integrity `ok`，schema `0.8.0`，inventory 17，Evidence 1129，external references 987，compound relationships 73。
- 矩阵：静态 pins 通过；novault/notag 执行态为 441 passed/8 skipped 与 441 passed/26 skipped。local 参考为 462 passed（5 个沙箱 socket/uv 网络失败不计代码缺陷）。

## 结论

r1 13 项有效问题均已修复；r2 未发现新问题。GitHub #108 的在线 state 因沙箱网络不可达，提交/推送前需用 `gh issue view 108` 复核。最终结论：**问题总数 0**。
