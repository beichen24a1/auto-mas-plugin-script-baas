from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from auto_mas_core import Config
from pydantic import ValidationError
from test_account_controls import fake_installation, task_worker

from baas_adapter import PLUGIN, BAASConfig, BAASUserConfig, worker

BEIJING = timezone(timedelta(hours=8))


def test_plan_registration_and_calendar_slots():
    from baas_adapter.plan import BAASPlanConfig

    assert PLUGIN.decl.plan_type is BAASPlanConfig
    plan = BAASPlanConfig(
        info={"mode": "ALL"},
        all={"task": "mail"},
        monday={"task": "lesson"},
        sunday={"task": ""},
        day_1={"task": "one"},
        day_2={"task": "two"},
        day_3={"task": "three"},
    )
    sunday_before = datetime(2027, 1, 4, 3, 59, tzinfo=BEIJING)
    monday_after = datetime(2027, 1, 4, 4, 0, tzinfo=BEIJING)
    assert plan.task_for(sunday_before) == "mail"
    assert plan._get_ui_tables()[0]["columns"] == ["all"]
    plan.info.mode = "Weekly"
    assert plan.task_for(sunday_before) == ""
    assert plan.task_for(monday_after) == "lesson"
    assert plan._get_ui_tables()[0]["columns"] == [
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
    ]
    plan.info.mode = "Rotate"
    plan.info.rotate_days = 3
    assert plan._get_ui_tables()[0]["columns"] == ["day_1", "day_2", "day_3"]
    expected = ("one", "two", "three")
    for i in range(4):
        moment = monday_after + timedelta(days=i)
        assert plan.task_for(moment) == expected[moment.date().toordinal() % 3]
    plan.info.rotate_days = 31
    assert len(plan._get_ui_tables()[0]["columns"]) == 31


def test_default_no_plan_keeps_direct_native_task():
    user = BAASUserConfig(job={"task": "mail"})
    assert user.info.plan_id == "-"
    assert worker.effective_task(user, datetime.now().astimezone()) == "mail"
    assert user._ui_visibility("job", "task").name == "SHOW"


def test_invalid_plan_task_rejected():
    from baas_adapter.plan import BAASPlanConfig

    with pytest.raises(ValidationError):
        BAASPlanConfig(all={"task": "--not-a-task"})


@pytest.mark.asyncio
async def test_selected_plan_preserves_profile_and_manual_task(monkeypatch, tmp_path):
    from baas_adapter.plan import BAASPlanConfig

    plans = Config.PlanConfig
    if plans.activation_state.name == "INACTIVE":
        plans.register_initial_type(BAASPlanConfig)
        await plans.activate()
    else:
        plans.add_type(BAASPlanConfig)
        await plans.commit()
    uid = plans.add(
        BAASPlanConfig, payload={"info": {"mode": "ALL"}, "all": {"task": "lesson"}}
    )
    await plans.commit()
    plan = plans[uid]
    exe, profile = fake_installation(tmp_path)
    from app.utils import io as config_io
    from auto_mas_core import ConfigCollection
    from auto_mas_core.host.config import config_manager

    store = tmp_path / "scripts.yaml"
    scripts = ConfigCollection.build([BAASConfig], file=store)
    await scripts.activate()
    script_id = scripts.add(BAASConfig, payload={"runtime": {"executable": str(exe)}})
    await scripts.commit()
    config = scripts[script_id]
    account_id = config.users.add(
        BAASUserConfig,
        payload={
            "info": {"plan_id": str(uid)},
            "job": {"profile": str(profile), "task": "mail"},
        },
    )
    await config.users.commit()
    user = config.users[account_id]
    await config_manager.flush()
    saved = config_io.read_dict_file(store)["data"][str(script_id)]["users"]["data"][
        str(account_id)
    ]
    assert saved["info"]["plan_id"] == str(uid)
    assert saved["job"]["task"] == "mail"
    assert worker.effective_task(user, datetime.now().astimezone()) == "lesson"
    assert user._ui_visibility("job", "task").name == "DISABLE"
    calls = []

    async def process(exe, *args, **opts):
        calls.append(args[-3:])
        opts["on_output"](
            "stdout", "MAS_BAAS:imports\nMAS_BAAS:profile\nMAS_BAAS:done\n"
        )
        return NS(returncode=0)

    monkeypatch.setattr(worker.ProcessRunner, "run_process", process)
    monkeypatch.setattr(worker.History, "record", AsyncMock())
    monkeypatch.setattr(worker.Notify, "push_statistics_report", AsyncMock())
    inst, node = task_worker(config, user, is_queue=False)
    before = plan.model_dump()
    await inst.run()
    assert calls == [("fixture", "lesson", "run")]
    assert user.job.task == "mail" and user.job.profile == profile
    assert plan.model_dump() == before
    plan.all.task = ""
    await plan.commit()
    assert worker.effective_task(user, datetime.now().astimezone()) == ""
    _, arguments = worker.command(config, user, task="")
    assert arguments[-3:] == ["fixture", "", "run"]
    assert user.job.task == "mail"
    assert node.status == "完成"

    # The public SDK deletes the target and unbinds the account to the documented default.
    plans.remove(uid)
    await plans.commit()
    await config_manager.flush()
    assert plans.get(uid) is None
    assert user.info.plan_id == "-"
    assert user._ui_visibility("job", "task").name == "SHOW"
    assert worker.effective_task(user, datetime.now().astimezone()) == "mail"
    assert len(calls) == 1
    saved = config_io.read_dict_file(store)["data"][str(script_id)]["users"]["data"][
        str(account_id)
    ]
    assert saved["info"]["plan_id"] == "-"


@pytest.mark.asyncio
async def test_wrong_type_plan_residual_does_not_run_native(monkeypatch, tmp_path):
    from auto_mas_core import PlanEntry

    class UnrelatedPlan(PlanEntry):
        pass

    plans = Config.PlanConfig
    if plans.activation_state.name == "INACTIVE":
        plans.register_initial_type(UnrelatedPlan)
        await plans.activate()
    else:
        plans.add_type(UnrelatedPlan)
        await plans.commit()
    uid = plans.add(UnrelatedPlan, payload={})
    await plans.commit()
    assert isinstance(plans.get(uid), UnrelatedPlan)
    exe, profile = fake_installation(tmp_path)
    config = BAASConfig(runtime={"executable": exe})
    # Deliberately inactive residual: SDK activation normally normalizes wrong type to '-'.
    user = BAASUserConfig(
        info={"plan_id": str(uid), "remained_day": 3},
        job={"profile": profile, "task": "mail"},
    )
    with pytest.raises(ValueError):
        worker.effective_task(user, datetime.now().astimezone())
    native = AsyncMock(return_value="must not run")
    history = AsyncMock()
    monkeypatch.setattr(worker, "run_baas", native)
    monkeypatch.setattr(worker.History, "record", history)
    monkeypatch.setattr(worker.Notify, "push_statistics_report", AsyncMock())
    inst, node = task_worker(config, user, is_queue=False)
    await inst.run()
    native.assert_not_awaited()
    assert history.await_args.args[0].status == "error"
    assert user.info.remained_day == 3 and user.data.proxy_times == 0
    activated = BAASUserConfig.build(info={"plan_id": str(uid)}, job={"task": "mail"})
    await activated.activate()
    assert activated.info.plan_id == "-"
    assert worker.effective_task(activated, datetime.now().astimezone()) == "mail"
