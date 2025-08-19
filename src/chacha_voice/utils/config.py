#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
配置管理模块
支持环境变量、配置文件和命令行参数的统一管理
"""

import os
import json
import logging
from typing import Dict, Any, Optional, Union
from pathlib import Path
from dataclasses import dataclass, asdict, field
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

@dataclass
class ASRConfig:
    """ASR配置"""
    provider: str = "whisper"  # whisper, azure
    model_size: str = "base"
    use_gpu: bool = False
    sample_rate: int = 16000
    chunk_duration: float = 2.0
    enable_audio_enhancement: bool = True
    enhancement_level: str = "standard"  # basic, standard, aggressive
    
    # Azure ASR 配置
    azure_key: Optional[str] = None
    azure_region: str = "eastus"
    azure_language: str = "zh-CN"

@dataclass
class LLMConfig:
    """LLM配置"""
    provider: str = "ollama"  # ollama, openai, azure
    model_name: str = "qwen2.5:3b"
    temperature: float = 0.7
    max_tokens: int = 1000
    system_prompt: str = "你是一个友好的AI助手，回答要简洁自然。"
    
    # OpenAI 配置
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    
    # Ollama 配置
    ollama_host: str = "localhost:11434"
    
    # Azure OpenAI 配置
    azure_openai_key: Optional[str] = None
    azure_openai_endpoint: Optional[str] = None
    azure_openai_version: str = "2024-02-01"

@dataclass
class TTSConfig:
    """TTS配置"""
    provider: str = "edge"  # edge, azure, openai
    voice: str = "zh-CN-YunxiNeural"
    rate: str = "+25%"
    pitch: str = "+0Hz"
    volume: str = "+0%"
    
    # Azure TTS 配置
    azure_key: Optional[str] = None
    azure_region: str = "eastus"
    
    # OpenAI TTS 配置
    openai_voice: str = "nova"
    openai_model: str = "tts-1"

@dataclass
class VADConfig:
    """VAD配置"""
    provider: str = "webrtc"  # webrtc, energy
    sensitivity: float = 1.0
    distance_threshold: float = 0.5
    silence_duration: float = 1.0
    voice_duration: float = 0.3
    
    # WebRTC VAD 特定配置
    webrtc_mode: int = 3  # 0-3, 越高越敏感

@dataclass
class AudioConfig:
    """音频配置"""
    input_device: Optional[int] = None
    output_device: Optional[int] = None
    sample_rate: int = 16000
    channels: int = 1
    chunk_size: int = 1024
    audio_format: str = "int16"

@dataclass
class LoggingConfig:
    """日志配置"""
    level: str = "INFO"
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    file_enabled: bool = True
    file_path: str = "logs/chacha_voice.log"
    max_file_size: int = 10 * 1024 * 1024  # 10MB
    backup_count: int = 5

@dataclass
class AppConfig:
    """应用主配置"""
    # 子配置
    asr: ASRConfig = field(default_factory=ASRConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    vad: VADConfig = field(default_factory=VADConfig)
    audio: AudioConfig = field(default_factory=AudioConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    
    # 应用级配置
    app_name: str = "ChaCha Voice"
    version: str = "0.1.0"
    debug: bool = False
    
    # 性能配置
    max_conversation_history: int = 20
    enable_metrics: bool = False
    metrics_port: int = 9090
    
    # 安全配置
    allow_external_access: bool = False
    api_rate_limit: int = 100  # requests per minute

class ConfigManager:
    """配置管理器"""
    
    def __init__(self, config_file: Optional[Union[str, Path]] = None):
        self.config_file = Path(config_file) if config_file else None
        self.config = AppConfig()
        
        # 加载配置的优先级：
        # 1. 默认配置 (已在dataclass中定义)
        # 2. 配置文件
        # 3. 环境变量
        self._load_config()
    
    def _load_config(self):
        """加载配置"""
        # 1. 加载 .env 文件
        load_dotenv()
        
        # 2. 从配置文件加载
        if self.config_file and self.config_file.exists():
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config_data = json.load(f)
                self._update_config_from_dict(config_data)
                logger.info(f"已从配置文件加载配置: {self.config_file}")
            except Exception as e:
                logger.warning(f"无法加载配置文件 {self.config_file}: {e}")
        
        # 3. 从环境变量加载
        self._load_from_env()
        
        logger.info("配置加载完成")
    
    def _update_config_from_dict(self, config_dict: Dict[str, Any]):
        """从字典更新配置"""
        for section, values in config_dict.items():
            if hasattr(self.config, section) and isinstance(values, dict):
                section_config = getattr(self.config, section)
                for key, value in values.items():
                    if hasattr(section_config, key):
                        setattr(section_config, key, value)
    
    def _load_from_env(self):
        """从环境变量加载配置"""
        # ASR 配置
        if api_key := os.getenv("AZURE_SPEECH_KEY"):
            self.config.asr.azure_key = api_key
        if region := os.getenv("AZURE_SPEECH_REGION"):
            self.config.asr.azure_region = region
        
        # LLM 配置
        if api_key := os.getenv("OPENAI_API_KEY"):
            self.config.llm.openai_api_key = api_key
        if base_url := os.getenv("OPENAI_BASE_URL"):
            self.config.llm.openai_base_url = base_url
        if azure_key := os.getenv("AZURE_OPENAI_KEY"):
            self.config.llm.azure_openai_key = azure_key
        if azure_endpoint := os.getenv("AZURE_OPENAI_ENDPOINT"):
            self.config.llm.azure_openai_endpoint = azure_endpoint
        
        # TTS 配置
        if api_key := os.getenv("AZURE_SPEECH_KEY"):
            self.config.tts.azure_key = api_key
        if region := os.getenv("AZURE_SPEECH_REGION"):
            self.config.tts.azure_region = region
        
        # 应用配置
        if debug := os.getenv("DEBUG"):
            self.config.debug = debug.lower() in ("true", "1", "yes")
        if log_level := os.getenv("LOG_LEVEL"):
            self.config.logging.level = log_level.upper()
        
        # GPU 配置
        if gpu_enabled := os.getenv("GPU_ENABLED"):
            self.config.asr.use_gpu = gpu_enabled.lower() in ("true", "1", "yes")
        
        # 音频增强配置
        if enhancement_level := os.getenv("ENHANCEMENT_LEVEL"):
            self.config.asr.enhancement_level = enhancement_level
    
    def save_config(self, file_path: Optional[Union[str, Path]] = None):
        """保存配置到文件"""
        target_file = Path(file_path) if file_path else self.config_file
        if not target_file:
            raise ValueError("未指定配置文件路径")
        
        # 确保目录存在
        target_file.parent.mkdir(parents=True, exist_ok=True)
        
        # 转换为字典并保存
        config_dict = asdict(self.config)
        
        try:
            with open(target_file, 'w', encoding='utf-8') as f:
                json.dump(config_dict, f, indent=2, ensure_ascii=False)
            logger.info(f"配置已保存到: {target_file}")
        except Exception as e:
            logger.error(f"保存配置失败: {e}")
            raise
    
    def get_config(self) -> AppConfig:
        """获取配置对象"""
        return self.config
    
    def update_config(self, **kwargs):
        """更新配置"""
        for key, value in kwargs.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
            else:
                logger.warning(f"未知配置项: {key}")
    
    def validate_config(self) -> bool:
        """验证配置"""
        errors = []
        
        # 验证必需的API密钥
        if self.config.asr.provider == "azure" and not self.config.asr.azure_key:
            errors.append("Azure ASR 需要 AZURE_SPEECH_KEY")
        
        if self.config.llm.provider == "openai" and not self.config.llm.openai_api_key:
            errors.append("OpenAI LLM 需要 OPENAI_API_KEY")
        
        if self.config.tts.provider == "azure" and not self.config.tts.azure_key:
            errors.append("Azure TTS 需要 AZURE_SPEECH_KEY")
        
        # 验证数值范围
        if not 0 <= self.config.llm.temperature <= 2:
            errors.append("LLM temperature 必须在 0-2 范围内")
        
        if not 0 <= self.config.vad.sensitivity <= 3:
            errors.append("VAD sensitivity 必须在 0-3 范围内")
        
        if errors:
            for error in errors:
                logger.error(f"配置验证错误: {error}")
            return False
        
        logger.info("配置验证通过")
        return True

# 全局配置实例
_config_manager: Optional[ConfigManager] = None

def get_config_manager(config_file: Optional[Union[str, Path]] = None) -> ConfigManager:
    """获取全局配置管理器"""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager(config_file)
    return _config_manager

def get_config() -> AppConfig:
    """获取全局配置"""
    return get_config_manager().get_config() 