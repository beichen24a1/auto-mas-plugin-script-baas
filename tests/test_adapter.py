import asyncio
import sys
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, Mock

import pytest
from auto_mas_core import TaskMode

from baas_adapter import (
    PLUGIN,
    BAASConfig,
    BAASExpander,
    BAASUserConfig,
    bridge,
    worker,
)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 安装目录锁")
def test_installation_lock_released_even_on_failure(tmp_path):
    with pytest.raises(RuntimeError, match="stop"):
        with bridge.installation_lock(tmp_path) as owner:
            assert owner
            with bridge.installation_lock(tmp_path) as other:
                assert not other
            raise RuntimeError("stop")
    with bridge.installation_lock(tmp_path) as next_owner:
        assert next_owner


@pytest.mark.parametrize("service", [True, False])
def test_desktop_guard_scopes_busy_installation(monkeypatch, tmp_path, service):
    import psutil

    proc = NS(
        info={"name": "python.exe" if service else "baas-tauri.exe"},
        exe=lambda: str(tmp_path / "baas-tauri.exe"),
        cmdline=lambda: ["python.exe", "main.service.py"],
        cwd=lambda: str(tmp_path),
    )
    monkeypatch.setattr(psutil, "process_iter", lambda attrs: [proc])
    assert bridge.desktop_busy(tmp_path)
    assert not bridge.desktop_busy(tmp_path / "different")


@pytest.fixture
def pair(tmp_path):
    root = tmp_path / "BAAS Tauri"
    for name in (
        "baas-tauri.exe",
        "main.py",
        "core/Baas_thread.py",
        ".venv/Scripts/python.exe",
        "config/static.json",
        "config/日服 A/config.json",
        "config/日服 A/event.json",
    ):
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    config = BAASConfig(runtime={"executable": root / "baas-tauri.exe"})
    user = BAASUserConfig(job={"profile": root / "config/日服 A/config.json"})
    return config, user


def test_declaration_and_form(pair):
    plugin = PLUGIN()
    config, user = pair
    assert plugin.script_type_key == "BAAS"
    assert plugin.supported_modes == (TaskMode.AUTO_PROXY,)
    assert plugin.user_type is type(user)
    assert user.info.mode == "native"
    assert user._get_ui_hints()["job"][0]["component"] == "path"
    assert config._get_ui_hints()["runtime"][0]["path_extensions"] == ["exe"]
    assert user._ui_visibility("game", "game_id").name == "HIDE"
    assert set(user._get_ui_hints()) == {"info", "job", "notify", "data"}
    assert set(config._get_ui_hints()) == {"info", "runtime"}
    assert (
        BAASUserConfig.model_validate(user.model_dump()).job.profile == user.job.profile
    )


@pytest.mark.parametrize("problem", ["other", "event", "python", "task", "exe"])
def test_invalid_launch(pair, problem, tmp_path):
    config, user = pair
    if problem == "other":
        file = tmp_path / "config.json"
        file.touch()
        user.job.profile = file
    elif problem == "event":
        user.job.profile.with_name("event.json").unlink()
    elif problem == "python":
        (config.runtime.executable.parent / ".venv/Scripts/python.exe").unlink()
    elif problem == "task":
        user.job.task = "--demo"
    else:
        config.runtime.executable = None
    with pytest.raises(ValueError):
        worker.command(config, user)


@pytest.mark.parametrize("mode,task", [(False, ""), (True, "mail")])
def test_command(pair, mode, task):
    config, user = pair
    config.runtime.check_only = mode
    user.job.task = task
    python, args = worker.command(config, user)
    assert python.parent.name == "Scripts"
    assert args[-3:] == ["日服 A", task, "check" if mode else "run"]


@pytest.fixture
def engine(monkeypatch):
    bot = Mock(flag_run=True)
    bot.init_all_data.return_value = True
    bot.send.return_value = True
    config = NS(config=NS(then="退出 Baas"), config_dir="stub")

    def factory(*args, **kwargs):
        bot.signal = args[4]
        return bot

    main = Mock()
    for key, module in {
        "core": NS(),
        "core.config": NS(),
        "core.Baas_thread": NS(Baas_thread=factory, func_dict={"mail": object()}),
        "core.config.config_set": NS(ConfigSet=Mock(return_value=config)),
        "core.scheduler": NS(Scheduler=Mock()),
        "main": NS(Main=main),
    }.items():
        monkeypatch.setitem(sys.modules, key, module)
    return bot, config, main


@pytest.mark.parametrize(
    "action", ["无动作", "关机", "退出 模拟器", "退出 Baas 和 模拟器"]
)
def test_refuse_post_actions(engine, action):
    bot, config, main = engine
    config.config.then = action
    assert bridge.execute("id", "", False) == "exit_action"
    main.assert_not_called()
    bot.send.assert_not_called()


def test_check_never_touches_device(engine):
    bot, config, main = engine
    assert bridge.execute("id", "", True) == "checked"
    assert bridge.execute("id", "mail", True) == "checked"
    assert bridge.execute("id", "unknown", True) == "unknown_task"
    main.assert_not_called()
    bot.init_all_data.assert_not_called()


@pytest.mark.parametrize(
    "result,signal,expected",
    [
        (True, 0, "done"),
        (False, 0, "incomplete"),
        (True, 1, "incomplete"),
        (True, None, "incomplete"),
    ],
)
def test_schedule_result(engine, result, signal, expected):
    bot, _, _ = engine

    def send(mode):
        assert mode == "start"
        if signal is not None:
            bot.signal.emit(signal)
        return result

    bot.send.side_effect = send
    assert bridge.execute("id", "", False) == expected


@pytest.mark.parametrize(
    "result,expected", [(True, "done"), (None, "failed"), (False, "failed")]
)
def test_single(engine, result, expected):
    bot, _, _ = engine
    bot.send.return_value = result
    assert bridge.execute("id", "mail", False) == expected
    bot.send.assert_called_once_with("solve", "mail")


def test_device_failure(engine):
    bot, _, _ = engine
    bot.init_all_data.return_value = False
    assert bridge.execute("id", "mail", False) == "device_failed"
    bot.send.assert_not_called()


@pytest.mark.parametrize(
    "outcome,expected",
    [
        ("done", "success"),
        ("checked", "skipped"),
        ("busy", "error"),
        ("timeout", "error"),
        ("cancel", "cancelled"),
        ("missing", "error"),
        ("nonzero", "error"),
        ("wrong_mode", "error"),
    ],
)
def test_host_lifecycle(monkeypatch, pair, outcome, expected):
    config, user = pair
    config.runtime.check_only = outcome == "checked"

    async def process(exe, *args, **opts):
        assert (
            opts["kill_tree_on_cancel"]
            and opts["cwd"] == config.runtime.executable.parent
        )
        assert opts["timeout"] == 5400
        opts["on_output"]("stdout", "MAS_BAAS:imports\nMAS_BAAS:profile\n")
        opts["on_output"]("stderr", "sensitive output")
        if outcome == "timeout":
            raise TimeoutError()
        if outcome == "cancel":
            raise asyncio.CancelledError()
        marker = {"missing": "running", "nonzero": "done", "wrong_mode": "checked"}.get(
            outcome, outcome
        )
        opts["on_output"]("stdout", "MAS_BAAS:" + marker + "\n")
        return NS(returncode=int(outcome == "nonzero"))

    monkeypatch.setattr(worker.ProcessRunner, "run_process", process)
    history = AsyncMock()
    monkeypatch.setattr(worker, "History", NS(record=history))
    notice = AsyncMock()
    monkeypatch.setattr(worker.Notify, "push_statistics_report", notice)
    node = worker.TaskUserItem(info={"user_id": "account", "name": "demo"})
    root = NS(info=NS(status="running"), mode=TaskMode.AUTO_PROXY)
    script = NS(
        task_info=root,
        info=NS(params={}, name="BAAS"),
        current=NS(log=""),
        user_list=[node],
        set_current_index=AsyncMock(),
        commit=AsyncMock(),
    )
    instance = BAASExpander(script, config).build_worker(node, user)
    if outcome == "cancel":
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(instance.run())
    else:
        asyncio.run(instance.run())
    assert instance.error is None
    history.assert_awaited_once()
    record = history.await_args.args[0]
    assert record.status == expected
    notice.assert_awaited_once()
    assert "sensitive" not in notice.await_args.kwargs["payload"].text
    assert "sensitive" not in record.logs
    assert bool(user.info.proxy_status) == (expected == "success")
    assert (
        node.info.status
        == {
            "success": "完成",
            "skipped": "跳过",
            "cancelled": "已取消",
            "error": "异常",
        }[expected]
    )
