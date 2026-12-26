"""Windows 桌面入口。程序只监听回环地址，数据与可卸载的程序文件分离。"""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import runpy
import sys
from threading import Thread
import tkinter as tk
from tkinter import messagebox

APP = "无觅智柜"
MUTEX = r"Local\WMCabinet.Desktop.4733B179"
PORT = 18765

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel.CreateMutexW.restype = wintypes.HANDLE
kernel.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel.CreateEventW.restype = wintypes.HANDLE
kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel.WaitForSingleObject.restype = wintypes.DWORD
kernel.SetEvent.argtypes = [wintypes.HANDLE]
kernel.CloseHandle.argtypes = [wintypes.HANDLE]


def start_window(root, event):
    from wm_cabinet import server
    from importlib.metadata import version

    data = Path(os.environ["LOCALAPPDATA"]) / "WMCabinet"
    data.mkdir(parents=True, exist_ok=True)
    os.chdir(data)
    # 使用安装包自己的初始化逻辑。它会跳过已有的器件档案。
    runpy.run_module("wm_cabinet.setup_demo", run_name="__main__")
    home = data / "workspace"
    store = server.Storage(home)
    for port in range(PORT, PORT + 16):
        try:
            http = server.ThreadingHTTPServer(("127.0.0.1", port), server.Handler)
            break
        except OSError as exc:
            if exc.winerror not in (10048, 10013):
                raise
    else:
        raise RuntimeError("本机端口 18765 至 18780 均不可用，请检查端口占用情况。")
    http.store = store
    base = f"http://127.0.0.1:{http.server_port}/"

    def launch(path=""):
        try:
            os.startfile(base + path)
        except OSError:
            root.deiconify()
            messagebox.showwarning(APP, "请将下方地址复制到浏览器打开。\n\n" + base + path, parent=root)

    def poll():
        if kernel.WaitForSingleObject(event, 0) == 0:
            launch()
        root.after(300, poll)

    def copy():
        root.clipboard_clear()
        root.clipboard_append(base)
        copy_btn.config(text="已复制")
        root.after(1800, lambda: copy_btn.config(text="复制地址"))

    def button(parent, label, command, primary=False):
        return tk.Button(parent, text=label, command=command, bg="#13679f" if primary else "#eaf1f6",
                         fg="white" if primary else "#24415b", relief="flat", cursor="hand2",
                         activebackground="#0e507c" if primary else "#d7e7f4",
                         activeforeground="white" if primary else "#12385b",
                         font=("Microsoft YaHei UI", 10), borderwidth=0, padx=11, pady=6)

    def label(parent, text, size=10, color="#536879", bold=False):
        return tk.Label(parent, text=text, fg=color, bg=parent["bg"],
                        font=("Microsoft YaHei UI", size, "bold" if bold else "normal"))

    root.title(APP + " · 运行管理")
    root.configure(bg="white")
    root.resizable(False, False)
    if hasattr(sys, "_MEIPASS"):
        root.iconbitmap(default=str(Path(sys._MEIPASS) / "cabinet.ico"))
    header = tk.Frame(root, bg="#293a48", padx=20, pady=14)
    header.pack(fill="x")
    label(header, APP, 16, "white", True).pack(side="left")
    label(header, " WM Cabinet", 11, "#bfd6e9").pack(side="left")
    label(header, "V" + version("wm-cabinet") + "  智能器件版", 10, "#c8e6fe").pack(side="right")
    main = tk.Frame(root, bg="white", padx=20, pady=18)
    main.pack(fill="both")
    row = tk.Frame(main, bg="white")
    row.pack(fill="x")
    label(row, "●  工作台运行中", 10, "#127562", True).pack(side="left")
    label(row, "    " + base, 10).pack(side="left")
    copy_btn = button(row, "复制地址", copy)
    copy_btn.pack(side="right", padx=(22, 0))
    label(main, "在浏览器中设计和保存工程。使用期间可将本窗口最小化。").pack(anchor="w", pady=(11, 14))
    buttons = tk.Frame(main, bg="white")
    buttons.pack(fill="x")
    for i, (title, path) in enumerate((("打开工作台", ""), ("电气实训", "?view=training"),
                                       ("高低压成套柜", "switchgear.html"),
                                       ("双轴接线示例", "?sample=dual&view=front"))):
        buttons.columnconfigure(i, weight=1, uniform="buttons")
        button(buttons, title, lambda path=path: launch(path), i == 0).grid(
            row=0, column=i, sticky="ew", padx=(0 if i == 0 else 7, 0))
    foot = tk.Frame(root, bg="#f3f6f9", padx=20, pady=12)
    foot.pack(fill="x")
    button(foot, "工程文件夹", lambda: os.startfile(home)).pack(side="left")
    button(foot, "退出程序", root.quit).pack(side="right")
    label(foot, "退出前请先保存工程。  ", 9).pack(side="right")
    root.protocol("WM_DELETE_WINDOW", root.quit)
    root.update_idletasks()
    x = max(0, (root.winfo_screenwidth() - root.winfo_reqwidth()) // 2)
    y = max(0, (root.winfo_screenheight() - root.winfo_reqheight()) // 2)
    root.geometry(f"+{x}+{y}")
    root.deiconify()
    thread = Thread(target=http.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
    thread.start()
    try:
        if "--no-browser" not in sys.argv:
            root.after(100, launch)
        root.after(300, poll)
        root.mainloop()
    finally:
        http.shutdown()
        http.server_close()


def main():
    # 第二次双击只让原窗口打开浏览器，不再创建服务或操作另一个端口。
    event = kernel.CreateEventW(None, False, False, MUTEX + ".Open")
    lock = kernel.CreateMutexW(None, False, MUTEX)
    existed = ctypes.get_last_error() == 183
    if not event or not lock:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if existed:
            kernel.SetEvent(event)
            return
        ctypes.windll.user32.SetProcessDPIAware()
        root = tk.Tk()
        root.withdraw()
        try:
            start_window(root, event)
        except Exception as exc:
            messagebox.showerror(APP, f"工作台未能启动。\n\n{exc}", parent=root)
        finally:
            root.destroy()
    finally:
        kernel.CloseHandle(lock)
        kernel.CloseHandle(event)


if __name__ == "__main__":
    main()
