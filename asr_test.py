

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
高性能VAD + 距离控制语音识别系统
保留完整VAD功能，提供对话模型接口，优化性能
当前版本为最优版本，需要调教成中间接口

"""

import whisper
import pyaudio
import threading
import time
import queue
import numpy as np
from typing import Dict, Callable, Optional, List
from dataclasses import dataclass
from enum import Enum
import logging


# 导入音频增强模块 - 暂时禁用以测试性能
# try:
#     from ..utils.audio_enhancer import AudioEnhancer
#     AUDIO_ENHANCEMENT_AVAILABLE = True
#     print("🎵 音频增强模块已导入")
# except ImportError as e:
#     AUDIO_ENHANCEMENT_AVAILABLE = False
#     print(f"⚠️ 音频增强模块不可用: {e}")

# 临时禁用音频增强测试性能
AUDIO_ENHANCEMENT_AVAILABLE = False
print("📻 音频增强已禁用 - 性能测试模式")

# Rich库组件
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.layout import Layout
from rich.align import Align
from rich import box

console = Console()
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

class RecognitionStatus(Enum):
    """识别状态枚举"""
    IDLE = "idle"
    LISTENING = "listening"
    RECOGNIZING = "recognizing"
    STOPPED = "stopped"

class VADStatus(Enum):
    """VAD状态枚举 - 用于对话管理"""
    SILENCE = "silence"           # 静音状态
    VOICE_START = "voice_start"   # 语音开始（重要：用于打断TTS）
    VOICE_ACTIVE = "voice_active" # 语音活跃中
    VOICE_END = "voice_end"       # 语音结束（重要：用于开始识别）
    DISTANCE_REJECT = "too_far"   # 距离过远被拒绝

@dataclass
class RecognitionResult:
    """识别结果数据类"""
    text: str
    confidence: float
    language: str
    is_final: bool
    timestamp: float
    duration: float
    processing_time: float = 0.0
    audio_energy: float = 0.0

@dataclass
class VADEvent:
    """VAD事件数据类 - 用于对话管理"""
    status: VADStatus
    timestamp: float
    energy: float
    confidence: float = 0.0  # VAD置信度
    duration: float = 0.0    # 语音持续时间（voice_end时有效）

class HighPerformanceVADWhisperRecognizer:
    """高性能VAD + Whisper识别器"""
    
    def __init__(self, 
                 model_size: str = "base",
                 sample_rate: int = 16000,
                 chunk_duration: float = 3.0,
                 distance_threshold: float = 0.8,
                 use_gpu: bool = True,
                 vad_sensitivity: float = 1.5,  # VAD敏感度调节
                 enable_audio_enhancement: bool = True,
                 enhancement_level: str = "standard",
                 debug_vad: bool = False):  # VAD调试模式
        """
        高性能VAD初始化
        
        Args:
            model_size: Whisper模型大小
            sample_rate: 音频采样率
            chunk_duration: 音频块时长
            distance_threshold: 距离阈值（米）
            use_gpu: 是否使用GPU
            vad_sensitivity: VAD敏感度 (0.5-2.0, 1.0为默认)
        """
        self.model_size = model_size
        self.sample_rate = sample_rate
        self.chunk_duration = chunk_duration
        self.use_gpu = use_gpu
        self.vad_sensitivity = vad_sensitivity
        self.debug_mode = debug_vad  # VAD调试模式
        
        # 距离控制设置 - 调整静音阈值，减少环境噪音影响
        base_energy_threshold = self._calculate_energy_threshold(distance_threshold)
        self.energy_threshold = base_energy_threshold * vad_sensitivity
        self.silence_threshold = self.energy_threshold * 0.3  # 提高静音阈值，减少环境噪音持续触发
        self.distance_desc = f"{distance_threshold:.1f}米以内"
        
        self.min_speech_duration = 0.1  # 降低到0.1秒，让短语音也能识别
        self.silence_duration_threshold = 0.3  # 大幅缩短到0.3秒，快速触发识别
        self.max_speech_duration = 5.0  # 添加最大语音时长，避免一直不结束
        
        # 音频配置
        self.chunk_size = int(sample_rate * chunk_duration)
        self.audio_format = pyaudio.paFloat32
        self.channels = 1
        
        # 状态管理
        self.status = RecognitionStatus.IDLE
        self.current_vad_status = VADStatus.SILENCE
        self.is_running = False
        
        # 回音抑制状态 - 减轻抑制强度
        self.echo_suppression_enabled = True
        self.last_tts_stop_time = 0.0  # 最后一次TTS停止的时间
        self.echo_suppression_duration = 0.1  # 大幅缩短回音抑制时间到0.1秒
        
        # 回调函数 - 核心接口
        self.on_partial_result: Optional[Callable[[RecognitionResult], None]] = None
        self.on_final_result: Optional[Callable[[RecognitionResult], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None
        self.on_status_changed: Optional[Callable[[RecognitionStatus], None]] = None
        
        # 🎯 VAD回调接口 - 给对话模型使用
        self.on_vad_event: Optional[Callable[[VADEvent], None]] = None  # VAD事件回调
        self.on_voice_start: Optional[Callable[[float, float], None]] = None  # (timestamp, energy) 语音开始
        self.on_voice_end: Optional[Callable[[float, float], None]] = None    # (timestamp, duration) 语音结束
        self.on_voice_active: Optional[Callable[[float], None]] = None        # (energy) 语音活跃中
        
        # Whisper模型
        self.model = None
        self.device = "cuda" if use_gpu else "cpu"
        
        # 音频增强组件
        self.enable_audio_enhancement = enable_audio_enhancement and AUDIO_ENHANCEMENT_AVAILABLE
        if self.enable_audio_enhancement:
            self.audio_enhancer = AudioEnhancer(
                target_sr=sample_rate,
                enable_enhancement=False,
                enhancement_level=enhancement_level
            )
            console.print(f"[green]🎵 音频增强已启用 - 级别: {enhancement_level}[/green]")
        else:
            self.audio_enhancer = None
            console.print("[yellow]📻 使用基础音频处理[/yellow]")
        
        # 音频相关
        self.audio = None
        self.audio_stream = None
        self.audio_queue = queue.Queue()
        self.audio_buffer = []
        
        # 线程管理
        self.recognition_thread = None
        
        # VAD状态管理
        self.is_speaking = False
        self.speech_start_time = None
        self.silence_start_time = None
        self.last_voice_energy = 0.0
        
        # 性能监测
        self.current_energy = 0.0
        self.energy_history = []
        self.vad_events_count = 0
        self.distance_rejections = 0
        self.listening_start_time = None
        self.total_recognitions = 0
        self.successful_recognitions = 0
        
        # Rich相关
        self.console = console
        self.status_text = "初始化中..."
        
        self._load_model()
    
    def _calculate_energy_threshold(self, distance_meters: float) -> float:
        """根据距离计算能量阈值 - 根据实际测试调整到极低值"""
        if distance_meters <= 0:
            return 0.0005  # 距离无限制时，使用极极低的阈值
        elif distance_meters <= 0.3:
            return 0.0008  # 30cm，极极低阈值
        elif distance_meters <= 0.5:
            return 0.0007  # 50cm，极极低阈值
        elif distance_meters <= 0.8:
            return 0.0006  # 80cm，极极低阈值  
        elif distance_meters <= 1.0:
            return 0.0005  # 1米，极极低阈值
        else:
            return 0.0005  # 更远距离，最低阈值
    
    def _load_model(self):
        """加载Whisper模型"""
        try:
            with console.status(f"[bold blue]正在加载Whisper模型: {self.model_size}..."):
                if self.use_gpu:
                    try:
                        import torch
                        if torch.cuda.is_available():
                            self.model = whisper.load_model(self.model_size, device="cuda")
                            console.print(f"[bold green]✅ GPU加速启用")
                        else:
                            self.model = whisper.load_model(self.model_size, device="cpu")
                            self.device = "cpu"
                            console.print(f"[bold yellow]⚠️ GPU不可用，使用CPU")
                    except ImportError:
                        self.model = whisper.load_model(self.model_size, device="cpu")
                        self.device = "cpu"
                        console.print(f"[bold yellow]⚠️ PyTorch未安装，使用CPU")
                else:
                    self.model = whisper.load_model(self.model_size, device="cpu")
                    
            console.print(f"[bold green]✅ 模型加载完成: {self.model_size} ({self.device})")
            console.print(f"[bold cyan]📏 距离控制: {self.distance_desc} (阈值: {self.energy_threshold:.3f})")
            console.print(f"[bold magenta]🎯 VAD敏感度: {self.vad_sensitivity:.1f}")
            self.status_text = "模型已就绪"
            
        except Exception as e:
            error_msg = f"模型加载失败: {str(e)}"
            console.print(f"[bold red]❌ {error_msg}")
            if self.on_error:
                self.on_error(error_msg)
    
    def _high_performance_vad(self, audio_data: np.ndarray) -> tuple[VADStatus, float, float]:
        """
        高性能VAD - 既快速又准确
        返回: (VAD状态, 能量值, VAD置信度)
        """
        # 快速RMS计算
        rms = np.sqrt(np.mean(audio_data ** 2))
        self.current_energy = rms
        
        # 增强信号质量评估 - 更好的噪音过滤
        if len(audio_data) > 0:
            # 动态范围检查 - 避免突发噪音
            peak = np.max(np.abs(audio_data))
            dynamic_range = rms / max(peak, 1e-6)
            
            # 频率分散度检查 - 真实语音vs单调噪音
            diff_var = np.var(np.diff(audio_data)) if len(audio_data) > 1 else 0
            
            # 零交叉率检查 - 语音特征检测
            zero_crossings = np.sum(np.diff(np.signbit(audio_data))) / len(audio_data)
            
            # 短时能量波动检查 - 稳定噪音vs语音
            window_size = min(len(audio_data) // 4, 1000)
            if len(audio_data) > window_size:
                energy_windows = [np.sqrt(np.mean(audio_data[i:i+window_size]**2)) 
                                for i in range(0, len(audio_data)-window_size, window_size//2)]
                energy_variance = np.var(energy_windows) if len(energy_windows) > 1 else 0
            else:
                energy_variance = 0
            
            # VAD置信度计算 - 多维度检测
            energy_confidence = min(1.0, rms / self.energy_threshold) if rms > self.silence_threshold else 0.0
            signal_quality = min(1.0, dynamic_range * 8) * min(1.0, diff_var * 800)
            speech_like = min(1.0, zero_crossings * 20) * min(1.0, energy_variance * 100)
            
            # 综合评分，放宽语音检测要求
            vad_confidence = (energy_confidence * 0.6 + signal_quality * 0.2 + speech_like * 0.2)
            
            # 噪音抑制：大幅放宽条件，只过滤极差信号
            if signal_quality < 0.05 or speech_like < 0.02:  # 极大放宽阈值
                vad_confidence = 0.0
        else:
            vad_confidence = 0.0
        
        # 距离控制判断 - 完全简化，只看基础能量
        current_threshold = self.energy_threshold
        
        has_sufficient_energy = rms > current_threshold
        above_silence = rms > self.silence_threshold
        
        current_time = time.time()
        
        # VAD状态机 - 最简单的能量检测，取消所有复杂判断
        is_valid_speech = has_sufficient_energy and above_silence
        
        if is_valid_speech:
            # 有足够能量，距离合适
            if not self.is_speaking:
                # 语音开始
                self.is_speaking = True
                self.speech_start_time = current_time
                self.silence_start_time = None
                self.last_voice_energy = rms
                return VADStatus.VOICE_START, rms, vad_confidence
            else:
                # 检查是否超时，强制结束
                if current_time - self.speech_start_time >= self.max_speech_duration:
                    speech_duration = current_time - self.speech_start_time
                    self.is_speaking = False
                    self.speech_start_time = None
                    self.silence_start_time = None
                    return VADStatus.VOICE_END, rms, vad_confidence, speech_duration
                else:
                    # 语音持续中
                    self.silence_start_time = None
                    return VADStatus.VOICE_ACTIVE, rms, vad_confidence
                
        elif above_silence and not is_valid_speech:
            # 有声音但距离不够 - 距离拒绝
            if self.is_speaking:
                # 正在说话时突然距离变远
                return VADStatus.VOICE_ACTIVE, rms, vad_confidence * 0.5  # 降低置信度
            else:
                self.distance_rejections += 1
                return VADStatus.DISTANCE_REJECT, rms, 0.0
                
        else:
            # 静音状态
            if self.is_speaking:
                # 检查是否应该结束语音
                if self.silence_start_time is None:
                    self.silence_start_time = current_time
                elif current_time - self.silence_start_time >= self.silence_duration_threshold:
                    # 语音结束
                    speech_duration = current_time - self.speech_start_time
                    self.is_speaking = False
                    self.speech_start_time = None
                    self.silence_start_time = None
                    return VADStatus.VOICE_END, rms, vad_confidence, speech_duration
                else:
                    # 短暂静音，还在语音中
                    return VADStatus.VOICE_ACTIVE, rms, vad_confidence * 0.3
            
            return VADStatus.SILENCE, rms, 0.0
    
    def _fire_vad_event(self, vad_status: VADStatus, energy: float, confidence: float = 0.0, duration: float = 0.0):
        # 实时显示VAD调试信息（仅在调试模式下）
        if hasattr(self, 'debug_mode') and self.debug_mode:
            console.print(f"[dim cyan]🎙️ VAD: {vad_status.value} | 能量:{energy:.6f} | 能量阈值:{self.energy_threshold:.6f} | 静音阈值:{self.silence_threshold:.6f} | 检测:{energy > self.energy_threshold}[/dim cyan]")
        """触发VAD事件 - 给对话模型使用"""
        timestamp = time.time()
        
        # 创建VAD事件
        vad_event = VADEvent(
            status=vad_status,
            timestamp=timestamp,
            energy=energy,
            confidence=confidence,
            duration=duration
        )
        
        # 触发通用VAD事件回调
        if self.on_vad_event:
            try:
                self.on_vad_event(vad_event)
            except Exception as e:
                logger.error(f"VAD事件回调错误: {e}")
        
        # 触发特定事件回调
        try:
            if vad_status == VADStatus.VOICE_START and self.on_voice_start:
                self.on_voice_start(timestamp, energy)
            elif vad_status == VADStatus.VOICE_END and self.on_voice_end:
                self.on_voice_end(timestamp, duration)
            elif vad_status == VADStatus.VOICE_ACTIVE and self.on_voice_active:
                self.on_voice_active(energy)
        except Exception as e:
            logger.error(f"VAD回调错误: {e}")
        
        # 更新统计
        self.vad_events_count += 1
        self.current_vad_status = vad_status
    
    def _optimized_transcribe(self, audio_data: np.ndarray) -> dict:
        """优化的转录 - 集成音频增强"""
        
        # 音频增强预处理
        if self.enable_audio_enhancement and self.audio_enhancer:
            try:
                enhanced_audio, enhancement_stats = self.audio_enhancer.enhance_for_whisper(
                    audio_data, self.sample_rate
                )
                
                # 记录增强效果 (只在显著改善时显示)
                if enhancement_stats.get('trimmed_seconds', 0) > 0.1:
                    console.print(f"[dim]🎵 音频增强: 剪裁{enhancement_stats['trimmed_seconds']:.2f}s, "
                                f"处理{enhancement_stats['processing_time']*1000:.1f}ms[/dim]")
                
                audio_data = enhanced_audio
            except Exception as e:
                logger.warning(f"音频增强失败，使用原始音频: {e}")
                # 基础预处理作为后备方案
                max_val = np.max(np.abs(audio_data))
                if max_val > 0:
                    audio_data = audio_data / max_val * 0.85
        else:
            # 基础预处理
            max_val = np.max(np.abs(audio_data))
            if max_val > 0:
                audio_data = audio_data / max_val * 0.85
        
        # 高性能转录参数
        transcribe_options = {
            "language": None,  # 中英文自动识别
            "fp16": False,
            "verbose": False,
            "beam_size": 1,    # 最快速度
            "best_of": 1,
            "temperature": 0.0,
            "compression_ratio_threshold": 2.4,
            "logprob_threshold": -1.0,
            "no_speech_threshold": 0.6,
            "condition_on_previous_text": False,
            "word_timestamps": False,
            "prepend_punctuations": "\"'([{-",
            "append_punctuations": "\"'.。,，!！?？:：)]}、"
        }
        
        return self.model.transcribe(audio_data, **transcribe_options)
    
    def _calculate_confidence(self, result: dict) -> float:
        """简化置信度计算"""
        if "segments" not in result or not result["segments"]:
            return 0.5
        
        avg_logprobs = [seg.get("avg_logprob", -1.5) for seg in result["segments"]]
        avg_logprob = np.mean(avg_logprobs)
        confidence = max(0.0, min(1.0, (avg_logprob + 2.0) / 2.0))
        return confidence
    
    def _audio_callback(self, in_data, frame_count, time_info, status):
        """音频回调"""
        if self.is_running:
            audio_data = np.frombuffer(in_data, dtype=np.float32)
            self.audio_queue.put(audio_data.copy())
        return (in_data, pyaudio.paContinue)
    
    def _start_audio_stream(self):
        """启动音频流 - 优化回音抑制"""
        try:
            self.audio = pyaudio.PyAudio()
            
            # 尝试获取默认输入设备信息以优化设置
            default_input_info = None
            try:
                default_input_device = self.audio.get_default_input_device_info()
                default_input_info = default_input_device
            except:
                pass
            
            # 优化的音频流配置 - 减少延迟和回音
            stream_config = {
                'format': self.audio_format,
                'channels': self.channels,
                'rate': self.sample_rate,
                'input': True,
                'frames_per_buffer': 512,  # 减小缓冲区减少延迟
                'stream_callback': self._audio_callback
            }
            
            # 如果有默认输入设备，使用它并优化设置
            if default_input_info:
                stream_config['input_device_index'] = default_input_info['index']
                
            self.audio_stream = self.audio.open(**stream_config)
            self.audio_stream.start_stream()
            self.status_text = "音频流运行中 (回音优化)"
            
        except Exception as e:
            error_msg = f"音频流启动失败: {str(e)}"
            console.print(f"[bold red]❌ {error_msg}")
            if self.on_error:
                self.on_error(error_msg)
    
    def _stop_audio_stream(self):
        """停止音频流"""
        try:
            if self.audio_stream:
                self.audio_stream.stop_stream()
                self.audio_stream.close()
                self.audio_stream = None
            if self.audio:
                self.audio.terminate()
                self.audio = None
        except Exception as e:
            logger.error(f"停止音频流错误: {str(e)}")
    
    def _process_audio_chunk(self, audio_data: np.ndarray, audio_energy: float) -> Optional[RecognitionResult]:
        """处理音频块"""
        try:
            if len(audio_data) < self.sample_rate * self.min_speech_duration:
                return None
            
            processing_start = time.time()
            
            with console.status("[bold yellow]🔄 识别中..."):
                result = self._optimized_transcribe(audio_data)
            
            processing_time = time.time() - processing_start
            
            text = result.get("text", "").strip()
            if not text:
                return None
            
            detected_language = result.get("language", "unknown")
            confidence = self._calculate_confidence(result)
            
            return RecognitionResult(
                text=text,
                confidence=confidence,
                language=detected_language,
                is_final=True,
                timestamp=time.time(),
                duration=len(audio_data) / self.sample_rate,
                processing_time=processing_time,
                audio_energy=audio_energy
            )
            
        except Exception as e:
            console.print(f"[bold red]❌ 处理错误: {str(e)}")
            return None
    
    def _recognition_worker(self):
        """识别工作线程 - 集成VAD"""
        try:
            while self.is_running:
                try:
                    audio_data = self.audio_queue.get(timeout=0.1)
                    self.audio_buffer.extend(audio_data)
                    
                    # 高性能VAD检测
                    vad_result = self._high_performance_vad(audio_data)
                    
                    if len(vad_result) == 4:  # voice_end with duration
                        vad_status, energy, confidence, duration = vad_result
                        self._fire_vad_event(vad_status, energy, confidence, duration)
                        
                        # 语音结束，开始识别
                        if len(self.audio_buffer) > 0:
                            self.total_recognitions += 1
                            self.status_text = "🔄 正在识别..."
                            
                            audio_array = np.array(self.audio_buffer)
                            avg_energy = np.sqrt(np.mean(audio_array ** 2))
                            
                            result = self._process_audio_chunk(audio_array, avg_energy)
                            if result:
                                self.successful_recognitions += 1
                                if self.on_final_result:
                                    self.on_final_result(result)
                        
                        # 重置缓冲区
                        self.audio_buffer = []
                        self.status_text = f"等待语音... ({self.distance_desc})"
                        
                    else:  # 其他VAD状态
                        vad_status, energy, confidence = vad_result
                        self._fire_vad_event(vad_status, energy, confidence)
                        
                        # 更新状态显示
                        if vad_status == VADStatus.VOICE_START:
                            self.status_text = f"🎤 语音开始 (能量: {energy:.4f})"
                        elif vad_status == VADStatus.VOICE_ACTIVE:
                            self.status_text = f"🗣️ 语音活跃 (能量: {energy:.4f})"
                        elif vad_status == VADStatus.DISTANCE_REJECT:
                            self.status_text = f"🔴 距离过远 (能量: {energy:.4f} < {self.energy_threshold:.3f})"
                        elif vad_status == VADStatus.SILENCE:
                            self.status_text = f"🔇 静音状态 (能量: {energy:.4f})"
                    
                    # 记录能量历史
                    self.energy_history.append(energy)
                    if len(self.energy_history) > 100:
                        self.energy_history.pop(0)
                    
                    # 限制缓冲区大小
                    max_buffer_size = self.sample_rate * 20
                    if len(self.audio_buffer) > max_buffer_size:
                        keep_size = self.sample_rate * 15
                        self.audio_buffer = self.audio_buffer[-keep_size:]
                    
                except queue.Empty:
                    continue
                except Exception as e:
                    console.print(f"[bold red]❌ 工作线程错误: {str(e)}")
                    
        except Exception as e:
            error_msg = f"识别处理错误: {str(e)}"
            console.print(f"[bold red]❌ {error_msg}")
            if self.on_error:
                self.on_error(error_msg)
    
    # 🎯 对话模型接口方法
    
    def set_vad_callbacks(self, 
                         on_voice_start: Callable[[float, float], None] = None,
                         on_voice_end: Callable[[float, float], None] = None, 
                         on_voice_active: Callable[[float], None] = None,
                         on_vad_event: Callable[[VADEvent], None] = None):
        """设置VAD回调 - 对话模型使用"""
        self.on_voice_start = on_voice_start
        self.on_voice_end = on_voice_end  
        self.on_voice_active = on_voice_active
        self.on_vad_event = on_vad_event
    
    def notify_tts_stopped(self):
        """通知ASR TTS已停止 - 用于回音抑制"""
        self.last_tts_stop_time = time.time()
        
    def _is_in_echo_suppression_period(self):
        """检查是否在回音抑制期内"""
        if not self.echo_suppression_enabled:
            return False
        return (time.time() - self.last_tts_stop_time) < self.echo_suppression_duration
        console.print("[bold green]✅ VAD回调已设置")
    
    def get_current_vad_status(self) -> VADStatus:
        """获取当前VAD状态"""
        return self.current_vad_status
    
    def is_user_speaking(self) -> bool:
        """用户是否正在说话 - 对话模型可用此判断是否打断TTS"""
        return self.current_vad_status in [VADStatus.VOICE_START, VADStatus.VOICE_ACTIVE]
    
    def get_current_voice_energy(self) -> float:
        """获取当前语音能量"""
        return self.current_energy
    
    def adjust_vad_sensitivity(self, sensitivity: float):
        """动态调整VAD敏感度 (0.5-2.0)"""
        self.vad_sensitivity = max(0.5, min(2.0, sensitivity))
        base_threshold = self._calculate_energy_threshold(0.5)  # 基础0.5米阈值
        self.energy_threshold = base_threshold * self.vad_sensitivity
        self.silence_threshold = self.energy_threshold * 0.3
        console.print(f"[bold blue]🎯 VAD敏感度调整: {self.vad_sensitivity:.1f} (阈值: {self.energy_threshold:.3f})")
    
    # 标准接口方法
    
    def start_continuous_recognition(self):
        """开始连续识别"""
        try:
            if self.is_running:
                console.print("[bold yellow]⚠️ 已在运行中")
                return
            
            if not self.model:
                raise Exception("模型未加载")
            
            console.print("[bold green]🎙️ 开始高性能VAD识别...")
            console.print(f"[bold cyan]📏 距离控制: {self.distance_desc}")
            console.print(f"[bold magenta]🎯 VAD功能: 已启用，敏感度 {self.vad_sensitivity:.1f}")
            
            self.is_running = True
            self.total_recognitions = 0
            self.successful_recognitions = 0
            self.vad_events_count = 0
            self.distance_rejections = 0
            self.energy_history = []
            
            # 清空队列和缓冲区
            while not self.audio_queue.empty():
                try:
                    self.audio_queue.get_nowait()
                except queue.Empty:
                    break
            
            self.audio_buffer = []
            self.status_text = "准备中..."
            
            # 启动音频流和识别线程
            self._start_audio_stream()
            self.recognition_thread = threading.Thread(target=self._recognition_worker, daemon=True)
            self.recognition_thread.start()
            
            console.print("[bold green]✅ 启动成功，VAD接口已就绪")
            self.status_text = f"等待语音... ({self.distance_desc})"
            
        except Exception as e:
            error_msg = f"启动失败: {str(e)}"
            console.print(f"[bold red]❌ {error_msg}")
            self.is_running = False
            if self.on_error:
                self.on_error(error_msg)
    
    def stop_continuous_recognition(self):
        """停止连续识别"""
        try:
            if not self.is_running:
                console.print("[bold yellow]⚠️ 未在运行")
                return
            
            console.print("[bold yellow]🛑 停止识别...")
            self.is_running = False
            self.status_text = "正在停止..."
            
            self._stop_audio_stream()
            
            if self.recognition_thread and self.recognition_thread.is_alive():
                self.recognition_thread.join(timeout=2.0)
            
            console.print("[bold green]✅ 停止成功")
            self.status_text = "已停止"
            
        except Exception as e:
            error_msg = f"停止失败: {str(e)}"
            console.print(f"[bold red]❌ {error_msg}")
    
    def get_status_table(self) -> Table:
        """状态表格"""
        table = Table(title="🎯 高性能VAD + 语音识别状态", box=box.ROUNDED)
        table.add_column("项目", style="cyan", no_wrap=True)
        table.add_column("状态", style="magenta")
        table.add_column("数值", style="green")
        
        # 模型信息
        table.add_row("🤖 模型", f"{self.model_size} ({self.device})", "")
        table.add_row("🌐 语言", "中文 + 英文", "")
        
        # VAD状态
        vad_emoji = {
            VADStatus.SILENCE: "🔇",
            VADStatus.VOICE_START: "🎤", 
            VADStatus.VOICE_ACTIVE: "🗣️",
            VADStatus.VOICE_END: "⏹️",
            VADStatus.DISTANCE_REJECT: "🔴"
        }
        table.add_row("🎯 VAD状态", f"{vad_emoji.get(self.current_vad_status, '❓')} {self.current_vad_status.value}", "")
        table.add_row("🎚️ VAD敏感度", f"{self.vad_sensitivity:.1f}", "")
        
        # 距离控制
        table.add_row("📏 距离限制", self.distance_desc, "")
        table.add_row("🔊 能量阈值", f"{self.energy_threshold:.3f}", "")
        table.add_row("📈 当前能量", f"{self.current_energy:.4f}", 
                     "🟢 合适" if self.current_energy > self.energy_threshold else "🔴 过远")
        
        # 运行状态
        table.add_row("💬 当前状态", self.status_text, "")
        
        # 统计信息
        table.add_row("📊 识别次数", str(self.total_recognitions), "")
        table.add_row("✅ 成功识别", str(self.successful_recognitions), "")
        table.add_row("🎯 VAD事件", str(self.vad_events_count), "")
        table.add_row("🚫 距离拒绝", str(self.distance_rejections), "")
        
        # 平均能量
        if self.energy_history:
            avg_energy = np.mean(self.energy_history)
            table.add_row("📊 平均能量", f"{avg_energy:.4f}", "")
        
        return table

def main():
    """主函数 - 演示VAD功能"""
    
    results_history = []
    vad_events_log = []
    
    def on_final_result(result: RecognitionResult):
        results_history.append(result)
    
    def on_error(error_msg: str):
        console.print(f"[bold red]❌ 错误: {error_msg}")
    
    # 🎯 VAD事件处理 - 对话模型可以参考这些回调
    def on_voice_start(timestamp: float, energy: float):
        """语音开始 - 重要：用于打断TTS"""
        console.print(f"[bold green]🎤 语音开始! 时间: {time.strftime('%H:%M:%S', time.localtime(timestamp))}, 能量: {energy:.4f}")
        # 在实际对话系统中，这里可以：
        # 1. 立即停止TTS播放
        # 2. 通知对话管理器用户开始说话
    
    def on_voice_end(timestamp: float, duration: float):
        """语音结束 - 重要：用于触发识别"""
        console.print(f"[bold blue]⏹️ 语音结束! 时长: {duration:.1f}秒")
        # 在实际对话系统中，这里可以：
        # 1. 准备开始ASR识别
        # 2. 显示"正在思考..."状态
    
    def on_voice_active(energy: float):
        """语音活跃中 - 可用于实时反馈"""
        pass  # 避免过多输出，实际使用中可以更新UI状态
    
    def on_vad_event(vad_event: VADEvent):
        """VAD事件 - 完整事件记录"""
        vad_events_log.append(vad_event)
        if len(vad_events_log) > 50:  # 保留最近50个事件
            vad_events_log.pop(0)
    
    # 创建高性能VAD识别器
    recognizer = HighPerformanceVADWhisperRecognizer(
        model_size="base",
        chunk_duration=2.0,             # 🔄 保持2秒处理时间
        distance_threshold=0.8,         # 🔄 适中距离控制，减少过滤
        use_gpu=True,
        vad_sensitivity=1.5,            # 🔄 适中敏感度，平衡检测与噪音
        enable_audio_enhancement=False, # 已禁用，保持高性能
        debug_vad=True                  # 🔑 保持调试，观察VAD检测情况
    )
    
    # 设置识别回调
    recognizer.on_final_result = on_final_result
    recognizer.on_error = on_error
    
    # 🎯 设置VAD回调 - 对话模型的核心接口
    recognizer.set_vad_callbacks(
        on_voice_start=on_voice_start,
        on_voice_end=on_voice_end,
        on_voice_active=on_voice_active,
        on_vad_event=on_vad_event
    )
    
    def create_results_table() -> Table:
        """结果表格"""
        table = Table(title=f"📝 识别结果 (共{len(results_history)}条)", box=box.ROUNDED, show_lines=True)
        table.add_column("序号", style="cyan", width=4)
        table.add_column("时间", style="cyan", width=8)
        table.add_column("语言", style="blue", width=4)
        table.add_column("置信度", style="yellow", width=6)
        table.add_column("耗时", style="green", width=6)
        table.add_column("能量", style="red", width=6)
        table.add_column("内容", style="white", no_wrap=False)
        
        for idx, result in enumerate(results_history, 1):
            time_str = time.strftime("%H:%M:%S", time.localtime(result.timestamp))
            confidence_str = f"{result.confidence:.0%}"
            confidence_color = "green" if result.confidence >= 0.7 else "yellow" if result.confidence >= 0.4 else "red"
            
            table.add_row(
                str(idx),
                time_str,
                result.language,
                f"[{confidence_color}]{confidence_str}[/{confidence_color}]",
                f"{result.processing_time:.1f}s",
                f"{result.audio_energy:.3f}",
                result.text
            )
        
        return table
    
    def create_vad_log_table() -> Table:
        """VAD事件日志表格"""
        table = Table(title=f"🎯 VAD事件日志 (最近{len(vad_events_log)}条)", box=box.ROUNDED)
        table.add_column("时间", style="cyan", width=8)
        table.add_column("事件", style="magenta", width=12)
        table.add_column("能量", style="red", width=8)
        table.add_column("置信度", style="yellow", width=6)
        
        for event in vad_events_log[-10:]:  # 显示最近10条
            time_str = time.strftime("%H:%M:%S", time.localtime(event.timestamp))
            event_emoji = {
                VADStatus.SILENCE: "🔇 静音",
                VADStatus.VOICE_START: "🎤 开始",
                VADStatus.VOICE_ACTIVE: "🗣️ 活跃", 
                VADStatus.VOICE_END: "⏹️ 结束",
                VADStatus.DISTANCE_REJECT: "🔴 拒绝"
            }
            
            table.add_row(
                time_str,
                event_emoji.get(event.status, event.status.value),
                f"{event.energy:.4f}",
                f"{event.confidence:.1%}" if event.confidence > 0 else "N/A"
            )
        
        return table
    
    def create_layout() -> Layout:
        layout = Layout()
        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="status", size=18),    # VAD状态表格
            Layout(name="vad_log", size=8),    # VAD事件日志
            Layout(name="results", ratio=1),   # 识别结果
            Layout(name="footer", size=2)
        )
        return layout
    
    try:
        console.print(Panel.fit(
            "[bold blue]🎯 高性能VAD + 语音识别系统[/bold blue]\n"
            f"[cyan]🤖 模型: {recognizer.model_size} ({recognizer.device})[/cyan]\n"
            "[yellow]📏 距离控制: 50cm以内触发识别[/yellow]\n"
            "[green]🎯 VAD功能: 完整支持，提供对话模型接口[/green]\n"
            "[magenta]⚡ 高性能: 优化计算，保持实时响应[/magenta]",
            title="VAD + 语音识别系统",
            border_style="blue"
        ))
        
        recognizer.start_continuous_recognition()
        layout = create_layout()
        
        with Live(layout, refresh_per_second=3, screen=True) as live:
            while True:
                try:
                    layout["header"].update(
                        Panel(Align.center("[bold green]🎯 VAD + 语音识别系统 - 运行中[/bold green]"), style="green")
                    )
                    
                    layout["status"].update(recognizer.get_status_table())
                    layout["vad_log"].update(create_vad_log_table())
                    layout["results"].update(create_results_table())
                    
                    # 显示当前用户说话状态
                    is_speaking = recognizer.is_user_speaking()
                    speaking_status = "🗣️ 用户正在说话" if is_speaking else "🔇 用户未说话"
                    
                    layout["footer"].update(
                        Panel(Align.center(f"[dim]Ctrl+C停止 | VAD接口已就绪 | {speaking_status}[/dim]"), style="dim")
                    )
                    
                    time.sleep(0.33)
                    
                except KeyboardInterrupt:
                    break
                    
    except KeyboardInterrupt:
        console.print("\n[bold yellow]🛑 用户中断...[/bold yellow]")
    finally:
        recognizer.stop_continuous_recognition()
        
        if results_history:
            confidences = [r.confidence for r in results_history if r.confidence > 0]
            processing_times = [r.processing_time for r in results_history if r.processing_time > 0]
            
            avg_confidence = np.mean(confidences) if confidences else 0
            avg_processing_time = np.mean(processing_times) if processing_times else 0
            
            console.print(Panel.fit(
                f"[bold green]📊 运行统计[/bold green]\n"
                f"[cyan]总识别: {len(results_history)}次[/cyan]\n"
                f"[cyan]VAD事件: {recognizer.vad_events_count}次[/cyan]\n"
                f"[cyan]距离拒绝: {recognizer.distance_rejections}次[/cyan]\n"
                f"[cyan]平均置信度: {avg_confidence:.1%}[/cyan]\n"
                f"[cyan]平均耗时: {avg_processing_time:.1f}秒[/cyan]",
                title="统计报告",
                border_style="green"
            ))
            
            console.print("\n[bold blue]📜 识别记录:[/bold blue]")
            for idx, result in enumerate(results_history, 1):
                time_str = time.strftime("%H:%M:%S", time.localtime(result.timestamp))
                console.print(f"[cyan]{idx}.[/cyan] [{time_str}] [{result.confidence:.0%}] {result.text}")
        
        console.print("[bold blue] VAD系统已退出[/bold blue]")

if __name__ == "__main__":
    main()
