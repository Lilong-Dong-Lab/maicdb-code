WARNING: proceeding, even though we could not create PATH aliases: Refusing to create helper binaries under temporary dir "/tmp" (codex_home: AbsolutePathBuf("/tmp/codex-dual-review-home"))
2026-11-29T09:33:13.761399Z  WARN codex_core_plugins::loader: failed to load plugin: plugin is not installed plugin="documents@openai-primary-runtime" path=/tmp/codex-dual-review-home/plugins/cache/openai-primary-runtime/documents
2026-11-29T09:33:13.761435Z  WARN codex_core_plugins::loader: failed to load plugin: plugin is not installed plugin="pdf@openai-primary-runtime" path=/tmp/codex-dual-review-home/plugins/cache/openai-primary-runtime/pdf
2026-11-29T09:33:13.761437Z  WARN codex_core_plugins::loader: failed to load plugin: plugin is not installed plugin="presentations@openai-primary-runtime" path=/tmp/codex-dual-review-home/plugins/cache/openai-primary-runtime/presentations
2026-11-29T09:33:13.761439Z  WARN codex_core_plugins::loader: failed to load plugin: plugin is not installed plugin="spreadsheets@openai-primary-runtime" path=/tmp/codex-dual-review-home/plugins/cache/openai-primary-runtime/spreadsheets
2026-11-29T09:33:13.761441Z  WARN codex_core_plugins::loader: failed to load plugin: plugin is not installed plugin="template-creator@openai-primary-runtime" path=/tmp/codex-dual-review-home/plugins/cache/openai-primary-runtime/template-creator
2026-11-29T09:33:13.769214Z  WARN codex_models_manager::model_info: Unknown model gpt-5.6-luna is used. This will use fallback model metadata.
OpenAI Codex v0.172.0
--------
workdir: /home/xinfang/.codex/worktrees/issue-97-evidence-provenance-spine/maicdb-code
model: group/mistral-qwen-glm-smart-routing
provider: magpie
approval: never
sandbox: read-only
reasoning effort: high
reasoning summaries: none
session id: 01a226a6-c69e-7081-9fd2-e7fd1037583b
--------
user
# 审查任务：八票总体实现对抗性复核（pr107-ar1，adversarial）

你是一名严苛的数据库/静态网站审稿人，任务是**攻击**这八张票（GitHub #97–#104）的总体实现。假设每一处都可能出错，主动找漏洞。

## 背景

- 审查对象：PR #107 分支 `origin/restore/pr105` 的总体实现，对应 GitHub Issues #97–#104。
- 基线：`origin/main`（72cd2be1c1d5e99dbaa6af4baa08f768c93898bb）。
- 审查 diff：`git diff origin/main...origin/restore/pr105`。
- 注意：`origin/restore/pr105` 相对基线包含“恢复 PR #105 spine”的恢复提交；历史中曾 merge/revert，不要把 restore 归为功能缺陷。
- 工作区若缺少 `scripts/read-suite-pin.py` 或 `tests/suite-signatures.json`，请直接用 `git show origin/restore/pr105:<path>` 读取，不要把本地未提交状态误判为分支问题。

## 审查范围与验收来源

代码/文档/测试/站点：`src/maicdb/**`、`site/**`（排除生成物）、`tests/**`、`docs/**`、`db/README.md`、`GLOSSARY.md`、`README.md`、CI/hooks/scripts。

对应八项能力：
1. #97 Evidence provenance spine：稳定 Evidence item、多对多 subject、公共评审状态、biophysics 站点/query/export 呈现。
2. #98 Evidence parity/authority：三类 fact family 全覆盖、字段 parity、统一 authoritative resolution path、披露与后续移除 issue。
3. #99 Construct-mediated linkage：完整 Construct、双向实验/变异遍历、旧 direct links 兼容。
4. #100 Structure-function mapping：残基/位置/构建突变/结构页遍历、Evidence provenance。
5. #101 Semantic external-reference matrix：resource、external ID、relationship、URL、version 语义、subject typed links。
6. #102 Native data-layer marking：source_reported/curated/computed inventory 与 query/site/export 传播。
7. #103 Compound-channel relationship + parameter provenance：contextual role/direction/assay/concentration-response、原始值/单位、转换与 Evidence。
8. #104 Coverage statistics：whole/family/channel 四类统计、census、cross-foot、站点呈现。

## 对抗性审查维度

1. 验收完整性：逐张票核对实现是否有隐藏断链，而不是只看测试名。
2. 权威/兼容边界：是否过度声明 authoritative、遗漏 unresolved/frozen disclosure、泄漏 vault-only editorial history。
3. 数据保真：迁移/ID/FK/subject links 是否可能丢行、重复、错配或改变语义。
4. 查询/站点/导出一致性：同一 provenance/path 是否在 payload、页面、CLI/SQLite/SQL/manifest 中一致。
5. 受控词表与枚举：空值、版本语义、关系语义、data layer 是否存在逃逸或 Python repr 泄漏。
6. 统计正确性：coverage/linkage/review 计数是否口径清晰、交叉可复核。
7. 测试强度：测试是否断言最终站点/导出/数据库事实，而非仅断言内部函数。

## 报告纪律

- 只报实质问题；每条注明位置、依据（issue AC 或基线对应处）、建议修法。
- 不报：本地工作区未提交文件；PR #105 曾 merge/revert 的历史过程；CI 的历史失败（另有专项修复）；本地预览生成物；措辞偏好。
- 可运行只读检查（`git show`、`git diff`、`rg`、`sqlite3`）。
- 最后输出「## 总结论 问题总数： N」。

2026-11-29T09:33:13.839688Z  WARN codex_core_plugins::startup_sync: git sync failed for curated plugin sync; falling back to GitHub HTTP error=git ls-remote curated plugins repo failed with status exit status: 128: fatal: unable to access 'https://github.com/openai/plugins.git/': Could not resolve host: github.com
2026-11-29T09:33:13.849031Z  WARN codex_core_plugins::startup_sync: GitHub HTTP sync failed for curated plugin sync; falling back to export archive error=failed to get curated plugins repository from https://api.github.com/repos/openai/plugins: error sending request for url (https://api.github.com/repos/openai/plugins) backup_archive_api_url="https://chatgpt.com/backend-api/plugins/export/curated"
2026-11-29T09:33:13.857128Z  WARN codex_core_plugins::manager: failed to sync curated plugins repo: git sync failed for curated plugin sync: git ls-remote curated plugins repo failed with status exit status: 128: fatal: unable to access 'https://github.com/openai/plugins.git/': Could not resolve host: github.com; GitHub HTTP sync failed for curated plugin sync: failed to get curated plugins repository from https://api.github.com/repos/openai/plugins: error sending request for url (https://api.github.com/repos/openai/plugins); export archive sync failed for curated plugin sync: failed to get curated plugins export archive metadata from https://chatgpt.com/backend-api/plugins/export/curated: error sending request for url (https://chatgpt.com/backend-api/plugins/export/curated)
2026-11-29T09:33:16.841277Z  WARN codex_core::responses_retry: stream connection failed; waiting to retry turn_id=01a226a6-c6b3-7a02-82da-2ae7b0851580 error=Connection failed: error sending request retry_delay=5s
ERROR: Reconnecting... waiting for network
2026-11-29T09:33:23.766950Z  WARN codex_core::shell_snapshot: Failed to create shell snapshot for bash: Snapshot command timed out for bash
2026-11-29T09:33:24.817857Z  WARN codex_core::responses_retry: stream connection failed; waiting to retry turn_id=01a226a6-c6b3-7a02-82da-2ae7b0851580 error=Connection failed: error sending request retry_delay=10s
ERROR: Reconnecting... waiting for network
2026-11-29T09:33:37.670729Z  WARN codex_core::responses_retry: stream connection failed; waiting to retry turn_id=01a226a6-c6b3-7a02-82da-2ae7b0851580 error=Connection failed: error sending request retry_delay=20s
ERROR: Reconnecting... waiting for network
2026-11-29T09:34:00.586911Z  WARN codex_core::responses_retry: stream connection failed; waiting to retry turn_id=01a226a6-c6b3-7a02-82da-2ae7b0851580 error=Connection failed: error sending request retry_delay=40s
ERROR: Reconnecting... waiting for network
2026-11-29T09:34:43.574096Z  WARN codex_core::responses_retry: stream connection failed; waiting to retry turn_id=01a226a6-c6b3-7a02-82da-2ae7b0851580 error=Connection failed: error sending request retry_delay=60s
ERROR: Reconnecting... waiting for network
