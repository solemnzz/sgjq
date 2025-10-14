"""
四国军棋棋盘坐标系统
管理129个可放置点的精确像素坐标和逻辑坐标映射
"""
import cv2
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
import json
from pathlib import Path

# 尝试导入配置文件,如果不存在则使用默认值
try:
    from config.coordinate_config import CoordinateConfig
    CONFIG = CoordinateConfig()
except ImportError:
    # 默认配置
    class CoordinateConfig:
        PIXEL_TO_NODE_TOLERANCE = 20
        CAMP_DETECTION_TOLERANCE = 30
        ENABLE_POSITION_ADJUSTMENT = False
        GLOBAL_OFFSET = (0, 0)
        REGION_OFFSETS = {
            "上方": (0, 0), "下方": (0, 0),
            "左侧": (0, 0), "右侧": (0, 0), "中央": (0, 0)
        }
        CELL_CENTER_MODE = 'center'
        CELL_OFFSET_RATIO = (0.5, 0.5)
        NODE_MARKER_SIZE = {'camp': 8, 'initial': 5, 'center': 5, 'regular': 4}
        NODE_COLORS = {
            'camp': (255, 0, 255),
            'initial': (0, 255, 255),
            'center': (255, 255, 0),
            'regular': (0, 255, 0)
        }
        COORD_TEXT_SIZE = 0.3
        SHOW_COORD_TEXT = True
        DEBUG_MODE = False
    CONFIG = CoordinateConfig()


@dataclass
class NodeInfo:
    """棋盘节点信息"""
    region: str  # 区域名称: 上方/下方/左侧/右侧/中央
    row: int  # 逻辑行号
    col: int  # 逻辑列号
    pixel_x: int  # 像素坐标X
    pixel_y: int  # 像素坐标Y
    is_camp: bool = False  # 是否为行营
    is_initial_pos: bool = False  # 是否为初始摆放位置
    node_id: str = ""  # 唯一标识符


@dataclass
class CampInfo:
    """行营信息"""
    pixel_x: int
    pixel_y: int
    region: str
    camp_index: int  # 该区域的第几个行营(0或1)
    confidence: float = 1.0


class BoardCoordinateSystem:
    """
    棋盘坐标系统

    负责:
    1. 计算所有129个节点的精确像素坐标
    2. 提供像素坐标↔逻辑坐标的双向映射
    3. 管理行营位置
    4. 标记初始摆放位置
    """

    def __init__(self, regions: Dict[str, Tuple[int, int, int, int]]):
        """
        初始化坐标系统

        Args:
            regions: 区域边界字典 {区域名: (x1, y1, x2, y2)}
        """
        self.regions = regions
        self.nodes: List[NodeInfo] = []  # 所有节点列表
        self.node_map: Dict[str, NodeInfo] = {}  # node_id -> NodeInfo
        self.pixel_map: Dict[Tuple[int, int], NodeInfo] = {}  # (px, py) -> NodeInfo
        self.camps: List[CampInfo] = []  # 行营列表

        self._calculate_all_nodes()

    def _calculate_all_nodes(self):
        """计算所有129个节点的坐标"""
        # 1. 计算4个玩家区域 (每个30个点,共120个)
        # 上方/下方: 6行×5列 (横着的)
        for region in ["上方", "下方"]:
            if region in self.regions:
                self._calculate_region_nodes(region, rows=6, cols=5)

        # 左侧/右侧: 5行×6列 (竖着的)
        for region in ["左侧", "右侧"]:
            if region in self.regions:
                self._calculate_region_nodes(region, rows=5, cols=6)

        # 2. 计算中央区域 (3×3=9个点)
        if "中央" in self.regions:
            self._calculate_center_nodes()

        # 3. 标记初始摆放位置 (玩家区域的前5行)
        self._mark_initial_positions()

    def _calculate_region_nodes(self, region: str, rows: int, cols: int):
        """
        计算玩家区域的节点坐标

        Args:
            region: 区域名称
            rows: 行数 (6)
            cols: 列数 (5)
        """
        x1, y1, x2, y2 = self.regions[region]
        region_w = x2 - x1
        region_h = y2 - y1

        # 计算单元格尺寸
        cell_w = region_w / cols
        cell_h = region_h / rows

        # 获取偏移量配置
        if CONFIG.CELL_CENTER_MODE == 'center':
            offset_x, offset_y = 0.5, 0.5
        else:
            offset_x, offset_y = CONFIG.CELL_OFFSET_RATIO

        # 获取区域偏移量
        region_offset = CONFIG.REGION_OFFSETS.get(region, (0, 0))
        global_offset = CONFIG.GLOBAL_OFFSET if CONFIG.ENABLE_POSITION_ADJUSTMENT else (0, 0)

        for row in range(rows):
            for col in range(cols):
                # 计算单元格中心点
                base_x = int(x1 + (col + offset_x) * cell_w)
                base_y = int(y1 + (row + offset_y) * cell_h)

                # 应用偏移量
                if CONFIG.ENABLE_POSITION_ADJUSTMENT:
                    center_x = base_x + global_offset[0] + region_offset[0]
                    center_y = base_y + global_offset[1] + region_offset[1]
                else:
                    center_x = base_x
                    center_y = base_y

                # 调试输出
                if CONFIG.DEBUG_MODE:
                    print(f"[调试] {region} R{row}C{col}: ({base_x},{base_y}) -> ({center_x},{center_y})")

                # 创建节点
                node_id = f"{region}_R{row}C{col}"
                node = NodeInfo(
                    region=region,
                    row=row,
                    col=col,
                    pixel_x=center_x,
                    pixel_y=center_y,
                    node_id=node_id
                )

                self.nodes.append(node)
                self.node_map[node_id] = node
                self.pixel_map[(center_x, center_y)] = node

    def _calculate_center_nodes(self):
        """计算中央区域的节点坐标 (3×3网格)"""
        x1, y1, x2, y2 = self.regions["中央"]
        region_w = x2 - x1
        region_h = y2 - y1

        rows, cols = 3, 3
        cell_w = region_w / cols
        cell_h = region_h / rows

        for row in range(rows):
            for col in range(cols):
                center_x = int(x1 + (col + 0.5) * cell_w)
                center_y = int(y1 + (row + 0.5) * cell_h)

                node_id = f"中央_R{row}C{col}"
                node = NodeInfo(
                    region="中央",
                    row=row,
                    col=col,
                    pixel_x=center_x,
                    pixel_y=center_y,
                    node_id=node_id
                )

                self.nodes.append(node)
                self.node_map[node_id] = node
                self.pixel_map[(center_x, center_y)] = node

    def _mark_initial_positions(self):
        """标记初始摆放位置"""
        for node in self.nodes:
            if node.region in ["上方", "下方"]:
                # 上方/下方: 6行×5列,前5行(row 0-4)的所有列都是初始位置
                if node.row < 5:
                    node.is_initial_pos = True
            elif node.region in ["左侧", "右侧"]:
                # 左侧/右侧: 5行×6列,需要排除第6列(col=5,即大本营列)
                # 所以是 5行×5列 = 25个初始位置
                if node.col < 5:  # 只有前5列(col 0-4)才是初始位置
                    node.is_initial_pos = True

    def pixel_to_logical(self, px: int, py: int, tolerance: int = None) -> Optional[NodeInfo]:
        """
        像素坐标转换为逻辑坐标

        Args:
            px: 像素X坐标
            py: 像素Y坐标
            tolerance: 容差范围(像素), 如果为None则使用配置文件中的值

        Returns:
            NodeInfo对象,如果找不到则返回None
        """
        # 使用配置的容差值
        if tolerance is None:
            tolerance = CONFIG.PIXEL_TO_NODE_TOLERANCE

        # 精确匹配
        if (px, py) in self.pixel_map:
            return self.pixel_map[(px, py)]

        # 容差范围内查找最近的节点
        min_dist = float('inf')
        nearest_node = None

        for node in self.nodes:
            dist = np.sqrt((node.pixel_x - px)**2 + (node.pixel_y - py)**2)
            if dist < min_dist and dist <= tolerance:
                min_dist = dist
                nearest_node = node

        # 调试输出
        if CONFIG.DEBUG_MODE:
            if nearest_node:
                print(f"[调试] 像素({px},{py}) -> 节点{nearest_node.node_id}, 距离={min_dist:.2f}px")
            else:
                print(f"[调试] 像素({px},{py}) -> 未找到匹配节点 (容差={tolerance}px)")

        return nearest_node

    def logical_to_pixel(self, region: str, row: int, col: int) -> Optional[Tuple[int, int]]:
        """
        逻辑坐标转换为像素坐标

        Args:
            region: 区域名称
            row: 行号
            col: 列号

        Returns:
            (px, py) 或 None
        """
        node_id = f"{region}_R{row}C{col}"
        if node_id in self.node_map:
            node = self.node_map[node_id]
            return (node.pixel_x, node.pixel_y)
        return None

    def get_node_by_id(self, node_id: str) -> Optional[NodeInfo]:
        """根据node_id获取节点信息"""
        return self.node_map.get(node_id)

    def get_all_nodes(self) -> List[NodeInfo]:
        """获取所有节点"""
        return self.nodes.copy()

    def get_region_nodes(self, region: str) -> List[NodeInfo]:
        """获取指定区域的所有节点"""
        return [n for n in self.nodes if n.region == region]

    def get_initial_positions(self) -> List[NodeInfo]:
        """获取所有初始摆放位置"""
        return [n for n in self.nodes if n.is_initial_pos]

    def get_camps(self) -> List[CampInfo]:
        """获取所有行营位置"""
        return self.camps.copy()

    def add_camp(self, camp: CampInfo):
        """添加行营"""
        self.camps.append(camp)

        # 标记对应节点为行营
        node = self.pixel_to_logical(camp.pixel_x, camp.pixel_y, tolerance=30)
        if node:
            node.is_camp = True

    def is_camp_position(self, px: int, py: int, tolerance: int = 30) -> bool:
        """判断给定位置是否为行营"""
        node = self.pixel_to_logical(px, py, tolerance)
        return node.is_camp if node else False

    def visualize_nodes(self, screenshot: np.ndarray,
                       show_grid: bool = True,
                       show_camps: bool = True,
                       show_initial: bool = True,
                       region_colors_override: Dict[str, str] = None) -> np.ndarray:
        """
        可视化所有节点

        Args:
            screenshot: 原始截图
            show_grid: 是否显示网格线
            show_camps: 是否高亮显示行营
            show_initial: 是否高亮显示初始位置
            region_colors_override: 区域到棋子颜色的映射 (如 {"上方": "green"})

        Returns:
            可视化图像
        """
        vis_img = screenshot.copy()

        # 棋子颜色到BGR的映射
        piece_color_to_bgr = {
            "blue": (255, 0, 0),       # 蓝色
            "green": (0, 255, 0),      # 绿色
            "orange": (0, 165, 255),   # 橙色
            "purple": (255, 0, 255),   # 紫色
        }

        # 如果提供了实际颜色映射，使用它；否则使用默认
        if region_colors_override:
            region_colors = {}
            for region, piece_color in region_colors_override.items():
                region_colors[region] = piece_color_to_bgr.get(piece_color, (128, 128, 128))
            region_colors["中央"] = (255, 255, 255)  # 中央始终白色
        else:
            # 默认映射（可能不准确）
            region_colors = {
                "上方": (0, 255, 0),      # 默认绿色
                "下方": (255, 0, 0),      # 默认蓝色
                "左侧": (255, 0, 255),    # 默认紫色
                "右侧": (0, 165, 255),    # 默认橙色
                "中央": (255, 255, 255)   # 白色
            }

        # 绘制所有节点
        for node in self.nodes:
            # 根据区域获取颜色
            color = region_colors.get(node.region, (128, 128, 128))

            # 根据节点类型确定大小
            if show_camps and node.is_camp:
                radius = CONFIG.NODE_MARKER_SIZE['camp']
            elif show_initial and node.is_initial_pos:
                radius = CONFIG.NODE_MARKER_SIZE['initial']
            elif node.region == "中央":
                radius = CONFIG.NODE_MARKER_SIZE['center']
            else:
                radius = CONFIG.NODE_MARKER_SIZE['regular']

            # 绘制节点
            cv2.circle(vis_img, (node.pixel_x, node.pixel_y), radius, color, -1)
            cv2.circle(vis_img, (node.pixel_x, node.pixel_y), radius + 2, color, 1)

            # 添加坐标文字 (使用配置)
            if CONFIG.SHOW_COORD_TEXT:
                label = f"R{node.row}C{node.col}"
                cv2.putText(vis_img, label, (node.pixel_x - 15, node.pixel_y - 10),
                           cv2.FONT_HERSHEY_SIMPLEX, CONFIG.COORD_TEXT_SIZE, (255, 255, 255), 1)

        # 绘制区域边界
        for region, (x1, y1, x2, y2) in self.regions.items():
            color = (0, 0, 255) if region == "中央" else (0, 255, 0)
            cv2.rectangle(vis_img, (x1, y1), (x2, y2), color, 2)
            cv2.putText(vis_img, region, (x1 + 5, y1 + 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

        # 添加统计信息
        stats_text = [
            f"总节点数: {len(self.nodes)}",
            f"行营数: {sum(1 for n in self.nodes if n.is_camp)}",
            f"初始位置: {sum(1 for n in self.nodes if n.is_initial_pos)}",
            f"容差: {CONFIG.PIXEL_TO_NODE_TOLERANCE}px"
        ]

        y_offset = 30
        for text in stats_text:
            cv2.putText(vis_img, text, (10, y_offset),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            y_offset += 25

        return vis_img

    def save_to_json(self, filepath: str):
        """保存坐标系统到JSON文件"""
        data = {
            'regions': self.regions,
            'nodes': [
                {
                    'node_id': n.node_id,
                    'region': n.region,
                    'row': int(n.row),  # 确保是Python int
                    'col': int(n.col),  # 确保是Python int
                    'pixel_x': int(n.pixel_x),  # 确保是Python int
                    'pixel_y': int(n.pixel_y),  # 确保是Python int
                    'is_camp': bool(n.is_camp),
                    'is_initial_pos': bool(n.is_initial_pos)
                }
                for n in self.nodes
            ],
            'camps': [
                {
                    'pixel_x': int(c.pixel_x),  # 确保是Python int
                    'pixel_y': int(c.pixel_y),  # 确保是Python int
                    'region': c.region,
                    'camp_index': int(c.camp_index),  # 确保是Python int
                    'confidence': float(c.confidence)  # 确保是Python float
                }
                for c in self.camps
            ]
        }

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

    @classmethod
    def load_from_json(cls, filepath: str) -> 'BoardCoordinateSystem':
        """从JSON文件加载坐标系统"""
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 重建regions字典
        regions = {k: tuple(v) for k, v in data['regions'].items()}

        # 创建实例
        coord_system = cls(regions)

        # 恢复行营信息
        coord_system.camps = [
            CampInfo(
                pixel_x=c['pixel_x'],
                pixel_y=c['pixel_y'],
                region=c['region'],
                camp_index=c['camp_index'],
                confidence=c.get('confidence', 1.0)
            )
            for c in data.get('camps', [])
        ]

        # 更新节点的行营标记
        for camp in coord_system.camps:
            node = coord_system.pixel_to_logical(camp.pixel_x, camp.pixel_y, tolerance=30)
            if node:
                node.is_camp = True

        return coord_system


class CampDetector:
    """
    行营检测器

    使用template_xingying.png模板检测20个行营位置（4个玩家区域 × 5个行营）
    """

    def __init__(self, template_path: str, match_threshold: float = 0.7):
        """
        初始化检测器

        Args:
            template_path: 行营模板图片路径
            match_threshold: 匹配阈值
        """
        self.template = cv2.imread(template_path, cv2.IMREAD_COLOR)
        if self.template is None:
            raise FileNotFoundError(f"找不到行营模板: {template_path}")

        self.template_gray = cv2.cvtColor(self.template, cv2.COLOR_BGR2GRAY)
        self.match_threshold = match_threshold
        self.template_h, self.template_w = self.template_gray.shape

    def detect_camps(self, board_image: np.ndarray,
                    regions: Dict[str, Tuple[int, int, int, int]],
                    expected_per_region: int = 5) -> List[CampInfo]:
        """
        检测所有行营

        Args:
            board_image: 棋盘图像
            regions: 区域字典
            expected_per_region: 每个玩家区域预期的行营数量 (四国军棋是5个)

        Returns:
            检测到的行营列表
        """
        camps = []

        # 转换为灰度图
        gray_image = cv2.cvtColor(board_image, cv2.COLOR_BGR2GRAY)

        # 在每个玩家区域内搜索行营
        for region in ["上方", "下方", "左侧", "右侧"]:
            if region not in regions:
                continue

            x1, y1, x2, y2 = regions[region]
            region_roi = gray_image[y1:y2, x1:x2]

            # 模板匹配
            result = cv2.matchTemplate(region_roi, self.template_gray, cv2.TM_CCOEFF_NORMED)

            # 找到所有超过阈值的匹配
            locations = np.where(result >= self.match_threshold)

            # 收集匹配结果
            region_camps = []
            for pt in zip(*locations[::-1]):
                confidence = result[pt[1], pt[0]]
                center_x = x1 + pt[0] + self.template_w // 2
                center_y = y1 + pt[1] + self.template_h // 2

                region_camps.append({
                    'x': center_x,
                    'y': center_y,
                    'confidence': float(confidence)
                })

            # 非极大值抑制 (去除重复检测)
            region_camps = self._non_max_suppression_camps(region_camps, min_distance=30)

            # 取置信度最高的N个
            region_camps.sort(key=lambda c: c['confidence'], reverse=True)
            region_camps = region_camps[:expected_per_region]

            # 创建CampInfo对象
            for idx, camp in enumerate(region_camps):
                camp_info = CampInfo(
                    pixel_x=camp['x'],
                    pixel_y=camp['y'],
                    region=region,
                    camp_index=idx,
                    confidence=camp['confidence']
                )
                camps.append(camp_info)

        return camps

    def _non_max_suppression_camps(self, camps: List[Dict], min_distance: int) -> List[Dict]:
        """
        行营检测的非极大值抑制

        Args:
            camps: 候选行营列表
            min_distance: 最小距离阈值

        Returns:
            过滤后的行营列表
        """
        if not camps:
            return []

        # 按置信度排序
        camps = sorted(camps, key=lambda c: c['confidence'], reverse=True)

        keep = []
        for camp in camps:
            # 检查是否与已保留的行营距离过近
            too_close = False
            for kept_camp in keep:
                dist = np.sqrt((camp['x'] - kept_camp['x'])**2 +
                             (camp['y'] - kept_camp['y'])**2)
                if dist < min_distance:
                    too_close = True
                    break

            if not too_close:
                keep.append(camp)

        return keep

    def visualize_camps(self, image: np.ndarray, camps: List[CampInfo]) -> np.ndarray:
        """可视化检测到的行营"""
        vis_img = image.copy()

        for camp in camps:
            # 绘制圆圈
            cv2.circle(vis_img, (camp.pixel_x, camp.pixel_y), 15, (255, 0, 255), 3)

            # 添加标签
            label = f"{camp.region[0]}{camp.camp_index+1}"
            cv2.putText(vis_img, label, (camp.pixel_x - 10, camp.pixel_y - 20),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 255), 2)

            # 显示置信度
            conf_text = f"{camp.confidence:.2f}"
            cv2.putText(vis_img, conf_text, (camp.pixel_x - 10, camp.pixel_y + 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)

        return vis_img


# 使用示例
if __name__ == "__main__":
    # 从regions.json加载区域数据
    regions_file = Path("data/regions.json")
    if regions_file.exists():
        import json
        with open(regions_file, 'r', encoding='utf-8') as f:
            regions = json.load(f)

        # 创建坐标系统
        coord_system = BoardCoordinateSystem(regions)

        print("[OK] 坐标系统初始化完成")
        print(f"  - 总节点数: {len(coord_system.nodes)}")
        print(f"  - 初始位置数: {sum(1 for n in coord_system.nodes if n.is_initial_pos)}")

        # 测试像素到逻辑的转换
        test_pixel = (500, 300)
        node = coord_system.pixel_to_logical(*test_pixel)
        if node:
            print(f"\n[OK] 像素坐标 {test_pixel} -> 逻辑坐标: {node.region} R{node.row}C{node.col}")

        # 保存到文件
        output_file = "data/board_coordinates.json"
        coord_system.save_to_json(output_file)
        print(f"\n[OK] 坐标系统已保存到: {output_file}")
    else:
        print("错误: 找不到 data/regions.json 文件")
        print("请先运行主程序并完成一次识别以生成区域数据")
