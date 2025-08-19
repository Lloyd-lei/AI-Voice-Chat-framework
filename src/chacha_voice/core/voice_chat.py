#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
语音聊天主控制器 - 重构版本
基于原始的FastVoiceChat，保持核心逻辑不变，只进行模块化重构
"""

import asyncio
import time
import queue
import threading
import logging
import re
from enum import Enum
from typing import Optional

# 导入重构后的模块
from .asr import HighPerformanceVADWhisperRecognizer, RecognitionResult
from .llm import LLMManager, OllamaModelInterface
from .tts import EdgeTTSTest

# 设置日志
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

class ChatState(Enum):
    """简化的聊天状态"""
    LISTENING = "listening"    # 等待用户输入
    THINKING = "thinking"      # LLM处理中
    SPEAKING = "speaking"      # TTS播放中

class VoiceChat:
    """语音聊天主控制器 - 基于原FastVoiceChat重构"""
    
    def __init__(self, config=None):
        print("🚀 初始化语音聊天系统...")
        
        # 配置
        self.config = config or self._get_default_config()
        
        # 核心组件
        self.asr = None
        self.llm_manager = None 
        self.tts_engine = None
        
        # 状态管理 - 保持原有简化设计
        self.state = ChatState.LISTENING
        self.state_lock = threading.Lock()
        
        # 输入队列 - 保持原有设计
        self.voice_queue = queue.Queue()
        self.keyboard_queue = queue.Queue()
        
        # 控制变量
        self.is_running = True
        self.conversation_id = None
        
        # TTS控制
        self.current_tts_task = None
        
        print("✅ 语音聊天系统初始化完成")
    
    def _get_default_config(self):
        """获取默认配置"""
        return {
            'asr': {
                'model_size': 'base',
                'use_gpu': False,
                'distance_threshold': 0.5,
                'vad_sensitivity': 1.0,
                'enable_audio_enhancement': True,
                'enhancement_level': 'standard'
            },
            'llm': {
                'model_name': 'qwen2.5:3b',
                'system_prompt': '你是一个友好的AI助手，回答要简洁自然。'
            },
            'tts': {
                'voice': 'zh-CN-YunxiNeural',
                'rate': '+25%'
            }
        }
    
    def _clean_text_for_tts(self, text: str) -> str:
        """清理文本，移除对TTS不友好的内容 - 保持原有逻辑"""
        if not text or not text.strip():
            return ""
        
        # 原始文本备份用于调试
        original_text = text
        
        # 1. 移除或替换特殊符号
        # 移除星号标记 (markdown粗体/斜体)
        text = re.sub(r'\*+([^*]+)\*+', r'\1', text)
        
        # 移除下划线标记
        text = re.sub(r'_+([^_]+)_+', r'\1', text)
        
        # 移除markdown代码块
        text = re.sub(r'```[\s\S]*?```', '代码块', text)
        text = re.sub(r'`([^`]+)`', r'\1', text)
        
        # 2. 处理特殊标点和符号
        # 移除多余的特殊符号和标点
        text = re.sub(r'[#@$%^&+=\[\]{}|\\<>~`*]', '', text)
        
        # 处理连续的标点符号
        text = re.sub(r'[.]{3,}', '...', text)  # 多于3个点改为省略号
        text = re.sub(r'[!]{2,}', '!', text)
        text = re.sub(r'[?]{2,}', '?', text)
        text = re.sub(r'[:]{2,}', ':', text)
        
        # 3. 处理网址和邮箱
        text = re.sub(r'http[s]?://[^\s]+', '网址链接', text)
        text = re.sub(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', '邮箱地址', text)
        
        # 处理类似GitHub链接等
        text = re.sub(r'github\.com/[^\s]+', '代码仓库', text)
        text = re.sub(r'www\.[^\s]+', '网站', text)
        
        # 4. 处理换行和空白
        # 将多个换行符替换为句号
        text = re.sub(r'\n{2,}', '。', text)
        text = re.sub(r'\n', '，', text)
        
        # 移除多余的空格
        text = re.sub(r'\s+', ' ', text)
        
        # 5. 处理括号内容
        # 移除圆括号内的纯英文内容
        text = re.sub(r'\([A-Za-z\s,.\-_]+\)', '', text)
        # 移除方括号内的内容
        text = re.sub(r'\[[A-Za-z\s,.\-_]+\]', '', text)
        
        # 6. 最终清理
        text = text.strip()
        
        # 确保文本以适当的标点符号结尾
        if text and not re.search(r'[.!?。！？]$', text):
            text += '。'
        
        # 调试输出（只在文本有明显变化时显示）
        if original_text.strip() != text.strip():
            # 计算变化的字符数
            char_diff = len(original_text) - len(text)
            if char_diff > 3:  # 只在显著变化时显示
                print(f"📝 TTS文本清理 (减少{char_diff}个字符):")
                print(f"   原始: {original_text[:50]}{'...' if len(original_text) > 50 else ''}")
                print(f"   清理: {text[:50]}{'...' if len(text) > 50 else ''}")
        
        return text
    
    async def initialize(self):
        """初始化所有组件 - 保持原有逻辑"""
        try:
            # 1. 初始化LLM
            print("🧠 初始化LLM...")
            self.llm_manager = LLMManager()
            model_interface = OllamaModelInterface(self.config['llm']['model_name'])
            self.llm_manager.add_model("default", model_interface)
            self.conversation_id = self.llm_manager.create_conversation(
                system_prompt=self.config['llm']['system_prompt']
            )
            
            # 2. 初始化ASR (启用音频增强)
            print("🎙️ 初始化ASR...")
            asr_config = self.config['asr']
            self.asr = HighPerformanceVADWhisperRecognizer(
                model_size=asr_config['model_size'],
                use_gpu=asr_config['use_gpu'],
                distance_threshold=asr_config['distance_threshold'],
                vad_sensitivity=asr_config['vad_sensitivity'],
                enable_audio_enhancement=asr_config['enable_audio_enhancement'],
                enhancement_level=asr_config['enhancement_level']
            )
            self.asr.on_final_result = self._on_voice_input
            self.asr.on_error = self._on_asr_error
            
            # 3. 初始化TTS
            print("🔊 初始化TTS...")
            self.tts_engine = EdgeTTSTest()
            
            print("✅ 所有组件初始化完成")
            return True
            
        except Exception as e:
            print(f"❌ 初始化失败: {e}")
            return False
    
    def _on_voice_input(self, result: RecognitionResult):
        """语音输入回调 - 保持原有逻辑"""
        if result and result.text.strip():
            text = result.text.strip()
            
            # 检查打断关键词
            interrupt_keywords = ['停止', 'stop', '暂停', 'pause', '不对', '重来']
            if any(keyword in text.lower() for keyword in interrupt_keywords):
                print(f"🛑 检测到打断关键词: {text}")
                # 创建异步任务处理打断
                asyncio.create_task(self._interrupt_tts(f"语音打断: {text}"))
                return
            
            # 普通语音输入
            self.voice_queue.put(text)
            print(f"🎙️ 语音输入: {text}")
    
    def _on_asr_error(self, error):
        """ASR错误回调 - 保持原有逻辑"""
        print(f"⚠️ ASR错误: {error}")
    
    def _keyboard_listener(self):
        """键盘输入监听 - 保持原有逻辑"""
        while self.is_running:
            try:
                user_input = input()
                if user_input.strip() == "":
                    # 空Enter = 打断
                    self.keyboard_queue.put("INTERRUPT")
                else:
                    # 文字输入
                    self.keyboard_queue.put(user_input.strip())
            except (EOFError, KeyboardInterrupt):
                break
            except Exception as e:
                print(f"⚠️ 键盘输入错误: {e}")
    
    async def _interrupt_tts(self, reason: str = "用户打断"):
        """异步打断TTS播放 - 保持原有逻辑"""
        interrupted = False
        
        with self.state_lock:
            if self.state in [ChatState.THINKING, ChatState.SPEAKING]:
                print(f"🛑 打断: {reason} (当前状态: {self.state.value})")
                
                # 取消当前TTS任务
                if self.current_tts_task and not self.current_tts_task.done():
                    self.current_tts_task.cancel()
                    print("🛑 TTS任务已取消")
                    self.current_tts_task = None
                
                # 立即切换到监听状态
                old_state = self.state
                self.state = ChatState.LISTENING
                interrupted = True
                
                print(f"✅ 状态切换: {old_state.value} → {self.state.value}")
        
        if interrupted:
            # 重启ASR (在锁外进行异步操作)
            if self.asr:
                self.asr.notify_tts_stopped()
                await asyncio.sleep(0.2)  # 短暂等待
                if not self.asr.is_running:
                    self.asr.start_continuous_recognition()
                    print("🔄 ASR已重启")
            return True
        
        return False
    
    async def _process_conversation(self, user_input: str):
        """处理对话 - 保持原有核心逻辑"""
        
        # 状态检查 - 如果正在说话或思考，先打断
        with self.state_lock:
            if self.state != ChatState.LISTENING:
                print(f"⚠️ 当前状态{self.state.value}，先打断再处理新输入")
        
        # 如果需要打断，先执行打断
        if self.state != ChatState.LISTENING:
            await self._interrupt_tts("新输入打断")
        
        # 再次检查状态并设置为思考
        with self.state_lock:
            if self.state == ChatState.LISTENING:
                self.state = ChatState.THINKING
            else:
                print(f"⚠️ 打断后状态异常: {self.state.value}")
                return
        
        try:
            print(f"\n用户: {user_input}")
            
            # 停止ASR
            if self.asr and self.asr.is_running:
                self.asr.stop_continuous_recognition()
            
            # LLM生成回复 - 使用非流式确保稳定
            start_time = time.time()
            response, metadata = await self.llm_manager.chat(
                conversation_id=self.conversation_id,
                message=user_input,
                model_name="default",
                stream=False  # 非流式，确保完整回复
            )
            llm_time = time.time() - start_time
            
            print(f"AI: {response}")
            print(f"⏱️ LLM用时: {llm_time:.2f}s")
            
            # 切换到说话状态
            with self.state_lock:
                if self.state == ChatState.THINKING:  # 确保没被打断
                    self.state = ChatState.SPEAKING
                else:
                    print("⚠️ 被打断，跳过TTS")
                    return
            
            # TTS播放 - 异步任务
            self.current_tts_task = asyncio.create_task(
                self._play_tts(response)
            )
            
            # 等待TTS完成
            await self.current_tts_task
            
        except asyncio.CancelledError:
            print("🛑 对话被取消")
        except Exception as e:
            print(f"❌ 对话处理错误: {e}")
        finally:
            # 确保返回监听状态
            with self.state_lock:
                if self.state in [ChatState.THINKING, ChatState.SPEAKING]:
                    self.state = ChatState.LISTENING
                    
                    # 重启ASR
                    if self.asr:
                        self.asr.notify_tts_stopped()
                        await asyncio.sleep(0.2)
                        if not self.asr.is_running:
                            self.asr.start_continuous_recognition()
                            print("🔄 ASR已重启")
    
    async def _play_tts(self, text: str):
        """播放TTS - 可被中断，保持原有逻辑"""
        try:
            start_time = time.time()
            
            # 清理文本，移除对TTS不友好的内容
            cleaned_text = self._clean_text_for_tts(text)
            
            if not cleaned_text or not cleaned_text.strip():
                print("⚠️ 文本清理后为空，跳过TTS")
                return
            
            # 使用清理后的文本进行TTS合成
            result = await self.tts_engine.synthesize_with_playback_control(
                text=cleaned_text,
                voice=self.config['tts']['voice'],
                rate=self.config['tts']['rate']
            )
            
            if result['success']:
                total_time = time.time() - start_time
                print(f"✅ TTS完成: {total_time:.2f}s")
            else:
                print(f"❌ TTS失败: {result.get('error')}")
                
        except asyncio.CancelledError:
            print("🛑 TTS被取消")
            raise
        except Exception as e:
            print(f"❌ TTS错误: {e}")
        finally:
            self.current_tts_task = None
    
    async def run(self):
        """运行聊天系统 - 保持原有主循环逻辑"""
        print("\n🚀 启动语音聊天系统")
        print("💡 语音输入: 直接说话")
        print("💡 文字输入: 输入文字+Enter")
        print("💡 打断TTS: 按Enter键或说'停止'")
        print("💡 退出程序: Ctrl+C")
        print("-" * 40)
        
        try:
            # 启动键盘监听
            keyboard_thread = threading.Thread(
                target=self._keyboard_listener, 
                daemon=True
            )
            keyboard_thread.start()
            
            # 启动ASR
            if self.asr:
                self.asr.start_continuous_recognition()
            
            # 主循环 - 保持原有简单高效设计
            while self.is_running:
                input_processed = False
                
                # 处理语音输入
                try:
                    voice_input = self.voice_queue.get_nowait()
                    await self._process_conversation(voice_input)
                    input_processed = True
                except queue.Empty:
                    pass
                
                # 处理键盘输入
                try:
                    keyboard_input = self.keyboard_queue.get_nowait()
                    if keyboard_input == "INTERRUPT":
                        success = await self._interrupt_tts("Enter键打断")
                        if success:
                            print("✅ 已通过Enter键打断")
                    else:
                        print(f"⌨️ 键盘输入: {keyboard_input}")
                        await self._process_conversation(keyboard_input)
                    input_processed = True
                except queue.Empty:
                    pass
                
                # 没有输入时短暂休眠
                if not input_processed:
                    await asyncio.sleep(0.05)
                
        except KeyboardInterrupt:
            print("\n🛑 用户退出")
        finally:
            await self._cleanup()
    
    async def _cleanup(self):
        """清理资源 - 保持原有逻辑"""
        print("\n🧹 清理资源...")
        self.is_running = False
        
        # 停止ASR
        if self.asr and self.asr.is_running:
            self.asr.stop_continuous_recognition()
        
        # 取消TTS任务
        if self.current_tts_task:
            self.current_tts_task.cancel()
            try:
                await self.current_tts_task
            except asyncio.CancelledError:
                pass
        
        print("✅ 清理完成") 