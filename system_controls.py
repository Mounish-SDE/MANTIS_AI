import ctypes
import os
import platform
import socket
import subprocess
import time

import psutil
import pyautogui
import pygetwindow as gw


def _focus_browser_if_open() -> None:
    try:
        for w in gw.getAllWindows():
            t = (w.title or "").lower()
            if w.visible and not w.isMinimized and any(
                b in t for b in ("youtube", "google chrome", "microsoft edge", "brave", "firefox")
            ):
                w.activate()
                time.sleep(0.1)
                break
    except Exception:
        pass


def media_action(action: str) -> str:
    act = (action or "").strip().lower()
    _focus_browser_if_open()
    if act == "skip_forward":
        pyautogui.press("l")
        return "Skipped forward 10 seconds."
    if act == "skip_backward":
        pyautogui.press("j")
        return "Went backward 10 seconds."
    if act == "fullscreen":
        pyautogui.press("f")
        return "Entered fullscreen."
    if act == "exit_fullscreen":
        pyautogui.press("escape")
        return "Exited fullscreen."
    return f"Unsupported media action: {action}"


def power_and_window_action(action: str) -> str:
    act = (action or "").strip().lower()
    if act == "start_menu":
        pyautogui.press("win")
        return "Opened Start menu."
    if act == "task_manager":
        subprocess.Popen(["taskmgr.exe"])
        return "Opened Task Manager."
    if act == "minimize_all":
        pyautogui.hotkey("win", "m")
        return "Minimized all windows."
    if act == "show_desktop":
        pyautogui.hotkey("win", "d")
        return "Showing desktop."
    if act == "settings":
        os.startfile("ms-settings:")
        return "Opened Windows Settings."
    if act == "display_settings":
        os.startfile("ms-settings:display")
        return "Opened Display Settings."
    if act == "sound_settings":
        os.startfile("ms-settings:sound")
        return "Opened Sound Settings."
    if act == "network_settings":
        os.startfile("ms-settings:network")
        return "Opened Network Settings."
    if act == "bluetooth_settings":
        os.startfile("ms-settings:bluetooth")
        return "Opened Bluetooth Settings."
    if act == "restart":
        subprocess.Popen(["shutdown", "/r", "/t", "0"])
        return "Restarting your laptop."
    if act == "shutdown":
        subprocess.Popen(["shutdown", "/s", "/t", "0"])
        return "Shutting down your laptop."
    if act == "sleep":
        pyautogui.hotkey("win", "x")
        time.sleep(0.4)
        pyautogui.press("u")
        time.sleep(0.25)
        pyautogui.press("s")
        return "Putting your laptop to sleep."
    return f"Unsupported action: {action}"


def _get_cpu_name() -> str:
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"],
            text=True,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).strip()
        if out:
            return out.splitlines()[0].strip()
    except Exception:
        pass
    return platform.processor() or "Unknown CPU"


def get_system_info(topic: str = "summary") -> str:
    t = (topic or "summary").lower()
    vm = psutil.virtual_memory()
    total_ram = vm.total / (1024 ** 3)
    used_ram = vm.used / (1024 ** 3)
    disk = psutil.disk_usage("C:\\")
    free_gb = disk.free / (1024 ** 3)
    total_gb = disk.total / (1024 ** 3)
    bat = psutil.sensors_battery()

    if t == "cpu_name":
        return f"Your CPU is {_get_cpu_name()} ({psutil.cpu_count(logical=False)} cores, {psutil.cpu_count()} threads)."
    if t == "cpu_usage":
        return f"Current processor usage is {psutil.cpu_percent(interval=0.25):.1f}%."
    if t == "ram_total":
        return f"Your laptop has {total_ram:.1f} GB of RAM."
    if t == "ram_used":
        return f"RAM usage is {used_ram:.1f} GB out of {total_ram:.1f} GB ({vm.percent:.0f}%)."
    if t == "storage":
        return f"Available storage on C: is {free_gb:.1f} GB free out of {total_gb:.1f} GB."
    if t == "battery":
        if not bat:
            return "No battery detected."
        state = "charging" if bat.power_plugged else "on battery"
        return f"Battery is at {bat.percent:.0f}% ({state})."
    if t == "charging":
        if not bat:
            return "No battery detected."
        return f"Yes, your laptop is charging ({bat.percent:.0f}%)." if bat.power_plugged else f"No, your laptop is not charging ({bat.percent:.0f}%)."
    if t == "windows":
        return f"You are running {platform.system()} {platform.release()} (Build {platform.version()})."
    if t == "hostname":
        return f"Your computer name is {socket.gethostname()}."
    if t == "uptime":
        secs = int(time.time() - psutil.boot_time())
        hrs, rem = divmod(secs, 3600)
        mins, _ = divmod(rem, 60)
        return f"Your laptop has been running for {hrs} hours and {mins} minutes."
    if t == "internet":
        try:
            socket.create_connection(("8.8.8.8", 53), timeout=1.5).close()
            return "You are connected to the internet."
        except Exception:
            return "You appear to be offline."
    if t == "network_speed":
        n1 = psutil.net_io_counters()
        time.sleep(0.5)
        n2 = psutil.net_io_counters()
        down_kbps = ((n2.bytes_recv - n1.bytes_recv) * 2) / 1024.0
        up_kbps = ((n2.bytes_sent - n1.bytes_sent) * 2) / 1024.0
        return f"Current network activity: {down_kbps:.1f} KB/s download, {up_kbps:.1f} KB/s upload."
    if t == "running_apps":
        titles = [w.title.strip() for w in gw.getAllWindows() if w.visible and (w.title or "").strip()]
        unique = list(dict.fromkeys(titles))[:10]
        return "Running applications:\n" + "\n".join(f"• {x}" for x in unique) if unique else "No visible applications found."
    if t == "top_resources":
        procs = []
        for p in psutil.process_iter(["name", "memory_info"]):
            try:
                mb = (p.info["memory_info"].rss or 0) / (1024 ** 2)
                procs.append((mb, p.info["name"]))
            except Exception:
                pass
        procs.sort(reverse=True)
        top = procs[:5]
        return "Top memory-consuming apps:\n" + "\n".join(f"• {name} — {mb:.0f} MB" for mb, name in top)

    bat_txt = f"{bat.percent:.0f}% ({'charging' if bat.power_plugged else 'battery'})" if bat else "N/A"
    return (
        f"System Info ({socket.gethostname()}):\n"
        f"• OS: {platform.system()} {platform.release()}\n"
        f"• CPU: {_get_cpu_name()} ({psutil.cpu_percent(interval=0.2):.0f}% used)\n"
        f"• RAM: {used_ram:.1f} / {total_ram:.1f} GB ({vm.percent:.0f}%)\n"
        f"• Storage (C:): {free_gb:.1f} / {total_gb:.1f} GB free\n"
        f"• Battery: {bat_txt}"
    )