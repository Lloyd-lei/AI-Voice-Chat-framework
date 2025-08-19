#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Edge-TTS 测试脚本
使用微软Edge浏览器的TTS服务 - 免费且高质量
特点: 300-800ms延迟，神经网络声音，完全免费
当前最好方案，需要抽象成接口，方便调用
"""

import asyncio
import time
import tempfile
import os
import subprocess
import platform
import re
import threading
from typing import Optional, Dict, List

class EdgeTTSTest:
    def __init__(self):
        """初始化Edge-TTS测试器"""
        self.platform = platform.system()
        self.edge_tts_available = self._check_edge_tts()
        
        # Edge-TTS支持的高质量声音
        self.voices = {
            # 中文声音 (神经网络)
            'zh-CN-XiaoxiaoNeural': '晓晓 (温柔女声)',
            'zh-CN-YunxiNeural': '云希 (阳光男声)',
            'zh-CN-YunjianNeural': '云健 (成熟男声)',
            'zh-CN-XiaoyiNeural': '晓伊 (甜美女声)',
            'zh-CN-YunyangNeural': '云扬 (专业男声)',
            'zh-CN-XiaochenNeural': '晓辰 (温暖女声)',
            'zh-CN-XiaohanNeural': '晓涵 (稳重女声)',
            'zh-CN-XiaomengNeural': '晓梦 (少女声)',
            'zh-CN-XiaomoNeural': '晓墨 (知性女声)',
            'zh-CN-XiaoqiuNeural': '晓秋 (温情女声)',
            'zh-CN-XiaoruiNeural': '晓睿 (活泼女声)',
            'zh-CN-XiaoshuangNeural': '晓双 (少女声)',
            'zh-CN-XiaoxuanNeural': '晓萱 (优雅女声)',
            'zh-CN-XiaoyanNeural': '晓颜 (客服声)',
            'zh-CN-XiaoyouNeural': '晓悠 (儿童声)',
            'zh-CN-XiaozhenNeural': '晓甄 (亲切女声)',
            'zh-CN-YunfengNeural': '云枫 (温和男声)',
            'zh-CN-YunhaoNeural': '云皓 (激昂男声)',
            'zh-CN-YunxiaNeural': '云夏 (清爽男声)',
            'zh-CN-YunyeNeural': '云野 (磁性男声)',
            'zh-CN-YunzeNeural': '云泽 (温润男声)',
            
            # 英文声音 (神经网络)
            'en-US-AriaNeural': 'Aria (专业女声)',
            'en-US-JennyNeural': 'Jenny (友好女声)',
            'en-US-GuyNeural': 'Guy (新闻男声)',
            'en-US-AmberNeural': 'Amber (温暖女声)',
            'en-US-AnaNeural': 'Ana (读书声)',
            'en-US-BrandonNeural': 'Brandon (年轻男声)',
            'en-US-ChristopherNeural': 'Christopher (成熟男声)',
            'en-US-CoraNeural': 'Cora (活泼女声)',
            'en-US-ElizabethNeural': 'Elizabeth (优雅女声)',
            'en-US-EricNeural': 'Eric (叙述男声)',
            'en-US-JacobNeural': 'Jacob (清晰男声)',
            'en-US-JaneNeural': 'Jane (自然女声)',
            'en-US-JasonNeural': 'Jason (活力男声)',
            'en-US-MichelleNeural': 'Michelle (专业女声)',
            'en-US-MonicaNeural': 'Monica (亲切女声)',
            'en-US-NancyNeural': 'Nancy (资深女声)',
            'en-US-RogerNeural': 'Roger (深沉男声)',
            'en-US-SaraNeural': 'Sara (温柔女声)',
            'en-US-SteffanNeural': 'Steffan (商务男声)',
            'en-US-TonyNeural': 'Tony (新闻男声)'
        }
        
        # 语速和音调预设
        self.rate_presets = {
            'very_slow': '-50%',
            'slow': '-25%',
            'normal': '+0%',
            'fast': '+25%',
            'very_fast': '+50%',
            'ultra_fast': '+75%'
        }
        
        self.pitch_presets = {
            'very_low': '-50Hz',
            'low': '-25Hz',
            'normal': '+0Hz',
            'high': '+25Hz',
            'very_high': '+50Hz'
        }
        
        print("☁️  Edge-TTS 测试脚本启动")
        print(f"🖥️  平台: {self.platform}")
        
        if self.edge_tts_available:
            print("✅ Edge-TTS已安装")
            print(f"🎵 支持 {len(self.voices)} 种高质量神经网络声音")
        else:
            print("❌ Edge-TTS未安装")
            print("💡 安装方法: pip install edge-tts")
    
    def _check_edge_tts(self) -> bool:
        """检查Edge-TTS是否可用"""
        try:
            import edge_tts
            return True
        except ImportError:
            return False
    
    def detect_language(self, text: str) -> str:
        """检测文本语言并推荐声音"""
        if re.search(r'[\u4e00-\u9fff]', text):
            return 'zh-CN-XiaoxiaoNeural'  # 中文默认：晓晓
        else:
            return 'en-US-AriaNeural'      # 英文默认：Aria
    
    async def synthesize_async(self, 
                              text: str, 
                              voice: str = None,
                              rate: str = '+0%',
                              pitch: str = '+0Hz',
                              volume: str = '+0%') -> Dict:
        """
        Edge-TTS异步语音合成
        
        Args:
            text: 要合成的文本
            voice: 声音选择
            rate: 语速 (-50% 到 +100%)
            pitch: 音调 (-50Hz 到 +50Hz)
            volume: 音量 (-50% 到 +50%)
        """
        if not self.edge_tts_available:
            return {'success': False, 'error': 'Edge-TTS未安装'}
        
        try:
            import edge_tts
        except ImportError:
            return {'success': False, 'error': 'Edge-TTS未安装'}
        
        # 自动选择声音
        if voice is None:
            voice = self.detect_language(text)
        
        # 只在非多线程环境下打印调试信息
        import threading
        if threading.active_count() <= 2:  # 主线程 + 可能的一个其他线程
            print(f"☁️  Edge-TTS合成: {text[:30]}...")
            print(f"🔊 声音: {voice}")
            print(f"   ({self.voices.get(voice, '未知声音')})")
            print(f"🚄 语速: {rate}")
            print(f"🎵 音调: {pitch}")
        
        start_time = time.time()
        
        try:
            # 创建临时文件
            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as tmp_file:
                audio_file = tmp_file.name
            
            # 创建TTS通信对象 - 使用正确的API
            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate=rate,
                pitch=pitch,
                volume=volume
            )
            
            # 生成并保存音频
            await communicate.save(audio_file)
            
            elapsed = time.time() - start_time
            
            # 播放音频
            self._play_audio_file(audio_file)
            
            # 性能分析
            char_count = len(text)
            chars_per_sec = char_count / elapsed if elapsed > 0 else 0
            
            # 判断性能
            if char_count <= 10 and elapsed <= 1.0:
                status = "🟢 满足实时对话要求"
            elif elapsed <= 1.5:
                status = "🟡 基本满足要求"
            else:
                status = "🔴 稍慢"
            
            # 只在非多线程环境下打印结果
            import threading
            if threading.active_count() <= 2:
                print(f"✅ Edge-TTS完成!")
                print(f"⏱️  耗时: {elapsed:.3f}秒")
                print(f"📊 速度: {chars_per_sec:.1f} 字符/秒")
                print(f"📈 状态: {status}")
            
            # 延迟删除临时文件
            import threading
            threading.Timer(8.0, lambda: self._safe_remove(audio_file)).start()
            
            return {
                'success': True,
                'elapsed': elapsed,
                'chars_per_sec': chars_per_sec,
                'status': status,
                'audio_file': audio_file
            }
            
        except Exception as e:
            elapsed = time.time() - start_time
            return {
                'success': False, 
                'elapsed': elapsed,
                'error': str(e)
            }
    
    async def synthesize_with_playback_control(self, 
                                           text: str, 
                                           on_play_complete: Optional[callable] = None,
                                           **kwargs) -> Dict:
        """
        TTS合成并控制播放，支持播放完成回调
        这是你需要的真正并行架构的核心方法
        """
        if not self.edge_tts_available:
            return {'success': False, 'error': 'Edge-TTS未安装'}
        
        try:
            import edge_tts
        except ImportError:
            return {'success': False, 'error': 'Edge-TTS未安装'}
        
        # 自动选择声音
        voice = kwargs.get('voice') or self.detect_language(text)
        rate = kwargs.get('rate', '+0%')
        pitch = kwargs.get('pitch', '+0Hz')
        volume = kwargs.get('volume', '+0%')
        
        print(f"☁️ 并行TTS处理: {text[:30]}...")
        
        synthesis_start = time.time()
        
        try:
            # 创建临时文件
            with tempfile.NamedTemporaryFile(suffix='.mp3', delete=False) as tmp_file:
                audio_file = tmp_file.name
            
            # TTS合成
            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate=rate,
                pitch=pitch,
                volume=volume
            )
            
            await communicate.save(audio_file)
            synthesis_time = time.time() - synthesis_start
            
            # 异步播放并等待完成
            playback_duration = await self._play_audio_file_async(audio_file)
            total_time = time.time() - synthesis_start
            
            print(f"✅ TTS+播放完成: 合成{synthesis_time:.2f}s + 播放{playback_duration:.2f}s")
            
            # 播放完成回调
            if on_play_complete:
                try:
                    if asyncio.iscoroutinefunction(on_play_complete):
                        await on_play_complete()
                    else:
                        on_play_complete()
                except Exception as e:
                    print(f"⚠️ 播放完成回调错误: {e}")
            
            # 延迟删除临时文件
            threading.Timer(5.0, lambda: self._safe_remove(audio_file)).start()
            
            return {
                'success': True,
                'synthesis_time': synthesis_time,
                'playback_duration': playback_duration,
                'total_time': total_time,
                'audio_file': audio_file
            }
            
        except Exception as e:
            elapsed = time.time() - synthesis_start
            return {
                'success': False, 
                'elapsed': elapsed,
                'error': str(e)
            }
    
    def synthesize(self, text: str, **kwargs) -> Dict:
        """同步包装器"""
        return asyncio.run(self.synthesize_async(text, **kwargs))
    
    def _play_audio_file(self, audio_file: str):
        """播放音频文件"""
        try:
            if self.platform == 'Darwin':  # macOS
                subprocess.Popen(['afplay', audio_file])
            elif self.platform == 'Linux':  # Linux
                subprocess.Popen(['mpg321', audio_file])  # 或aplay
            elif self.platform == 'Windows':  # Windows
                os.startfile(audio_file)
        except Exception as e:
            print(f"❌ 播放失败: {e}")
            print(f"音频文件: {audio_file}")
    
    async def _play_audio_file_async(self, audio_file: str) -> float:
        """异步播放音频文件并等待完成，返回实际播放时长"""
        try:
            # 获取音频时长 - 优雅降级
            duration = self._get_audio_duration(audio_file)
            
            play_start = time.time()
            
            if self.platform == 'Darwin':  # macOS
                process = await asyncio.create_subprocess_exec(
                    'afplay', audio_file,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL
                )
                await process.wait()
            elif self.platform == 'Linux':  # Linux
                process = await asyncio.create_subprocess_exec(
                    'mpg321', audio_file,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL
                )
                await process.wait()
            elif self.platform == 'Windows':  # Windows
                # Windows比较复杂，使用pygame或直接sleep估算
                await asyncio.sleep(duration)
            
            actual_duration = time.time() - play_start
            return actual_duration
            
        except Exception as e:
            print(f"❌ 异步播放失败: {e}")
            # 如果播放失败，等待估算时长
            await asyncio.sleep(2.0)
            return 2.0
    
    def _get_audio_duration(self, audio_file: str) -> float:
        """获取音频文件时长 - 多种方法降级"""
        try:
            # 方法1: 尝试使用mutagen
            try:
                import mutagen
                from mutagen.mp3 import MP3
                audio_info = MP3(audio_file)
                return audio_info.info.length
            except:
                pass
            
            # 方法2: 使用ffprobe（如果可用）
            try:
                import subprocess
                result = subprocess.run(
                    ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', 
                     '-of', 'csv=p=0', audio_file],
                    capture_output=True, text=True, timeout=5
                )
                if result.returncode == 0:
                    return float(result.stdout.strip())
            except:
                pass
            
            # 方法3: 根据文件大小估算（MP3大概1MB/分钟）
            try:
                file_size_mb = os.path.getsize(audio_file) / (1024 * 1024)
                estimated_duration = file_size_mb * 60  # 粗略估算
                return min(max(estimated_duration, 1.0), 30.0)  # 限制在1-30秒
            except:
                pass
            
        except Exception as e:
            print(f"⚠️ 获取音频时长失败: {e}")
        
        # 方法4: 默认估算（基于文本长度）
        return 3.0  # 默认3秒
    
    def _safe_remove(self, file_path: str):
        """安全删除文件"""
        try:
            if os.path.exists(file_path):
                os.unlink(file_path)
        except:
            pass
    
    def benchmark_test(self):
        """性能基准测试"""
        if not self.edge_tts_available:
            print("❌ Edge-TTS未安装，无法进行测试")
            return
        
        print("\n🧪 Edge-TTS性能基准测试")
        print("🎯 目标: 10个汉字 ≤ 1秒")
        print("-" * 50)
        
        test_cases = [
            ("你好世界测试文本", "中文10字测试", "zh-CN-XiaoxiaoNeural"),
            ("Hello world test", "英文短文测试", "en-US-AriaNeural"),
            ("这是一个稍微长一点的测试文本用来检验性能", "中文长文测试", "zh-CN-XiaoxiaoNeural"),
            ("This is a longer test text to check performance", "英文长文测试", "en-US-AriaNeural")
        ]
        
        rates = ['+0%', '+25%', '+50%']
        
        async def run_benchmark():
            for rate in rates:
                print(f"\n🚄 测试语速: {rate}")
                print("-" * 30)
                
                for text, desc, voice in test_cases:
                    print(f"\n📝 {desc}: {text}")
                    result = await self.synthesize_async(text, voice=voice, rate=rate)
                    
                    if result['success']:
                        print(f"✅ 成功 - {result['elapsed']:.3f}s")
                    else:
                        print(f"❌ 失败 - {result.get('error', '未知错误')}")
                    
                    # 等待播放完成
                    await asyncio.sleep(1)
        
        asyncio.run(run_benchmark())
    
    def voice_comparison(self, text: str = "你好，这是声音对比测试"):
        """声音对比测试"""
        if not self.edge_tts_available:
            print("❌ Edge-TTS未安装，无法进行测试")
            return
        
        print(f"\n🎭 Edge-TTS声音对比测试")
        print(f"📝 测试文本: {text}")
        print("-" * 50)
        
        # 根据文本选择合适的声音进行测试
        language = self.detect_language(text)
        
        if 'zh-CN' in language:
            # 中文声音推荐
            popular_voices = [
                'zh-CN-XiaoxiaoNeural',  # 晓晓 - 最受欢迎
                'zh-CN-YunxiNeural',     # 云希 - 男声
                'zh-CN-XiaoyiNeural',    # 晓伊 - 甜美
                'zh-CN-YunjianNeural',   # 云健 - 成熟男声
                'zh-CN-XiaomoNeural'     # 晓墨 - 知性
            ]
        else:
            # 英文声音推荐
            popular_voices = [
                'en-US-AriaNeural',      # Aria - 专业
                'en-US-JennyNeural',     # Jenny - 友好
                'en-US-GuyNeural',       # Guy - 新闻男声
                'en-US-JasonNeural',     # Jason - 活力男声
                'en-US-SaraNeural'       # Sara - 温柔女声
            ]
        
        print(f"🎵 测试 {len(popular_voices)} 种热门声音:")
        
        async def test_voices():
            for voice in popular_voices:
                print(f"\n🔊 {voice}")
                print(f"   ({self.voices.get(voice, '未知')})")
                result = await self.synthesize_async(text, voice=voice)
                
                if result['success']:
                    print(f"✅ 耗时: {result['elapsed']:.3f}s")
                else:
                    print(f"❌ 失败: {result.get('error', '未知')}")
                
                await asyncio.sleep(2)  # 等待播放完成
        
        asyncio.run(test_voices())
    
    def speed_optimization_test(self, text: str = "语速优化测试文本"):
        """语速优化测试"""
        if not self.edge_tts_available:
            print("❌ Edge-TTS未安装，无法进行测试")
            return
        
        print(f"\n🚀 Edge-TTS语速优化测试")
        print(f"📝 测试文本: {text}")
        print("🎯 目标: 找到最快但质量可接受的语速")
        print("-" * 50)
        
        # 测试不同语速
        speed_tests = [
            ('+0%', '标准语速'),
            ('+25%', '快速'),
            ('+50%', '很快'),
            ('+75%', '极速'),
            ('+100%', '疯狂模式')
        ]
        
        voice = self.detect_language(text)
        
        async def test_speeds():
            for rate, name in speed_tests:
                print(f"\n⚡ {name}: {rate}")
                result = await self.synthesize_async(text, voice=voice, rate=rate)
                
                if result['success']:
                    print(f"✅ {name}: {result['elapsed']:.3f}s")
                    
                    # 询问用户反馈
                    try:
                        feedback = input("👂 声音质量如何? (优秀/良好/一般/差/跳过): ").strip()
                        if feedback in ['优秀', '良好']:
                            print(f"👍 推荐语速: {rate}")
                        elif feedback == '差':
                            print("👎 此语速质量不佳")
                    except KeyboardInterrupt:
                        break
                else:
                    print(f"❌ {name}: 失败")
                
                await asyncio.sleep(0.5)
        
        asyncio.run(test_speeds())
    
    def real_conversation_simulation(self):
        """实时AI对话模拟测试"""
        if not self.edge_tts_available:
            print("❌ Edge-TTS未安装，无法进行测试")
            return
        
        print(f"\n🗣️  实时AI对话模拟测试")
        print("🎯 使用Edge-TTS模拟真实AI对话")
        print("-" * 50)
        
        # AI常见回复
        ai_responses = [
            "我明白了",
            "好的，让我来帮你",
            "这是一个很好的问题",
            "我需要更多信息",
            "让我想想",
            "没问题",
            "当然可以",
            "我建议你这样做",
            "这样应该就可以了",
            "还有其他问题吗",
            "让我为你查找相关信息",
            "根据我的了解",
            "希望这能帮到你",
            "如果还有疑问请告诉我",
            "我很乐意协助你"
        ]
        
        async def simulate_conversation():
            print("📝 测试AI常见回复的Edge-TTS表现:")
            total_time = 0
            success_count = 0
            
            for i, response in enumerate(ai_responses, 1):
                print(f"\n🤖 AI回复 {i}: {response}")
                result = await self.synthesize_async(
                    response, 
                    voice='zh-CN-XiaoxiaoNeural',
                    rate='+25%'  # 稍快语速
                )
                
                if result['success']:
                    total_time += result['elapsed']
                    success_count += 1
                    
                    # 判断是否适合实时对话
                    if result['elapsed'] <= 0.8:
                        quality = "🟢 优秀"
                    elif result['elapsed'] <= 1.2:
                        quality = "🟡 可接受"
                    else:
                        quality = "🔴 稍慢"
                    
                    print(f"   ⏱️ {result['elapsed']:.3f}s {quality}")
                else:
                    print(f"   ❌ 失败")
                
                await asyncio.sleep(0.3)
            
            if success_count > 0:
                avg_time = total_time / success_count
                print(f"\n📊 Edge-TTS对话测试结果:")
                print(f"   平均耗时: {avg_time:.3f}秒")
                print(f"   成功率: {success_count}/{len(ai_responses)} ({success_count/len(ai_responses)*100:.1f}%)")
                
                if avg_time <= 0.8:
                    print(f"   🟢 Edge-TTS非常适合实时AI对话!")
                elif avg_time <= 1.2:
                    print(f"   🟡 Edge-TTS基本满足实时对话要求")
                else:
                    print(f"   🔴 Edge-TTS对实时对话稍慢但可接受")
        
        asyncio.run(simulate_conversation())
    
    def show_popular_voices(self, language: str = 'zh'):
        """显示热门声音列表"""
        print(f"\n🎵 {language.upper()} 热门声音推荐:")
        print("-" * 50)
        
        if language == 'zh':
            popular = [
                ('zh-CN-XiaoxiaoNeural', '晓晓 - 温柔女声 (最受欢迎)'),
                ('zh-CN-YunxiNeural', '云希 - 阳光男声'),
                ('zh-CN-XiaoyiNeural', '晓伊 - 甜美女声'),
                ('zh-CN-YunjianNeural', '云健 - 成熟男声'),
                ('zh-CN-XiaomoNeural', '晓墨 - 知性女声'),
                ('zh-CN-XiaochenNeural', '晓辰 - 温暖女声'),
                ('zh-CN-YunyeNeural', '云野 - 磁性男声'),
                ('zh-CN-XiaohanNeural', '晓涵 - 稳重女声')
            ]
        else:
            popular = [
                ('en-US-AriaNeural', 'Aria - 专业女声 (推荐)'),
                ('en-US-JennyNeural', 'Jenny - 友好女声'),
                ('en-US-GuyNeural', 'Guy - 新闻男声'),
                ('en-US-JasonNeural', 'Jason - 活力男声'),
                ('en-US-SaraNeural', 'Sara - 温柔女声'),
                ('en-US-ChristopherNeural', 'Christopher - 成熟男声'),
                ('en-US-ElizabethNeural', 'Elizabeth - 优雅女声'),
                ('en-US-TonyNeural', 'Tony - 新闻男声')
            ]
        
        for voice_id, description in popular:
            print(f"🔊 {voice_id}")
            print(f"   {description}")
            print()

def main():
    """主程序"""
    print("☁️  Edge-TTS 专项测试")
    print("🎯 免费高质量神经网络TTS")
    print("=" * 50)
    
    # 初始化测试器
    tts = EdgeTTSTest()
    
    if not tts.edge_tts_available:
        return
    
    print("\n📝 使用说明:")
    print("• 直接输入文字测试Edge-TTS")
    print("• 'benchmark' - 性能基准测试")
    print("• 'voices' - 声音对比测试")
    print("• 'optimize' - 语速优化测试")
    print("• 'conversation' - 实时对话模拟")
    print("• 'popular zh/en' - 显示热门声音")
    print("• 'fast' - 快速模式 (+25%)")
    print("• 'ultra' - 极速模式 (+50%)")
    print("• 'quit' - 退出")
    print("-" * 50)
    
    # 当前设置
    current_rate = '+0%'
    current_voice = None  # 自动检测
    
    while True:
        try:
            user_input = input(f"\n[{current_rate}] 请输入: ").strip()
            
            if not user_input:
                continue
            
            if user_input.lower() == 'quit':
                print("👋 再见!")
                break
            
            elif user_input.lower() == 'benchmark':
                tts.benchmark_test()
            
            elif user_input.lower() == 'voices':
                test_text = input("输入测试文本 (回车使用默认): ").strip()
                if not test_text:
                    test_text = "你好，这是声音对比测试"
                tts.voice_comparison(test_text)
            
            elif user_input.lower() == 'optimize':
                test_text = input("输入测试文本 (回车使用默认): ").strip()
                if not test_text:
                    test_text = "语速优化测试文本"
                tts.speed_optimization_test(test_text)
            
            elif user_input.lower() == 'conversation':
                tts.real_conversation_simulation()
            
            elif user_input.lower().startswith('popular'):
                parts = user_input.split()
                lang = parts[1] if len(parts) > 1 else 'zh'
                tts.show_popular_voices(lang)
            
            elif user_input.lower() == 'fast':
                current_rate = '+25%'
                print(f"⚡ 已切换到快速模式 ({current_rate})")
            
            elif user_input.lower() == 'ultra':
                current_rate = '+50%'
                print(f"🚀 已切换到极速模式 ({current_rate})")
            
            else:
                # 常规测试
                char_count = len(user_input)
                print(f"📝 文本长度: {char_count} 字符")
                
                result = tts.synthesize(
                    user_input,
                    voice=current_voice,  # None = 自动检测
                    rate=current_rate
                )
                
                if not result['success']:
                    print(f"❌ Edge-TTS错误: {result.get('error', '未知错误')}")
        
        except KeyboardInterrupt:
            print("\n👋 程序被中断，再见!")
            break
        except Exception as e:
            print(f"❌ 错误: {e}")

if __name__ == "__main__":
    main()