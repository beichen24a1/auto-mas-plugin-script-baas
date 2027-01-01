"""原生配置归 BAAS 所有，MAS 保存托管与账号调度控制。"""

import asyncio
import os
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from auto_mas_core import (
    AccountGameBinding,
    ConfigCollection,
    ConfigGroup,
    FilePath,
    GameBinding,
    PluginError,
    ScriptEntry,
    TagItem,
    Trigger,
    UserEntry,
    collection,
    select,
    trigger,
    trigger_field,
    ui,
    ui_visibility,
)
from auto_mas_core.host.config import UiVisibility, legacy, ref, tz
from auto_mas_core.host.config_types import STANDARD_BLOCKED_DIRS, path_policy
from auto_mas_core.host.models_config_shared import none_as
from auto_mas_core.host.utils import UTC4
from pydantic import Field

from .plan import BAASPlanConfig


class BAASUserConfig(UserEntry):
    class Account(UserEntry.Info):
        mode: Annotated[Literal["native"], ui(visibility=UiVisibility.HIDE)] = "native"
        config_path: Annotated[str, ui(visibility=UiVisibility.HIDE)] = ""
        if_quick_config: Annotated[bool, ui(visibility=UiVisibility.HIDE)] = False

        plan_id: Annotated[
            UUID | str,
            select(endpoint="/api/plugin/options/plans"),
            ref("PlanConfig", default="-", entry_types=(BAASPlanConfig,)),
        ] = Field(default="-", description="BAAS 计划表（未选择时使用直接任务）")
        notes: Annotated[
            str, ui(widget="textarea"), legacy(group="Info", name="Notes")
        ] = Field(default="", description="备注")
        remained_day: Annotated[
            int,
            Field(ge=-1, le=9999),
            none_as(-1),
            legacy(group="Info", name="RemainedDay"),
        ] = Field(default=-1, description="剩余天数（-1 不限，0 停止）")
        if_script_before_task: Annotated[
            bool, legacy(group="Info", name="IfScriptBeforeTask")
        ] = Field(default=False, description="任务前执行脚本")
        script_before_task: Annotated[
            FilePath, legacy(group="Info", name="ScriptBeforeTask")
        ] = Field(default=None, description="任务前脚本路径")
        if_script_after_task: Annotated[
            bool, legacy(group="Info", name="IfScriptAfterTask")
        ] = Field(default=False, description="任务后执行脚本")
        script_after_task: Annotated[
            FilePath, legacy(group="Info", name="ScriptAfterTask")
        ] = Field(default=None, description="任务后脚本路径")

    class Data(ConfigGroup):
        last_proxy_date: Annotated[
            datetime,
            tz(UTC4),
            ui(format="date", visibility=UiVisibility.DISABLE),
            legacy(group="Data", name="LastProxyDate"),
        ] = Field(
            default_factory=lambda: datetime(2000, 1, 1, tzinfo=UTC4),
            description="上次成功的 MAS 代理日期",
        )
        proxy_times: Annotated[
            int,
            Field(ge=0),
            ui(visibility=UiVisibility.DISABLE),
            legacy(group="Data", name="ProxyTimes"),
        ] = Field(default=0, description="上次代理日期内成功次数")

    class Job(ConfigGroup):
        profile: Annotated[
            Path | None,
            path_policy(
                kind="file", extensions=(".json",), blocked_dirs=STANDARD_BLOCKED_DIRS
            ),
        ] = Field(
            default=None, description="选择 BAAS 安装目录下 config/配置档/config.json"
        )
        task: str = Field(
            default="",
            max_length=100,
            description="仅未选择计划表时使用。留空运行原生日程，需在 BAAS 设置完成后「退出 Baas」；单项填任务 ID，如 mail",
        )

    info: Account = Field(default_factory=Account, description="账号信息")
    job: Job = Field(default_factory=Job, description="BAAS 任务")
    data: Data = Field(default_factory=Data, description="代理记录")

    class Notify(UserEntry.Notify):
        if_send_statistic: Annotated[
            bool,
            legacy(group="Notify", name="IfSendStatistic"),
            ui(visibility=lambda entry: entry._notify_visibility()),
        ] = Field(default=False, description="发送本账号运行结果")

    notify: Notify = Field(default_factory=Notify)

    def completed_today(self, now: datetime) -> int:
        day = now.astimezone(UTC4).date()
        return (
            self.data.proxy_times
            if self.data.last_proxy_date.astimezone(UTC4).date() == day
            else 0
        )

    def record_success(self, now: datetime) -> None:
        today = self.completed_today(now)
        if today == 0 and self.info.remained_day > 0:
            self.info.remained_day -= 1
        self.data.last_proxy_date = now.astimezone(UTC4)
        self.data.proxy_times = today + 1

    def compute_tags(self) -> list[TagItem]:
        tags = super().compute_tags()
        days = self.info.remained_day
        tags.append(
            TagItem(
                text=f"剩余天数：{days}天" if days >= 0 else "剩余天数：不限",
                color="orange" if days == 0 else "blue",
            )
        )
        if self.info.notes.strip():
            tags.append(TagItem(text=f"备注：{self.info.notes[:20]}", color="blue"))
        return tags

    @ui_visibility("job.task")
    def direct_task_visibility(self):
        return UiVisibility.SHOW if self.info.plan_id == "-" else UiVisibility.DISABLE

    game: Annotated[AccountGameBinding, ui(visibility=UiVisibility.HIDE)] = Field(
        default_factory=AccountGameBinding
    )

    @ui_visibility("info.proxy_status")
    def readonly_status(self):
        return UiVisibility.DISABLE

    @ui_visibility("info.last_result")
    def readonly_result(self):
        return UiVisibility.DISABLE


class BAASConfig(ScriptEntry):
    class Runtime(ConfigGroup):
        executable: Annotated[
            Path | None,
            path_policy(
                kind="file", extensions=(".exe",), blocked_dirs=STANDARD_BLOCKED_DIRS
            ),
            ui(action_ref="runtime.find_installation"),
        ] = Field(
            default=None, description="选择 BAAS Tauri 安装目录下的 baas-tauri.exe"
        )
        find_installation: Trigger = trigger(
            timeout=30, description="查找正在运行的 BAAS Tauri"
        )
        timeout_minutes: int = Field(
            default=90,
            ge=1,
            le=1440,
            description="原生执行超时（分钟）",
        )
        hard_timeout_minutes: int = Field(
            default=0,
            ge=0,
            le=9999,
            description="账号总时限（分钟，0 为关闭），含准备、前置脚本和重试等待",
        )
        daily_proxy_limit: int = Field(
            default=0,
            ge=0,
            le=9999,
            description="每日代理次数限制（仅调度队列，0 不限）",
        )
        busy_attempts: int = Field(
            default=1,
            ge=1,
            le=10,
            description="启动前安装占用时最大尝试次数（不重试已开始的任务）",
        )
        check_only: bool = Field(
            default=False,
            description="仅验证配置和运行环境，不启动游戏，不计入代理成功",
        )

    runtime: Runtime = Field(default_factory=Runtime, description="BAAS Tauri")
    users: ConfigCollection[BAASUserConfig] = collection(BAASUserConfig)

    game: Annotated[GameBinding, ui(visibility=UiVisibility.HIDE)] = Field(
        default_factory=GameBinding
    )

    @trigger_field("runtime.find_installation")
    async def _find_installation(self) -> None:
        from .discovery import discover_installations

        candidates = await asyncio.to_thread(discover_installations)
        if not candidates:
            raise PluginError("未找到 BAAS Tauri，请手动选择已完成初始化的主程序。")
        current = self.runtime.executable
        if len(candidates) == 1:
            candidate = candidates[0]
            if current is None:
                self.runtime.executable = candidate
                await self.commit()
                return
            if os.path.normcase(str(current)) == os.path.normcase(str(candidate)):
                return
        choices = "；".join(str(path) for path in candidates)
        raise PluginError(f"已找到 BAAS Tauri：{choices}。未更改原路径，请手动选择。")

    @ui_visibility("execution_session.target")
    def hide_session(self):
        return UiVisibility.HIDE
