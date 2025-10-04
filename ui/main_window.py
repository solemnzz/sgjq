import tkinter as tk
from tkinter import ttk
from utils.constants import APP_TITLE, WINDOW_SIZE

class MainWindow:
    """主窗口管理器 - 负责窗口基本设置和布局"""

    def __init__(self):
        """初始化主窗口"""
        self.root = tk.Tk()
        self._setup_window()

    def _setup_window(self):
        """设置窗口基本属性"""
        self.root.title(APP_TITLE)
        self.root.geometry(WINDOW_SIZE)
        self.root.resizable(False, False)

    def get_root(self) -> tk.Tk:
        """获取根窗口对象"""
        return self.root

    def set_closing_callback(self, callback):
        """设置窗口关闭回调"""
        self.root.protocol("WM_DELETE_WINDOW", callback)

    def run(self):
        """运行主循环"""
        self.root.mainloop()

    def after(self, ms, func, *args):
        """设置延时执行"""
        return self.root.after(ms, func, *args)