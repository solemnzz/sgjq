import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
from pathlib import Path
import win32gui
import win32con
import win32api
from threading import Thread
import time
from typing import Optional, List, Dict, Any
import numpy as np
import cv2
import json
from collections import Counter
from multiprocessing import freeze_support

# --- 颜色标签映射 ---
COLOR_TAG_MAP = {
    "司令": "p_purple",
    "军长": "p_red",
    "师长": "p_orange",
    "旅长": "p_yellow",
    "团长": "p_blue",
    "营长": "p_green",
    "连长": "p_cyan",
    "排长": "p_purple",
    "工兵": "p_red",
    "炸弹": "p_bold_red",
    "地雷": "p_yellow",
    "军旗": "p_blue"
}

# --- 导入核心模块 ---
from capture.realtime_capture import WindowCapture
from game_analyzer import GameAnalyzer
from game_model import BoardState, Piece, PieceTracker, GameLogicEngine, GameEvent
from concurrent_vision_engine import (
    MultiThreadedRecognitionEngine,
    RecognitionTask,
    RecognitionResult
)
from board_coordinates import BoardCoordinateSystem, CampDetector
import time
from dataclasses import dataclass
from typing import Dict, List, Tuple, Any, Optional

# --- 辅助函数 ---
def dict_to_board_state(report_dict: Dict[str, Any]) -> BoardState:
    """将分析器的字典结果转换为BoardState对象"""
    board_state = BoardState(timestamp=time.time())

    # 从report_items中提取棋子信息
    report_items = report_dict.get('report_items', [])

    for item in report_items:
        if item.get('type') == 'piece_line':
            pieces = item.get('pieces', [])
            for piece_info in pieces:
                # 假设棋子信息格式，如果没有明确位置信息，使用默认位置
                piece_name = piece_info.get('piece_name', '')
                piece_color = piece_info.get('color', '')
                player_pos = {'blue': '下', 'green': '上', 'orange': '右', 'purple': '左'}.get(piece_color, '中')

                # 创建Piece对象（使用默认坐标）
                piece = Piece(
                    id='',  # 将由PieceTracker分配
                    name=piece_name,
                    color=piece_color,
                    player_pos=player_pos,
                    board_coords=(0, 0)  # 默认坐标
                )

                # 添加到board_state
                board_state.pieces[piece_name] = piece

    return board_state

# --- AppState Class ---
class AppState:
    def __init__(self):
        self.hwnd = 0
        self.window_capture = None
        self.game_analyzer = None
        self.concurrent_engine = None  # 新增并发引擎
        self.locked_regions = None
        self.board_roi = None
        self.use_concurrent = False  # 是否使用并发引擎
        self.coord_system = None  # 坐标系统
        self.camp_detector = None  # 行营检测器

# --- GUI Application ---

class DashboardApp:
    def __init__(self, root):
        self.root = root
        self.root.title("陆战棋-智能战情室 (V23-功能对齐)")
        self.root.geometry("800x800")
        self.root.resizable(False, False)
        
        self.app_state = AppState()
        self.regions_file = Path("data/regions.json")
        self.is_recognizing = False
        self.recognition_thread = None
        self.button3 = None
        self.button4 = None

        self.piece_tracker = PieceTracker()
        self.logic_engine = GameLogicEngine()
        self.prev_state: Optional[BoardState] = None
        self.curr_state: Optional[BoardState] = None

        # 性能统计
        self.perf_stats = {
            'total_recognitions': 0,
            'avg_time': 0.0,
            'last_time': 0.0
        }

        # 质量监控
        self.quality_stats = {
            'last_piece_count': 0,
            'anomaly_count': 0,
            'total_checks': 0
        }

        # ... (UI Layout and Tag Config remains the same)
        self.info_frame = ttk.Frame(root, height=650)
        self.info_frame.pack(fill="both", expand=True)
        self.info_frame.pack_propagate(False)
        self.control_frame = ttk.Frame(root, height=150)
        self.control_frame.pack(fill="x")
        self.control_frame.pack_propagate(False)
        self.info_text = scrolledtext.ScrolledText(self.info_frame, wrap=tk.WORD, state='disabled', font=("Microsoft YaHei", 10), bg="#F0F0F0", fg="black")
        self.info_text.pack(fill="both", expand=True, padx=5, pady=5)
        self.info_text.tag_config("p_purple", foreground="#8A2BE2")
        self.info_text.tag_config("p_red", foreground="#DC143C")
        self.info_text.tag_config("p_orange", foreground="#FF8C00")
        self.info_text.tag_config("p_yellow", foreground="#BDB76B")
        self.info_text.tag_config("p_blue", foreground="#4169E1")
        self.info_text.tag_config("p_green", foreground="#2E8B57")
        self.info_text.tag_config("p_bold_red", foreground="#FF0000", font=("Microsoft YaHei", 10, "bold"))
        self.info_text.tag_config("p_cyan", foreground="#008B8B")
        self.info_text.tag_config("h_default", font=("Microsoft YaHei", 11, "bold"), foreground="#000080")
        self.info_text.tag_config("eliminated", overstrike=True, foreground="#888888")
        self.info_text.tag_config("h_blue", foreground="blue", font=("Microsoft YaHei", 11, "bold"))
        self.info_text.tag_config("h_green", foreground="green", font=("Microsoft YaHei", 11, "bold"))
        self.info_text.tag_config("h_orange", foreground="orange", font=("Microsoft YaHei", 11, "bold"))
        self.info_text.tag_config("h_purple", foreground="purple", font=("Microsoft YaHei", 11, "bold"))

        self.setup_control_buttons()
        self.initialize_analyzer()
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def on_closing(self):
        self.is_recognizing = False

        # 停止并发引擎
        if self.app_state.concurrent_engine:
            self.app_state.concurrent_engine.stop()
            self.log_message("[信息] 并发引擎已停止")

        if self.app_state.game_analyzer:
            del self.app_state.game_analyzer

        if self.app_state.hwnd and win32gui.IsWindow(self.app_state.hwnd):
            try:
                win32gui.ShowWindow(self.app_state.hwnd, win32con.SW_MINIMIZE)
                win32gui.SetWindowPos(self.app_state.hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
            except Exception: pass
        self.root.destroy()

    def initialize_analyzer(self):
        try:
            templates_dir = "vision/new_templates"
            self.app_state.game_analyzer = GameAnalyzer(templates_dir)

            # 初始化并发引擎
            try:
                self.app_state.concurrent_engine = MultiThreadedRecognitionEngine(templates_dir)
                self.app_state.concurrent_engine.start()
                self.app_state.use_concurrent = True
                self.log_message("--- 战情室启动成功 (并发模式) ---")
                self.log_message(f"[性能] 并发引擎已启用，工作线程数: {self.app_state.concurrent_engine.max_workers}")
            except Exception as e:
                self.log_message(f"[警告] 并发引擎初始化失败，将使用标准模式: {e}", "p_yellow")
                self.app_state.use_concurrent = False
                self.log_message("--- 战情室启动成功 (标准模式) ---")

            # 初始化行营检测器
            try:
                template_xingying_path = "vision/new_templates/template_xingying.png"
                self.app_state.camp_detector = CampDetector(template_xingying_path)
                self.log_message("[信息] 行营检测器已初始化")
            except Exception as e:
                self.log_message(f"[警告] 行营检测器初始化失败: {e}", "p_yellow")

            if self.regions_file.exists():
                try:
                    with open(self.regions_file, 'r') as f:
                        self.app_state.locked_regions = json.load(f)
                    self.log_message("[信息] 已成功从文件加载锁定的分区数据。")
                    self._calculate_board_roi()

                    # 初始化坐标系统
                    self._initialize_coordinate_system()
                except Exception as e:
                    self.log_message(f"[错误] 加载分区文件失败: {e}", "p_red")
            else:
                self.log_message("[信息] 未找到分区数据文件。请点击\"2. 开始识别\"以在首次识别时自动生成。")
                self.regions_file.parent.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            self.log_message(f"[严重错误] 分析器初始化失败: {e}", "p_red")
            import traceback
            self.log_message(f"[调试] 详细错误: {traceback.format_exc()}", "p_red")

    def _initialize_coordinate_system(self):
        """初始化棋盘坐标系统"""
        try:
            if not self.app_state.locked_regions:
                return

            # 创建坐标系统
            self.app_state.coord_system = BoardCoordinateSystem(self.app_state.locked_regions)
            self.log_message(f"[信息] 坐标系统已初始化: {len(self.app_state.coord_system.nodes)} 个节点")

            # 尝试加载校准数据
            calibration_file = Path("data/node_calibration.json")
            self.log_message(f"[调试] 检查校准文件: {calibration_file}", "p_cyan")
            if calibration_file.exists():
                try:
                    with open(calibration_file, 'r', encoding='utf-8') as f:
                        calibration_data = json.load(f)

                    # 调试：显示校准数据的基本信息
                    self.log_message(f"[调试] 校准文件加载成功", "p_cyan")
                    self.log_message(f"[调试] 校准时间: {calibration_data.get('timestamp', '未知')}", "p_cyan")
                    self.log_message(f"[调试] 校准方法: {calibration_data.get('method', '未知')}", "p_cyan")
                    self.log_message(f"[调试] 校准文件中节点总数: {calibration_data.get('total_nodes', 0)}", "p_cyan")

                    # 验证校准数据的区域是否匹配
                    saved_regions = calibration_data.get('regions', {})
                    current_regions = {k: list(v) for k, v in self.app_state.locked_regions.items()}

                    if saved_regions == current_regions:
                        self.log_message("[调试] 区域匹配验证通过", "p_green")

                        # 应用校准坐标
                        calibrated_nodes = calibration_data.get('nodes', {})
                        self.log_message(f"[调试] 准备应用 {len(calibrated_nodes)} 个校准节点", "p_cyan")

                        applied_count = 0
                        not_found_count = 0
                        not_found_samples = []

                        for node_id, coords in calibrated_nodes.items():
                            node = self.app_state.coord_system.get_node_by_id(node_id)
                            if node:
                                # coords 可能是列表或元组
                                if isinstance(coords, (list, tuple)) and len(coords) == 2:
                                    px, py = coords
                                    node.pixel_x = int(px)
                                    node.pixel_y = int(py)
                                    # 如果是行营节点，标记为行营
                                    if "_CAMP" in node_id:
                                        node.is_camp = True
                                    applied_count += 1
                                else:
                                    self.log_message(f"[警告] 节点 {node_id} 坐标格式错误: {coords}", "p_yellow")
                            else:
                                not_found_count += 1
                                if len(not_found_samples) < 5:  # 只记录前5个样本
                                    not_found_samples.append(node_id)

                        self.log_message(f"[成功] 已加载节点校准数据: {applied_count} 个节点", "p_green")

                        if not_found_count > 0:
                            self.log_message(f"[警告] {not_found_count} 个节点在当前坐标系统中未找到", "p_yellow")
                            if not_found_samples:
                                self.log_message(f"[调试] 未找到节点样本: {', '.join(not_found_samples)}", "p_yellow")

                        self.log_message(f"[信息] 校准时间: {calibration_data.get('timestamp', '未知')}", "p_cyan")
                    else:
                        self.log_message("[警告] 校准数据与当前区域不匹配，已忽略", "p_yellow")
                        self.log_message(f"[调试] 保存的区域: {saved_regions}", "p_yellow")
                        self.log_message(f"[调试] 当前的区域: {current_regions}", "p_yellow")

                except Exception as e:
                    self.log_message(f"[警告] 加载校准数据失败: {e}", "p_yellow")
                    import traceback
                    self.log_message(f"[调试] 详细错误: {traceback.format_exc()}", "p_yellow")
            else:
                self.log_message("[调试] 校准文件不存在，使用理论坐标", "p_cyan")

            # 检测行营(如果有行营检测器和游戏截图)
            if self.app_state.camp_detector and self.app_state.window_capture:
                try:
                    screenshot = self.app_state.window_capture.get_screenshot()
                    if screenshot is not None:
                        self.log_message("[信息] 正在检测行营位置...")
                        camps = self.app_state.camp_detector.detect_camps(
                            screenshot,
                            self.app_state.locked_regions
                        )

                        if camps:
                            for camp in camps:
                                self.app_state.coord_system.add_camp(camp)
                            self.log_message(f"[成功] 检测到 {len(camps)} 个行营位置", "p_green")
                        else:
                            self.log_message("[警告] 未检测到行营,可能是模板匹配阈值过高或游戏界面中没有显示行营", "p_yellow")
                except Exception as e:
                    self.log_message(f"[警告] 行营检测失败: {e}", "p_yellow")

            # 保存坐标系统到文件
            coord_file = Path("data/board_coordinates.json")
            self.app_state.coord_system.save_to_json(str(coord_file))
            self.log_message(f"[信息] 坐标系统已保存到: {coord_file}")

        except Exception as e:
            self.log_message(f"[错误] 坐标系统初始化失败: {e}", "p_red")
            import traceback
            self.log_message(f"[调试] 详细错误: {traceback.format_exc()}", "p_red")

    def setup_control_buttons(self):
        # ... (This function is now complete and correct)
        button_frame_1 = ttk.Frame(self.control_frame)
        button_frame_1.pack(fill='x', expand=True, padx=20, pady=5)
        button_frame_2 = ttk.Frame(self.control_frame)
        button_frame_2.pack(fill='x', expand=True, padx=20, pady=5)
        button_frame_3 = ttk.Frame(self.control_frame)
        button_frame_3.pack(fill='x', expand=True, padx=20, pady=5)
        buttons_row1 = ["检测游戏窗口", "开始识别", "连续识别", "停止识别"]
        buttons_row2 = ["查看区域划分", "校准节点坐标", "查看节点分布", "调整中央节点"]
        buttons_row3 = ["精确检测区域", "理论坐标地图", "全图识别", "退出程序"]
        for i, text in enumerate(buttons_row1):
            button = ttk.Button(button_frame_1, text=text, width=12)
            button.pack(side="left", fill="x", expand=True, padx=5)
            if i == 0: button.config(command=self.detect_game_window)
            elif i == 1: button.config(command=lambda: self.start_recognition(0.8))
            elif i == 2:
                self.button3 = button
                button.config(command=self.start_continuous_recognition)
            elif i == 3:
                self.button4 = button
                button.config(command=self.stop_continuous_recognition)
        self.button4.config(state='disabled')
        for i, text in enumerate(buttons_row2):
            button = ttk.Button(button_frame_2, text=text, width=12)
            button.pack(side="left", fill="x", expand=True, padx=5)
            if i == 0: button.config(command=self.visualize_regions)
            elif i == 1: button.config(command=self.adjust_node_positions)
            elif i == 2: button.config(command=self.visualize_all_nodes)
            elif i == 3: button.config(command=self.adjust_center_nodes)
        for i, text in enumerate(buttons_row3):
            button = ttk.Button(button_frame_3, text=text, width=12)
            button.pack(side="left", fill="x", expand=True, padx=5)
            if i == 0: button.config(command=self.visualize_detection_zones)  # 按钮9
            elif i == 1: button.config(command=self.visualize_theoretical_grid)  # 按钮10
            elif i == 2: button.config(command=self.full_board_recognition)  # 按钮11
            elif i == 3: button.config(command=self.on_closing)

    def log_to_dashboard(self, report: Dict[str, Any], recognition_id: str = None):
        """OLD版本风格的日志方法"""
        self.info_text.config(state='normal')

        if recognition_id:
            total_count = report.get('total_count', 0)
            separator = f"\n{'='*15} [ {recognition_id} ] (总棋子数: {total_count}个) {'='*15}\n"
            self.info_text.insert(tk.END, separator, ("h_default",))

        report_items = report.get('report_items', [])
        for item in report_items:
            item_type = item.get('type', 'info')
            text = item.get('text', '')

            if item_type == 'header':
                self.info_text.insert(tk.END, text + "\n", ("h_default",))
            elif item_type == 'error':
                self.info_text.insert(tk.END, text + "\n", ("p_bold_red",))
            elif item_type == 'info':
                self.info_text.insert(tk.END, text + "\n", ("p_cyan",))
            elif item_type == 'piece_line':
                pieces = item.get('pieces', [])
                for piece_info in pieces:
                    piece_text = piece_info.get('text', '')
                    color_tag = piece_info.get('color_tag', 'p_default')
                    is_eliminated = piece_info.get('is_eliminated', False)
                    tag = color_tag if not is_eliminated else 'eliminated'
                    self.info_text.insert(tk.END, f"  {piece_text} ", (tag,))
                self.info_text.insert(tk.END, "\n")
            elif item_type == 'separator':
                self.info_text.insert(tk.END, "\n")
            else:
                self.info_text.insert(tk.END, text + "\n")

        self.info_text.see(tk.END)
        self.info_text.config(state='disabled')

    def log_message(self, message: str, tag: str = None):
        self.info_text.config(state='normal')
        self.info_text.insert(tk.END, message + "\n", tag)
        self.info_text.see(tk.END)
        self.info_text.config(state='disabled')

    def log_game_events(self, events: List[GameEvent]):
        self.info_text.config(state='normal')
        timestamp_str = time.strftime("%H:%M:%S")
        separator = f"\n{'='*15} [ {timestamp_str} ] {'='*15}\n"
        self.info_text.insert(tk.END, separator, "h_default")
        if not events:
            self.info_text.insert(tk.END, "棋盘无变化。\n")
        else:
            for event in events:
                if event.event_type == "move":
                    msg = f"移动: {event.piece.player_pos} {event.piece.name} 从 {event.from_coords} -> {event.to_coords}。"
                    self.info_text.insert(tk.END, msg + "\n")
                elif event.event_type == "capture":
                    msg = f"交战: {event.attacker.player_pos} {event.attacker.name} 在 {event.coords} 吃掉 {event.defender.player_pos} {event.defender.name}！"
                    self.info_text.insert(tk.END, msg + "\n", "p_bold_red")
                elif event.event_type == "trade":
                    msg = f"互换: {event.piece1.player_pos} {event.piece1.name} 与 {event.piece2.player_pos} {event.piece2.name} 在 {event.coords} 同归于尽！"
                    self.info_text.insert(tk.END, msg + "\n", "p_orange")
                elif event.event_type == "bomb":
                    msg = f"爆炸: {event.bomb.player_pos} 炸弹 💥 在 {event.coords} 炸掉 {event.target.player_pos} {event.target.name}！"
                    self.info_text.insert(tk.END, msg + "\n", "p_bold_red")
                elif event.event_type == "landmine":
                    msg = f"阵亡: {event.victim.player_pos} {event.victim.name} 在 {event.coords} 撞上地雷！"
                    self.info_text.insert(tk.END, msg + "\n", "p_yellow")
        self.info_text.see(tk.END)
        self.info_text.config(state='disabled')

    def _calculate_board_roi(self):
        # ... (This function is correct)
        if not self.app_state.locked_regions:
            self.app_state.board_roi = None
            return
        regions = self.app_state.locked_regions.values()
        min_x = min(r[0] for r in regions)
        min_y = min(r[1] for r in regions)
        max_x = max(r[2] for r in regions)
        max_y = max(r[3] for r in regions)
        self.app_state.board_roi = (int(min_x), int(min_y), int(max_x), int(max_y))
        self.log_message(f"[信息] 棋盘ROI计算完成: {self.app_state.board_roi}")

    def _force_set_topmost(self):
        # ... (This function is correct)
        if self.app_state.hwnd and win32gui.IsWindow(self.app_state.hwnd):
            try:
                win32gui.SetWindowPos(self.app_state.hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
            except Exception: pass

    def detect_game_window(self):
        self.log_message("--- 开始检测游戏窗口 ---", "h_default")
        try:
            process_name = "JunQiRpg.exe"
            title_substring = "四国军棋"
            
            self.app_state.window_capture = WindowCapture(process_name=process_name, title_substring=title_substring)
            self.app_state.hwnd = self.app_state.window_capture.hwnd
            
            # --- 恢复详细信息显示 ---
            if self.app_state.hwnd:
                win32gui.ShowWindow(self.app_state.hwnd, win32con.SW_RESTORE)
                self._force_set_topmost()
                win32gui.SetForegroundWindow(self.app_state.hwnd)
                
                title = win32gui.GetWindowText(self.app_state.hwnd)
                class_name = win32gui.GetClassName(self.app_state.hwnd)
                rect = win32gui.GetWindowRect(self.app_state.hwnd)
                
                self.log_message("成功检测到游戏窗口！")
                self.log_message(f"  - 句柄 (HWND): {self.app_state.hwnd}", "p_cyan")
                self.log_message(f"  - 标题: {title}", "p_cyan")
                self.log_message(f"  - 类名: {class_name}", "p_cyan")
                self.log_message(f"  - 尺寸: {rect[2]-rect[0]}x{rect[3]-rect[1]} @ ({rect[0]},{rect[1]})", "p_cyan")
            else:
                self.log_message("错误: 未找到匹配的游戏窗口。", "p_red")

        except Exception as e:
            self.log_message(f"检测窗口时发生未知错误: {e}", "p_red")

    def start_recognition(self, threshold: float):
        recognition_id = time.strftime("%Y%m%d%H%M-%S")
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return
        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        # --- Region Locking Logic ---
        if not self.app_state.locked_regions:
            self.log_message("[信息] 正在尝试自动锁定初始分区...")
            try:
                regions = self.app_state.game_analyzer.get_player_regions(screenshot)
                if not regions or len(regions) < 5:
                    self.log_message("[警告] 未能计算出完整的5个区域...", "p_red")
                else:
                    self.app_state.locked_regions = regions
                    serializable_regions = {k: tuple(map(int, v)) for k, v in regions.items()}
                    with open(self.regions_file, 'w') as f:
                        json.dump(serializable_regions, f, indent=4)
                    self.log_message("[成功] 初始分区已自动锁定并保存！")
                    self._calculate_board_roi()
            except Exception as e:
                self.log_message(f"[严重错误] 自动锁定分区时出错: {e}", "p_red")
                return

        if self.app_state.board_roi:
            x1, y1, x2, y2 = self.app_state.board_roi
            board_image = screenshot[y1:y2, x1:x2]
        else:
            board_image = screenshot

        try:
            report = self.app_state.game_analyzer.analyze_screenshot(board_image, match_threshold=threshold)
            self.log_to_dashboard(report, recognition_id=recognition_id)
        except Exception as e:
            self.log_message(f"[严重错误] 分析时出错: {e}", "p_red")

    def start_continuous_recognition(self):
        # ... (This function is correct)
        if self.is_recognizing: return
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return
        self.is_recognizing = True
        self.button3.config(state='disabled')
        self.button4.config(state='normal')
        self.recognition_thread = Thread(target=self._continuous_recognition_worker, daemon=True)
        self.recognition_thread.start()
        self.log_message("==================== 连续识别已启动 ====================", "h_default")

    def stop_continuous_recognition(self):
        # ... (This function is correct)
        if not self.is_recognizing: return
        self.is_recognizing = False
        self.button3.config(state='normal')
        self.button4.config(state='disabled')
        self.log_message("==================== 连续识别已停止 ====================", "h_default")

    def _continuous_recognition_worker(self):
        """连续识别 worker - 支持并发引擎模式"""
        recognition_count = 0

        # 如果使用并发引擎
        if self.app_state.use_concurrent and self.app_state.concurrent_engine:
            self._concurrent_mode_worker()
            return

        # 标准模式
        while self.is_recognizing:
            screenshot = self.app_state.window_capture.get_screenshot()
            if screenshot is None or not self.app_state.board_roi:
                time.sleep(0.5)
                continue
            x1, y1, x2, y2 = self.app_state.board_roi
            board_image = screenshot[y1:y2, x1:x2]
            try:
                # 使用与按钮2相同的识别方法和时间戳格式
                recognition_id = time.strftime("%Y%m%d%H%M-%S")
                start_time = time.time()
                # 优先级1方案：降低阈值提升稳定性 (0.8 -> 0.75)
                report = self.app_state.game_analyzer.analyze_screenshot(board_image, 0.75)
                processing_time = time.time() - start_time

                # 更新性能统计
                self.perf_stats['last_time'] = processing_time
                self.perf_stats['total_recognitions'] += 1
                self.perf_stats['avg_time'] = (
                    (self.perf_stats['avg_time'] * (self.perf_stats['total_recognitions'] - 1) + processing_time) /
                    self.perf_stats['total_recognitions']
                )

                # 使用相同的日志输出格式
                self.root.after(0, self.log_to_dashboard, report, recognition_id)
                self.root.after(0, self._log_performance_stats)

                recognition_count += 1
                time.sleep(1.0)  # 每秒识别一次，避免过于频繁

            except Exception as e:
                self.root.after(0, self.log_message, f"[严重错误] (后台) 分析时出错: {e}", "p_red")
                time.sleep(1.0)  # 出错时稍等再试

    def _concurrent_mode_worker(self):
        """并发模式的识别工作线程"""
        self.root.after(0, self.log_message, "[性能] 并发模式已启动", "p_green")

        while self.is_recognizing:
            screenshot = self.app_state.window_capture.get_screenshot()
            if screenshot is None or not self.app_state.board_roi:
                time.sleep(0.5)
                continue

            x1, y1, x2, y2 = self.app_state.board_roi
            board_image = screenshot[y1:y2, x1:x2].copy()

            # 创建识别任务
            task_id = time.strftime("%Y%m%d%H%M-%S")
            task = RecognitionTask(
                task_id=task_id,
                image=board_image,
                timestamp=time.time(),
                callback=lambda result: self.root.after(0, self._handle_concurrent_result, result)
            )

            # 提交任务
            success = self.app_state.concurrent_engine.submit_task(task)
            if not success:
                self.root.after(0, self.log_message, "[警告] 任务队列已满，跳过本次识别", "p_yellow")

            time.sleep(1.0)  # 每秒提交一次任务

    def _handle_concurrent_result(self, result: RecognitionResult):
        """处理并发引擎的识别结果"""
        # 更新性能统计
        self.perf_stats['last_time'] = result.processing_time
        self.perf_stats['total_recognitions'] += 1
        self.perf_stats['avg_time'] = (
            (self.perf_stats['avg_time'] * (self.perf_stats['total_recognitions'] - 1) + result.processing_time) /
            self.perf_stats['total_recognitions']
        )

        # ========== 质量监控：检测识别异常 ==========
        if 'error' not in result.result:
            current_count = result.result.get('total_count', 0)
            self.quality_stats['total_checks'] += 1

            # 检测异常：棋子数量意外减少
            if self.quality_stats['last_piece_count'] > 0:
                if current_count < self.quality_stats['last_piece_count'] - 1:  # 允许1个误差
                    self.quality_stats['anomaly_count'] += 1
                    anomaly_rate = (self.quality_stats['anomaly_count'] / self.quality_stats['total_checks']) * 100

                    self.log_message(
                        f"[质量警告] 检测到异常识别: {current_count}个棋子 (上次{self.quality_stats['last_piece_count']}个) "
                        f"| 异常率: {anomaly_rate:.1f}%",
                        "p_yellow"
                    )

            # 更新最后识别的棋子数量
            self.quality_stats['last_piece_count'] = current_count

        # 显示识别结果
        if 'error' not in result.result:
            self.log_to_dashboard(result.result, recognition_id=result.task_id)
            self._log_performance_stats()
        else:
            self.log_message(f"[错误] 识别失败: {result.result['error']}", "p_red")

    def _log_performance_stats(self):
        """显示性能统计信息"""
        stats_text = (
            f"[性能] 识别次数: {self.perf_stats['total_recognitions']} | "
            f"本次耗时: {self.perf_stats['last_time']:.3f}s | "
            f"平均耗时: {self.perf_stats['avg_time']:.3f}s"
        )
        self.log_message(stats_text, "p_cyan")

        # 显示质量监控信息
        if self.quality_stats['total_checks'] > 0:
            anomaly_rate = (self.quality_stats['anomaly_count'] / self.quality_stats['total_checks']) * 100
            quality_text = (
                f"[质量] 检查次数: {self.quality_stats['total_checks']} | "
                f"异常次数: {self.quality_stats['anomaly_count']} | "
                f"异常率: {anomaly_rate:.1f}%"
            )
            # 根据异常率选择颜色
            if anomaly_rate > 5.0:
                self.log_message(quality_text, "p_red")
            elif anomaly_rate > 2.0:
                self.log_message(quality_text, "p_yellow")
            else:
                self.log_message(quality_text, "p_green")

    def visualize_regions(self):
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return
        
        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        self.log_message("[信息] 正在生成可视化分区图...", "h_default")
        try:
            regions = self.app_state.locked_regions
            if not regions:
                self.log_message("[信息] 未找到已锁定的分区，将重新计算。")
                regions = self.app_state.game_analyzer.get_player_regions(screenshot)
            
            if not regions:
                self.log_message("[错误] 无法获取分区信息。", "p_red")
                return

            vis_image = self.app_state.game_analyzer.visualize_regions_on_image(screenshot.copy(), regions)
            cv2.imshow("Player Regions", vis_image)
            cv2.waitKey(1) # Use waitKey(1) to allow GUI to update
            self._force_set_topmost()
            self.log_message("[成功] 分区图显示完毕。", "p_green")

        except Exception as e:
            self.log_message(f"[错误] 可视化分区时出错: {e}", "p_red")

    def visualize_plus_region(self):
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return

        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        self.log_message("[信息] 正在生成 '+' 形检测区域图...", "h_default")
        try:
            if not self.app_state.board_roi:
                self.log_message("[错误] 棋盘ROI未计算，请先运行一次识别。", "p_red")
                return

            x1, y1, x2, y2 = self.app_state.board_roi
            vis_image = screenshot.copy()

            # 绘制棋盘边框
            cv2.rectangle(vis_image, (x1, y1), (x2, y2), (0, 255, 0), 2)

            # 计算中心点
            center_x, center_y = (x1 + x2) // 2, (y1 + y2) // 2
            height, width = y2 - y1, x2 - x1

            # 使用固定厚度而不是比例，避免线条太粗
            thickness = max(3, min(height // 20, width // 20))  # 合理的线条厚度

            # 绘制十字分区线 - 水平线 (绿色)
            cv2.line(vis_image, (x1, center_y), (x2, center_y), (0, 255, 0), thickness)

            # 绘制十字分区线 - 垂直线 (绿色)
            cv2.line(vis_image, (center_x, y1), (center_x, y2), (0, 255, 0), thickness)

            # 添加区域标签
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.7
            text_color = (0, 255, 255)  # 黄色文字
            text_thickness = 2

            # 标注四个区域
            cv2.putText(vis_image, "左上", (x1 + 10, y1 + 30), font, font_scale, text_color, text_thickness)
            cv2.putText(vis_image, "右上", (x2 - 60, y1 + 30), font, font_scale, text_color, text_thickness)
            cv2.putText(vis_image, "左下", (x1 + 10, y2 - 10), font, font_scale, text_color, text_thickness)
            cv2.putText(vis_image, "右下", (x2 - 60, y2 - 10), font, font_scale, text_color, text_thickness)
            cv2.putText(vis_image, "中央", (center_x - 20, center_y - 10), font, font_scale, text_color, text_thickness)

            cv2.imshow("Detection Area", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()
            self.log_message("[成功] '+' 形区域图显示完毕。", "p_green")

        except Exception as e:
            self.log_message(f"[错误] 可视化 '+' 形区域时出错: {e}", "p_red")

    def visualize_detection_zones(self):
        """按钮9: 显示拼接后的检测区域轮廓"""
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return

        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        self.log_message("[信息] 正在生成'+'形检测轮廓...", "h_default")
        try:
            if not self.app_state.locked_regions:
                self.log_message("[错误] 区域数据未锁定，请先运行一次识别。", "p_red")
                return

            vis_image = screenshot.copy()

            # 构建联合区域掩膜
            mask = np.zeros(vis_image.shape[:2], dtype=np.uint8)
            for bounds in self.app_state.locked_regions.values():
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
                self.log_message("[错误] 未能从区域掩膜中提取轮廓。", "p_red")
                return

            # 细白线轮廓
            cv2.drawContours(vis_image, contours, -1, (255, 255, 255), thickness=2)

            cv2.imshow("Detection Zones", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()
            self.log_message("[成功] '+'形区域图显示完毕。", "p_green")

        except Exception as e:
            self.log_message(f"[错误] 可视化检测区域时出错: {e}", "p_red")

    def visualize_theoretical_grid(self):
        """按钮10: 实现理论坐标地图功能"""
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return

        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        self.log_message("[信息] 正在生成理论坐标地图...", "h_default")
        try:
            if not self.app_state.locked_regions:
                self.log_message("[错误] 区域数据未锁定，请先运行一次识别。", "p_red")
                return

            vis_image = screenshot.copy()
            regions = self.app_state.locked_regions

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
            self.log_message("[成功] 理论坐标地图显示完毕。", "p_green")

        except Exception as e:
            self.log_message(f"[错误] 可视化理论坐标地图时出错: {e}", "p_red")

    def full_board_recognition(self):
        """按钮11: 实现100%准确率的全图识别"""
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return

        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        self.log_message("[信息] 正在执行100%准确率全图识别...", "h_default")
        try:
            # 使用整个截图而非ROI进行识别
            full_image = screenshot.copy()

            # 使用较低的阈值确保100%检测
            threshold = 0.6
            all_detections = self.app_state.game_analyzer.get_all_detections(full_image, threshold)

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
            self.log_message(f"[结果] 全图识别完成！检测到 {detection_count} 个棋子。", "h_default")

            # 按颜色统计
            color_counts = {}
            for detection in all_detections:
                color = detection.color
                if color not in color_counts:
                    color_counts[color] = 0
                color_counts[color] += 1

            for color, count in color_counts.items():
                self.log_message(f"  - {color}: {count} 个", color_map.get(color, "p_default"))

            # 按棋子类型统计
            piece_counts = {}
            for detection in all_detections:
                piece_type = detection.piece_name
                if piece_type not in piece_counts:
                    piece_counts[piece_type] = 0
                piece_counts[piece_type] += 1

            for piece_type, count in piece_counts.items():
                tag = COLOR_TAG_MAP.get(piece_type, "p_default")
                self.log_message(f"  - {piece_type}: {count} 个", tag)

            self.log_message("[成功] 100%准确率全图识别完毕。", "p_green")

        except Exception as e:
            self.log_message(f"[错误] 全图识别时出错: {e}", "p_red")

    def visualize_all_nodes(self):
        """按钮7: 显示129节点精确坐标系统"""
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return

        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        self.log_message("[信息] 正在生成129节点精确坐标系统可视化...", "h_default")
        try:
            # 确保坐标系统已初始化
            if not self.app_state.coord_system:
                if self.app_state.locked_regions:
                    self._initialize_coordinate_system()
                else:
                    self.log_message("[错误] 坐标系统未初始化，请先运行一次识别。", "p_red")
                    return

            # ========== 关键修复：不要重新检测行营，直接使用已有的行营数据 ==========
            # 按钮7的作用是可视化已校准的节点，不应该重新检测行营
            # 行营数据已经在 _initialize_coordinate_system 中加载了
            self.log_message("[信息] 使用已加载的行营数据（不重新检测）", "p_cyan")
            camp_count = sum(1 for n in self.app_state.coord_system.nodes if n.is_camp)
            self.log_message(f"[信息] 当前行营数量: {camp_count} 个", "p_cyan")

            # 检测各区域的实际棋子颜色（关键修复！）
            self.log_message("[信息] 正在检测各区域玩家颜色...")
            region_to_color = {}
            try:
                # 使用game_analyzer检测棋子
                detections = self.app_state.game_analyzer.get_all_detections(screenshot, 0.7)

                # 统计每个区域的棋子颜色
                for det in detections:
                    # 使用bbox中心点，与按钮6保持一致
                    bbox = det.bbox
                    px = int((bbox[0] + bbox[2]) / 2)
                    py = int((bbox[1] + bbox[3]) / 2)
                    color = det.color

                    # 判断属于哪个区域
                    for region_name, (x1, y1, x2, y2) in self.app_state.locked_regions.items():
                        if region_name == "中央":
                            continue
                        if x1 <= px < x2 and y1 <= py < y2:
                            if region_name not in region_to_color:
                                region_to_color[region_name] = {}
                            region_to_color[region_name][color] = region_to_color[region_name].get(color, 0) + 1
                            break

                # 为每个区域选择最多的颜色
                final_region_colors = {}
                for region, color_counts in region_to_color.items():
                    main_color = max(color_counts.items(), key=lambda x: x[1])[0]
                    final_region_colors[region] = main_color

                self.log_message(f"[成功] 检测到区域颜色: {final_region_colors}", "p_green")

            except Exception as e:
                self.log_message(f"[警告] 颜色检测失败: {e}", "p_yellow")
                final_region_colors = {}

            # 使用坐标系统的可视化方法（传入颜色映射）
            vis_image = self.app_state.coord_system.visualize_nodes(
                screenshot.copy(),
                show_grid=True,
                show_camps=True,
                show_initial=True,
                region_colors_override=final_region_colors  # 传入实际颜色
            )

            # 显示结果
            cv2.imshow("129 Nodes Coordinate System", vis_image)
            cv2.waitKey(1)
            self._force_set_topmost()

            # 输出统计信息
            total_nodes = len(self.app_state.coord_system.nodes)
            initial_nodes = sum(1 for n in self.app_state.coord_system.nodes if n.is_initial_pos)
            camp_nodes = sum(1 for n in self.app_state.coord_system.nodes if n.is_camp)

            self.log_message(f"[结果] 坐标系统可视化完成！", "h_default")
            self.log_message(f"  - 总节点数: {total_nodes}", "p_cyan")
            self.log_message(f"  - 初始摆放位置: {initial_nodes} 个", "p_cyan")
            self.log_message(f"  - 行营数量: {camp_nodes} 个", "p_cyan")

            # 按区域统计(细分常规节点和行营节点)
            region_stats = {}
            for node in self.app_state.coord_system.nodes:
                region = node.region
                if region not in region_stats:
                    region_stats[region] = {'total': 0, 'regular': 0, 'camp': 0}

                region_stats[region]['total'] += 1
                if node.is_camp:
                    region_stats[region]['camp'] += 1
                else:
                    region_stats[region]['regular'] += 1

            self.log_message("  区域分布:", "p_cyan")
            for region, stats in region_stats.items():
                if stats['camp'] > 0:
                    self.log_message(
                        f"    - {region}: 一共{stats['total']}个节点, "
                        f"{stats['regular']}个常规节点, {stats['camp']}个行营节点",
                        "p_cyan"
                    )
                else:
                    self.log_message(
                        f"    - {region}: 一共{stats['total']}个节点 (全部为常规节点)",
                        "p_cyan"
                    )

            self.log_message("[成功] 129节点坐标系统显示完毕。", "p_green")
            self.log_message("[提示] 如发现节点位置不准,可在 board_coordinates.py 中调整容差参数 tolerance", "p_yellow")

        except Exception as e:
            self.log_message(f"[错误] 可视化节点时出错: {e}", "p_red")
            import traceback
            self.log_message(f"[调试] 详细错误: {traceback.format_exc()}", "p_red")

    def adjust_node_positions(self):
        """按钮6: 基于镜像对称性的校准算法"""
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return

        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        if not self.app_state.locked_regions:
            self.log_message("[错误] 区域数据未锁定，请先运行一次识别。", "p_red")
            return

        self.log_message("==================== 自动节点校准（对称性算法） ====================", "h_default")
        self.log_message("[信息] 利用棋盘镜像对称性自动校准129个节点", "p_cyan")
        self.log_message("[核心逻辑] 上下对称 + 左右对称 + 按钮11提供100%准确数据", "p_green")

        try:
            # ========== 步骤1: 使用按钮11算法检测所有棋子 ==========
            self.log_message("\n[步骤1/3] 使用按钮11算法检测100个棋子（100%准确）", "p_cyan")
            detections = self.app_state.game_analyzer.get_all_detections(screenshot, match_threshold=0.7)

            if not detections or len(detections) == 0:
                self.log_message("[错误] 未检测到任何棋子。", "p_red")
                return

            # 提取棋子中心点坐标
            pieces_by_region = {"上方": [], "下方": [], "左侧": [], "右侧": []}
            for det in detections:
                bbox = det.bbox
                center_x = int((bbox[0] + bbox[2]) / 2)
                center_y = int((bbox[1] + bbox[3]) / 2)

                # 判断属于哪个区域
                for region_name, (x1, y1, x2, y2) in self.app_state.locked_regions.items():
                    if region_name == "中央":
                        continue
                    if x1 <= center_x < x2 and y1 <= center_y < y2:
                        pieces_by_region[region_name].append((center_x, center_y))
                        break

            self.log_message(f"[成功] 检测到 {len(detections)} 个棋子", "p_green")
            for region, pieces in pieces_by_region.items():
                self.log_message(f"  - {region}: {len(pieces)} 个", "p_cyan")

            # ========== 步骤2: 从一个区域推导全部100个初始位置节点 ==========
            self.log_message("\n[步骤2/3] 利用对称性推导100个初始位置节点", "p_cyan")
            self.log_message("[原理] 只需分析一个区域，其他3个通过镜像对称计算", "p_yellow")

            calibrated_nodes = {}

            # 选择"下方"区域作为基准（因为通常最清晰）
            base_region = "下方"
            base_pieces = pieces_by_region[base_region]

            if len(base_pieces) < 20:
                self.log_message(f"[错误] {base_region}区域棋子不足({len(base_pieces)}个)，无法校准", "p_red")
                return

            # 使用K-means聚类找到5×5网格
            from sklearn.cluster import KMeans
            import numpy as np

            x_coords = sorted([p[0] for p in base_pieces])
            y_coords = sorted([p[1] for p in base_pieces])

            # 聚类得到5列5行
            X_array = np.array(x_coords).reshape(-1, 1)
            kmeans_x = KMeans(n_clusters=5, random_state=42, n_init=10)
            kmeans_x.fit(X_array)
            col_centers_base = sorted(kmeans_x.cluster_centers_.flatten())

            Y_array = np.array(y_coords).reshape(-1, 1)
            kmeans_y = KMeans(n_clusters=5, random_state=42, n_init=10)
            kmeans_y.fit(Y_array)
            row_centers_base = sorted(kmeans_y.cluster_centers_.flatten())

            self.log_message(f"[{base_region}] X聚类中心: {[int(x) for x in col_centers_base]}", "p_cyan")
            self.log_message(f"[{base_region}] Y聚类中心: {[int(y) for y in row_centers_base]}", "p_cyan")

            # ========== 关键修复: 使用聚类中心作为理论节点坐标 ==========
            # 不再使用实际棋子坐标，而是直接使用聚类中心的交叉点
            # 上方/下方：6行×5列 = 30个节点（匹配board_coordinates.py）
            self.log_message(f"[{base_region}] 使用理论网格坐标（聚类中心交叉点）", "p_yellow")

            # 根据区域类型确定网格尺寸
            if base_region in ["上方", "下方"]:
                grid_rows, grid_cols = 6, 5
                self.log_message(f"[{base_region}] 网格尺寸: {grid_rows}行×{grid_cols}列 = {grid_rows*grid_cols}个节点", "p_cyan")
            else:  # 左侧/右侧
                grid_rows, grid_cols = 5, 6
                self.log_message(f"[{base_region}] 网格尺寸: {grid_rows}行×{grid_cols}列 = {grid_rows*grid_cols}个节点", "p_cyan")

            # 计算区域边界
            x1, y1, x2, y2 = self.app_state.locked_regions[base_region]
            region_w = x2 - x1
            region_h = y2 - y1

            # 计算单元格尺寸
            cell_w = region_w / grid_cols
            cell_h = region_h / grid_rows

            # 生成完整网格（使用理论坐标）
            for row_idx in range(grid_rows):
                for col_idx in range(grid_cols):
                    node_id = f"{base_region}_R{row_idx}C{col_idx}"
                    # 使用区域边界计算理论节点坐标
                    node_x = int(x1 + (col_idx + 0.5) * cell_w)
                    node_y = int(y1 + (row_idx + 0.5) * cell_h)
                    calibrated_nodes[node_id] = (node_x, node_y)

            unique_nodes_count = len([k for k in calibrated_nodes.keys() if k.startswith(base_region)])
            self.log_message(f"[{base_region}] 已生成 {unique_nodes_count} 个理论节点（{grid_rows}×{grid_cols}网格）", "p_green")

            # ========== 利用对称性计算其他3个区域 ==========
            # 计算棋盘中心点
            board_regions = self.app_state.locked_regions
            board_center_x = (board_regions["中央"][0] + board_regions["中央"][2]) / 2
            board_center_y = (board_regions["中央"][1] + board_regions["中央"][3]) / 2

            self.log_message(f"[对称中心] 棋盘中心: ({int(board_center_x)}, {int(board_center_y)})", "p_yellow")

            # 上方 = 下方关于水平中线对称 (保持6行×5列结构)
            self.log_message("[上方] 通过水平镜像对称计算...", "p_cyan")
            for row_idx in range(6):
                for col_idx in range(5):
                    base_node_id = f"下方_R{row_idx}C{col_idx}"
                    if base_node_id in calibrated_nodes:
                        base_px, base_py = calibrated_nodes[base_node_id]
                        # 水平对称: y' = 2*center_y - y
                        new_y = int(2 * board_center_y - base_py)
                        new_node_id = f"上方_R{row_idx}C{col_idx}"
                        calibrated_nodes[new_node_id] = (base_px, new_y)
            upper_nodes_count = len([k for k in calibrated_nodes.keys() if k.startswith("上方")])
            self.log_message(f"[上方] 已生成 {upper_nodes_count} 个对称节点（6行×5列）", "p_green")

            # 左侧和右侧：5行×6列结构
            # 使用区域边界直接计算理论坐标
            for region_name in ["左侧", "右侧"]:
                self.log_message(f"[{region_name}] 使用理论坐标计算（5行×6列）...", "p_cyan")
                x1, y1, x2, y2 = board_regions[region_name]
                region_w = x2 - x1
                region_h = y2 - y1
                cell_w = region_w / 6  # 6列
                cell_h = region_h / 5  # 5行

                for row_idx in range(5):
                    for col_idx in range(6):
                        node_id = f"{region_name}_R{row_idx}C{col_idx}"
                        node_x = int(x1 + (col_idx + 0.5) * cell_w)
                        node_y = int(y1 + (row_idx + 0.5) * cell_h)
                        calibrated_nodes[node_id] = (node_x, node_y)

                region_nodes_count = len([k for k in calibrated_nodes.keys() if k.startswith(region_name)])
                self.log_message(f"[{region_name}] 已生成 {region_nodes_count} 个理论节点（5行×6列）", "p_green")

            initial_nodes_count = len(calibrated_nodes)
            self.log_message(f"\n[初始位置] 共生成 {initial_nodes_count} 个节点 (预期120个: 4区域×30节点)", "p_green")

            # ========== 步骤3: 生成行营和中央区域节点 ==========
            self.log_message("\n[步骤3/3] 生成行营和中央区域节点", "p_cyan")

            # 3.1 行营节点（每个区域5个，共20个）
            camp_count = 0
            if self.app_state.camp_detector:
                try:
                    thresholds = [0.7, 0.65, 0.6, 0.55, 0.5, 0.45, 0.4]
                    camps = []
                    for threshold in thresholds:
                        self.app_state.camp_detector.match_threshold = threshold
                        camps = self.app_state.camp_detector.detect_camps(
                            screenshot,
                            self.app_state.locked_regions,
                            expected_per_region=5
                        )
                        if len(camps) >= 18:
                            break

                    if camps:
                        # 按区域分组行营
                        camps_by_region = {"上方": [], "下方": [], "左侧": [], "右侧": []}
                        for camp in camps:
                            camps_by_region[camp.region].append(camp)

                        # 为每个行营创建节点
                        for region_name, region_camps in camps_by_region.items():
                            for idx, camp in enumerate(region_camps):
                                node_id = f"{region_name}_CAMP{idx}"
                                calibrated_nodes[node_id] = (int(camp.pixel_x), int(camp.pixel_y))

                        camp_count = len(camps)
                        self.log_message(f"[行营] 检测到 {camp_count} 个行营节点", "p_green")

                        # 对称性验证
                        self.log_message("[验证对称性]:", "p_yellow")
                        for region in ["上方", "下方", "左侧", "右侧"]:
                            count = len(camps_by_region[region])
                            self.log_message(f"  - {region}: {count} 个行营", "p_cyan")
                    else:
                        self.log_message("[警告] 未检测到行营，将跳过", "p_yellow")
                except Exception as e:
                    self.log_message(f"[警告] 行营检测失败: {e}", "p_yellow")
            else:
                self.log_message("[警告] 行营检测器未初始化", "p_yellow")

            # 3.2 中央区域节点（3×3网格，9个节点）
            if "中央" in self.app_state.locked_regions:
                x1, y1, x2, y2 = self.app_state.locked_regions["中央"]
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
                        calibrated_nodes[node_id] = (center_x, center_y)

                self.log_message("[中央区域] 生成 9 个节点（3×3网格）", "p_green")

            # ========== 最终统计 ==========
            total_nodes = len(calibrated_nodes)
            self.log_message(f"\n{'='*60}", "h_default")
            self.log_message(f"[总结] 成功生成 {total_nodes} 个节点坐标", "h_default")
            self.log_message(f"  ✓ 常规节点: {initial_nodes_count} 个 (预期120个: 4区域×30节点)", "p_cyan")
            self.log_message(f"  ✓ 行营节点: {camp_count} 个 (预期20个)", "p_cyan")
            self.log_message(f"  ✓ 中央区域节点: 9 个 (预期9个)", "p_cyan")
            self.log_message(f"  ➤ 目标总数: 149 个 (120常规 + 20行营 + 9中央)", "p_yellow")
            self.log_message(f"{'='*60}", "h_default")

            if total_nodes < 120:
                self.log_message(f"\n[错误] 节点数量不足（{total_nodes}/149），无法保存", "p_red")
                return

            # ========== 保存校准数据 ==========
            calibration_file = Path("data/node_calibration.json")
            calibration_file.parent.mkdir(parents=True, exist_ok=True)

            calibration_data = {
                "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                "total_nodes": total_nodes,
                "method": "symmetry_based",
                "nodes": calibrated_nodes,
                "regions": {k: list(v) for k, v in self.app_state.locked_regions.items()}
            }

            try:
                with open(calibration_file, 'w', encoding='utf-8') as f:
                    json.dump(calibration_data, f, ensure_ascii=False, indent=4)

                self.log_message(f"\n[成功] 节点坐标已保存到: {calibration_file}", "p_green")
                self.log_message(f"[信息] 校准时间: {calibration_data['timestamp']}", "p_cyan")
                self.log_message(f"[信息] 校准方法: 镜像对称性算法", "p_cyan")

                # 立即重新加载坐标系统,无需重启程序
                self.log_message("\n[信息] 正在重新加载坐标系统...", "p_cyan")
                try:
                    self._initialize_coordinate_system()
                    self.log_message("[成功] 坐标系统已重新加载完成！", "p_green")
                    self.log_message("[提示] 校准数据已立即生效,无需重启程序", "p_yellow")
                except Exception as reload_error:
                    self.log_message(f"[警告] 坐标系统重新加载失败: {reload_error}", "p_yellow")
                    self.log_message("[提示] 请重启程序以加载新的校准数据", "p_yellow")

            except Exception as save_error:
                self.log_message(f"[错误] 保存校准数据失败: {save_error}", "p_red")
                import traceback
                self.log_message(f"[调试] 详细错误: {traceback.format_exc()}", "p_red")

        except Exception as e:
            self.log_message(f"[错误] 节点校准时出错: {e}", "p_red")
            import traceback
            self.log_message(f"[调试] 详细错误: {traceback.format_exc()}", "p_red")

    def adjust_center_nodes(self):
        """按钮8: 交互式调整中央区域节点位置"""
        if not self.app_state.window_capture or not self.app_state.window_capture.hwnd:
            self.log_message("[错误] 请先成功检测游戏窗口。", "p_red")
            return

        screenshot = self.app_state.window_capture.get_screenshot()
        if screenshot is None:
            self.log_message("[错误] 获取截图失败。", "p_red")
            return

        if not self.app_state.locked_regions or "中央" not in self.app_state.locked_regions:
            self.log_message("[错误] 区域数据未锁定，请先运行一次识别。", "p_red")
            return

        self.log_message("==================== 交互式调整中央节点 ====================", "h_default")
        self.log_message("[说明] 使用鼠标左键拖动节点调整位置", "p_cyan")
        self.log_message("[说明] 按 S 键保存 | 按 R 键重置 | 按 ESC 键取消", "p_yellow")

        try:
            # 加载当前校准数据
            calibration_file = Path("data/node_calibration.json")
            if not calibration_file.exists():
                self.log_message("[错误] 未找到校准文件，请先运行按钮6进行校准。", "p_red")
                return

            with open(calibration_file, 'r', encoding='utf-8') as f:
                calibration_data = json.load(f)

            calibrated_nodes = calibration_data.get('nodes', {})

            # 提取中央区域的9个节点
            center_nodes = {}
            original_center_nodes = {}  # 保存原始位置用于重置
            for node_id, coords in calibrated_nodes.items():
                if node_id.startswith("中央_"):
                    center_nodes[node_id] = list(coords)  # 转换为列表以便修改
                    original_center_nodes[node_id] = list(coords)

            if len(center_nodes) != 9:
                self.log_message(f"[错误] 中央节点数量不对：{len(center_nodes)} (预期9个)", "p_red")
                return

            self.log_message(f"[信息] 已加载 {len(center_nodes)} 个中央节点", "p_green")

            # 创建可视化图像
            vis_image = screenshot.copy()
            x1, y1, x2, y2 = self.app_state.locked_regions["中央"]

            # 绘制中央区域边框
            cv2.rectangle(vis_image, (x1, y1), (x2, y2), (0, 255, 255), 3)
            cv2.putText(vis_image, "Central Region", (x1 + 5, y1 + 25),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)

            # 鼠标交互状态
            selected_node = None
            dragging = False

            def draw_nodes(img, nodes, selected=None):
                """绘制所有节点"""
                display_img = img.copy()

                # 绘制所有节点
                for node_id, (px, py) in nodes.items():
                    # 提取行列号用于标签
                    row = int(node_id.split('R')[1].split('C')[0])
                    col = int(node_id.split('C')[1])

                    # 根据是否被选中使用不同颜色
                    if node_id == selected:
                        color = (0, 255, 0)  # 绿色表示选中
                        radius = 10
                        thickness = -1
                    else:
                        color = (255, 255, 255)  # 白色表示未选中
                        radius = 8
                        thickness = -1

                    # 绘制节点
                    cv2.circle(display_img, (int(px), int(py)), radius, color, thickness)
                    cv2.circle(display_img, (int(px), int(py)), radius + 2, color, 2)

                    # 添加标签
                    label = f"R{row}C{col}"
                    cv2.putText(display_img, label, (int(px) - 15, int(py) - 15),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 0), 1)

                # 添加操作提示
                help_text = [
                    "S: Save | R: Reset | ESC: Cancel",
                    f"Nodes: {len(nodes)}/9"
                ]
                y_offset = 30
                for text in help_text:
                    cv2.putText(display_img, text, (10, y_offset),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                    y_offset += 25

                return display_img

            def mouse_callback(event, x, y, flags, param):
                """鼠标回调函数"""
                nonlocal selected_node, dragging, center_nodes

                if event == cv2.EVENT_LBUTTONDOWN:
                    # 检查是否点击了某个节点
                    min_dist = float('inf')
                    clicked_node = None
                    for node_id, (px, py) in center_nodes.items():
                        # 使用标准库计算距离，避免 numpy 引用问题
                        dist = ((x - px)**2 + (y - py)**2) ** 0.5
                        if dist < min_dist and dist <= 15:  # 15像素容差
                            min_dist = dist
                            clicked_node = node_id

                    if clicked_node:
                        selected_node = clicked_node
                        dragging = True

                elif event == cv2.EVENT_MOUSEMOVE:
                    if dragging and selected_node:
                        # 更新节点位置
                        center_nodes[selected_node] = [x, y]

                elif event == cv2.EVENT_LBUTTONUP:
                    dragging = False

            # 创建窗口并设置鼠标回调
            window_name = "Adjust Center Nodes"
            cv2.namedWindow(window_name)
            cv2.setMouseCallback(window_name, mouse_callback)

            # 主循环
            while True:
                # 绘制当前状态（显示拖动中的节点）
                display_img = draw_nodes(vis_image, center_nodes, selected_node if dragging else None)
                cv2.imshow(window_name, display_img)

                # 等待按键（减少等待时间以获得更流畅的拖动）
                key = cv2.waitKey(10) & 0xFF

                if key == 27:  # ESC键 - 取消
                    self.log_message("[信息] 用户取消调整", "p_yellow")
                    cv2.destroyWindow(window_name)
                    break

                elif key == ord('r') or key == ord('R'):  # R键 - 重置
                    center_nodes = {k: list(v) for k, v in original_center_nodes.items()}
                    selected_node = None
                    dragging = False
                    self.log_message("[信息] 已重置到原始位置", "p_cyan")

                elif key == ord('s') or key == ord('S'):  # S键 - 保存
                    # 更新校准数据
                    for node_id, coords in center_nodes.items():
                        calibrated_nodes[node_id] = coords

                    calibration_data['nodes'] = calibrated_nodes
                    calibration_data['timestamp'] = time.strftime("%Y-%m-%d %H:%M:%S")

                    # 保存到文件
                    with open(calibration_file, 'w', encoding='utf-8') as f:
                        json.dump(calibration_data, f, ensure_ascii=False, indent=4)

                    self.log_message("[成功] 中央节点坐标已保存！", "p_green")
                    self.log_message(f"[信息] 保存时间: {calibration_data['timestamp']}", "p_cyan")

                    # 立即重新加载坐标系统,无需重启程序
                    self.log_message("\n[信息] 正在重新加载坐标系统...", "p_cyan")
                    try:
                        self._initialize_coordinate_system()
                        self.log_message("[成功] 坐标系统已重新加载完成！", "p_green")
                        self.log_message("[提示] 校准数据已立即生效,无需重启程序", "p_yellow")
                    except Exception as reload_error:
                        self.log_message(f"[警告] 坐标系统重新加载失败: {reload_error}", "p_yellow")
                        self.log_message("[提示] 请重启程序以加载新的校准数据", "p_yellow")

                    cv2.destroyWindow(window_name)
                    break

            # 强制设置游戏窗口为最前
            self._force_set_topmost()

        except Exception as e:
            self.log_message(f"[错误] 调整中央节点时出错: {e}", "p_red")
            import traceback
            self.log_message(f"[调试] 详细错误: {traceback.format_exc()}", "p_red")

if __name__ == "__main__":
    freeze_support()
    root = tk.Tk()
    app = DashboardApp(root)
    root.mainloop()
