"""由 BAAS 自带的 Python 3.9 独立执行。只调用上游示例及原生调度接口。"""

import hashlib
import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


def report(code):
    print("\nMAS_BAAS:" + code, flush=True)


@contextmanager
def installation_lock(root):
    """同一安装目录内的账号共用设备与 OCR，跨 MAS 托管串行占用。"""
    import msvcrt

    name = hashlib.sha256(os.fsencode(os.path.normcase(str(root)))).hexdigest()
    with (Path(tempfile.gettempdir()) / ("mas-baas-" + name + ".lock")).open(
        "a+b"
    ) as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
            return
        yield True  # 关闭文件时 Windows 自动释放锁。


def desktop_busy(root):
    import psutil

    for proc in psutil.process_iter(["name"]):
        name = (proc.info["name"] or "").lower()
        if name not in ("baas-tauri.exe", "python.exe", "pythonw.exe"):
            continue
        try:
            if name == "baas-tauri.exe":
                if Path(proc.exe()).resolve() == root / name:
                    return True
            else:
                for arg in proc.cmdline()[1:3]:
                    if Path(arg).name.lower() == "main.service.py":
                        if (
                            Path(proc.cwd()) / arg
                        ).resolve() == root / "main.service.py":
                            return True
        except psutil.NoSuchProcess:
            continue
        except psutil.AccessDenied:
            if name == "baas-tauri.exe":
                return True
    return False


class ExitSignal:
    code = None

    def emit(self, code):
        self.code = code


def execute(profile, task, check):
    report("imports")
    from core.Baas_thread import Baas_thread, func_dict
    from core.config.config_set import ConfigSet
    from core.scheduler import Scheduler
    from main import Main

    report("profile")
    config = ConfigSet(config_dir=profile)
    # 交给上游解析，配置损坏时禁止当作空日程执行。
    Scheduler(None, config.config_dir).heartbeat()
    if task and task not in func_dict:
        return "unknown_task"
    if not task and config.config.then != "退出 Baas":
        return "exit_action"
    if check:
        return "checked"

    report("ocr")
    main = Main(ocr_needed=["en-us", "zh-cn"], jsonify=True, lazy_data=True)
    if main.init_all_data(need_ocr_update_check=False) is False or main.ocr is None:
        return "ocr_failed"
    signal = ExitSignal()
    baas = Baas_thread(config, None, None, None, signal, jsonify=True)
    baas.set_ocr(main.ocr)
    report("device")
    try:
        if baas.init_all_data() is not True:
            return "device_failed"
        report("running")
        if task:
            return (
                "done"
                if baas.send("solve", task) is True and baas.flag_run
                else "failed"
            )
        # 调度器可因人工接管返回 True，必须同时收到上游正常退出信号。
        if config.config.then != "退出 Baas":
            return "exit_action"
        ok = baas.send("start")
        return "done" if ok is True and signal.code == 0 else "incomplete"
    finally:
        provider = getattr(
            getattr(baas, "screenshot", None), "screenshot_instance", None
        )
        if callable(getattr(provider, "close", None)):
            provider.close()


def run():
    root = Path.cwd().resolve()
    sys.path.insert(0, str(root))
    profile, task, mode = sys.argv[1:]
    if mode == "check":
        return execute(profile, task, True)
    if mode != "run":
        return "invalid"
    with installation_lock(root) as acquired:
        if not acquired or desktop_busy(root):
            return "busy"
        return execute(profile, task, False)


if __name__ == "__main__":
    result = run()
    report(result)
    sys.exit(0 if result in ("checked", "done") else 1)
