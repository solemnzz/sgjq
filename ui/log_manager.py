import tkinter as tk
from tkinter import ttk, scrolledtext
from typing import Dict, Any, List, Optional
from game_model import GameEvent
import time
from utils.constants import COLOR_TAG_MAP

class LogManager:
    """日志管理器 - 负责所有日志显示和格式化"""

    def __init__(self, parent_widget: tk.Widget):
        """初始化日志管理器"""
        self.parent_widget = parent_widget
        self._setup_ui()

    def _setup_ui(self):
        """设置UI界面"""
        # 创建信息框架
        self.info_frame = ttk.Frame(self.parent_widget, height=650)
        self.info_frame.pack(fill="both", expand=True)
        self.info_frame.pack_propagate(False)

        # 创建文本显示区域
        self.info_text = scrolledtext.ScrolledText(
            self.info_frame,
            wrap=tk.WORD,
            state='disabled',
            font=("Microsoft YaHei", 10),
            bg="#F0F0F0",
            fg="black"
        )
        self.info_text.pack(fill="both", expand=True, padx=5, pady=5)

        # 配置颜色标签
        self._setup_tags()

    def _setup_tags(self):
        """设置文本标签样式"""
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

    def log_message(self, message: str, tag: str = None):
        """记录普通日志消息"""
        self.info_text.config(state='normal')
        self.info_text.insert(tk.END, message + "\n", tag)
        self.info_text.see(tk.END)
        self.info_text.config(state='disabled')

    def log_header(self, message: str):
        """记录标题消息"""
        self.log_message(message, "h_default")

    def log_error(self, message: str):
        """记录错误消息"""
        self.log_message(message, "p_red")

    def log_success(self, message: str):
        """记录成功消息"""
        self.log_message(message, "p_green")

    def log_info(self, message: str, tag: str = None):
        """记录信息消息"""
        if tag is None:
            tag = "p_cyan"
        self.log_message(message, tag)

    def log_to_dashboard(self, report: Dict[str, Any], recognition_id: str = None):
        """记录分析报告"""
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

    def log_game_events(self, events: List[GameEvent]):
        """记录游戏事件"""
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

    def get_frame(self) -> ttk.Frame:
        """获取信息框架"""
        return self.info_frame