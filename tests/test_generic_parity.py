import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from auto_mas_core import PluginError, TaskMode

from baas_adapter import BAASConfig, BAASUserConfig, worker


def installation(root):
    for name in (
        "baas-tauri.exe",
        "main.py",
        "core/Baas_thread.py",
        ".venv/Scripts/python.exe",
        "config/static.json",
    ):
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.touch()
    return root / "baas-tauri.exe"


def test_generic_notification_schema():
    user = BAASUserConfig()
    assert "notify" in user._get_ui_hints()
    assert user.notify.enabled is False
    assert user.notify.if_send_statistic is False
    user.notify.enabled = True
    user.notify.if_send_statistic = True
    restored = BAASUserConfig.model_validate(user.model_dump())
    assert restored.notify.enabled and restored.notify.if_send_statistic


def test_installation_discovery_scope(tmp_path):
    from baas_adapter import discovery

    good = installation(tmp_path / "valid")
    bare = tmp_path / "bare" / "baas-tauri.exe"
    bare.parent.mkdir()
    bare.touch()
    assert discovery.collect_installations(
        [str(good), str(good), str(bare), "baas-tauri.exe"]
    ) == (good.resolve(),)


def test_find_installation_preserves_explicit_choice(monkeypatch, tmp_path):
    from baas_adapter import discovery

    found = installation(tmp_path / "candidate")
    explicit = installation(tmp_path / "explicit")
    cfg = BAASConfig(runtime={"executable": explicit})
    monkeypatch.setattr(discovery, "discover_installations", lambda: (found,))
    with pytest.raises(PluginError):
        asyncio.run(cfg._find_installation())
    assert cfg.runtime.executable == explicit


def test_result_notification_failure_nonfatal(monkeypatch):
    send = AsyncMock(side_effect=RuntimeError("notification transport failed"))
    monkeypatch.setattr(worker.Notify, "push_statistics_report", send)
    user = BAASUserConfig()
    task = NS(info=NS(status="running"), mode=TaskMode.AUTO_PROXY)
    asyncio.run(worker.send_account_result(user, task, "demo", "error", "safe reason"))
    send.assert_awaited_once()
    kw = send.await_args.kwargs
    assert kw["user_config"] is user and kw["task_info"] is task
    assert "safe reason" in kw["payload"].text


def test_task_report_counts_skip_not_failure(monkeypatch):
    send = AsyncMock()
    monkeypatch.setattr(worker.Notify, "push_proxy_result", send)
    users = [
        NS(name="success", status="完成", result="done"),
        NS(name="checked", status="跳过", result="check only"),
        NS(name="cancelled", status="已取消", result="cancelled"),
        NS(name="failure", status="异常", result="failed"),
    ]
    task = NS(info=NS(status="running"), mode=TaskMode.AUTO_PROXY)
    asyncio.run(worker.send_task_report(task, "BAAS", users, "begin"))
    send.assert_awaited_once()
    r = send.await_args.kwargs["report"]
    assert r.completed_count == 1 and r.uncompleted_count == 2
    assert "check only" in r.result


@pytest.mark.parametrize("mode", ["single", "same", "multiple", "none"])
def test_find_installation_only_fills_unique_empty_path(monkeypatch, tmp_path, mode):

    from baas_adapter import discovery

    path = installation(tmp_path / "first")
    other = installation(tmp_path / "second")
    candidates = {
        "single": (path,),
        "same": (path,),
        "multiple": (path, other),
        "none": (),
    }[mode]
    cfg = BAASConfig(runtime={"executable": path if mode == "same" else None})
    commit = AsyncMock()
    monkeypatch.setattr(BAASConfig, "commit", commit)
    monkeypatch.setattr(discovery, "discover_installations", lambda: candidates)
    if mode in ("multiple", "none"):
        with pytest.raises(PluginError):
            asyncio.run(cfg._find_installation())
        assert cfg.runtime.executable is None
    else:
        asyncio.run(cfg._find_installation())
        assert cfg.runtime.executable == path
    assert commit.await_count == (1 if mode == "single" else 0)
    assert (
        cfg._get_ui_hints()["runtime"][0]["action_ref"] == "runtime.find_installation"
    )


def test_native_notification_policy_respects_account_switches():
    user = BAASUserConfig()
    assert worker.Notify.user_statistic_targets(user) == []
    user.notify.enabled = True
    assert worker.Notify.user_statistic_targets(user) == []
    user.notify.if_send_statistic = True
    assert len(worker.Notify.user_statistic_targets(user)) == 1
    user.notify.enabled = False
    assert worker.Notify.user_statistic_targets(user) == []


def test_running_discovery_only_reads_exact_process_name(monkeypatch, tmp_path):
    import psutil

    from baas_adapter import discovery

    good = installation(tmp_path / "valid")

    def denied():
        raise psutil.AccessDenied(8)

    def never():
        pytest.fail("unrelated executable inspected")

    procs = [
        NS(info={"name": "BAAS-Tauri.exe"}, exe=lambda: str(good)),
        NS(info={"name": "baas-tauri.exe"}, exe=denied),
        NS(info={"name": "other.exe"}, exe=never),
    ]
    monkeypatch.setattr(psutil, "process_iter", lambda *args, **kwargs: procs)
    assert discovery._running_targets() == [str(good)]
    assert discovery.discover_installations() == (good.resolve(),)


def test_expander_finish_routes_one_aggregate_report(monkeypatch):
    from baas_adapter import BAASExpander

    send = AsyncMock(side_effect=RuntimeError("transport failed"))
    monkeypatch.setattr(worker.Notify, "push_proxy_result", send)
    task = NS(info=NS(status="running"), mode=TaskMode.AUTO_PROXY)
    user = NS(name="fixture", status="完成", result="done")
    script = NS(task_info=task, info=NS(name="BAAS", params={}), users={"1": user})
    expander = BAASExpander(script, BAASConfig())
    asyncio.run(expander.finish())
    send.assert_awaited_once()
    assert user.status == "完成"
