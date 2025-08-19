"""
ChaCha Voice - 外部服务语音助手系统

一个支持多种外部 API 服务的实时语音助手系统，具有灵活的模块化架构和本地备用功能。
"""

__version__ = "0.1.0"
__author__ = "ChaCha Voice Team"
__email__ = "contact@chacha-voice.com"

from .core.voice_chat import VoiceChat
from .core.asr import HighPerformanceVADWhisperRecognizer, RecognitionResult
from .core.llm import LLMManager, OllamaModelInterface
from .core.tts import EdgeTTSTest

__all__ = [
    "VoiceChat",
    "HighPerformanceVADWhisperRecognizer",
    "RecognitionResult", 
    "LLMManager",
    "OllamaModelInterface",
    "EdgeTTSTest",
] 