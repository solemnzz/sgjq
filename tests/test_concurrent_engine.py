"""
测试并发视觉引擎性能

对比标准模式和并发模式的识别性能
"""

import cv2
import numpy as np
import time
from pathlib import Path

from concurrent_vision_engine import MultiThreadedRecognitionEngine, RecognitionTask
from game_analyzer import GameAnalyzer


def create_test_image(size=(800, 600)):
    """创建测试图像"""
    image = np.random.randint(0, 255, (*size, 3), dtype=np.uint8)
    return image


def test_standard_mode(analyzer, test_image, iterations=10):
    """测试标准模式性能"""
    print("\n" + "="*50)
    print("测试标准模式 (GameAnalyzer)")
    print("="*50)

    times = []
    for i in range(iterations):
        start = time.time()
        try:
            result = analyzer.analyze_screenshot(test_image, match_threshold=0.8)
            elapsed = time.time() - start
            times.append(elapsed)
            print(f"  迭代 {i+1}/{iterations}: {elapsed:.4f}s")
        except Exception as e:
            print(f"  迭代 {i+1} 失败: {e}")

    if times:
        avg_time = sum(times) / len(times)
        min_time = min(times)
        max_time = max(times)

        print(f"\n标准模式统计:")
        print(f"  平均耗时: {avg_time:.4f}s")
        print(f"  最短耗时: {min_time:.4f}s")
        print(f"  最长耗时: {max_time:.4f}s")
        print(f"  总耗时: {sum(times):.4f}s")
        return avg_time

    return 0


def test_concurrent_mode(engine, test_image, iterations=10):
    """测试并发模式性能"""
    print("\n" + "="*50)
    print("测试并发模式 (MultiThreadedRecognitionEngine)")
    print("="*50)

    results = []
    result_count = [0]  # 使用列表以便在回调中修改

    def result_callback(result):
        results.append(result.processing_time)
        result_count[0] += 1

    # 提交所有任务
    start_submit = time.time()
    for i in range(iterations):
        task = RecognitionTask(
            task_id=f"test_{i}",
            image=test_image.copy(),
            timestamp=time.time(),
            callback=result_callback
        )
        success = engine.submit_task(task)
        if not success:
            print(f"  任务 {i+1} 提交失败（队列已满）")

    submit_time = time.time() - start_submit
    print(f"任务提交耗时: {submit_time:.4f}s")

    # 等待所有结果
    print("等待所有任务完成...")
    timeout = 30  # 30秒超时
    start_wait = time.time()

    while result_count[0] < iterations:
        time.sleep(0.1)
        if time.time() - start_wait > timeout:
            print(f"超时！仅完成 {result_count[0]}/{iterations} 个任务")
            break

    total_time = time.time() - start_submit

    if results:
        avg_time = sum(results) / len(results)
        min_time = min(results)
        max_time = max(results)

        print(f"\n并发模式统计:")
        print(f"  平均处理耗时: {avg_time:.4f}s")
        print(f"  最短处理耗时: {min_time:.4f}s")
        print(f"  最长处理耗时: {max_time:.4f}s")
        print(f"  总墙钟时间: {total_time:.4f}s")
        print(f"  完成任务数: {len(results)}/{iterations}")

        # 获取引擎统计
        stats = engine.get_stats()
        print(f"\n引擎统计:")
        print(f"  工作线程数: {stats['max_workers']}")
        print(f"  处理任务数: {stats['tasks_processed']}")
        print(f"  平均处理时间: {stats['average_processing_time']:.4f}s")
        print(f"  任务添加数: {stats['added']}")
        print(f"  任务消费数: {stats['consumed']}")
        print(f"  任务丢弃数: {stats['dropped']}")

        return avg_time, total_time

    return 0, 0


def main():
    print("="*50)
    print("并发视觉引擎性能测试")
    print("="*50)

    templates_dir = "vision/new_templates"

    # 检查模板目录
    if not Path(templates_dir).exists():
        print(f"错误: 模板目录不存在: {templates_dir}")
        return

    # 创建测试图像
    print("\n创建测试图像...")
    test_image = create_test_image()
    print(f"测试图像尺寸: {test_image.shape}")

    # 初始化分析器
    print("\n初始化标准分析器...")
    try:
        analyzer = GameAnalyzer(templates_dir)
        print("标准分析器初始化成功")
    except Exception as e:
        print(f"标准分析器初始化失败: {e}")
        return

    # 初始化并发引擎
    print("\n初始化并发引擎...")
    try:
        engine = MultiThreadedRecognitionEngine(templates_dir)
        engine.start()
        print(f"并发引擎初始化成功 (工作线程数: {engine.max_workers})")
    except Exception as e:
        print(f"并发引擎初始化失败: {e}")
        return

    # 测试迭代次数
    iterations = 10
    print(f"\n测试迭代次数: {iterations}")

    try:
        # 测试标准模式
        standard_avg = test_standard_mode(analyzer, test_image, iterations)

        # 测试并发模式
        concurrent_avg, concurrent_total = test_concurrent_mode(engine, test_image, iterations)

        # 性能对比
        if standard_avg > 0 and concurrent_avg > 0:
            print("\n" + "="*50)
            print("性能对比总结")
            print("="*50)
            print(f"标准模式平均耗时: {standard_avg:.4f}s")
            print(f"并发模式平均耗时: {concurrent_avg:.4f}s")
            print(f"并发模式总墙钟时间: {concurrent_total:.4f}s")

            speedup = standard_avg / concurrent_avg
            efficiency = (standard_avg * iterations) / concurrent_total

            print(f"\n性能提升:")
            print(f"  单任务加速比: {speedup:.2f}x")
            print(f"  整体效率提升: {efficiency:.2f}x")
            print(f"  时间节省: {((standard_avg - concurrent_avg) / standard_avg * 100):.1f}%")

    finally:
        # 清理
        print("\n清理资源...")
        engine.stop()
        print("测试完成！")


if __name__ == "__main__":
    main()
