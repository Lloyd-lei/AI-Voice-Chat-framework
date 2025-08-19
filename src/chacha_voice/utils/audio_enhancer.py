#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
音频增强模块 - 使用 librosa 提升语音识别准确率
集成到现有的语音识别流程中
"""

import numpy as np
import time
import logging
from typing import Tuple, Dict, Optional

# 尝试导入librosa，如果失败则禁用增强功能
try:
    import librosa
    LIBROSA_AVAILABLE = True
    print("✅ Librosa可用 - 音频增强功能已启用")
except ImportError:
    LIBROSA_AVAILABLE = False
    print("⚠️ Librosa不可用 - 将使用基础音频处理")

# 设置日志
logger = logging.getLogger(__name__)

class AudioEnhancer:
    """
    音频增强处理器
    使用librosa优化音频质量，提升ASR准确率
    """
    
    def __init__(self, 
                 target_sr: int = 16000,
                 enable_enhancement: bool = True,
                 enhancement_level: str = "standard"):
        """
        初始化音频增强器
        
        Args:
            target_sr: 目标采样率 (Whisper标准16kHz)
            enable_enhancement: 是否启用增强功能
            enhancement_level: 增强级别 ('basic', 'standard', 'aggressive')
        """
        self.target_sr = target_sr
        self.enable_enhancement = enable_enhancement and LIBROSA_AVAILABLE
        self.enhancement_level = enhancement_level
        
        # 根据增强级别设置参数
        self._setup_enhancement_params()
        
        # 性能统计
        self.stats = {
            'total_processed': 0,
            'total_enhancement_time': 0,
            'average_processing_time': 0
        }
        
        if self.enable_enhancement:
            logger.info(f"🎵 音频增强器初始化完成 - 级别: {enhancement_level}")
        else:
            logger.info("📻 使用基础音频处理 (librosa不可用)")
    
    def _setup_enhancement_params(self):
        """根据增强级别设置参数"""
        if self.enhancement_level == "basic":
            self.preemphasis_coef = 0.95
            self.trim_db = 25
            self.noise_reduction_alpha = 1.0
            self.min_audio_length = 0.2  # 最小音频长度(秒)
        elif self.enhancement_level == "standard":
            self.preemphasis_coef = 0.97
            self.trim_db = 20
            self.noise_reduction_alpha = 1.5
            self.min_audio_length = 0.1
        elif self.enhancement_level == "aggressive":
            self.preemphasis_coef = 0.98
            self.trim_db = 15
            self.noise_reduction_alpha = 2.0
            self.min_audio_length = 0.05
        else:
            # 默认使用standard
            self._setup_enhancement_params()
            return
    
    def enhance_for_whisper(self, audio_data: np.ndarray, original_sr: int) -> Tuple[np.ndarray, Dict]:
        """
        为Whisper ASR优化音频数据
        
        Args:
            audio_data: 原始音频数据
            original_sr: 原始采样率
            
        Returns:
            (增强后的音频数据, 处理统计信息)
        """
        start_time = time.time()
        
        # 基础统计信息
        stats = {
            'original_duration': len(audio_data) / original_sr,
            'original_sr': original_sr,
            'target_sr': self.target_sr,
            'enhancement_enabled': self.enable_enhancement,
            'enhancement_level': self.enhancement_level
        }
        
        if not self.enable_enhancement or not LIBROSA_AVAILABLE:
            # 基础处理：只做重采样和标准化
            processed_audio = self._basic_processing(audio_data, original_sr, stats)
        else:
            # 完整增强处理
            processed_audio = self._enhanced_processing(audio_data, original_sr, stats)
        
        # 计算处理时间
        processing_time = time.time() - start_time
        stats['processing_time'] = processing_time
        stats['final_duration'] = len(processed_audio) / self.target_sr
        stats['length_ratio'] = stats['final_duration'] / stats['original_duration']
        
        # 更新全局统计
        self._update_global_stats(processing_time)
        
        return processed_audio, stats
    
    def _basic_processing(self, audio_data: np.ndarray, original_sr: int, stats: Dict) -> np.ndarray:
        """基础音频处理 - 不依赖librosa"""
        processed_audio = audio_data.copy()
        
        # 标准化
        max_val = np.max(np.abs(processed_audio))
        if max_val > 0:
            processed_audio = processed_audio / max_val
        stats['normalized'] = True
        
        # 重采样 (如果需要且librosa可用)
        if original_sr != self.target_sr and LIBROSA_AVAILABLE:
            processed_audio = librosa.resample(
                processed_audio, 
                orig_sr=original_sr, 
                target_sr=self.target_sr
            )
            stats['resampled'] = True
        else:
            stats['resampled'] = False
        
        stats['enhanced_features'] = ['normalization']
        return processed_audio
    
    def _enhanced_processing(self, audio_data: np.ndarray, original_sr: int, stats: Dict) -> np.ndarray:
        """完整的音频增强处理流程"""
        processed_audio = audio_data.copy()
        enhanced_features = []
        
        try:
            # 1. 初始标准化
            processed_audio = librosa.util.normalize(processed_audio)
            enhanced_features.append('normalization')
            
            # 2. 智能静音剪裁 (只对较长音频进行)
            if len(processed_audio) / original_sr > self.min_audio_length:
                original_length = len(processed_audio)
                processed_audio, _ = librosa.effects.trim(
                    processed_audio, 
                    top_db=self.trim_db,
                    frame_length=1024,
                    hop_length=256
                )
                
                trimmed_seconds = (original_length - len(processed_audio)) / original_sr
                if trimmed_seconds > 0.02:  # 只记录显著的剪裁
                    stats['trimmed_seconds'] = trimmed_seconds
                    enhanced_features.append('silence_trimming')
                else:
                    stats['trimmed_seconds'] = 0
            else:
                stats['trimmed_seconds'] = 0
            
            # 3. 预加重 (增强高频成分)
            processed_audio = librosa.effects.preemphasis(
                processed_audio, 
                coef=self.preemphasis_coef
            )
            enhanced_features.append('preemphasis')
            
            # 4. 轻度降噪 (只对足够长的音频)
            if len(processed_audio) / original_sr > 0.3:
                processed_audio = self._spectral_noise_reduction(processed_audio, original_sr)
                enhanced_features.append('noise_reduction')
                stats['noise_reduced'] = True
            else:
                stats['noise_reduced'] = False
            
            # 5. 高质量重采样
            if original_sr != self.target_sr:
                processed_audio = librosa.resample(
                    processed_audio,
                    orig_sr=original_sr,
                    target_sr=self.target_sr,
                    res_type='kaiser_best'
                )
                enhanced_features.append('high_quality_resampling')
                stats['resampled'] = True
            else:
                stats['resampled'] = False
            
            # 6. 最终标准化
            processed_audio = librosa.util.normalize(processed_audio)
            
            stats['enhanced_features'] = enhanced_features
            
        except Exception as e:
            # 如果增强处理失败，回退到基础处理
            logger.warning(f"音频增强失败，使用基础处理: {e}")
            processed_audio = self._basic_processing(audio_data, original_sr, stats)
            stats['enhancement_error'] = str(e)
        
        return processed_audio
    
    def _spectral_noise_reduction(self, audio: np.ndarray, sr: int) -> np.ndarray:
        """基于频谱的温和降噪"""
        try:
            # 短时傅里叶变换
            stft = librosa.stft(audio, n_fft=1024, hop_length=256)
            magnitude = np.abs(stft)
            phase = np.angle(stft)
            
            # 估计噪声谱 (使用前5%的帧)
            noise_frame_count = max(1, int(magnitude.shape[1] * 0.05))
            noise_spectrum = np.median(magnitude[:, :noise_frame_count], axis=1, keepdims=True)
            
            # 温和的谱减法
            enhanced_magnitude = magnitude - self.noise_reduction_alpha * noise_spectrum
            # 保留至少20%的原始信号
            enhanced_magnitude = np.maximum(enhanced_magnitude, 0.2 * magnitude)
            
            # 重构音频
            enhanced_stft = enhanced_magnitude * np.exp(1j * phase)
            enhanced_audio = librosa.istft(enhanced_stft, hop_length=256)
            
            return enhanced_audio
            
        except Exception as e:
            logger.warning(f"频谱降噪失败: {e}")
            return audio
    
    def _update_global_stats(self, processing_time: float):
        """更新全局处理统计"""
        self.stats['total_processed'] += 1
        self.stats['total_enhancement_time'] += processing_time
        self.stats['average_processing_time'] = (
            self.stats['total_enhancement_time'] / self.stats['total_processed']
        )
    
    def get_performance_stats(self) -> Dict:
        """获取性能统计信息"""
        return self.stats.copy()
    
    def is_available(self) -> bool:
        """检查增强功能是否可用"""
        return LIBROSA_AVAILABLE and self.enable_enhancement

# 全局实例，供其他模块使用
default_enhancer = AudioEnhancer(enable_enhancement=True, enhancement_level="standard")

def enhance_audio_for_asr(audio_data: np.ndarray, sr: int) -> Tuple[np.ndarray, Dict]:
    """
    便捷函数：使用默认配置增强音频
    
    Args:
        audio_data: 音频数据
        sr: 采样率
        
    Returns:
        (增强后的音频, 统计信息)
    """
    return default_enhancer.enhance_for_whisper(audio_data, sr)