import tkinter as tk
from multiprocessing import freeze_support

# 导入模块化组件
from utils.app_config import AppConfig
from ui.main_window import MainWindow
from ui.log_manager import LogManager
from ui.button_controller import ButtonController
from controllers.window_controller import WindowController
from controllers.visualization_controller import VisualizationController
from controllers.recognition_controller_new import RecognitionController
from services.game_state_service import GameStateService
from services.recognition_service import RecognitionService

class ModularDashboardApp:
    """模块化的仪表板应用 - 作为各模块的协调器"""

    def __init__(self):
        """初始化应用"""
        # 创建主窗口
        self.main_window = MainWindow()
        self.root = self.main_window.get_root()

        # 创建配置
        self.config = AppConfig()

        # 初始化各个模块
        self._initialize_modules()

        # 设置模块间的连接
        self._setup_module_connections()

        # 设置窗口关闭回调
        self.main_window.set_closing_callback(self.on_closing)

    def _initialize_modules(self):
        """初始化所有模块"""
        # 创建日志管理器（需要先创建，因为其他模块需要使用）
        self.log_manager = LogManager(self.root)

        # 创建核心服务
        self.window_controller = WindowController(self.config, self.log_manager)
        self.recognition_service = RecognitionService(self.config, self.log_manager)
        self.game_state_service = GameStateService(self.log_manager)

        # 创建控制器
        self.visualization_controller = VisualizationController(
            self.window_controller,
            self.recognition_service,
            self.log_manager
        )
        self.button_controller = ButtonController(self.root, self.log_manager)
        self.recognition_controller = RecognitionController(
            self.window_controller,
            self.recognition_service,
            self.game_state_service,
            self.log_manager
        )

    def _setup_module_connections(self):
        """设置模块间的连接和回调"""
        # 设置按钮回调
        self.button_controller.set_callback('detect_window', self.on_detect_window)
        self.button_controller.set_callback('start_recognition', self.on_start_recognition)
        self.button_controller.set_callback('start_continuous', self.on_start_continuous)
        self.button_controller.set_callback('stop_continuous', self.on_stop_continuous)
        self.button_controller.set_callback('visualize_regions', self.on_visualize_regions)
        self.button_controller.set_callback('visualize_plus_region', self.on_visualize_plus_region)
        self.button_controller.set_callback('visualize_nodes', self.on_visualize_nodes)
        self.button_controller.set_callback('visualize_detection_zones', self.on_visualize_detection_zones)
        self.button_controller.set_callback('visualize_theoretical_grid', self.on_visualize_theoretical_grid)
        self.button_controller.set_callback('full_board_recognition', self.on_full_board_recognition)
        self.button_controller.set_callback('exit_app', self.on_closing)

        # 设置UI布局
        self._setup_ui_layout()

    def _setup_ui_layout(self):
        """设置UI布局"""
        # 获取日志框架和控制框架
        log_frame = self.log_manager.get_frame()
        control_frame = self.button_controller.get_frame()

        # 确保框架正确打包
        if log_frame:
            log_frame.pack(fill="both", expand=True, before=self.root.winfo_children()[0] if self.root.winfo_children() else None)
        if control_frame:
            control_frame.pack(fill="x", after=log_frame if log_frame else None)

        # 初始化分析器
        self.recognition_service.initialize_analyzer()

    # === 按钮事件处理器 ===
    def on_detect_window(self):
        """检测游戏窗口"""
        self.window_controller.detect_game_window()

    def on_start_recognition(self):
        """开始识别"""
        self.recognition_controller.start_single_recognition()

    def on_start_continuous(self):
        """开始连续识别"""
        self.recognition_controller.start_continuous_recognition(self.button_controller)

    def on_stop_continuous(self):
        """停止连续识别"""
        self.recognition_controller.stop_continuous_recognition(self.button_controller)

    def on_visualize_regions(self):
        """可视化区域"""
        self.visualization_controller.visualize_regions()

    def on_visualize_plus_region(self):
        """可视化+形区域"""
        self.visualization_controller.visualize_plus_region()

    def on_visualize_nodes(self):
        """可视化节点"""
        self.visualization_controller.visualize_all_nodes()

    def on_visualize_detection_zones(self):
        """可视化检测区域"""
        self.visualization_controller.visualize_detection_zones()

    def on_visualize_theoretical_grid(self):
        """可视化理论网格"""
        self.visualization_controller.visualize_theoretical_grid()

    def on_full_board_recognition(self):
        """全图识别"""
        self.visualization_controller.full_board_recognition()

    def on_closing(self):
        """应用关闭处理"""
        # 停止连续识别
        if hasattr(self, 'recognition_controller'):
            self.recognition_controller.stop_continuous_recognition(self.button_controller)

        # 恢复窗口状态
        if hasattr(self, 'window_controller'):
            self.window_controller.restore_window_state()

        # 销毁分析器
        if hasattr(self, 'recognition_service') and self.recognition_service.game_analyzer:
            del self.recognition_service.game_analyzer

        # 销毁窗口
        self.root.destroy()

    def run(self):
        """运行应用"""
        self.main_window.run()

def main():
    """主函数"""
    freeze_support()
    app = ModularDashboardApp()
    app.run()

if __name__ == "__main__":
    main()