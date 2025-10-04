import tkinter as tk
from tkinter import ttk
from threading import Thread
import time
from typing import Callable, Optional
from utils.constants import BUTTON_CONFIG, BUTTON_WIDTH, BUTTON_PADDING

class ButtonController:
    """按钮控制器 - 管理所有按钮事件处理"""

    def __init__(self, parent_widget: tk.Widget, log_manager):
        """初始化按钮控制器"""
        self.parent_widget = parent_widget
        self.log_manager = log_manager
        self.control_frame: Optional[ttk.Frame] = None
        self.button3: Optional[ttk.Button] = None
        self.button4: Optional[ttk.Button] = None

        # 回调函数 - 将在外部设置
        self.callbacks = {
            'detect_window': None,
            'start_recognition': None,
            'start_continuous': None,
            'stop_continuous': None,
            'visualize_regions': None,
            'visualize_plus_region': None,
            'visualize_nodes': None,
            'visualize_detection_zones': None,
            'visualize_theoretical_grid': None,
            'full_board_recognition': None,
            'exit_app': None
        }

    def setup_control_buttons(self):
        """设置控制按钮"""
        # 创建控制框架
        self.control_frame = ttk.Frame(self.parent_widget, height=150)
        self.control_frame.pack(fill="x")
        self.control_frame.pack_propagate(False)

        # 创建三行按钮框架
        button_frame_1 = ttk.Frame(self.control_frame)
        button_frame_1.pack(fill='x', expand=True, padx=20, pady=5)
        button_frame_2 = ttk.Frame(self.control_frame)
        button_frame_2.pack(fill='x', expand=True, padx=20, pady=5)
        button_frame_3 = ttk.Frame(self.control_frame)
        button_frame_3.pack(fill='x', expand=True, padx=20, pady=5)

        # 创建按钮
        self._create_button_row(button_frame_1, BUTTON_CONFIG["row1"], [
            self.callbacks['detect_window'],
            self.callbacks['start_recognition'],
            self.callbacks['start_continuous'],
            self.callbacks['stop_continuous']
        ])

        self._create_button_row(button_frame_2, BUTTON_CONFIG["row2"], [
            self.callbacks['visualize_regions'],
            self.callbacks['visualize_plus_region'],
            self.callbacks['visualize_nodes'],
            None  # 功能按钮暂未实现
        ])

        self._create_button_row(button_frame_3, BUTTON_CONFIG["row3"], [
            self.callbacks['visualize_detection_zones'],
            self.callbacks['visualize_theoretical_grid'],
            self.callbacks['full_board_recognition'],
            self.callbacks['exit_app']
        ])

        # 禁用连续识别的停止按钮
        if self.button4:
            self.button4.config(state='disabled')

    def _create_button_row(self, parent_frame: ttk.Frame, button_texts: list, commands: list):
        """创建一行按钮"""
        for i, text in enumerate(button_texts):
            button = ttk.Button(parent_frame, text=text, width=BUTTON_WIDTH)
            button.pack(side="left", fill="x", expand=True, padx=BUTTON_PADDING)

            # 设置命令
            if commands and i < len(commands) and commands[i]:
                button.config(command=commands[i])

            # 保存特定按钮的引用
            if text == "连续识别":
                self.button3 = button
            elif text == "停止识别":
                self.button4 = button

    def set_callback(self, action_name: str, callback: Callable):
        """设置回调函数"""
        if action_name in self.callbacks:
            self.callbacks[action_name] = callback

    def enable_continuous_mode(self):
        """启用连续识别模式"""
        if self.button3:
            self.button3.config(state='disabled')
        if self.button4:
            self.button4.config(state='normal')

    def disable_continuous_mode(self):
        """禁用连续识别模式"""
        if self.button3:
            self.button3.config(state='normal')
        if self.button4:
            self.button4.config(state='disabled')

    def get_frame(self) -> ttk.Frame:
        """获取控制框架"""
        return self.control_frame

    def set_button_state(self, button_text: str, state: str):
        """设置特定按钮的状态"""
        # 这里可以扩展为根据文本找到按钮并设置状态
        pass