"""
超简单的节点位置调节工具
按方向键微调，直到节点对齐棋盘，然后按S保存
"""
import cv2
import numpy as np
import json
from pathlib import Path
import sys

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from capture.realtime_capture import WindowCapture
from board_coordinates import BoardCoordinateSystem


class SimpleAdjuster:
    def __init__(self):
        self.offsets = {
            "上方": [0, 0],
            "下方": [0, 0],
            "左侧": [0, 0],
            "右侧": [0, 0],
            "中央": [0, 0]
        }
        self.current_region = "上方"
        self.region_order = ["上方", "下方", "左侧", "右侧", "中央"]
        self.step = 1  # 每次移动的像素数

    def load_game(self):
        """加载游戏窗口"""
        print("正在检测游戏窗口...")
        self.capture = WindowCapture("JunQiRpg.exe", "四国军棋")
        if not self.capture.hwnd:
            print("错误：找不到游戏窗口")
            return False

        self.screenshot = self.capture.get_screenshot()
        if self.screenshot is None:
            print("错误：获取截图失败")
            return False

        print("✓ 游戏窗口检测成功")
        return True

    def load_regions(self):
        """加载区域数据"""
        regions_file = Path("data/regions.json")
        if not regions_file.exists():
            print("错误：找不到 data/regions.json")
            return False

        with open(regions_file, 'r') as f:
            self.regions = json.load(f)
        print("✓ 区域数据加载成功")
        return True

    def visualize(self):
        """显示当前状态"""
        vis = self.screenshot.copy()

        # 应用偏移创建临时坐标系统
        adjusted_regions = {}
        for region, (x1, y1, x2, y2) in self.regions.items():
            offset = self.offsets[region]
            adjusted_regions[region] = (
                x1 + offset[0],
                y1 + offset[1],
                x2 + offset[0],
                y2 + offset[1]
            )

        coord_system = BoardCoordinateSystem(adjusted_regions)

        # 颜色映射
        region_colors = {
            "上方": (0, 255, 0),      # 绿色
            "下方": (255, 0, 0),      # 蓝色
            "左侧": (255, 0, 255),    # 紫色
            "右侧": (0, 165, 255),    # 橙色
            "中央": (255, 255, 255)   # 白色
        }

        # 绘制所有节点
        for node in coord_system.nodes:
            color = region_colors.get(node.region, (128, 128, 128))

            # 当前选中的区域用更大的圆
            if node.region == self.current_region:
                radius = 6
                thickness = 2
            else:
                radius = 3
                thickness = 1

            cv2.circle(vis, (node.pixel_x, node.pixel_y), radius, color, thickness)

        # 绘制区域边界
        for region, (x1, y1, x2, y2) in adjusted_regions.items():
            color = region_colors.get(region, (128, 128, 128))
            if region == self.current_region:
                thickness = 3
            else:
                thickness = 1
            cv2.rectangle(vis, (x1, y1), (x2, y2), color, thickness)

        # 显示帮助信息
        help_texts = [
            f"当前调节: {self.current_region} (Tab切换)",
            f"偏移: X={self.offsets[self.current_region][0]:+3d}, Y={self.offsets[self.current_region][1]:+3d}",
            "",
            "方向键: 移动节点",
            "+/-: 调整步长(当前: {}px)".format(self.step),
            "Tab: 切换区域",
            "R: 重置当前区域",
            "S: 保存配置",
            "Q: 退出"
        ]

        y_offset = 30
        for text in help_texts:
            cv2.putText(vis, text, (10, y_offset),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            cv2.putText(vis, text, (10, y_offset),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)
            y_offset += 25

        return vis

    def save_config(self):
        """保存配置到文件"""
        config_file = Path("config/coordinate_config.py")

        # 读取现有配置
        with open(config_file, 'r', encoding='utf-8') as f:
            content = f.read()

        # 更新配置
        import re

        # 启用调整
        content = re.sub(
            r'ENABLE_POSITION_ADJUSTMENT\s*=\s*False',
            'ENABLE_POSITION_ADJUSTMENT = True',
            content
        )

        # 更新偏移量
        region_offsets_str = "    REGION_OFFSETS = {\n"
        for region in ["上方", "下方", "左侧", "右侧", "中央"]:
            offset = self.offsets[region]
            region_offsets_str += f'        "{region}": ({offset[0]}, {offset[1]}),\n'
        region_offsets_str += "    }"

        content = re.sub(
            r'REGION_OFFSETS\s*=\s*\{[^}]+\}',
            region_offsets_str.strip(),
            content,
            flags=re.DOTALL
        )

        # 保存
        with open(config_file, 'w', encoding='utf-8') as f:
            f.write(content)

        print(f"\n✓ 配置已保存到: {config_file}")
        print("\n当前偏移量：")
        for region in ["上方", "下方", "左侧", "右侧", "中央"]:
            offset = self.offsets[region]
            if offset[0] != 0 or offset[1] != 0:
                print(f"  {region}: 右移{offset[0]:+d}px, 下移{offset[1]:+d}px")

    def run(self):
        """主循环"""
        if not self.load_game():
            return
        if not self.load_regions():
            return

        print("\n" + "="*60)
        print("超简单调节工具 - 按方向键移动节点")
        print("="*60)
        print("1. 使用 Tab 键选择要调节的区域")
        print("2. 使用 ↑↓←→ 方向键移动节点")
        print("3. 使用 +/- 调整移动步长")
        print("4. 对准后按 S 保存，按 Q 退出")
        print("="*60 + "\n")

        while True:
            vis = self.visualize()
            cv2.imshow("节点位置调节 - 按Q退出", vis)

            key = cv2.waitKey(10) & 0xFF

            if key == ord('q') or key == 27:  # Q或ESC退出
                break
            elif key == ord('\t') or key == 9:  # Tab切换区域
                idx = self.region_order.index(self.current_region)
                self.current_region = self.region_order[(idx + 1) % len(self.region_order)]
                print(f"切换到: {self.current_region}")
            elif key == 82 or key == 0:  # 上箭头
                self.offsets[self.current_region][1] -= self.step
                print(f"{self.current_region}: 上移{self.step}px")
            elif key == 84 or key == 1:  # 下箭头
                self.offsets[self.current_region][1] += self.step
                print(f"{self.current_region}: 下移{self.step}px")
            elif key == 81 or key == 2:  # 左箭头
                self.offsets[self.current_region][0] -= self.step
                print(f"{self.current_region}: 左移{self.step}px")
            elif key == 83 or key == 3:  # 右箭头
                self.offsets[self.current_region][0] += self.step
                print(f"{self.current_region}: 右移{self.step}px")
            elif key == ord('+') or key == ord('='):  # 增加步长
                self.step = min(self.step + 1, 10)
                print(f"步长: {self.step}px")
            elif key == ord('-') or key == ord('_'):  # 减少步长
                self.step = max(self.step - 1, 1)
                print(f"步长: {self.step}px")
            elif key == ord('r'):  # 重置当前区域
                self.offsets[self.current_region] = [0, 0]
                print(f"{self.current_region}: 已重置")
            elif key == ord('s'):  # 保存
                self.save_config()
                print("\n✓ 保存成功！重启程序即可生效。")

        cv2.destroyAllWindows()


if __name__ == "__main__":
    adjuster = SimpleAdjuster()
    adjuster.run()
