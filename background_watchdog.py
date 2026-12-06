import os
import threading
import time
from typing import Callable

_STOP_EVENT = threading.Event()
_PAUSED = False
_STARTED = False
_LAST_ALERTS: dict[str, float] = {}


def _should_alert(key: str, cooldown_sec: float = 1800.0) -> bool:
    now = time.time()
    if now - _LAST_ALERTS.get(key, 0.0) >= cooldown_sec:
        _LAST_ALERTS[key] = now
        return True
    return False


def run_single_watchdog_check() -> list[str]:
    import psutil

    alerts: list[str] = []
    try:
        disk = psutil.disk_usage("C:\\" if os.name == "nt" else "/")
        free_gb = disk.free / (1024 ** 3)
        if free_gb < 3.0 and _should_alert("disk", 1800.0):
            alerts.append(f"Storage alert: only {free_gb:.1f} GB free on C drive.")
    except Exception:
        pass

    try:
        ram = psutil.virtual_memory()
        if ram.percent > 92.0 and _should_alert("ram", 900.0):
            alerts.append(f"Memory alert: RAM usage is at {ram.percent:.0f}%.")
    except Exception:
        pass

    try:
        bat = psutil.sensors_battery()
        if bat and (not bat.power_plugged) and bat.percent <= 20 and _should_alert("battery", 900.0):
            alerts.append(f"Battery alert: {bat.percent:.0f}% remaining and unplugged.")
    except Exception:
        pass

    return alerts


def start_watchdog(alert_callback: Callable[[str], None], interval_seconds: int = 300) -> None:
    global _STARTED
    if _STARTED:
        return
    _STARTED = True
    _STOP_EVENT.clear()

    def _loop():
        time.sleep(20)
        while not _STOP_EVENT.is_set():
            if not _PAUSED:
                for msg in run_single_watchdog_check():
                    try:
                        alert_callback(msg)
                    except Exception:
                        pass
            _STOP_EVENT.wait(interval_seconds)

    t = threading.Thread(target=_loop, daemon=True)
    t.start()


def handle_watchdog_command(command: str) -> str | None:
    global _PAUSED
    low = (command or "").lower().strip(" .!?")
    if low in {"pause watchdog", "stop watchdog", "disable watchdog"}:
        _PAUSED = True
        return "Proactive background watchdog paused."
    if low in {"resume watchdog", "start watchdog", "enable watchdog"}:
        _PAUSED = False
        return "Proactive background watchdog active."
    if low in {"watchdog status", "check watchdog"}:
        alerts = run_single_watchdog_check()
        state = "paused" if _PAUSED else "active"
        return f"Watchdog is {state}. Current alerts: {', '.join(alerts) if alerts else 'None'}."
    return None