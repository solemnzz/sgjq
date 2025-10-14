"""
棋盘坐标系统配置文件
用于调节节点位置计算和匹配精度
"""

# ==============================================================================
# 节点位置计算配置
# ==============================================================================

class CoordinateConfig:
    """坐标系统配置类"""

    # ------------------------------
    # 像素坐标映射配置
    # ------------------------------

    # 容差范围(像素) - 用于将识别到的棋子坐标映射到最近节点
    # 默认值: 20像素
    # 说明: 增大此值可以提高容错率,但可能导致误匹配
    #       减小此值可以提高精确度,但可能导致识别失败
    # 建议范围: 10-30像素
    PIXEL_TO_NODE_TOLERANCE = 20

    # 行营检测容差(像素)
    # 默认值: 30像素
    # 说明: 检测到的行营中心点与节点坐标的最大允许距离
    CAMP_DETECTION_TOLERANCE = 30

    # ------------------------------
    # 节点位置微调配置
    # ------------------------------

    # 是否启用位置微调
    # 说明: 启用后会根据下面的偏移量微调所有节点的像素坐标
    ENABLE_POSITION_ADJUSTMENT = False

    # 全局偏移量 (px, py)
    # 说明: 将所有节点向右移动px像素,向下移动py像素
    # 用法: 如果发现所有节点都偏移了固定距离,可以在这里修正
    # 示例: GLOBAL_OFFSET = (2, -3) 表示向右移2像素,向上移3像素
    GLOBAL_OFFSET = (0, 0)

    # 按区域的偏移量 (单位:像素)
    # 说明: 可以针对每个区域设置不同的偏移量
    # 用法: 如果某个区域的节点位置不准,单独调整该区域
    REGION_OFFSETS = {
        "上方": (0, 0),   # (右移, 下移)
        "下方": (0, 0),
        "左侧": (0, 0),
        "右侧": (0, 0),
        "中央": (0, 0)
    }

    # ------------------------------
    # 网格计算配置
    # ------------------------------

    # 单元格中心点计算方式
    # 'center': 单元格中心点 (默认)
    # 'custom': 自定义偏移比例
    CELL_CENTER_MODE = 'center'

    # 自定义偏移比例 (仅当CELL_CENTER_MODE='custom'时生效)
    # 说明: 0.5表示单元格中心, 0.0表示左上角, 1.0表示右下角
    # 示例: (0.5, 0.45) 表示水平居中,垂直偏上一点
    CELL_OFFSET_RATIO = (0.5, 0.5)

    # ------------------------------
    # 可视化配置
    # ------------------------------

    # 节点标记大小
    NODE_MARKER_SIZE = {
        'camp': 8,          # 行营节点半径
        'initial': 5,       # 初始位置节点半径
        'center': 5,        # 中央区域节点半径
        'regular': 4        # 普通节点半径
    }

    # 节点颜色 (BGR格式)
    NODE_COLORS = {
        'camp': (255, 0, 255),      # 紫色 - 行营
        'initial': (0, 255, 255),   # 黄色 - 初始位置
        'center': (255, 255, 0),    # 青色 - 中央
        'regular': (0, 255, 0)      # 绿色 - 普通位置
    }

    # 坐标文字大小
    COORD_TEXT_SIZE = 0.3

    # 是否显示节点坐标文字
    SHOW_COORD_TEXT = True

    # ------------------------------
    # 调试配置
    # ------------------------------

    # 启用调试模式
    # 说明: 启用后会输出详细的坐标计算日志
    DEBUG_MODE = False

    # 调试输出文件
    DEBUG_LOG_FILE = "data/coordinate_debug.log"


# ==============================================================================
# 使用说明
# ==============================================================================

"""
### 1. 解决节点位置偏移问题

如果发现所有节点都向某个方向偏移了固定距离:

```python
ENABLE_POSITION_ADJUSTMENT = True
GLOBAL_OFFSET = (5, -3)  # 向右移5像素,向上移3像素
```

### 2. 解决某个区域节点位置不准

如果只有某个区域(如"上方")的节点位置不准:

```python
ENABLE_POSITION_ADJUSTMENT = True
REGION_OFFSETS = {
    "上方": (3, -2),   # 上方区域向右移3像素,向上移2像素
    "下方": (0, 0),
    "左侧": (0, 0),
    "右侧": (0, 0),
    "中央": (0, 0)
}
```

### 3. 调整容差范围

如果识别到的棋子经常找不到对应的节点:

```python
PIXEL_TO_NODE_TOLERANCE = 30  # 增大容差
```

如果识别到的棋子经常匹配到错误的节点:

```python
PIXEL_TO_NODE_TOLERANCE = 15  # 减小容差
```

### 4. 精细调整单元格中心点

如果网格计算方式有问题,可以微调单元格中心点:

```python
CELL_CENTER_MODE = 'custom'
CELL_OFFSET_RATIO = (0.5, 0.48)  # 水平居中,垂直稍微偏上
```

### 5. 启用调试模式

如果需要诊断问题,可以启用调试模式:

```python
DEBUG_MODE = True
```

调试日志会保存到 data/coordinate_debug.log
"""


# ==============================================================================
# 预设配置方案
# ==============================================================================

class PresetConfigs:
    """预设配置方案"""

    # 高精度模式 (严格匹配)
    HIGH_PRECISION = {
        'PIXEL_TO_NODE_TOLERANCE': 15,
        'CAMP_DETECTION_TOLERANCE': 25,
    }

    # 高容错模式 (宽松匹配)
    HIGH_TOLERANCE = {
        'PIXEL_TO_NODE_TOLERANCE': 30,
        'CAMP_DETECTION_TOLERANCE': 40,
    }

    # 默认模式 (平衡)
    DEFAULT = {
        'PIXEL_TO_NODE_TOLERANCE': 20,
        'CAMP_DETECTION_TOLERANCE': 30,
    }


def apply_preset(preset_name: str):
    """
    应用预设配置

    Args:
        preset_name: 预设名称 ('high_precision', 'high_tolerance', 'default')
    """
    preset_map = {
        'high_precision': PresetConfigs.HIGH_PRECISION,
        'high_tolerance': PresetConfigs.HIGH_TOLERANCE,
        'default': PresetConfigs.DEFAULT
    }

    if preset_name not in preset_map:
        raise ValueError(f"未知的预设配置: {preset_name}")

    preset = preset_map[preset_name]
    for key, value in preset.items():
        setattr(CoordinateConfig, key, value)

    print(f"[配置] 已应用预设: {preset_name}")
    for key, value in preset.items():
        print(f"  - {key}: {value}")
