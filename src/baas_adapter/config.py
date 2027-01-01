"""原生配置归 BAAS 所有，MAS 只保存路径、执行方式与超时。"""

from pathlib import Path
from typing import Annotated, Literal

from auto_mas_core import (
    AccountGameBinding,
    ConfigCollection,
    ConfigGroup,
    GameBinding,
    ScriptEntry,
    UserEntry,
    collection,
    ui,
    ui_visibility,
)
from auto_mas_core.host.config import UiVisibility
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
    notify: Annotated[UserEntry.Notify, ui(visibility=UiVisibility.HIDE)] = Field(
        default_factory=UserEntry.Notify
    )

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
        ] = Field(
            default=None, description="选择 BAAS Tauri 安装目录下的 baas-tauri.exe"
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

    @ui_visibility("execution_session.target")
    def hide_session(self):
        return UiVisibility.HIDE
