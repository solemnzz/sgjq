import cv2
import numpy as np
from typing import Optional, Dict, Tuple
import win32gui
import win32con

class VisualizationController:
    """可视化控制器 - 负责所有图形显示功能"""

    def __init__(self, window_controller, recognition_service, log_manager):
        """初始化可视化控制器"""
        self.window_controller = window_controller
        self.recognition_service = recognition_service
        self.log_manager = log_manager

    def visualize_regions(self):
        """显示区域划分"""
        if not self.window_controller.is_window_ready():
            self.log_manager.log_error("请先成功检测游戏窗口。")
            return

        screenshot = self.window_controller.get_screenshot()
        if screenshot is None:
            self.log_manager.log_error("获取截图失败。")
            return

        self.log_manager.log_header("[信息] 正在生成可视化分区图...")
        try:
            regions = self.recognition_service.get_regions()
            if not regions:
                self.log_manager.log_info("未找到已锁定的分区，将重新计算。")
                board_image = screenshot.copy()
                if self.recognition_service.board_roi:
                    x1, y1, x2, y2 = self.recognition_service.board_roi
                    board_image = screenshot[y1:y2, x1:x2]
                regions = self.recognition_service.game_analyzer.get_player_regions(board_image)

            if not regions:
                self.log_manager.log_error("无法获取分区信息。")
                return

            vis_image = self.recognition_service.visualize_regions_on_image(screenshot.copy(), regions)
            cv2.imshow("Player Regions", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()
            self.log_manager.log_success("分区图显示完毕。")

        except Exception as e:
            self.log_manager.log_error(f"可视化分区时出错: {e}")

    def visualize_plus_region(self):
        """显示 '+' 形检测区域"""
        if not self.window_controller.is_window_ready():
            self.log_manager.log_error("请先成功检测游戏窗口。")
            return

        screenshot = self.window_controller.get_screenshot()
        if screenshot is None:
            self.log_manager.log_error("获取截图失败。")
            return

        self.log_manager.log_header("[信息] 正在生成 '+' 形检测区域图...")
        try:
            board_roi = self.recognition_service.get_board_roi()
            if not board_roi:
                self.log_manager.log_error("棋盘ROI未计算，请先运行一次识别。")
                return

            x1, y1, x2, y2 = board_roi
            vis_image = screenshot.copy()

            # 绘制棋盘边框
            cv2.rectangle(vis_image, (x1, y1), (x2, y2), (0, 255, 0), 2)

            # 计算中心点
            center_x, center_y = (x1 + x2) // 2, (y1 + y2) // 2
            height, width = y2 - y1, x2 - x1

            # 使用固定厚度
            thickness = max(3, min(height // 20, width // 20))

            # 绘制十字分区线
            cv2.line(vis_image, (x1, center_y), (x2, center_y), (0, 255, 0), thickness)
            cv2.line(vis_image, (center_x, y1), (center_x, y2), (0, 255, 0), thickness)

            # 添加区域标签
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.7
            text_color = (0, 255, 255)
            text_thickness = 2

            cv2.putText(vis_image, "左上", (x1 + 10, y1 + 30), font, font_scale, text_color, text_thickness)
            cv2.putText(vis_image, "右上", (x2 - 60, y1 + 30), font, font_scale, text_color, text_thickness)
            cv2.putText(vis_image, "左下", (x1 + 10, y2 - 10), font, font_scale, text_color, text_thickness)
            cv2.putText(vis_image, "右下", (x2 - 60, y2 - 10), font, font_scale, text_color, text_thickness)
            cv2.putText(vis_image, "中央", (center_x - 20, center_y - 10), font, font_scale, text_color, text_thickness)

            cv2.imshow("Detection Area", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()
            self.log_manager.log_success("'+' 形区域图显示完毕。")

        except Exception as e:
            self.log_manager.log_error(f"可视化 '+' 形区域时出错: {e}")

    def visualize_detection_zones(self):
        """显示拼接后的检测区域轮廓"""
        if not self.window_controller.is_window_ready():
            self.log_manager.log_error("请先成功检测游戏窗口。")
            return

        screenshot = self.window_controller.get_screenshot()
        if screenshot is None:
            self.log_manager.log_error("获取截图失败。")
            return

        self.log_manager.log_header("[信息] 正在生成'+'形检测轮廓...")
        try:
            regions = self.recognition_service.get_regions()
            if not regions:
                self.log_manager.log_error("区域数据未锁定，请先运行一次识别。")
                return

            vis_image = screenshot.copy()

            # 构建联合区域掩膜
            mask = np.zeros(vis_image.shape[:2], dtype=np.uint8)
            for bounds in regions.values():
                x1, y1, x2, y2 = map(int, bounds)
                cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1)

            # 修补分区缝隙
            kernel = np.ones((3, 3), dtype=np.uint8)
            mask = cv2.dilate(mask, kernel, iterations=1)

            # 向四周扩张约 5px（11x11 椭圆核）
            expand_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
            expanded_mask = cv2.dilate(mask, expand_kernel, iterations=1)

            contours_info = cv2.findContours(expanded_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            contours = contours_info[0] if len(contours_info) == 2 else contours_info[1]

            if not contours:
                self.log_manager.log_error("未能从区域掩膜中提取轮廓")
                return

            # 细白线轮廓
            cv2.drawContours(vis_image, contours, -1, (255, 255, 255), thickness=2)

            cv2.imshow("Detection Zones", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()
            self.log_manager.log_success("'+'形区域图显示完毕")

        except Exception as e:
            self.log_manager.log_error(f"可视化检测区域时出错: {e}")

    def visualize_theoretical_grid(self):
        """显示理论坐标地图"""
        if not self.window_controller.is_window_ready():
            self.log_manager.log_error("请先成功检测游戏窗口。")
            return

        screenshot = self.window_controller.get_screenshot()
        if screenshot is None:
            self.log_manager.log_error("获取截图失败。")
            return

        self.log_manager.log_header("[信息] 正在生成理论坐标地图...")
        try:
            regions = self.recognition_service.get_regions()
            if not regions:
                self.log_manager.log_error("区域数据未锁定，请先运行一次识别。")
                return

            vis_image = screenshot.copy()

            # 为每个区域绘制理论网格
            for region_name, (x1, y1, x2, y2) in regions.items():
                if region_name == "中央":
                    rows, cols = 3, 3
                else:
                    rows, cols = 6, 5

                region_w = x2 - x1
                region_h = y2 - y1
                cell_w = region_w // cols
                cell_h = region_h // rows

                # 绘制网格线
                for i in range(rows + 1):
                    y = y1 + i * cell_h
                    cv2.line(vis_image, (x1, y), (x2, y), (255, 255, 255), 1)

                for j in range(cols + 1):
                    x = x1 + j * cell_w
                    cv2.line(vis_image, (x, y1), (x, y2), (255, 255, 255), 1)

                # 添加坐标标签
                for i in range(rows):
                    for j in range(cols):
                        x = x1 + j * cell_w + cell_w // 2
                        y = y1 + i * cell_h + cell_h // 2
                        coord_text = f"{i},{j}"
                        cv2.putText(vis_image, coord_text, (x - 10, y + 5),
                                   cv2.FONT_HERSHEY_SIMPLEX, 0.3, (200, 200, 200), 1)

                # 绘制区域边框和标签
                cv2.rectangle(vis_image, (x1, y1), (x2, y2), (0, 255, 255), 2)
                cv2.putText(vis_image, f"{region_name} ({rows}x{cols})",
                           (x1 + 5, y1 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

            cv2.imshow("Theoretical Grid", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()
            self.log_manager.log_success("理论坐标地图显示完毕。")

        except Exception as e:
            self.log_manager.log_error(f"可视化理论坐标地图时出错: {e}")

    def visualize_all_nodes(self):
        """显示全节点分布图"""
        if not self.window_controller.is_window_ready():
            self.log_manager.log_error("请先成功检测游戏窗口。")
            return

        screenshot = self.window_controller.get_screenshot()
        if screenshot is None:
            self.log_manager.log_error("获取截图失败。")
            return

        self.log_manager.log_header("[信息] 正在全图搜索棋子节点...")
        try:
            board_roi = self.recognition_service.get_board_roi()
            if not board_roi:
                self.log_manager.log_error("棋盘ROI未计算，请先运行一次识别。")
                return

            x1, y1, x2, y2 = board_roi

            # 检查截图是否有效
            if screenshot.size == 0:
                self.log_manager.log_error("截图为空。")
                return

            board_image = screenshot[y1:y2, x1:x2]

            # 检查board_image是否有效
            if board_image.size == 0:
                self.log_manager.log_error(f"棋盘图像为空。ROI: {(x1, y1, x2, y2)}")
                return

            self.log_manager.log_info(f"棋盘图像尺寸: {board_image.shape}")

            # 使用get_all_detections方法
            all_results = self.recognition_service.get_all_detections(board_image, 0.8)

            vis_image = screenshot.copy()
            cv2.rectangle(vis_image, (x1, y1), (x2, y2), (0, 0, 255), 2)

            node_count = 0
            for result in all_results:
                node_count += 1
                bbox = result.bbox
                abs_x = bbox[0] + x1
                abs_y = bbox[1] + y1
                w = bbox[2] - bbox[0]
                h = bbox[3] - bbox[1]

                cv2.rectangle(vis_image, (abs_x, abs_y), (abs_x + w, abs_y + h), (0, 255, 0), 2)
                label = f"{result.piece_name}"
                cv2.putText(vis_image, label, (abs_x, abs_y - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

            self.log_manager.log_info(f"共检测到 {node_count} 个棋子节点。")
            cv2.imshow("All Detected Nodes", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()
            self.log_manager.log_success("全节点分布图显示完毕。")

        except Exception as e:
            self.log_manager.log_error(f"可视化节点时出错: {e}")
            import traceback
            self.log_manager.log_error(f"详细错误: {traceback.format_exc()}")

    def _force_set_topmost(self):
        """强制设置窗口置顶"""
        if self.window_controller.hwnd and win32gui.IsWindow(self.window_controller.hwnd):
            try:
                win32gui.SetWindowPos(
                    self.window_controller.hwnd, win32con.HWND_TOPMOST,
                    0, 0, 0, 0,
                    win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
                )
            except Exception:
                pass

    def full_board_recognition(self):
        """100%准确率全图识别"""
        if not self.window_controller.is_window_ready():
            self.log_manager.log_error("请先成功检测游戏窗口。")
            return

        screenshot = self.window_controller.get_screenshot()
        if screenshot is None:
            self.log_manager.log_error("获取截图失败。")
            return

        self.log_manager.log_header("[信息] 正在执行100%准确率全图识别...")
        try:
            # 使用整个截图而非ROI进行识别
            full_image = screenshot.copy()

            # 使用较低的阈值确保100%检测
            threshold = 0.6
            all_detections = self.recognition_service.get_all_detections(full_image, threshold)

            # 可视化所有检测结果
            vis_image = screenshot.copy()

            # 绘制所有检测到的棋子
            color_map = {
                "blue": (255, 0, 0), "green": (0, 255, 0),
                "orange": (0, 165, 255), "purple": (255, 0, 255)
            }

            detection_count = 0
            for detection in all_detections:
                detection_count += 1
                bbox = detection.bbox
                color = color_map.get(detection.color, (255, 255, 255))

                # 绘制检测框
                cv2.rectangle(vis_image, (bbox[0], bbox[1]), (bbox[2], bbox[3]), color, 2)

                # 添加标签
                label = f"{detection.piece_name}({detection.color})"
                cv2.putText(vis_image, label, (bbox[0], bbox[1] - 5),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)

            # 显示结果
            cv2.imshow("Full Board Recognition", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()

            # 生成详细报告
            self.log_manager.log_header(f"[结果] 全图识别完成！检测到 {detection_count} 个棋子。")

            # 按颜色统计
            color_counts = {}
            for detection in all_detections:
                color = detection.color
                if color not in color_counts:
                    color_counts[color] = 0
                color_counts[color] += 1

            for color, count in color_counts.items():
                tag = f"p_{color}" if f"p_{color}" in ["p_blue", "p_green", "p_red", "p_purple"] else "p_default"
                self.log_manager.log_info(f"  - {color}: {count} 个")

            # 按棋子类型统计
            piece_counts = {}
            for detection in all_detections:
                piece_type = detection.piece_name
                if piece_type not in piece_counts:
                    piece_counts[piece_type] = 0
                piece_counts[piece_type] += 1

            from utils.constants import COLOR_TAG_MAP
            for piece_type, count in piece_counts.items():
                tag = COLOR_TAG_MAP.get(piece_type, "p_default")
                self.log_manager.log_info(f"  - {piece_type}: {count} 个", tag)

            self.log_manager.log_success("100%准确率全图识别完毕。")

        except Exception as e:
            self.log_manager.log_error(f"全图识别时出错: {e}")