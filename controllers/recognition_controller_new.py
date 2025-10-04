import tkinter as tk
from tkinter import ttk
from threading import Thread
import time
from typing import Callable, Optional
from utils.constants import BUTTON_CONFIG, BUTTON_WIDTH, BUTTON_PADDING

class RecognitionController:
    """识别控制器 - 管理识别逻辑和连续识别"""

    def __init__(self, window_controller, recognition_service, game_state_service, log_manager):
        """初始化识别控制器"""
        self.window_controller = window_controller
        self.recognition_service = recognition_service
        self.game_state_service = game_state_service
        self.log_manager = log_manager
        self.is_recognizing = False
        self.recognition_thread: Optional[Thread] = None

    def start_single_recognition(self, threshold: float = None):
        """开始单次识别"""
        if not self.window_controller.is_window_ready():
            self.log_manager.log_error("请先成功检测游戏窗口。")
            return

        screenshot = self.window_controller.get_screenshot()
        if screenshot is None:
            self.log_manager.log_error("获取截图失败。")
            return

        try:
            recognition_id = time.strftime("%Y%m%d%H%M-%S")
            report = self.recognition_service.analyze_screenshot(screenshot, threshold)
            self.log_manager.log_to_dashboard(report, recognition_id=recognition_id)

            # 更新游戏状态
            self.game_state_service.update_state(report)

        except Exception as e:
            self.log_manager.log_error(f"分析时出错: {e}")

    def start_continuous_recognition(self, button_controller):
        """开始连续识别"""
        if self.is_recognizing:
            return

        if not self.window_controller.is_window_ready():
            self.log_manager.log_error("请先成功检测游戏窗口。")
            return

        self.is_recognizing = True
        button_controller.enable_continuous_mode()
        self.recognition_thread = Thread(
            target=self._continuous_recognition_worker,
            daemon=True
        )
        self.recognition_thread.start()
        self.log_manager.log_header("==================== 连续识别已启动 ====================")

    def stop_continuous_recognition(self, button_controller):
        """停止连续识别"""
        if not self.is_recognizing:
            return

        self.is_recognizing = False
        button_controller.disable_continuous_mode()
        self.log_manager.log_header("==================== 连续识别已停止 ====================")

    def _continuous_recognition_worker(self):
        """连续识别工作线程"""
        while self.is_recognizing:
            screenshot = self.window_controller.get_screenshot()
            if screenshot is None:
                time.sleep(0.5)
                continue

            try:
                recognition_id = time.strftime("%Y%m%d%H%M-%S")
                report = self.recognition_service.analyze_screenshot(screenshot)

                # 使用线程安全的方式更新UI
                import tkinter as tk
                if hasattr(self.log_manager, 'info_text'):
                    self.log_manager.info_text.after(0, self.log_manager.log_to_dashboard, report, recognition_id)

                # 更新游戏状态
                self.game_state_service.update_state(report)

                time.sleep(1.0)  # 每秒识别一次

            except Exception as e:
                import tkinter as tk
                if hasattr(self.log_manager, 'info_text'):
                    self.log_manager.info_text.after(0, self.log_manager.log_error, f"(后台) 分析时出错: {e}")
                time.sleep(1.0)