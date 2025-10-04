from typing import Optional, Dict, Any, List
from game_model import BoardState, PieceTracker, GameLogicEngine, GameEvent
import time
import json
from pathlib import Path

class GameStateService:
    """游戏状态管理服务 - 负责状态跟踪和事件分析"""

    def __init__(self, log_manager):
        """初始化游戏状态服务"""
        self.log_manager = log_manager
        self.piece_tracker = PieceTracker()
        self.logic_engine = GameLogicEngine()
        self.prev_state: Optional[BoardState] = None
        self.curr_state: Optional[BoardState] = None

    def update_state(self, report: Dict[str, Any]) -> List[GameEvent]:
        """更新游戏状态并返回事件列表"""
        # 将报告转换为BoardState对象
        new_state = self._dict_to_board_state(report)

        # 更新状态
        self.curr_state = self.piece_tracker.update_state(self.prev_state, new_state)

        # 比较状态并生成事件
        events = []
        if self.prev_state:
            events = self.logic_engine.compare_states(self.prev_state, self.curr_state)

        # 记录事件
        self.log_manager.log_game_events(events)

        # 更新前一个状态
        self.prev_state = self.curr_state

        return events

    def _dict_to_board_state(self, report_dict: Dict[str, Any]) -> BoardState:
        """将分析器的字典结果转换为BoardState对象"""
        board_state = BoardState(timestamp=time.time())

        # 从report_items中提取棋子信息
        report_items = report_dict.get('report_items', [])

        for item in report_items:
            if item.get('type') == 'piece_line':
                pieces = item.get('pieces', [])
                for piece_info in pieces:
                    # 获取棋子信息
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

    def reset_state(self):
        """重置状态"""
        self.prev_state = None
        self.curr_state = None
        self.piece_tracker = PieceTracker()

    def get_current_state(self) -> Optional[BoardState]:
        """获取当前状态"""
        return self.curr_state

    def get_previous_state(self) -> Optional[BoardState]:
        """获取前一个状态"""
        return self.prev_state

    def has_initial_state(self) -> bool:
        """是否有初始状态"""
        return self.prev_state is not None

    def export_state(self, file_path: str):
        """导出当前状态到文件"""
        if not self.curr_state:
            return False

        try:
            state_data = {
                'timestamp': self.curr_state.timestamp,
                'pieces': []
            }

            for piece in self.curr_state.pieces.values():
                piece_data = {
                    'name': piece.name,
                    'color': piece.color,
                    'player_pos': piece.player_pos,
                    'board_coords': piece.board_coords
                }
                state_data['pieces'].append(piece_data)

            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(state_data, f, ensure_ascii=False, indent=2)

            return True
        except Exception as e:
            self.log_manager.log_error(f"导出状态失败: {e}")
            return False

    def get_pieces_by_player(self) -> Dict[str, List]:
        """按玩家获取棋子统计"""
        if not self.curr_state:
            return {}

        player_pieces = {}
        for piece in self.curr_state.pieces.values():
            player = piece.player_pos
            if player not in player_pieces:
                player_pieces[player] = []
            player_pieces[player].append(piece)

        return player_pieces

    def get_piece_count_by_type(self) -> Dict[str, int]:
        """获取棋子类型统计"""
        if not self.curr_state:
            return {}

        piece_counts = {}
        for piece in self.curr_state.pieces.values():
            piece_type = piece.name
            if piece_type not in piece_counts:
                piece_counts[piece_type] = 0
            piece_counts[piece_type] += 1

        return piece_counts