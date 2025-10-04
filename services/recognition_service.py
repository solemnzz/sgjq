from typing import Dict, Any, Optional, Tuple
import json
import numpy as np
from game_analyzer import GameAnalyzer
from utils.app_config import AppConfig

class RecognitionService:
    """识别服务 - 负责图像识别和分析"""

    def __init__(self, config: AppConfig, log_manager):
        """初始化识别服务"""
        self.config = config
        self.log_manager = log_manager
        self.game_analyzer: Optional[GameAnalyzer] = None
        self.locked_regions: Optional[Dict[str, Tuple]] = None
        self.board_roi: Optional[Tuple[int, int, int, int]] = None

    def initialize_analyzer(self) -> bool:
        """初始化分析器"""
        try:
            self.game_analyzer = GameAnalyzer(self.config.templates_dir)
            self.log_manager.log_success("--- 战情室启动成功 ---")

            # 尝试加载已保存的区域数据
            if self.config.regions_file_exists:
                try:
                    with open(self.config.regions_file, 'r') as f:
                        self.locked_regions = json.load(f)
                    self.log_manager.log_info("已成功从文件加载锁定的分区数据。")
                    self._calculate_board_roi()
                    return True
                except Exception as e:
                    self.log_manager.log_error(f"加载分区文件失败: {e}")
                    return False
            else:
                self.log_manager.log_info("未找到分区数据文件。请点击\"开始识别\"以在首次识别时自动生成。")
                self.config.ensure_data_dir()
                return True

        except Exception as e:
            self.log_manager.log_error(f"分析器初始化失败: {e}")
            import traceback
            self.log_manager.log_error(f"详细错误: {traceback.format_exc()}")
            return False

    def analyze_screenshot(self, screenshot: np.ndarray, threshold: float = None) -> Dict[str, Any]:
        """分析截图并返回报告"""
        if not self.game_analyzer:
            raise ValueError("分析器未初始化")

        if threshold is None:
            threshold = self.config.recognition_threshold

        # 如果有ROI，先裁剪图像
        if self.board_roi:
            x1, y1, x2, y2 = self.board_roi
            board_image = screenshot[y1:y2, x1:x2]
        else:
            board_image = screenshot

        # 自动检测区域（如果尚未锁定）
        if not self.locked_regions:
            self._auto_detect_regions(board_image)

        # 执行分析
        return self.game_analyzer.analyze_screenshot(board_image, match_threshold=threshold)

    def _auto_detect_regions(self, image: np.ndarray) -> bool:
        """自动检测区域"""
        self.log_manager.log_info("正在尝试自动锁定初始分区...")
        try:
            regions = self.game_analyzer.get_player_regions(image)
            if not regions or len(regions) < 5:
                self.log_manager.log_error("未能计算出完整的5个区域...")
                return False
            else:
                self.locked_regions = regions
                serializable_regions = {k: tuple(map(int, v)) for k, v in regions.items()}
                with open(self.config.regions_file, 'w') as f:
                    json.dump(serializable_regions, f, indent=4)
                self.log_manager.log_success("初始分区已自动锁定并保存！")
                self._calculate_board_roi()
                return True
        except Exception as e:
            self.log_manager.log_error(f"自动锁定分区时出错: {e}")
            return False

    def _calculate_board_roi(self):
        """计算棋盘ROI"""
        if not self.locked_regions:
            self.board_roi = None
            return

        regions = self.locked_regions.values()
        min_x = min(r[0] for r in regions)
        min_y = min(r[1] for r in regions)
        max_x = max(r[2] for r in regions)
        max_y = max(r[3] for r in regions)
        self.board_roi = (int(min_x), int(min_y), int(max_x), int(max_y))
        self.log_manager.log_info(f"棋盘ROI计算完成: {self.board_roi}")

    def get_all_detections(self, image: np.ndarray, threshold: float = None) -> list:
        """获取所有检测结果"""
        if not self.game_analyzer:
            return []

        if threshold is None:
            threshold = self.config.recognition_threshold

        return self.game_analyzer.get_all_detections(image, threshold)

    def visualize_regions_on_image(self, image: np.ndarray, regions: Dict[str, Tuple] = None) -> np.ndarray:
        """在图像上可视化区域"""
        if not self.game_analyzer:
            return image

        if regions is None:
            regions = self.locked_regions

        if not regions:
            return image

        return self.game_analyzer.visualize_regions_on_image(image.copy(), regions)

    def is_ready(self) -> bool:
        """检查识别服务是否准备就绪"""
        return self.game_analyzer is not None

    def has_regions(self) -> bool:
        """检查是否有区域数据"""
        return self.locked_regions is not None

    def get_regions(self) -> Optional[Dict[str, Tuple]]:
        """获取区域数据"""
        return self.locked_regions

    def get_board_roi(self) -> Optional[Tuple[int, int, int, int]]:
        """获取棋盘ROI"""
        return self.board_roi

    def force_reload_regions(self):
        """强制重新加载区域数据"""
        if self.config.regions_file_exists:
            try:
                with open(self.config.regions_file, 'r') as f:
                    self.locked_regions = json.load(f)
                self._calculate_board_roi()
                self.log_manager.log_info("区域数据重新加载成功。")
            except Exception as e:
                self.log_manager.log_error(f"重新加载区域数据失败: {e}")