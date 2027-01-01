import asyncio
import sys
from datetime import datetime, timedelta
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from auto_mas_core import TaskMode
from auto_mas_core.host.utils import UTC4

from baas_adapter import BAASConfig, BAASExpander, BAASUserConfig, worker


def test_account_notes_and_remaining_days():
    user = BAASUserConfig(info={"notes": "fixture-note", "remained_day": 0})
    assert user.info.notes == "fixture-note"
    assert user.info.remained_day == 0
    assert any("fixture-note" in tag.text for tag in user.compute_tags())
    cfg = BAASConfig()
    task = NS(info=NS(status="running"), mode=TaskMode.AUTO_PROXY, is_queue_task=False)
    expander = BAASExpander(NS(task_info=task, info=NS(params={}, name="BAAS")), cfg)
    assert not expander.can_run_user(user)
    user.info.remained_day = -1
    assert expander.can_run_user(user)


def test_account_daily_success_only_and_day_rollover():
    now = datetime(2027, 1, 1, 12, tzinfo=UTC4)
    user = BAASUserConfig(info={"remained_day": 3})
    assert user.completed_today(now) == 0
    user.record_success(now)
    assert (user.info.remained_day, user.completed_today(now)) == (2, 1)
    user.record_success(now + timedelta(hours=1))
    assert (user.info.remained_day, user.completed_today(now)) == (2, 2)
    assert user.completed_today(now + timedelta(days=1)) == 0
    user.record_success(now + timedelta(days=1))
    assert (user.info.remained_day, user.completed_today(now + timedelta(days=1))) == (
        1,
        1,
    )


def test_safe_busy_retry_only_uses_pre_native_marker(monkeypatch, tmp_path):
    config = BAASConfig(runtime={"busy_attempts": 3})
    user = BAASUserConfig()
    call = AsyncMock(side_effect=[worker.BAASBusyError("busy"), "done"])
    monkeypatch.setattr(worker, "run_baas", call)
    monkeypatch.setattr(worker, "retry_delay", AsyncMock())
    progress = AsyncMock()
    result = asyncio.run(
        worker.run_with_busy_retry(config, user, [], progress=progress)
    )
    assert result == "done" and call.await_count == 2
    progress.assert_awaited_once()
    call.reset_mock(side_effect=True)
    call.side_effect = ValueError("native already started, no automatic retry")
    with pytest.raises(ValueError):
        asyncio.run(worker.run_with_busy_retry(config, user, [], progress=progress))
    call.assert_awaited_once()


def test_optional_hook_policy_without_native_execution(monkeypatch, tmp_path):
    hook = tmp_path / "hook.cmd"
    hook.touch()
    config = BAASConfig()
    user = BAASUserConfig(
        info={
            "if_script_before_task": True,
            "script_before_task": hook,
            "if_script_after_task": True,
            "script_after_task": hook,
        }
    )
    task = NS(info=NS(status="running"), mode=TaskMode.AUTO_PROXY, is_queue_task=False)
    script = NS(task_info=task, info=NS(params={}, name="BAAS"))
    instance = BAASExpander(script, config).build_worker(
        worker.TaskUserItem(info={"user_id": "id", "name": "fixture"}), user
    )
    run = AsyncMock(return_value=True)
    monkeypatch.setattr(worker, "execute_script_task", run)
    instance.stages = []
    asyncio.run(instance.run_user_scripts_before())
    asyncio.run(instance.run_user_scripts_after())
    asyncio.run(instance.run_user_scripts_after())
    assert run.await_count == 2


def fake_installation(tmp_path):
    root = tmp_path / "baas"
    for path in (
        "baas-tauri.exe",
        "main.py",
        "core/Baas_thread.py",
        ".venv/Scripts/python.exe",
        "config/static.json",
        "config/fixture/config.json",
        "config/fixture/event.json",
    ):
        f = root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.touch()
    return root / "baas-tauri.exe", root / "config/fixture/config.json"


@pytest.mark.parametrize(
    "stages_before, native_stage, exitcode, busy",
    [
        ([], False, 1, True),
        (["hook failure"], False, 1, True),
        ([], True, 1, False),
        ([], False, 0, False),
    ],
)
def test_busy_marker_requires_no_new_native_stage(
    monkeypatch, tmp_path, stages_before, native_stage, exitcode, busy
):
    exe, profile = fake_installation(tmp_path)
    config = BAASConfig(runtime={"executable": exe})
    user = BAASUserConfig(job={"profile": profile})

    async def process(*args, **kwargs):
        if native_stage:
            kwargs["on_output"]("stdout", "MAS_BAAS:imports\nMAS_BAAS:running\n")
        kwargs["on_output"]("stdout", "MAS_BAAS:busy\n")
        return NS(returncode=exitcode)

    monkeypatch.setattr(worker.ProcessRunner, "run_process", process)
    with pytest.raises(ValueError) as info:
        asyncio.run(worker.run_baas(config, user, stages_before))
    assert isinstance(info.value, worker.BAASBusyError) is busy


def task_worker(config, user, *, is_queue):
    task = NS(
        info=NS(status="running"), mode=TaskMode.AUTO_PROXY, is_queue_task=is_queue
    )
    node = worker.TaskUserItem(info={"user_id": "fixture", "name": "fixture"})
    script = NS(
        task_info=task,
        info=NS(params={}, name="BAAS"),
        current=NS(log=""),
        user_list=[node],
        set_current_index=AsyncMock(),
        commit=AsyncMock(),
    )
    return BAASExpander(script, config).build_worker(node, user), node


@pytest.mark.asyncio
async def test_daily_limit_persisted_in_actual_host_account(monkeypatch, tmp_path):
    from app.utils import io as config_io
    from auto_mas_core import ConfigCollection
    from auto_mas_core.host.config import config_manager

    store = tmp_path / "scripts.yaml"
    scripts = ConfigCollection.build([BAASConfig], file=store)
    await scripts.activate()
    exe, profile = fake_installation(tmp_path)
    sid = scripts.add(
        BAASConfig,
        payload={"runtime": {"executable": str(exe), "daily_proxy_limit": 1}},
    )
    await scripts.commit()
    config = scripts[sid]
    uid = config.users.add(
        BAASUserConfig,
        payload={
            "info": {"name": "fixture", "remained_day": 3},
            "job": {"profile": str(profile)},
        },
    )
    await config.users.commit()
    user = config.users[uid]
    native = AsyncMock(return_value="native done")
    history = AsyncMock()
    notify = AsyncMock()
    monkeypatch.setattr(worker, "run_baas", native)
    monkeypatch.setattr(worker.History, "record", history)
    monkeypatch.setattr(worker.Notify, "push_statistics_report", notify)

    async def execute(is_queue):
        inst, node = task_worker(config, user, is_queue=is_queue)
        await inst.run()
        await config_manager.flush()
        saved = config_io.read_dict_file(store)["data"][str(sid)]["users"]["data"][
            str(uid)
        ]
        return node.status, saved["info"]["remained_day"], saved["data"]["proxy_times"]

    assert await execute(True) == ("完成", 2, 1)
    assert await execute(True) == ("跳过", 2, 1)
    assert native.await_count == 1
    assert await execute(False) == ("完成", 2, 2)
    native.side_effect = ValueError("native failure")
    assert await execute(False) == ("异常", 2, 2)
    config.runtime.check_only = True
    native.side_effect = None
    native.return_value = "config checked"
    assert await execute(True) == ("跳过", 2, 2)
    assert [call.args[0].status for call in history.await_args_list] == [
        "success",
        "skipped",
        "success",
        "error",
        "skipped",
    ]
    assert notify.await_count == 5


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario", ["timeout", "cancel", "check", "success", "after_only"]
)
async def test_hooks_single_pair_and_account_timeout(monkeypatch, tmp_path, scenario):
    exe, profile = fake_installation(tmp_path)
    hook = tmp_path / "hook.cmd"
    hook.touch()
    config = BAASConfig(
        runtime={
            "executable": exe,
            "check_only": scenario == "check",
            "busy_attempts": 2,
            "hard_timeout_minutes": 120,
        }
    )
    user = BAASUserConfig(
        info={
            "remained_day": 3,
            "if_script_before_task": scenario != "after_only",
            "script_before_task": hook,
            "if_script_after_task": True,
            "script_after_task": hook,
        },
        job={"profile": profile},
    )
    history = AsyncMock()

    async def execute_hook(*args, **kwargs):
        if scenario == "timeout" and hooks.await_count == 2:
            await asyncio.sleep(0.03)
        return True

    hooks = AsyncMock(side_effect=execute_hook)
    notify = AsyncMock()
    monkeypatch.setattr(worker, "execute_script_task", hooks)
    monkeypatch.setattr(worker.History, "record", history)
    monkeypatch.setattr(worker.Notify, "push_statistics_report", notify)

    async def native(*args, **kwargs):
        if scenario == "timeout":
            await asyncio.Event().wait()
        if scenario == "cancel":
            raise asyncio.CancelledError()
        return "done" if scenario in ("success", "after_only") else "checked"

    monkeypatch.setattr(worker, "run_baas", AsyncMock(side_effect=native))
    if scenario == "timeout":
        monkeypatch.setattr(
            worker, "account_timeout", lambda seconds: asyncio.timeout(0.01)
        )
    inst, node = task_worker(config, user, is_queue=False)
    if scenario == "cancel":
        with pytest.raises(asyncio.CancelledError):
            await inst.run()
    else:
        await inst.run()
    assert hooks.await_count == ({"check": 0, "after_only": 1}.get(scenario, 2))
    assert user.info.remained_day == (2 if scenario in ("success", "after_only") else 3)
    assert user.data.proxy_times == (1 if scenario in ("success", "after_only") else 0)
    assert (
        history.await_args.args[0].status
        == {
            "timeout": "error",
            "cancel": "cancelled",
            "check": "skipped",
            "success": "success",
            "after_only": "success",
        }[scenario]
    )
    notify.assert_awaited_once()


@pytest.mark.asyncio
async def test_optional_hook_failure_in_result_but_native_success_preserved(
    monkeypatch, tmp_path
):
    exe, profile = fake_installation(tmp_path)
    hook = tmp_path / "hook.cmd"
    hook.touch()
    cfg = BAASConfig(runtime={"executable": exe})
    user = BAASUserConfig(
        info={
            "if_script_before_task": True,
            "script_before_task": hook,
            "if_script_after_task": True,
            "script_after_task": hook,
        },
        job={"profile": profile},
    )
    monkeypatch.setattr(worker, "execute_script_task", AsyncMock(return_value=False))
    monkeypatch.setattr(worker, "run_baas", AsyncMock(return_value="native done"))
    history, notify = AsyncMock(), AsyncMock()
    monkeypatch.setattr(worker.History, "record", history)
    monkeypatch.setattr(worker.Notify, "push_statistics_report", notify)
    inst, node = task_worker(cfg, user, is_queue=False)
    await inst.run()
    record = history.await_args.args[0]
    assert record.status == "success"
    assert (
        "任务前脚本执行失败" in record.message
        and "任务后脚本执行失败" in record.message
    )
    assert (
        notify.await_args.kwargs["payload"].text
        == record.message
        == user.info.last_result
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("ack_lost", [False, True])
async def test_account_commit_failure_preserves_native_evidence_without_double_debit(
    monkeypatch, tmp_path, ack_lost
):
    from app.utils import io as config_io
    from auto_mas_core import ConfigCollection
    from auto_mas_core.host.config import config_manager

    store = tmp_path / "scripts.yaml"
    scripts = ConfigCollection.build([BAASConfig], file=store)
    await scripts.activate()
    exe, profile = fake_installation(tmp_path)
    sid = scripts.add(BAASConfig, payload={"runtime": {"executable": str(exe)}})
    await scripts.commit()
    cfg = scripts[sid]
    uid = cfg.users.add(
        BAASUserConfig,
        payload={"info": {"remained_day": 3}, "job": {"profile": str(profile)}},
    )
    await cfg.users.commit()
    user = cfg.users[uid]
    native = AsyncMock(return_value="native done")
    history, notify = AsyncMock(), AsyncMock()
    monkeypatch.setattr(worker, "run_baas", native)
    monkeypatch.setattr(worker.History, "record", history)
    monkeypatch.setattr(worker.Notify, "push_statistics_report", notify)
    original_commit = BAASUserConfig.commit
    calls = []

    async def interrupted_commit(self):
        caller = sys._getframe(1).f_code.co_name
        if caller in ("finish", "final_task"):
            calls.append(caller)
        if caller == "finish":
            if ack_lost:
                await original_commit(self)
            raise RuntimeError("synthetic commit failure or ambiguous acknowledgement")
        return await original_commit(self)

    monkeypatch.setattr(BAASUserConfig, "commit", interrupted_commit)
    inst, node = task_worker(cfg, user, is_queue=False)
    await inst.run()
    await config_manager.flush()
    native.assert_awaited_once()
    assert calls == ["finish", "final_task"]
    saved = config_io.read_dict_file(store)["data"][str(sid)]["users"]["data"][str(uid)]
    assert (saved["info"]["remained_day"], saved["data"]["proxy_times"]) == (2, 1)
    history.assert_awaited_once()
    notify.assert_awaited_once()
    record = history.await_args.args[0]
    assert (
        record.status == "success"
        and "native done" in record.message
        and "保存未确认" in record.message
    )
    assert notify.await_args.kwargs["payload"].text == record.message
    assert isinstance(inst.error, RuntimeError)
    assert node.status == "异常"


def test_independent_native_and_total_timeout_bounds():
    from pydantic import ValidationError

    cfg = BAASConfig()
    assert cfg.runtime.timeout_minutes == 90
    assert cfg.runtime.hard_timeout_minutes == 0
    assert (
        BAASConfig(runtime={"hard_timeout_minutes": 9999}).runtime.hard_timeout_minutes
        == 9999
    )
    for invalid in (-1, 10000):
        with pytest.raises(ValidationError):
            BAASConfig(runtime={"hard_timeout_minutes": invalid})
    for invalid in (0, 1441):
        with pytest.raises(ValidationError):
            BAASConfig(runtime={"timeout_minutes": invalid})


@pytest.mark.asyncio
@pytest.mark.parametrize("hard,expected", [(0, None), (120, 7200), (9999, 599940)])
async def test_independent_native_and_total_deadline(
    monkeypatch, tmp_path, hard, expected
):
    exe, profile = fake_installation(tmp_path)
    config = BAASConfig(runtime={"executable": exe, "hard_timeout_minutes": hard})
    user = BAASUserConfig(job={"profile": profile})
    outer, native = [], []

    def timer(seconds):
        outer.append(seconds)
        return asyncio.timeout(None)

    async def process(exe, *args, **kwargs):
        native.append(kwargs["timeout"])
        kwargs["on_output"](
            "stdout", "MAS_BAAS:imports\nMAS_BAAS:profile\nMAS_BAAS:done\n"
        )
        return NS(returncode=0)

    monkeypatch.setattr(worker, "account_timeout", timer)
    monkeypatch.setattr(worker.ProcessRunner, "run_process", process)
    monkeypatch.setattr(worker.History, "record", AsyncMock())
    monkeypatch.setattr(worker.Notify, "push_statistics_report", AsyncMock())
    inst, _ = task_worker(config, user, is_queue=False)
    await inst.run()
    assert outer == [expected]
    assert native == [5400]
