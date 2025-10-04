import win32gui
import win32con
import win32api
from capture.realtime_capture import WindowCapture
from typing import Optional, Tuple
from utils.app_config import AppConfig

class WindowController:
    """窗口管理器 - 负责游戏窗口检测和管理"""

    def __init__(self, config: AppConfig, log_manager):
        """初始化窗口管理器"""
        self.config = config
        self.log_manager = log_manager
        self.hwnd = 0
        self.window_capture: Optional[WindowCapture] = None

    def detect_game_window(self) -> bool:
        """检测游戏窗口"""
        self.log_manager.log_header("--- 开始检测游戏窗口 ---")

        try:
            # 创建窗口捕获对象
            self.window_capture = WindowCapture(
                process_name=self.config.process_name,
                title_substring=self.config.title_substring
            )
            self.hwnd = self.window_capture.hwnd

            if self.hwnd:
                # 恢复窗口并设置前台
                win32gui.ShowWindow(self.hwnd, win32con.SW_RESTORE)
                self._force_set_topmost()
                win32gui.SetForegroundWindow(self.hwnd)

                # 获取窗口信息
                title = win32gui.GetWindowText(self.hwnd)
                class_name = win32gui.GetClassName(self.hwnd)
                rect = win32gui.GetWindowRect(self.hwnd)

                # 记录成功信息
                self.log_manager.log_success("成功检测到游戏窗口！")
                self.log_manager.log_info(f"  - 句柄 (HWND): {self.hwnd}")
                self.log_manager.log_info(f"  - 标题: {title}")
                self.log_manager.log_info(f"  - 类名: {class_name}")
                self.log_manager.log_info(f"  - 尺寸: {rect[2]-rect[0]}x{rect[3]-rect[1]} @ ({rect[0]},{rect[1]})")

                return True
            else:
                self.log_manager.log_error("错误: 未找到匹配的游戏窗口。")
                return False

        except Exception as e:
            self.log_manager.log_error(f"检测窗口时发生未知错误: {e}")
            return False

    def get_screenshot(self):
        """获取游戏窗口截图"""
        if not self.window_capture:
            return None
        return self.window_capture.get_screenshot()

    def _force_set_topmost(self):
        """强制设置窗口置顶"""
        if self.hwnd and win32gui.IsWindow(self.hwnd):
            try:
                win32gui.SetWindowPos(
                    self.hwnd, win32con.HWND_TOPMOST,
                    0, 0, 0, 0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
                )
            except Exception:
                pass

    def restore_window_state(self):
        """恢复窗口状态"""
        if self.hwnd and win32gui.IsWindow(self.hwnd):
            try:
                win32gui.ShowWindow(self.hwnd, win32con.SW_MINIMIZE)
                win32gui.SetWindowPos(
                    self.hwnd, win32con.HWND_NOTOPMOST,
                    0, 0, 0, 0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
                )
            except Exception:
                pass

    def is_window_ready(self) -> bool:
        """检查窗口是否准备就绪"""
        return (self.window_capture is not None and
                self.hwnd != 0 and
                win32gui.IsWindow(self.hwnd))

    @property
    def window_info(self) -> dict:
        """获取窗口信息"""
        if not self.hwnd:
            return {}

        try:
            rect = win32gui.GetWindowRect(self.hwnd)
            title = win32gui.GetWindowText(self.hwnd)
            class_name = win32gui.GetClassName(self.hwnd)

            return {
                'hwnd': self.hwnd,
                'title': title,
                'class_name': class_name,
                'rect': rect,
                'width': rect[2] - rect[0],
                'height': rect[3] - rect[1]
            }
        except Exception:
            return {}