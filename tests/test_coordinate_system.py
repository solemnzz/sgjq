"""
测试坐标系统功能
验证129个节点的准确性和映射功能
"""
import json
from pathlib import Path
from board_coordinates import BoardCoordinateSystem, CampDetector
import cv2
import numpy as np

def test_coordinate_system():
    """测试坐标系统的基本功能"""

    print("="*60)
    print("陆战棋坐标系统功能测试")
    print("="*60)

    # 1. 加载区域数据
    regions_file = Path("data/regions.json")
    if not regions_file.exists():
        print("[错误] 未找到 data/regions.json 文件")
        print("请先运行主程序并完成一次识别以生成区域数据")
        return False

    with open(regions_file, 'r', encoding='utf-8') as f:
        regions = json.load(f)

    print(f"\n[步骤1] 加载区域数据: {len(regions)} 个区域")
    for region_name, bounds in regions.items():
        print(f"  - {region_name}: {bounds}")

    # 2. 创建坐标系统
    print("\n[步骤2] 初始化坐标系统...")
    coord_system = BoardCoordinateSystem(regions)

    total_nodes = len(coord_system.nodes)
    initial_positions = sum(1 for n in coord_system.nodes if n.is_initial_pos)
    camp_positions = sum(1 for n in coord_system.nodes if n.is_camp)

    print(f"  - 总节点数: {total_nodes}")
    print(f"  - 初始摆放位置: {initial_positions}")
    print(f"  - 行营数量: {camp_positions}")

    # 验证节点数量
    expected_nodes = 129
    if total_nodes != expected_nodes:
        print(f"[警告] 节点数量不符: 期望 {expected_nodes}, 实际 {total_nodes}")
        return False

    expected_initial = 100
    if initial_positions != expected_initial:
        print(f"[警告] 初始位置数量不符: 期望 {expected_initial}, 实际 {initial_positions}")

    # 3. 测试像素到逻辑坐标的映射
    print("\n[步骤3] 测试坐标映射功能...")
    test_cases = 0
    success_cases = 0

    for node in coord_system.nodes[:10]:  # 测试前10个节点
        # 测试精确匹配
        result = coord_system.pixel_to_logical(node.pixel_x, node.pixel_y)
        if result and result.node_id == node.node_id:
            success_cases += 1
        test_cases += 1

        # 测试容差匹配
        result2 = coord_system.pixel_to_logical(node.pixel_x + 5, node.pixel_y + 5, tolerance=10)
        if result2 and result2.node_id == node.node_id:
            success_cases += 1
        test_cases += 1

    print(f"  - 映射测试: {success_cases}/{test_cases} 通过")

    # 4. 测试逻辑到像素坐标的映射
    print("\n[步骤4] 测试反向映射功能...")
    reverse_test_cases = 0
    reverse_success = 0

    for region in ["上方", "下方", "左侧", "右侧"]:
        if region in regions:
            pixel_coords = coord_system.logical_to_pixel(region, 0, 0)
            if pixel_coords:
                reverse_success += 1
            reverse_test_cases += 1

    print(f"  - 反向映射测试: {reverse_success}/{reverse_test_cases} 通过")

    # 5. 区域分布统计
    print("\n[步骤5] 区域分布统计:")
    region_counts = {}
    for node in coord_system.nodes:
        region = node.region
        if region not in region_counts:
            region_counts[region] = 0
        region_counts[region] += 1

    for region, count in sorted(region_counts.items()):
        print(f"  - {region}: {count} 个节点")

    # 6. 保存坐标系统
    print("\n[步骤6] 保存坐标系统到文件...")
    output_file = Path("data/board_coordinates.json")
    coord_system.save_to_json(str(output_file))
    print(f"  - 已保存到: {output_file}")

    # 验证文件
    if output_file.exists():
        file_size = output_file.stat().st_size
        print(f"  - 文件大小: {file_size} 字节")

    # 7. 测试坐标系统加载
    print("\n[步骤7] 测试从文件加载坐标系统...")
    loaded_system = BoardCoordinateSystem.load_from_json(str(output_file))
    loaded_nodes = len(loaded_system.nodes)
    print(f"  - 加载的节点数: {loaded_nodes}")

    if loaded_nodes != total_nodes:
        print(f"[警告] 加载后节点数不一致: 原始 {total_nodes}, 加载 {loaded_nodes}")
        return False

    # 8. 最终验证
    print("\n" + "="*60)
    print("测试结果汇总:")
    print("="*60)

    all_passed = (
        total_nodes == expected_nodes and
        initial_positions == expected_initial and
        success_cases == test_cases and
        reverse_success == reverse_test_cases and
        loaded_nodes == total_nodes
    )

    if all_passed:
        print("[SUCCESS] 所有测试通过! 坐标系统功能正常!")
        return True
    else:
        print("[WARNING] 部分测试未通过，请检查详细信息")
        return False

if __name__ == "__main__":
    success = test_coordinate_system()
    exit(0 if success else 1)
