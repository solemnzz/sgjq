"""
手动节点位置调整工具
允许用户通过GUI界面手动拖动节点来调整位置
"""
import cv2
import numpy as np
import json
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import sys
sys.path.append(str(Path(__file__).parent.parent))

from board_coordinates import BoardCoordinateSystem, NodeInfo
from capture.realtime_capture import WindowCapture


class ManualNodeAdjuster:
    """手动节点位置调整器"""

    def __init__(self, coord_system: BoardCoordinateSystem, screenshot: np.ndarray):
        """
        初始化调整器

        Args:
            coord_system: 坐标系统实例
            screenshot: 游戏截图
        """
        self.coord_system = coord_system
        self.screenshot = screenshot.copy()
        self.display_image = screenshot.copy()
        self.window_name = "节点位置手动调整工具 - 拖动节点调整位置 | 按S保存 | 按R重置 | 按Q退出"

        # 拖动状态
        self.dragging = False
        self.selected_node: Optional[NodeInfo] = None
        self.mouse_x = 0
        self.mouse_y = 0

        # 区域颜色映射
        self.region_colors = {
            "上方": (0, 255, 0),      # 绿色
            "下方": (255, 0, 0),      # 蓝色
            "左侧": (255, 0, 255),    # 紫色
            "右侧": (0, 165, 255),    # 橙色
            "中央": (255, 255, 255)   # 白色
        }

        # 保存原始节点位置用于重置
        self.original_positions = {
            node.node_id: (node.pixel_x, node.pixel_y)
            for node in self.coord_system.nodes
        }

        # 调整记录
        self.adjustments: Dict[str, Tuple[int, int]] = {}

    def _find_nearest_node(self, x: int, y: int, max_distance: int = 20) -> Optional[NodeInfo]:
        """查找最近的节点"""
        min_dist = float('inf')
        nearest = None

        for node in self.coord_system.nodes:
            dist = np.sqrt((node.pixel_x - x)**2 + (node.pixel_y - y)**2)
            if dist < min_dist and dist <= max_distance:
                min_dist = dist
                nearest = node

        return nearest

    def _draw_nodes(self):
        """绘制所有节点"""
        self.display_image = self.screenshot.copy()

        # 绘制所有节点
        for node in self.coord_system.nodes:
            color = self.region_colors.get(node.region, (128, 128, 128))

            # 确定半径
            if node.is_camp:
                radius = 8
            elif node.is_initial_pos:
                radius = 5
            else:
                radius = 4

            # 高亮显示选中的节点
            if self.selected_node and node.node_id == self.selected_node.node_id:
                cv2.circle(self.display_image, (node.pixel_x, node.pixel_y), radius + 4, (0, 255, 255), 2)

            # 绘制节点
            cv2.circle(self.display_image, (node.pixel_x, node.pixel_y), radius, color, -1)
            cv2.circle(self.display_image, (node.pixel_x, node.pixel_y), radius + 2, color, 1)

            # 已调整的节点用红色边框标记
            if node.node_id in self.adjustments:
                cv2.circle(self.display_image, (node.pixel_x, node.pixel_y), radius + 3, (0, 0, 255), 2)

        # 如果正在拖动,显示从原位置到当前位置的连线
        if self.dragging and self.selected_node:
            orig_x, orig_y = self.original_positions[self.selected_node.node_id]
            cv2.line(self.display_image, (orig_x, orig_y),
                    (self.mouse_x, self.mouse_y), (0, 255, 255), 2)
            cv2.circle(self.display_image, (self.mouse_x, self.mouse_y), 6, (0, 255, 255), -1)

        # 显示帮助信息
        help_text = [
            "操作说明:",
            "1. 点击并拖动节点到新位置",
            "2. 红色边框表示已调整的节点",
            "3. S键保存调整 | R键重置所有 | Q键退出"
        ]

        y_offset = 30
        for text in help_text:
            cv2.putText(self.display_image, text, (10, y_offset),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3)  # 黑色阴影
            cv2.putText(self.display_image, text, (10, y_offset),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)  # 白色文字
            y_offset += 25

        # 显示调整统计
        stats_text = f"已调整: {len(self.adjustments)} 个节点"
        cv2.putText(self.display_image, stats_text, (10, self.display_image.shape[0] - 20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 3)
        cv2.putText(self.display_image, stats_text, (10, self.display_image.shape[0] - 20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

    def _mouse_callback(self, event, x, y, flags, param):
        """鼠标回调函数"""
        self.mouse_x = x
        self.mouse_y = y

        if event == cv2.EVENT_LBUTTONDOWN:
            # 查找点击位置附近的节点
            node = self._find_nearest_node(x, y, max_distance=15)
            if node:
                self.selected_node = node
                self.dragging = True

        elif event == cv2.EVENT_MOUSEMOVE:
            if self.dragging and self.selected_node:
                # 更新节点位置
                self.selected_node.pixel_x = x
                self.selected_node.pixel_y = y
                self._draw_nodes()
                cv2.imshow(self.window_name, self.display_image)

        elif event == cv2.EVENT_LBUTTONUP:
            if self.dragging and self.selected_node:
                # 记录调整
                old_x, old_y = self.original_positions[self.selected_node.node_id]
                offset_x = self.selected_node.pixel_x - old_x
                offset_y = self.selected_node.pixel_y - old_y

                if offset_x != 0 or offset_y != 0:
                    self.adjustments[self.selected_node.node_id] = (offset_x, offset_y)
                    print(f"[调整] {self.selected_node.node_id}: 偏移({offset_x}, {offset_y})")

                self.dragging = False
                self.selected_node = None
                self._draw_nodes()
                cv2.imshow(self.window_name, self.display_image)

    def _save_adjustments(self):
        """保存调整到配置文件"""
        if not self.adjustments:
            print("[信息] 没有需要保存的调整")
            return

        # 计算区域级别的统计偏移量
        region_offsets = {}
        for node_id, (offset_x, offset_y) in self.adjustments.items():
            node = self.coord_system.get_node_by_id(node_id)
            if node:
                region = node.region
                if region not in region_offsets:
                    region_offsets[region] = []
                region_offsets[region].append((offset_x, offset_y))

        # 计算每个区域的平均偏移量
        avg_offsets = {}
        for region, offsets in region_offsets.items():
            avg_x = int(np.mean([o[0] for o in offsets]))
            avg_y = int(np.mean([o[1] for o in offsets]))
            avg_offsets[region] = (avg_x, avg_y)

        # 生成配置建议
        print("\n" + "="*60)
        print("调整分析完成!")
        print("="*60)
        print("\n建议的配置修改 (复制到 config/coordinate_config.py):\n")
        print("ENABLE_POSITION_ADJUSTMENT = True")
        print("REGION_OFFSETS = {")
        for region in ["上方", "下方", "左侧", "右侧", "中央"]:
            if region in avg_offsets:
                offset = avg_offsets[region]
                print(f"    \"{region}\": {offset},  # 调整了 {len(region_offsets[region])} 个节点")
            else:
                print(f"    \"{region}\": (0, 0),")
        print("}")

        # 保存详细调整数据到JSON
        adjustments_file = Path("data/manual_adjustments.json")
        adjustments_data = {
            "region_averages": avg_offsets,
            "individual_nodes": self.adjustments,
            "total_adjusted": len(self.adjustments)
        }

        with open(adjustments_file, 'w', encoding='utf-8') as f:
            json.dump(adjustments_data, f, ensure_ascii=False, indent=4)

        print(f"\n详细调整数据已保存到: {adjustments_file}")
        print("="*60 + "\n")

    def _reset_adjustments(self):
        """重置所有调整"""
        for node in self.coord_system.nodes:
            if node.node_id in self.original_positions:
                orig_x, orig_y = self.original_positions[node.node_id]
                node.pixel_x = orig_x
                node.pixel_y = orig_y

        self.adjustments.clear()
        print("[信息] 已重置所有调整")
        self._draw_nodes()
        cv2.imshow(self.window_name, self.display_image)

    def run(self):
        """运行调整器"""
        cv2.namedWindow(self.window_name, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(self.window_name, self._mouse_callback)

        self._draw_nodes()
        cv2.imshow(self.window_name, self.display_image)

        print("\n" + "="*60)
        print("节点位置手动调整工具已启动")
        print("="*60)
        print("操作说明:")
        print("  - 点击并拖动节点到正确位置")
        print("  - 红色边框表示已调整的节点")
        print("  - 按 S 键保存调整配置")
        print("  - 按 R 键重置所有调整")
        print("  - 按 Q 键退出")
        print("="*60 + "\n")

        while True:
            key = cv2.waitKey(1) & 0xFF

            if key == ord('q') or key == ord('Q') or key == 27:  # Q或ESC退出
                print("\n[信息] 退出调整工具")
                break

            elif key == ord('s') or key == ord('S'):  # S保存
                self._save_adjustments()

            elif key == ord('r') or key == ord('R'):  # R重置
                self._reset_adjustments()

        cv2.destroyAllWindows()


def main():
    """主函数"""
    print("="*60)
    print("节点位置手动调整工具")
    print("="*60)

    # 1. 加载区域数据
    regions_file = Path("data/regions.json")
    if not regions_file.exists():
        print("[错误] 找不到 data/regions.json")
        print("请先运行主程序并点击'开始识别'生成区域数据")
        return

    with open(regions_file, 'r', encoding='utf-8') as f:
        regions = json.load(f)

    print("[成功] 已加载区域数据")

    # 2. 创建坐标系统
    coord_system = BoardCoordinateSystem(regions)
    print(f"[成功] 坐标系统已初始化: {len(coord_system.nodes)} 个节点")

    # 3. 获取游戏截图
    print("[信息] 正在检测游戏窗口...")
    try:
        window_capture = WindowCapture(
            process_name="JunQiRpg.exe",
            title_substring="四国军棋"
        )
        screenshot = window_capture.get_screenshot()

        if screenshot is None:
            print("[错误] 无法获取游戏截图")
            return

        print("[成功] 已获取游戏截图")

    except Exception as e:
        print(f"[错误] 窗口检测失败: {e}")
        print("请确保游戏正在运行")
        return

    # 4. 启动调整器
    adjuster = ManualNodeAdjuster(coord_system, screenshot)
    adjuster.run()


if __name__ == "__main__":
    main()
