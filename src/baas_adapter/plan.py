"""Host calendar selects a BAAS native schedule or one native task without editing profiles."""

from datetime import datetime
from typing import Annotated, Literal

from auto_mas_core import ConfigTableColumn, PlanEntry, UiVisibility, ui
from auto_mas_core.host.utils import UTC4
from pydantic import Field

WEEKDAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def mode_visibility(mode: str):
    return lambda entry: (
        UiVisibility.SHOW if entry.info.mode == mode else UiVisibility.HIDE
    )


def rotation_visibility(day: int):
    return lambda entry: (
        UiVisibility.SHOW
        if entry.info.mode == "Rotate" and day <= entry.info.rotate_days
        else UiVisibility.HIDE
    )


class DayTask(ConfigTableColumn):
    _table_key = "baas_calendar"
    _table_transpose = True
    task: str = Field(
        default="",
        max_length=100,
        pattern=r"^(?:[A-Za-z][A-Za-z0-9_]*)?$",
        description="原生任务 ID（留空运行原生日程）",
    )


class BAASPlanConfig(PlanEntry):
    class Info(PlanEntry.Info):
        name: str = Field(default="新 BAAS 计划表", description="计划表名称")
        mode: Literal["ALL", "Weekly", "Rotate"] = Field(
            default="Weekly", description="计划模式"
        )
        rotate_days: int = Field(default=7, ge=1, le=31, description="轮换天数")

    info: Info = Field(default_factory=Info)
    all: Annotated[DayTask, ui(visibility=mode_visibility("ALL"))] = Field(
        default_factory=DayTask, description="固定"
    )
    monday: Annotated[DayTask, ui(visibility=mode_visibility("Weekly"))] = Field(
        default_factory=DayTask, description="周一"
    )
    tuesday: Annotated[DayTask, ui(visibility=mode_visibility("Weekly"))] = Field(
        default_factory=DayTask, description="周二"
    )
    wednesday: Annotated[DayTask, ui(visibility=mode_visibility("Weekly"))] = Field(
        default_factory=DayTask, description="周三"
    )
    thursday: Annotated[DayTask, ui(visibility=mode_visibility("Weekly"))] = Field(
        default_factory=DayTask, description="周四"
    )
    friday: Annotated[DayTask, ui(visibility=mode_visibility("Weekly"))] = Field(
        default_factory=DayTask, description="周五"
    )
    saturday: Annotated[DayTask, ui(visibility=mode_visibility("Weekly"))] = Field(
        default_factory=DayTask, description="周六"
    )
    sunday: Annotated[DayTask, ui(visibility=mode_visibility("Weekly"))] = Field(
        default_factory=DayTask, description="周日"
    )
    day_1: Annotated[DayTask, ui(visibility=rotation_visibility(1))] = Field(
        default_factory=DayTask, description="第1天"
    )
    day_2: Annotated[DayTask, ui(visibility=rotation_visibility(2))] = Field(
        default_factory=DayTask, description="第2天"
    )
    day_3: Annotated[DayTask, ui(visibility=rotation_visibility(3))] = Field(
        default_factory=DayTask, description="第3天"
    )
    day_4: Annotated[DayTask, ui(visibility=rotation_visibility(4))] = Field(
        default_factory=DayTask, description="第4天"
    )
    day_5: Annotated[DayTask, ui(visibility=rotation_visibility(5))] = Field(
        default_factory=DayTask, description="第5天"
    )
    day_6: Annotated[DayTask, ui(visibility=rotation_visibility(6))] = Field(
        default_factory=DayTask, description="第6天"
    )
    day_7: Annotated[DayTask, ui(visibility=rotation_visibility(7))] = Field(
        default_factory=DayTask, description="第7天"
    )
    day_8: Annotated[DayTask, ui(visibility=rotation_visibility(8))] = Field(
        default_factory=DayTask, description="第8天"
    )
    day_9: Annotated[DayTask, ui(visibility=rotation_visibility(9))] = Field(
        default_factory=DayTask, description="第9天"
    )
    day_10: Annotated[DayTask, ui(visibility=rotation_visibility(10))] = Field(
        default_factory=DayTask, description="第10天"
    )
    day_11: Annotated[DayTask, ui(visibility=rotation_visibility(11))] = Field(
        default_factory=DayTask, description="第11天"
    )
    day_12: Annotated[DayTask, ui(visibility=rotation_visibility(12))] = Field(
        default_factory=DayTask, description="第12天"
    )
    day_13: Annotated[DayTask, ui(visibility=rotation_visibility(13))] = Field(
        default_factory=DayTask, description="第13天"
    )
    day_14: Annotated[DayTask, ui(visibility=rotation_visibility(14))] = Field(
        default_factory=DayTask, description="第14天"
    )
    day_15: Annotated[DayTask, ui(visibility=rotation_visibility(15))] = Field(
        default_factory=DayTask, description="第15天"
    )
    day_16: Annotated[DayTask, ui(visibility=rotation_visibility(16))] = Field(
        default_factory=DayTask, description="第16天"
    )
    day_17: Annotated[DayTask, ui(visibility=rotation_visibility(17))] = Field(
        default_factory=DayTask, description="第17天"
    )
    day_18: Annotated[DayTask, ui(visibility=rotation_visibility(18))] = Field(
        default_factory=DayTask, description="第18天"
    )
    day_19: Annotated[DayTask, ui(visibility=rotation_visibility(19))] = Field(
        default_factory=DayTask, description="第19天"
    )
    day_20: Annotated[DayTask, ui(visibility=rotation_visibility(20))] = Field(
        default_factory=DayTask, description="第20天"
    )
    day_21: Annotated[DayTask, ui(visibility=rotation_visibility(21))] = Field(
        default_factory=DayTask, description="第21天"
    )
    day_22: Annotated[DayTask, ui(visibility=rotation_visibility(22))] = Field(
        default_factory=DayTask, description="第22天"
    )
    day_23: Annotated[DayTask, ui(visibility=rotation_visibility(23))] = Field(
        default_factory=DayTask, description="第23天"
    )
    day_24: Annotated[DayTask, ui(visibility=rotation_visibility(24))] = Field(
        default_factory=DayTask, description="第24天"
    )
    day_25: Annotated[DayTask, ui(visibility=rotation_visibility(25))] = Field(
        default_factory=DayTask, description="第25天"
    )
    day_26: Annotated[DayTask, ui(visibility=rotation_visibility(26))] = Field(
        default_factory=DayTask, description="第26天"
    )
    day_27: Annotated[DayTask, ui(visibility=rotation_visibility(27))] = Field(
        default_factory=DayTask, description="第27天"
    )
    day_28: Annotated[DayTask, ui(visibility=rotation_visibility(28))] = Field(
        default_factory=DayTask, description="第28天"
    )
    day_29: Annotated[DayTask, ui(visibility=rotation_visibility(29))] = Field(
        default_factory=DayTask, description="第29天"
    )
    day_30: Annotated[DayTask, ui(visibility=rotation_visibility(30))] = Field(
        default_factory=DayTask, description="第30天"
    )
    day_31: Annotated[DayTask, ui(visibility=rotation_visibility(31))] = Field(
        default_factory=DayTask, description="第31天"
    )

    def task_for(self, now: datetime) -> str:
        day = now.astimezone(UTC4).date()
        if self.info.mode == "ALL":
            slot = "all"
        elif self.info.mode == "Weekly":
            slot = WEEKDAYS[day.weekday()]
        else:
            slot = f"day_{day.toordinal() % self.info.rotate_days + 1}"
        return getattr(self, slot).task
