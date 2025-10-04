from pathlib import Path

class AppConfig:
    """应用配置管理"""

    def __init__(self):
        self.templates_dir = "vision/new_templates"
        self.regions_file = Path("data/regions.json")
        self.process_name = "JunQiRpg.exe"
        self.title_substring = "四国军棋"
        self.recognition_threshold = 0.8
        self.continuous_interval = 1.0

    @property
    def regions_file_exists(self) -> bool:
        """检查区域文件是否存在"""
        return self.regions_file.exists()

    def ensure_data_dir(self):
        """确保数据目录存在"""
        self.regions_file.parent.mkdir(parents=True, exist_ok=True)