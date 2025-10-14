"""
高性能多线程图片识别引擎
为陆战棋智能战情室系统优化的并发处理架构
"""

import cv2
import numpy as np
import threading
import queue
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Tuple, Any, Optional, Callable
from dataclasses import dataclass
from pathlib import Path
import logging

# 导入核心模块
from vision.templates_manager import TemplatesManager

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class RecognitionTask:
    """识别任务数据结构"""
    task_id: str
    image: np.ndarray
    timestamp: float
    callback: Optional[Callable] = None
    priority: int = 0  # 优先级，数字越大优先级越高

@dataclass
class RecognitionResult:
    """识别结果数据结构"""
    task_id: str
    result: Any
    timestamp: float
    processing_time: float
    callback: Optional[Callable] = None  # 添加callback属性

class ThreadSafeImageBuffer:
    """线程安全的图像缓冲区"""

    def __init__(self, max_size: int = 10):
        self.buffer = queue.Queue(maxsize=max_size)
        self.lock = threading.RLock()
        self.stats = {
            'added': 0,
            'consumed': 0,
            'dropped': 0
        }

    def put(self, task: RecognitionTask, block: bool = False) -> bool:
        """添加任务到缓冲区"""
        try:
            self.buffer.put(task, block=block, timeout=0.1)
            with self.lock:
                self.stats['added'] += 1
            return True
        except queue.Full:
            with self.lock:
                self.stats['dropped'] += 1
            return False

    def get(self, block: bool = True, timeout: float = None) -> Optional[RecognitionTask]:
        """从缓冲区获取任务"""
        try:
            task = self.buffer.get(block=block, timeout=timeout)
            with self.lock:
                self.stats['consumed'] += 1
            return task
        except queue.Empty:
            return None

    def get_stats(self) -> Dict[str, int]:
        """获取缓冲区统计信息"""
        with self.lock:
            return self.stats.copy()

class OptimizedTemplateMatcher:
    """优化的模板匹配器 - 支持多线程并发"""

    def __init__(self, templates_manager: TemplatesManager):
        self.templates_manager = templates_manager
        self.hsv_color_ranges = {
            'blue':   {'lower': [100, 80, 80], 'upper': [130, 255, 255]},
            'green':  {'lower': [35, 40, 40], 'upper': [95, 255, 255]},
            'orange': {'lower': [5, 150, 150], 'upper': [20, 255, 255]},
            'purple': {'lower': [135, 80, 80], 'upper': [160, 255, 255]}
        }
        self._prepare_templates_cache()

    def _prepare_templates_cache(self):
        """预缓存模板处理结果"""
        self.templates_cache = {}
        all_templates = self.templates_manager.get_all_templates()

        for template in all_templates:
            if template.piece_type == "xingying":
                continue

            color = template.color
            if color not in self.templates_cache:
                self.templates_cache[color] = []

            # 预处理模板图像
            hsv_template = cv2.cvtColor(template.image, cv2.COLOR_BGR2HSV)
            lower_bound = np.array(self.hsv_color_ranges[color]['lower'])
            upper_bound = np.array(self.hsv_color_ranges[color]['upper'])
            template_mask = cv2.inRange(hsv_template, lower_bound, upper_bound)
            masked_template = cv2.bitwise_and(template.image, template.image, mask=template_mask)
            gray_template = cv2.cvtColor(masked_template, cv2.COLOR_BGR2GRAY)

            self.templates_cache[color].append({
                'template': template,
                'gray_template': gray_template,
                'shape': gray_template.shape
            })

    def match_image_parallel(self, image: np.ndarray, threshold: float = 0.8,
                           max_workers: int = None) -> List[Any]:
        """并行匹配图像中的模板"""
        if max_workers is None:
            max_workers = min(4, len(self.templates_cache))

        hsv_image = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        results = []

        # 使用线程池并行处理不同颜色
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {}

            for color, templates_data in self.templates_cache.items():
                if not templates_data:
                    continue

                future = executor.submit(
                    self._process_color_templates,
                    image, hsv_image, templates_data, color, threshold
                )
                futures[future] = color

            for future in as_completed(futures):
                try:
                    color_results = future.result()
                    results.extend(color_results)
                except Exception as e:
                    logger.error(f"颜色处理错误 {futures[future]}: {e}")

        return results

    def _process_color_templates(self, image: np.ndarray, hsv_image: np.ndarray,
                               templates_data: List[Dict], color: str,
                               threshold: float) -> List[Any]:
        """处理单个颜色的模板匹配"""
        results = []

        # 预处理图像
        lower_bound = np.array(self.hsv_color_ranges[color]['lower'])
        upper_bound = np.array(self.hsv_color_ranges[color]['upper'])
        mask = cv2.inRange(hsv_image, lower_bound, upper_bound)
        gray_masked_image = cv2.bitwise_and(image, image, mask=mask)
        gray_masked_image = cv2.cvtColor(gray_masked_image, cv2.COLOR_BGR2GRAY)

        for template_data in templates_data:
            template_obj = template_data['template']
            gray_template = template_data['gray_template']
            template_shape = template_data['shape']

            # 尺寸检查
            if (gray_template.shape[0] > gray_masked_image.shape[0] or
                gray_template.shape[1] > gray_masked_image.shape[1] or
                np.sum(gray_template) == 0):
                continue

            # 模板匹配
            match_result = cv2.matchTemplate(
                gray_masked_image, gray_template, cv2.TM_CCOEFF_NORMED
            )
            locations = np.where(match_result >= threshold)

            # 创建检测结果
            for pt in zip(*locations[::-1]):
                confidence = match_result[pt[1], pt[0]]
                results.append(DetectionResult(
                    template=template_obj,
                    location=pt,
                    confidence=confidence
                ))

        return results

@dataclass
class DetectionResult:
    """检测结果数据结构"""
    template: object
    location: tuple
    confidence: float

class MultiThreadedRecognitionEngine:
    """多线程识别引擎主类"""

    def __init__(self, templates_path: str, max_workers: int = None):
        self.templates_manager = TemplatesManager(templates_path)
        if not self.templates_manager.get_all_templates():
            raise Exception("错误: 模板加载失败。")

        self.matcher = OptimizedTemplateMatcher(self.templates_manager)

        # 线程池配置
        self.max_workers = max_workers or min(8, (len(self.templates_manager.get_all_templates()) // 4) + 1)

        # 任务队列和结果队列
        self.task_buffer = ThreadSafeImageBuffer(max_size=20)
        self.result_queue = queue.Queue()

        # 线程控制
        self.executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="Recognition")
        self.processing_thread = None
        self.result_thread = None

        # 状态管理
        self.is_running = False
        self.stats_lock = threading.RLock()
        self.stats = {
            'tasks_processed': 0,
            'total_processing_time': 0.0,
            'average_processing_time': 0.0,
            'queue_size': 0,
            'active_workers': 0
        }

        logger.info(f"多线程识别引擎初始化完成，工作线程数: {self.max_workers}")

    def start(self):
        """启动识别引擎"""
        if self.is_running:
            return

        self.is_running = True
        self.processing_thread = threading.Thread(
            target=self._processing_worker,
            name="ProcessingWorker",
            daemon=True
        )
        self.result_thread = threading.Thread(
            target=self._result_worker,
            name="ResultWorker",
            daemon=True
        )

        self.processing_thread.start()
        self.result_thread.start()
        logger.info("多线程识别引擎已启动")

    def stop(self):
        """停止识别引擎"""
        self.is_running = False
        if self.processing_thread:
            self.processing_thread.join(timeout=2.0)
        if self.result_thread:
            self.result_thread.join(timeout=2.0)
        self.executor.shutdown(wait=True)
        logger.info("多线程识别引擎已停止")

    def submit_task(self, task: RecognitionTask) -> bool:
        """提交识别任务"""
        if not self.is_running:
            return False

        success = self.task_buffer.put(task, block=False)
        if success:
            with self.stats_lock:
                self.stats['queue_size'] = self.task_buffer.buffer.qsize()
        return success

    def _processing_worker(self):
        """处理工作线程"""
        logger.info("处理工作线程启动")

        while self.is_running:
            task = self.task_buffer.get(block=True, timeout=1.0)
            if task is None:
                continue

            # 提交到线程池执行识别
            future = self.executor.submit(self._process_task, task)

            # 异步处理结果
            def handle_result(fut):
                try:
                    result = fut.result()
                    self.result_queue.put(result)
                except Exception as e:
                    logger.error(f"任务处理错误 {task.task_id}: {e}")

            future.add_done_callback(handle_result)

        logger.info("处理工作线程停止")

    def _result_worker(self):
        """结果处理工作线程"""
        logger.info("结果处理工作线程启动")

        while self.is_running:
            try:
                result = self.result_queue.get(block=True, timeout=1.0)
                if result and result.callback:
                    # 在主线程中执行回调
                    result.callback(result)

                # 更新统计信息
                with self.stats_lock:
                    self.stats['tasks_processed'] += 1
                    self.stats['total_processing_time'] += result.processing_time
                    self.stats['average_processing_time'] = (
                        self.stats['total_processing_time'] / self.stats['tasks_processed']
                    )
                    self.stats['queue_size'] = self.task_buffer.buffer.qsize()

            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"结果处理错误: {e}")

        logger.info("结果处理工作线程停止")

    def _process_task(self, task: RecognitionTask) -> RecognitionResult:
        """处理单个识别任务"""
        start_time = time.time()

        try:
            # 执行模板匹配
            detections = self.matcher.match_image_parallel(task.image, threshold=0.8)

            # 后处理（非极大值抑制等）
            filtered_detections = self._non_max_suppression(detections)

            # 生成分析报告
            report = self._generate_report(filtered_detections, task.image)

            processing_time = time.time() - start_time

            return RecognitionResult(
                task_id=task.task_id,
                result=report,
                timestamp=task.timestamp,
                processing_time=processing_time,
                callback=task.callback  # 传递callback
            )

        except Exception as e:
            logger.error(f"识别任务处理错误 {task.task_id}: {e}")
            return RecognitionResult(
                task_id=task.task_id,
                result={'error': str(e)},
                timestamp=task.timestamp,
                processing_time=time.time() - start_time,
                callback=task.callback  # 传递callback
            )

    def _non_max_suppression(self, detections: List[DetectionResult],
                           iou_threshold: float = 0.3) -> List[DetectionResult]:
        """非极大值抑制"""
        if not detections:
            return []

        detections.sort(key=lambda x: x.confidence, reverse=True)
        final_detections = []

        while detections:
            best = detections.pop(0)
            final_detections.append(best)

            remaining = []
            for other in detections:
                # 计算IoU
                iou = self._calculate_iou(best, other)
                if iou < iou_threshold:
                    remaining.append(other)

            detections = remaining

        return final_detections

    def _calculate_iou(self, det1: DetectionResult, det2: DetectionResult) -> float:
        """计算两个检测框的IoU"""
        box1 = self._get_bbox(det1)
        box2 = self._get_bbox(det2)

        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])

        intersection = max(0, x2 - x1) * max(0, y2 - y1)
        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
        union = area1 + area2 - intersection

        return intersection / union if union > 0 else 0

    def _get_bbox(self, detection: DetectionResult) -> Tuple[int, int, int, int]:
        """获取检测框坐标"""
        x1, y1 = detection.location
        x2 = x1 + detection.template.shape[0]
        y2 = y1 + detection.template.shape[1]
        return (x1, y1, x2, y2)

    def _generate_report(self, detections: List[DetectionResult],
                        image: np.ndarray) -> Dict[str, Any]:
        """生成分析报告"""
        if not detections:
            return {
                'total_count': 0,
                'report_items': [{'type': 'header', 'text': "未在截图中识别到任何棋子。"}]
            }

        # 这里可以复用原有的报告生成逻辑
        # 简化版本，实际使用时需要完整实现
        return {
            'total_count': len(detections),
            'detections': detections,
            'report_items': [{'type': 'info', 'text': f"识别到 {len(detections)} 个棋子"}]
        }

    def get_stats(self) -> Dict[str, Any]:
        """获取引擎统计信息"""
        with self.stats_lock:
            stats = self.stats.copy()

        stats.update(self.task_buffer.get_stats())
        stats['is_running'] = self.is_running
        stats['max_workers'] = self.max_workers

        return stats

# 使用示例
if __name__ == "__main__":
    # 测试代码
    engine = MultiThreadedRecognitionEngine("vision/new_templates")
    engine.start()

    # 模拟提交任务
    for i in range(10):
        dummy_image = np.zeros((100, 100, 3), dtype=np.uint8)
        task = RecognitionTask(
            task_id=f"test_{i}",
            image=dummy_image,
            timestamp=time.time()
        )
        engine.submit_task(task)

    time.sleep(5)  # 等待处理完成
    print("引擎统计:", engine.get_stats())
    engine.stop()