"""MAS 托管调度与 BAAS 运行桥。"""

import re
from datetime import datetime
from pathlib import Path

from auto_mas_core import AutoProxyWorker, TaskUserItem, UserEntry, UserExpander
from auto_mas_core.host.core import History
from auto_mas_core.host.core_history import HistorySaveError
from auto_mas_core.host.core_notify_report import render_user_result_text
from auto_mas_core.host.models_notification_report import UserReportText
from auto_mas_core.host.models_schema import HistoryWrite
from auto_mas_core.notify import Notify, NotifyPayload, TaskResultReport
from auto_mas_core.utils import ProcessRunner, get_logger

from .config import BAASConfig, BAASUserConfig

logger = get_logger("BAAS")
BRIDGE = Path(__file__).with_name("bridge.py").resolve()
STAGES = {
    "imports": "加载 BAAS 运行环境",
    "profile": "读取配置档与日程",
    "ocr": "初始化 OCR",
    "device": "初始化设备",
    "running": "运行 BAAS 任务",
}
ERRORS = {
    "unknown_task": "BAAS 未登记这个任务 ID，请核对英文任务名",
    "exit_action": "请在 BAAS 将日程完成后的动作设为「退出 Baas」并保存",
    "busy": "该安装正在使用，请退出 BAAS Tauri 或等待其他托管完成",
    "ocr_failed": "OCR 初始化失败，请先在 BAAS 中完成初始化",
    "device_failed": "设备初始化失败，请检查 BAAS 配置档的模拟器和连接设置",
    "failed": "BAAS 单项任务未成功，请查看 BAAS 日志",
    "incomplete": "BAAS 日程失败或未发出正常退出信号，请查看 BAAS 日志",
}


def command(config: BAASConfig, user: BAASUserConfig) -> tuple[Path, list[str]]:
    exe = config.runtime.executable
    file = user.job.profile
    if (
        not exe
        or not exe.is_absolute()
        or exe.name.lower() != "baas-tauri.exe"
        or not exe.is_file()
    ):
        raise ValueError("请在托管中选择已安装的 baas-tauri.exe")
    root = exe.resolve().parent
    python = root / ".venv" / "Scripts" / "python.exe"
    for item in (
        python,
        root / "main.py",
        root / "core" / "Baas_thread.py",
        root / "config" / "static.json",
    ):
        if not item.is_file():
            raise ValueError(f"缺少 {item.name}，请先在 BAAS Tauri 中完成安装和初始化")
    if not file or not file.is_absolute() or not file.is_file():
        raise ValueError("请为账号选择现有配置档的 config.json")
    profile = file.parent
    base = root / "config"
    if (
        file.name.lower() != "config.json"
        or profile.parent.resolve() != base
        or profile.resolve() != base / profile.name
        or file.resolve() != base / profile.name / "config.json"
    ):
        raise ValueError("配置必须位于所选 BAAS 安装的 config/配置档/config.json")
    events = profile / "event.json"
    if not events.is_file() or events.resolve() != base / profile.name / "event.json":
        raise ValueError("配置档缺少有效的 event.json，请先在 BAAS 保存日程")
    task = user.job.task.strip()
    if task and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", task):
        raise ValueError("单项任务请填写英文任务 ID，例如 mail")
    return python, [
        "-I",
        "-B",
        "-u",
        "-X",
        "utf8",
        str(BRIDGE),
        profile.name,
        task,
        "check" if config.runtime.check_only else "run",
    ]


async def run_baas(config: BAASConfig, user: BAASUserConfig, stages: list[str]) -> str:
    python, args = command(config, user)
    last = ""

    def observe(stream, text):
        nonlocal last
        if stream == "stdout":
            for line in text.splitlines():
                if line.startswith("MAS_BAAS:"):
                    last = line.removeprefix("MAS_BAAS:")
                    if last in STAGES:
                        stages.append(STAGES[last])

    try:
        result = await ProcessRunner.run_process(
            python,
            *args,
            cwd=python.parents[2],
            timeout=config.runtime.timeout_minutes * 60,
            kill_tree_on_cancel=True,
            on_output=observe,
            stream_tail_chars=2048,
        )
    except TimeoutError as exc:
        raise ValueError("BAAS 超时，请检查设备和日程退出设置") from exc
    except OSError as exc:
        raise ValueError("无法启动 BAAS 自带的 Python，请检查安装目录和权限") from exc
    if last in ERRORS:
        raise ValueError(ERRORS[last])
    expected = "checked" if config.runtime.check_only else "done"
    if result.returncode != 0 or last != expected:
        stage = stages[-1] if stages else "启动运行桥"
        raise ValueError(
            f"{stage}时未收到成功结果（返回码 {result.returncode}），请检查 BAAS 环境和日志"
        )
    if config.runtime.check_only:
        return "BAAS 配置检查通过，未运行游戏"
    return f"BAAS {user.job.task.strip() or '日程'}完成"


async def send_account_result(user_config, task_info, name, status, message) -> None:
    """Route the sanitized BAAS result through existing host notification policy."""
    outcome = {
        "success": "完成",
        "skipped": "跳过",
        "cancelled": "已取消",
        "error": "异常",
    }[status]
    payload = NotifyPayload(title=f"BAAS · {name} · {outcome}", text=message)
    try:
        await Notify.push_statistics_report(
            payload=payload, user_config=user_config, task_info=task_info
        )
    except Exception:
        logger.warning("BAAS 账号结果通知发送失败")


async def send_task_report(task_info, script_name, users, begin_time) -> None:
    """Send the standard task-level report, distinct from account notifications."""
    users = tuple(users)
    if not users:
        return
    now = datetime.now().astimezone()
    script_name = script_name or "BAAS"
    report = TaskResultReport.from_message(
        {
            "title": "自动代理任务报告",
            "script_name": script_name,
            "start_time": begin_time,
            "end_time": now.strftime("%Y-%m-%d %H:%M:%S"),
            "completed_count": sum(user.status == "完成" for user in users),
            "uncompleted_count": sum(
                user.status in {"异常", "等待", "已取消", "运行"} for user in users
            ),
            "result": render_user_result_text(
                UserReportText(name=user.name, result=user.result) for user in users
            ),
        }
    )
    try:
        await Notify.push_proxy_result(
            title=f"{now:%m-%d} | {script_name}的自动代理任务报告",
            report=report,
            task_info=task_info,
        )
    except Exception:
        logger.warning("BAAS 任务报告发送失败")


class BAASWorker(AutoProxyWorker):
    async def show_progress(self, value: str) -> None:
        self.script_info.current.log = value
        await self.script_info.commit()

    async def main_logic(self) -> None:
        self.started = datetime.now().astimezone()
        self.stages = []
        config = self.expander.script_config
        self.message = "BAAS 未能执行"
        status = "跳过" if config.runtime.check_only else "完成"
        try:
            if not isinstance(self.user_config, BAASUserConfig):
                raise ValueError("请先创建 BAAS 账号并选择配置档")
            await self.show_progress(
                "正在检查 BAAS 配置"
                if config.runtime.check_only
                else f"正在运行 BAAS {self.user_config.job.task.strip() or '日程'}"
            )
            self.message = await run_baas(config, self.user_config, self.stages)
        except ValueError as exc:
            status, self.message = "异常", str(exc)
        await self.expander.record_user_state(
            self.user_info, status=status, reason=self.message
        )
        await self.show_progress(self.message)

    async def finish(self) -> None:
        cancelled = self.cancelled or self.task_info.info.status == "cancelled"
        if cancelled:
            status, message = "cancelled", "BAAS 已取消"
        elif self.error is not None:
            status, message = "error", "BAAS 执行异常，请查看 MAS 日志"
        else:
            status = {"完成": "success", "跳过": "skipped"}.get(
                self.user_info.info.status, "error"
            )
            message = self.message
        now = datetime.now().astimezone()
        if isinstance(self.user_config, BAASUserConfig):
            self.user_config.info.last_result = message
            if status == "success":
                self.user_config.info.proxy_status = now.strftime("%m-%d %H:%M 完成")
        record = HistoryWrite(
            time=getattr(self, "started", now),
            username=self.user_info.info.name,
            script_name=self.script_info.info.name,
            status=status,
            message=message,
            logs="\n".join([*getattr(self, "stages", []), message]),
        )
        try:
            await History.record(record)
        except HistorySaveError as exc:
            detail = (
                "记录已入库，部分内容未保存" if exc.record_saved else "历史记录未入库"
            )
            logger.warning(f"BAAS {detail}")
            await self.show_progress(f"{message}，{detail}")
        if isinstance(self.user_config, BAASUserConfig):
            await send_account_result(
                self.user_config,
                self.task_info,
                self.user_info.info.name,
                status,
                message,
            )


class BAASExpander(UserExpander[BAASConfig]):
    def __init__(self, script, config, *, device=None):
        super().__init__(script, config, device=device)
        self.begin_time = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")

    async def finish(self) -> None:
        await send_task_report(
            self.task_info,
            self.script_info.info.name,
            self.script_info.users.values(),
            self.begin_time,
        )

    def build_worker(
        self, user: TaskUserItem, config: UserEntry | None, *, device=None
    ) -> BAASWorker:
        return BAASWorker(expander=self, user=user, config=config, device=device)
