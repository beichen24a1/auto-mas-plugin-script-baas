<!-- auto-mas:i18n
{
  "display_name_i18n": {"zh_CN":"BAAS 专项","en":"BAAS adapter","ja":"BAAS アダプター","zh_TW":"BAAS 專項","de_DE":"BAAS-Adapter","sv_SE":"BAAS-adapter"},
  "description_i18n": {"zh_CN":"在 AUTO-MAS 中按账号运行 BAAS Tauri 配置档的日程或单项任务。","en":"Run BAAS Tauri schedules or individual tasks per account.","ja":"アカウントごとに BAAS Tauri のスケジュールや単一タスクを実行します。","zh_TW":"依帳號執行 BAAS Tauri 排程或單項任務。","de_DE":"BAAS Tauri nach Konto steuern.","sv_SE":"Kör BAAS Tauri per konto."},
  "tags_i18n": {"zh_CN":["蔚蓝档案","脚本适配"],"en":["Blue Archive","Script adapter"],"ja":["ブルーアーカイブ","スクリプト"],"zh_TW":["蔚藍檔案","腳本適配"],"de_DE":["Blue Archive","Skriptadapter"],"sv_SE":["Blue Archive","Skriptadapter"]}
}
-->

# AUTO-MAS BAAS 专项

Windows 本地插件，面向 BAAS Tauri 0.0.16。插件 ID 为 `baas_adapter`，托管类型为 `BAAS`。需已完成 BAAS 首次安装，保留其自带 Python 环境。

## 安装与来源切换

| AUTO-MAS | 插件版本 | Core |
|---|---|---|
| 5.10.0-beta.5 | 2.0.0b1 | 5.10.0b5 |
| 5.10.0-beta.4 | 1.0.0b1 | 5.10.0b4 |

**beta.5：** [BAAS 2.0.0b1](https://pypi.org/project/auto-mas-baas-adapter/2.0.0b1/) 已发布到 PyPI，精确依赖 Core `5.10.0b5`，已在官方市场收录。可从插件市场安装对应版本。

若此前已解压过旧源码 ZIP，先备份 MAS 托管、账号和计划配置，再正常退出 MAS 并确认后端已停止。将同 ID 的本地源码项目（如 `plugins/baas_adapter/`）移到工作目录和源码根目录下 `plugins/` 等全部源码扫描范围之外的备份位置，保留原文件，不要删除或卸载原配置。重新启动 MAS，待市场可见后安装发行包，核对插件版本与安装来源，再检查原托管、账号和计划的配置及引用是否保留。不能让同 ID 源码和发行包并存：宿主会优先使用源码，并拒绝覆盖正在登记的本地源码。详见 [MAS 源码插件说明](https://doc.auto-mas.top/developer/plugins/fundamentals/develop.html)。

**beta.4：** 1.0.0b1 ZIP 是独立的历史兼容包，仅供仍使用 Core `5.10.0b4` 的用户。正常退出 MAS 后，将匹配 ZIP 解压到 MAS 工作目录的 `plugins` 文件夹，确认 `plugins/baas_adapter/` 下直接包含 `pyproject.toml` 和 `src/`，重启后启用 BAAS 专项。升级宿主前先备份配置并按上面的来源切换流程处理，不要将 beta.4 源码作为 beta.5 发行包使用。

## 配置和运行

1. 在 BAAS Tauri 中配置好游戏、设备和日程。日程模式请将任务结束动作设为「退出 Baas」。关机、关闭模拟器、无动作等设置会被插件拒绝，避免关机或无限等待。
2. 在 MAS 新建 BAAS 托管，可查找正在运行的 BAAS Tauri，也可手动选择可信安装目录的 `baas-tauri.exe`（查找不会覆盖手动路径），首次可打开「仅检查配置」。原生执行超时默认 90 分钟（保留 BAAS 原有默认值及 1～1440 分钟范围）。另可设置账号总时限（0～9999 分钟，默认 0 关闭，只限制整个账号准备、前置脚本、重试等待和原生执行，可按旧 MAA/MaaEnd 设置为 120 分钟）；无论总时限是否开启，原生超时仍生效。后置脚本在任务尾声单独执行。
3. 每个 MAS 账号选择同一安装目录里的 `config/<配置档>/config.json`。单项任务留空按原生日程运行，填 `mail` 等英文任务 ID 时仅调用该任务。
4. 选择自动代理。检查模式用 BAAS 自带的配置解析器读取配置和日程，检查任务名或退出动作。通过后标记跳过，不启动 OCR、模拟器或游戏。它不能验证设备连接或游戏登录。
5. 正式运行前完全退出该目录的 BAAS Tauri，关闭「仅检查配置」。同一安装同一时间只运行一个账号。请勿同时手动打开同一安装的客户端。实际游戏操作、资源消耗、日程进度写入和消息推送沿用 BAAS 设置。取消或超时由 MAS 清理本次启动的进程树，已经完成的游戏操作无法撤销。

每个账号可填写备注、剩余代理天数（-1 为不限，0 禁止实际代理）以及可选的前置/后置本地脚本。MAS 代理日期使用 UTC+4（北京时间每日 04:00 换日），与 BAAS 原生日程独立；只记录已确认成功的任务，每天首次成功扣减一天，每次成功累加当天代理次数。托管的每日代理次数限制仅约束调度队列，手动代理不受次数限制。只检查配置不执行前后脚本，也不消耗次数或天数。启动前安装占用可按配置等待重试（默认只尝试一次），不会重试已经进入 BAAS 原生执行的任务。

账号通知由 MAS 宿主的账号通知设置控制；一轮代理结束后按宿主全局任务报告设置汇总账号结果。通知不会包含 BAAS 原始输出。仅检查配置的结果标记为跳过，不计为游戏任务成功。BAAS 上游尚未提供可确认运行编号的接口，失败或取消后不自动重复已开始的原生任务。

## 计划表

可为每个 MAS 账号选择 BAAS 计划表。固定模式、星期模式和 1～31 日轮换模式均采用 MAS 日历（北京时间每日 04:00 换日）。每一日可填写一个当前 BAAS 原生任务 ID；留空则由 BAAS 原生日程决定实际任务。未选择计划表时保留账号自己的直接任务 ID，选择后该输入暂时不可编辑，解除计划关联即可恢复原设置。不写入 BAAS 的原生配置或日程；多项任务及游戏内细项仍在 BAAS 自身配置。

## 实现及边界

运行桥使用安装包 `service.example.py` 和 `cli.example.py` 展示的本机 Python 接口。沿用 BAAS 的 ConfigSet、Scheduler 和 Baas_thread，插件不解析配置字段文件，不改写结束动作。日程成功要求原生执行成功且收到退出码 0，单项要求任务明确返回成功。桥只上报阶段和结果，不将 BAAS 原始输出复制进 MAS 历史。仅支持主桌面自动代理，配置编辑仍在 BAAS 完成。

目标版本的桌面服务未提供可关联运行的 run_id。以后端提供可等待且能按运行编号停止的公开接口为迁移条件。BAAS 更新导致 Python 接口、配置路径或退出信号变化时，先用检查模式核对，错误时检查 BAAS 日志。

## 验证

使用 Python 3.12 和配套 MAS 宿主依赖，将宿主根目录、`plugins/auto_mas_core/src` 和本项目 `src` 加入 PYTHONPATH，在隔离目录运行 `python -m pytest tests`。构建 wheel 后可使用主仓 `scripts/plugin_compliance_check.py` 检查。测试使用模拟任务，不连接真实账号。

## 项目维护与反馈

主要维护者：[@beichen24a1](https://github.com/beichen24a1)。本仓库独立维护 BAAS 专项适配，不包含 BAAS Tauri 本体。当前主线面向 AUTO-MAS 5.10.0-beta.5；旧 beta.4 包为独立的历史兼容包。遇到问题请通过 [Issues](https://github.com/beichen24a1/auto-mas-plugin-script-baas/issues) 提供 MAS、插件和 BAAS Tauri 版本、复现步骤及脱敏日志。

本适配器采用 AGPL-3.0-or-later 许可证；外部软件依各自许可证分发。
