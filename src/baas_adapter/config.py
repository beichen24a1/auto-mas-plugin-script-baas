"""原生配置归 BAAS 所有，MAS 只保存路径、执行方式与超时。"""

import asyncio
import os
from pathlib import Path
from typing import Annotated, Literal

from auto_mas_core import (
    AccountGameBinding,
    ConfigCollection,
    ConfigGroup,
    GameBinding,
    PluginError,
    ScriptEntry,
    Trigger,
    UserEntry,
    collection,
    trigger,
    trigger_field,
    ui,
    ui_visibility,
)
from auto_mas_core.host.config import UiVisibility, legacy
from auto_mas_core.host.config_types import STANDARD_BLOCKED_DIRS, path_policy
from pydantic import Field


class BAASUserConfig(UserEntry):
    class Account(UserEntry.Info):
        mode: Annotated[Literal["native"], ui(visibility=UiVisibility.HIDE)] = "native"
        config_path: Annotated[str, ui(visibility=UiVisibility.HIDE)] = ""
        if_quick_config: Annotated[bool, ui(visibility=UiVisibility.HIDE)] = False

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
            description="留空运行日程，需在 BAAS 设置完成后「退出 Baas」。单项填任务 ID，如 mail",
        )

    info: Account = Field(default_factory=Account, description="账号信息")
    job: Job = Field(default_factory=Job, description="BAAS 任务")

    class Notify(UserEntry.Notify):
        if_send_statistic: Annotated[
            bool,
            legacy(group="Notify", name="IfSendStatistic"),
            ui(visibility=lambda entry: entry._notify_visibility()),
        ] = Field(default=False, description="发送本账号运行结果")

    notify: Notify = Field(default_factory=Notify)

    @ui_visibility("info.plan_id")
    def hide_plan(self):
        return UiVisibility.HIDE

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
            default=90, ge=1, le=1440, description="每个账号最长运行时间（分钟）"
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
