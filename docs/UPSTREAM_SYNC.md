# 上游同步操作卡（GUI 本地改动 × upstream 合并）

本仓库在 `main` 上维护本地 GUI 改动（pass 组合 / 三标签布局 / 关闭确认等），
同时跟踪上游 `meizhong986/WhisperJAV`。上游更新后按此清单操作，本地改动会被
**保留并合并**，而不是被覆盖。

## 前置（已配置好，勿重复）

- `upstream` remote 指向 meizhong986/WhisperJAV（`git remote -v` 可查）。
- `git config rerere.enabled true` —— git 记住每次手工解决的冲突，
  下次合并遇到同类冲突**自动复用**解法。

## 每次上游更新后的操作

```bash
git fetch upstream
git merge upstream/main
# 有冲突 → 逐个解决 → git add <文件> → git commit（git 会自动生成 merge commit）
git push origin main        # 推到自己的 fork
```

## 冲突热点（本轮改动涉及、上游也常动的区域）

| 文件 | 热点 | 处理提示 |
|------|------|---------|
| `whisperjav/webview_gui/assets/app.js` | `ProcessManager.start`、`SettingsPersistence.FIELDS`、badge/updateBadges、Ctrl+R 分发、DOMContentLoaded/pywebviewready 初始化列表 | 保留本地 ComboManager 相关行；上游对同名函数的结构性改动以语义为准逐段合 |
| `whisperjav/webview_gui/assets/index.html` | tab-bar / tab1(tab2 已删) / tab3 顶部（源语言 combobox + combo 三件套） | 本地结构是"删 tab2、tab3 顶部加两块"，上游若重排这些区域需手工对位 |
| `whisperjav/webview_gui/api.py` | preset 区块后的 combo 四方法、`_GUI_SETTINGS_MAP`（model_override 两行已删）、`_is_task_running/on_closing`、`start_translation` 的 `--match-video-name` 行 | 新增方法/参数整块保留即可 |
| `whisperjav/settings/gui_settings.py` | DEFAULT_GUI_SETTINGS 无 model_override 两键 | 上游若加新默认值，只增不减本地删除项 |
| `whisperjav/settings/combos.py` | 全新文件 | 不可能冲突 |
| `whisperjav/webview_gui/assets/i18n_zh.js` | 逐条英文→中文映射（combo、以影片名命名字幕等） | 新增条目整块保留；上游若也加了同一英文 key 的中文，取语义更准的一方 |
| `whisperjav/translate/cli.py` | 批量循环 output_path 计算块、translation_group 参数、output_naming import 行（`test_translate_targets.py` 断言其含 `from .output_naming import generate_output_path`） | `--match-video-name` 相关三段整块保留本地版 |
| `whisperjav/translate/output_naming.py` | `video_stem` 等新增函数（追加在文件尾部） | 不太会冲突；上游若改 `generate_output_path`，注意 `video_stem` 复用其语言表 |

## 万一合坏的退路

- 合并前打点：`git branch backup/pre-merge-<日期>`
- 合并结果不满意：`git reset --hard backup/pre-merge-<日期>`（未 push 前）
- 单文件恢复本地版：`git checkout --ours <文件>` 后 `git add <文件>`

## 提交纪律

- 本地改动不排除 asr_config.json 等运行时文件（last_dialog_dir 等）——commit 前用
  `git status` 检查，运行时残留在工作区不提交。
- commit 信息用 `type:description`（feat|fix|docs|chore）。
