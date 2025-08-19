"""
本地 LLM 管理器
支持多种本地模型性能测试、上下文管理和对话构建
使用 Ollama 和苹果 GPU 加速
"""

import time
import asyncio
import logging
import json
import uuid
from datetime import datetime
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, asdict
from abc import ABC, abstractmethod
import ollama
import threading
from concurrent.futures import ThreadPoolExecutor

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@dataclass
class Message:
    """消息数据结构"""
    id: str
    role: str  # 'user', 'assistant', 'system'
    content: str
    timestamp: float
    model: Optional[str] = None
    tokens: Optional[int] = None
    processing_time: Optional[float] = None

@dataclass
class ConversationContext:
    """对话上下文数据结构"""
    id: str
    messages: List[Message]
    created_at: float
    updated_at: float
    max_history: int = 20
    
    def add_message(self, message: Message):
        """添加消息到上下文"""
        self.messages.append(message)
        self.updated_at = time.time()
        
        # 保持历史长度限制
        if len(self.messages) > self.max_history:
            # 保留系统消息，删除最旧的用户/助手消息
            system_messages = [msg for msg in self.messages if msg.role == 'system']
            other_messages = [msg for msg in self.messages if msg.role != 'system']
            
            # 删除最旧的非系统消息
            other_messages = other_messages[-(self.max_history - len(system_messages)):]
            self.messages = system_messages + other_messages
    
    def get_recent_messages(self, count: int = 10) -> List[Message]:
        """获取最近的消息"""
        return self.messages[-count:]
    
    def to_ollama_format(self) -> List[Dict[str, str]]:
        """转换为 Ollama API 格式"""
        return [
            {
                "role": msg.role,
                "content": msg.content
            }
            for msg in self.messages
        ]

class StreamResponse:
    """流式响应类"""
    
    def __init__(self, token_queue, future, context, model_name, performance_stats, start_time, generation_start):
        self.token_queue = token_queue
        self.future = future
        self.context = context
        self.model_name = model_name
        self.performance_stats = performance_stats
        self.start_time = start_time
        self.generation_start = generation_start
        self.full_content = ""
        self.token_count = 0
    
    async def __aiter__(self):
        """异步迭代器，逐个返回token"""
        try:
            while True:
                # 从队列中获取token
                token_data = await self.token_queue.get()
                
                if token_data['type'] == 'token':
                    # 更新内容
                    self.full_content = token_data['full_content']
                    self.token_count = token_data['token_count']
                    
                    # 返回token信息
                    yield {
                        'token': token_data['content'],
                        'full_content': self.full_content,
                        'token_count': self.token_count,
                        'timestamp': token_data['timestamp'],
                        'model': self.model_name
                    }
                    
                elif token_data['type'] == 'done':
                    # 生成完成，保存到对话历史
                    self.full_content = token_data['full_content']
                    processing_time = token_data['processing_time']
                    
                    # 创建助手消息
                    assistant_message = Message(
                        id=str(uuid.uuid4()),
                        role="assistant",
                        content=self.full_content,
                        timestamp=time.time(),
                        model=self.model_name,
                        tokens=token_data['token_count'],
                        processing_time=processing_time
                    )
                    self.context.add_message(assistant_message)
                    
                    # 更新性能统计
                    self.performance_stats.update(
                        processing_time, 
                        token_data['token_count'], 
                        error=False
                    )
                    
                    # 返回完成信息
                    yield {
                        'type': 'done',
                        'full_content': self.full_content,
                        'processing_time': processing_time,
                        'total_time': time.time() - self.start_time,
                        'token_count': token_data['token_count'],
                        'model': self.model_name,
                        'message_id': assistant_message.id
                    }
                    break
                    
                elif token_data['type'] == 'error':
                    # 错误处理
                    processing_time = time.time() - self.generation_start
                    self.performance_stats.update(processing_time, 0, error=True)
                    
                    yield {
                        'type': 'error',
                        'error': token_data['error'],
                        'model': self.model_name
                    }
                    break
                    
        except Exception as e:
            logger.error(f"流式响应错误: {e}")
            yield {
                'type': 'error',
                'error': str(e),
                'model': self.model_name
            }

@dataclass
class ModelPerformance:
    """模型性能指标"""
    model_name: str
    total_requests: int = 0
    total_processing_time: float = 0.0
    total_tokens: int = 0
    avg_response_time: float = 0.0
    tokens_per_second: float = 0.0
    errors: int = 0
    success_rate: float = 0.0
    
    def update(self, processing_time: float, tokens: int = 0, error: bool = False):
        """更新性能指标"""
        self.total_requests += 1
        if not error:
            self.total_processing_time += processing_time
            self.total_tokens += tokens
            successful_requests = self.total_requests - self.errors
            if successful_requests > 0:
                self.avg_response_time = self.total_processing_time / successful_requests
                if self.total_processing_time > 0:
                    self.tokens_per_second = self.total_tokens / self.total_processing_time
        else:
            self.errors += 1
        
        self.success_rate = ((self.total_requests - self.errors) / self.total_requests) * 100

class BaseModelInterface(ABC):
    """模型接口基类"""
    
    @abstractmethod
    async def generate(self, messages: List[Dict[str, str]], **kwargs) -> Tuple[str, Dict[str, Any]]:
        """生成回复"""
        pass
    
    @abstractmethod
    def get_model_name(self) -> str:
        """获取模型名称"""
        pass

class OllamaModelInterface(BaseModelInterface):
    """Ollama 模型接口"""
    
    def __init__(self, model_name: str, host: str = "http://localhost:11434"):
        self.model_name = model_name
        self.host = host
        self.client = ollama.Client(host=host)
        self._test_connection()
    
    def _test_connection(self):
        """测试连接"""
        try:
            # 检查模型是否存在
            models = self.client.list()
            # 兼容新版ollama客户端
            if hasattr(models, 'models'):
                available_models = [model.model for model in models.models]
            else:
                available_models = [model['name'] for model in models['models']]
            if self.model_name not in available_models:
                logger.warning(f"模型 {self.model_name} 不在可用列表中: {available_models}")
                # 尝试拉取模型
                logger.info(f"尝试拉取模型 {self.model_name}...")
                self.client.pull(self.model_name)
            
            logger.info(f"✅ Ollama 模型 {self.model_name} 连接成功")
        except Exception as e:
            logger.error(f"❌ Ollama 连接失败: {e}")
            raise
    
    async def generate(self, messages: List[Dict[str, str]], stream: bool = False, **kwargs) -> Tuple[str, Dict[str, Any]]:
        """生成回复 - 支持流式和非流式"""
        start_time = time.time()
        
        try:
            if stream:
                # 流式生成
                return await self._generate_stream(messages, start_time, **kwargs)
            else:
                # 非流式生成（原有逻辑）
                loop = asyncio.get_event_loop()
                response = await loop.run_in_executor(
                    None,
                    self._generate_sync,
                    messages,
                    kwargs
                )
                
                processing_time = time.time() - start_time
                
                # 提取内容和元数据
                content = response['message']['content']
                metadata = {
                    'processing_time': processing_time,
                    'model': response.get('model', self.model_name),
                    'tokens': len(content.split()),  # 简单的 token 估算
                    'done': response.get('done', True),
                    'total_duration': response.get('total_duration', 0),
                    'load_duration': response.get('load_duration', 0),
                    'prompt_eval_duration': response.get('prompt_eval_duration', 0),
                    'eval_duration': response.get('eval_duration', 0),
                }
                
                return content, metadata
            
        except Exception as e:
            processing_time = time.time() - start_time
            logger.error(f"生成回复失败: {e}")
            raise Exception(f"模型生成失败: {e}")
    
    async def _generate_stream(self, messages: List[Dict[str, str]], start_time: float, **kwargs):
        """流式生成方法"""
        try:
            # 在线程池中执行流式调用
            loop = asyncio.get_event_loop()
            
            # 创建一个队列来传递token
            token_queue = asyncio.Queue()
            
            # 在执行器中运行流式生成
            def stream_worker():
                try:
                    full_content = ""
                    token_count = 0
                    
                    # 调用 Ollama 流式 API
                    stream = self.client.chat(
                        model=self.model_name,
                        messages=messages,
                        stream=True,
                        **kwargs
                    )
                    
                    for chunk in stream:
                        if 'message' in chunk and 'content' in chunk['message']:
                            token = chunk['message']['content']
                            full_content += token
                            token_count += 1
                            
                            # 将token放入队列
                            asyncio.run_coroutine_threadsafe(
                                token_queue.put({
                                    'type': 'token',
                                    'content': token,
                                    'full_content': full_content,
                                    'token_count': token_count,
                                    'timestamp': time.time()
                                }),
                                loop
                            )
                    
                    # 发送结束信号
                    processing_time = time.time() - start_time
                    asyncio.run_coroutine_threadsafe(
                        token_queue.put({
                            'type': 'done',
                            'full_content': full_content,
                            'processing_time': processing_time,
                            'token_count': token_count
                        }),
                        loop
                    )
                    
                except Exception as e:
                    asyncio.run_coroutine_threadsafe(
                        token_queue.put({
                            'type': 'error',
                            'error': str(e)
                        }),
                        loop
                    )
            
            # 启动流式生成任务
            future = loop.run_in_executor(None, stream_worker)
            
            # 返回队列用于流式消费
            return token_queue, future
            
        except Exception as e:
            logger.error(f"流式生成失败: {e}")
            raise
    
    def _generate_sync(self, messages: List[Dict[str, str]], kwargs: Dict) -> Dict:
        """同步生成方法"""
        return self.client.chat(
            model=self.model_name,
            messages=messages,
            **kwargs
        )
    
    def get_model_name(self) -> str:
        return self.model_name

class LLMManager:
    """LLM 管理器"""
    
    def __init__(self, default_system_prompt: str = None):
        self.models: Dict[str, BaseModelInterface] = {}
        self.conversations: Dict[str, ConversationContext] = {}
        self.performance_stats: Dict[str, ModelPerformance] = {}
        self.executor = ThreadPoolExecutor(max_workers=4)
        
        # 默认系统提示词
        self.default_system_prompt = default_system_prompt or """你是一个友好、智能的 AI 助手。请用中文回复，保持回答简洁明了，语调自然友好。"""
        
        logger.info("🤖 LLM 管理器初始化完成")
    
    def add_model(self, name: str, model_interface: BaseModelInterface):
        """添加模型"""
        self.models[name] = model_interface
        self.performance_stats[name] = ModelPerformance(model_name=name)
        logger.info(f"✅ 添加模型: {name}")
    
    def create_conversation(self, conversation_id: str = None, system_prompt: str = None) -> str:
        """创建新对话"""
        if not conversation_id:
            conversation_id = str(uuid.uuid4())
        
        # 创建对话上下文
        context = ConversationContext(
            id=conversation_id,
            messages=[],
            created_at=time.time(),
            updated_at=time.time()
        )
        
        # 添加系统消息
        if system_prompt or self.default_system_prompt:
            system_message = Message(
                id=str(uuid.uuid4()),
                role="system",
                content=system_prompt or self.default_system_prompt,
                timestamp=time.time()
            )
            context.add_message(system_message)
        
        self.conversations[conversation_id] = context
        logger.info(f"📝 创建对话: {conversation_id}")
        return conversation_id
    
    async def chat(self, 
                   conversation_id: str, 
                   message: str, 
                   model_name: str = None,
                   stream: bool = False,
                   **generation_kwargs):
        """进行对话"""
        
        # 选择模型
        if not model_name:
            if not self.models:
                raise ValueError("没有可用的模型")
            model_name = list(self.models.keys())[0]
        
        if model_name not in self.models:
            raise ValueError(f"模型 {model_name} 不存在")
        
        # 获取或创建对话
        if conversation_id not in self.conversations:
            self.create_conversation(conversation_id)
        
        context = self.conversations[conversation_id]
        model = self.models[model_name]
        
        # 添加用户消息
        user_message = Message(
            id=str(uuid.uuid4()),
            role="user",
            content=message,
            timestamp=time.time()
        )
        context.add_message(user_message)
        
        # 记录开始时间
        start_time = time.time()
        generation_start = time.time()
        
        try:
            if stream:
                # 流式生成
                return await self._chat_stream(
                    context, model, model_name, start_time, generation_start, **generation_kwargs
                )
            else:
                # 非流式生成（原有逻辑）
                response_content, metadata = await model.generate(
                    context.to_ollama_format(),
                    stream=False,
                    **generation_kwargs
                )
                
                processing_time = time.time() - generation_start
                
                # 创建助手消息
                assistant_message = Message(
                    id=str(uuid.uuid4()),
                    role="assistant",
                    content=response_content,
                    timestamp=time.time(),
                    model=model_name,
                    tokens=metadata.get('tokens', 0),
                    processing_time=processing_time
                )
                context.add_message(assistant_message)
                
                # 更新性能统计
                self.performance_stats[model_name].update(
                    processing_time, 
                    metadata.get('tokens', 0), 
                    error=False
                )
                
                # 添加详细时间信息
                total_time = time.time() - start_time
                detailed_metadata = {
                    **metadata,
                    'conversation_id': conversation_id,
                    'message_id': assistant_message.id,
                    'total_time': total_time,
                    'model_used': model_name,
                    'conversation_length': len(context.messages),
                    'timestamp': assistant_message.timestamp
                }
                
                logger.info(f"✅ 对话完成 [{model_name}]: {processing_time:.2f}s, {metadata.get('tokens', 0)} tokens")
                
                return response_content, detailed_metadata
            
        except Exception as e:
            # 更新错误统计
            processing_time = time.time() - generation_start
            self.performance_stats[model_name].update(processing_time, 0, error=True)
            
            logger.error(f"❌ 对话失败 [{model_name}]: {e}")
            raise
    
    async def _chat_stream(self, context, model, model_name, start_time, generation_start, **generation_kwargs):
        """流式聊天实现"""
        try:
            # 获取流式生成器
            token_queue, future = await model.generate(
                context.to_ollama_format(),
                stream=True,
                **generation_kwargs
            )
            
            # 返回流式响应对象
            return StreamResponse(
                token_queue=token_queue,
                future=future,
                context=context,
                model_name=model_name,
                performance_stats=self.performance_stats[model_name],
                start_time=start_time,
                generation_start=generation_start
            )
            
        except Exception as e:
            # 更新错误统计
            processing_time = time.time() - generation_start
            self.performance_stats[model_name].update(processing_time, 0, error=True)
            logger.error(f"❌ 流式对话失败 [{model_name}]: {e}")
            raise
    
    def get_conversation_history(self, conversation_id: str, limit: int = None) -> List[Dict]:
        """获取对话历史"""
        if conversation_id not in self.conversations:
            return []
        
        context = self.conversations[conversation_id]
        messages = context.get_recent_messages(limit) if limit else context.messages
        
        return [
            {
                'id': msg.id,
                'role': msg.role,
                'content': msg.content,
                'timestamp': msg.timestamp,
                'datetime': datetime.fromtimestamp(msg.timestamp).strftime('%Y-%m-%d %H:%M:%S'),
                'model': msg.model,
                'tokens': msg.tokens,
                'processing_time': msg.processing_time
            }
            for msg in messages
        ]
    
    def get_performance_stats(self, model_name: str = None) -> Dict:
        """获取性能统计"""
        if model_name:
            if model_name in self.performance_stats:
                return asdict(self.performance_stats[model_name])
            return {}
        
        return {
            name: asdict(stats) 
            for name, stats in self.performance_stats.items()
        }
    
    def clear_conversation(self, conversation_id: str):
        """清空对话"""
        if conversation_id in self.conversations:
            del self.conversations[conversation_id]
            logger.info(f"🗑️ 清空对话: {conversation_id}")
    
    def list_models(self) -> List[str]:
        """列出可用模型"""
        return list(self.models.keys())
    
    def list_conversations(self) -> List[Dict]:
        """列出所有对话"""
        return [
            {
                'id': conv_id,
                'created_at': context.created_at,
                'updated_at': context.updated_at,
                'message_count': len(context.messages),
                'datetime': datetime.fromtimestamp(context.updated_at).strftime('%Y-%m-%d %H:%M:%S')
            }
            for conv_id, context in self.conversations.items()
        ]

async def test_models_performance():
    """测试多个模型的性能"""
    
    # 创建管理器
    manager = LLMManager()
    
    # 自动检测可用的模型
    try:
        import ollama
        client = ollama.Client()
        available_models = client.list()
        model_names = [model['name'] for model in available_models['models']]
        
        print(f"🔍 检测到 {len(model_names)} 个本地模型:")
        for i, model in enumerate(model_names, 1):
            print(f"  {i}. {model}")
        
        # 优先选择一些常用模型进行测试（排除gpt-oss系列）
        preferred_order = [
            'qwen2.5:3b',        # 新模型：超快速度
            'qwen2.5:7b',        # 新模型：平衡性能
            'yi:6b',             # 新模型：零一万物6B
            'yi:9b',             # 新模型：零一万物9B  
            'qwen:7b',           # 经典：中文优秀
            'llama3.2:latest',   # 轻量快速
        ]
        
        # 过滤掉gpt-oss系列模型
        model_names = [name for name in model_names if not name.startswith('gpt-oss')]
        
        # 按优先级添加模型
        selected_models = []
        for preferred in preferred_order:
            if preferred in model_names:
                selected_models.append(preferred)
                if len(selected_models) >= 3:  # 最多测试3个模型
                    break
        
        # 如果没有找到优先模型，就用前3个可用的
        if not selected_models:
            selected_models = model_names[:3]
        
        print(f"\n🎯 选择测试模型: {selected_models}")
        
        # 添加选中的模型
        for model_name in selected_models:
            try:
                model_interface = OllamaModelInterface(model_name)
                manager.add_model(model_name, model_interface)
            except Exception as e:
                logger.warning(f"跳过模型 {model_name}: {e}")
                
    except Exception as e:
        logger.error(f"❌ 无法获取模型列表: {e}")
        return
    
    if not manager.models:
        logger.error("❌ 没有可用的模型")
        return
    
    # 测试问题
    test_questions = [
        "你好，请简单介绍一下自己",
        "什么是人工智能？",
        "请解释一下机器学习的基本概念",
        "写一首关于春天的短诗",
        "请推荐几本值得阅读的科技书籍"
    ]
    
    print("\n🚀 开始模型性能测试...")
    print("=" * 80)
    
    # 为每个模型测试
    for model_name in manager.list_models():
        print(f"\n📊 测试模型: {model_name}")
        print("-" * 40)
        
        conversation_id = manager.create_conversation()
        
        for i, question in enumerate(test_questions, 1):
            print(f"\n问题 {i}: {question}")
            
            try:
                start_time = time.time()
                response, metadata = await manager.chat(
                    conversation_id=conversation_id,
                    message=question,
                    model_name=model_name
                )
                
                print(f"回答: {response[:100]}...")
                print(f"⏱️  处理时间: {metadata['processing_time']:.2f}s")
                print(f"🔢 预估 tokens: {metadata['tokens']}")
                
            except Exception as e:
                print(f"❌ 错误: {e}")
    
    # 输出性能总结
    print("\n📈 性能总结")
    print("=" * 80)
    
    stats = manager.get_performance_stats()
    for model_name, stat in stats.items():
        print(f"\n模型: {model_name}")
        print(f"  总请求数: {stat['total_requests']}")
        print(f"  成功率: {stat['success_rate']:.1f}%")
        print(f"  平均响应时间: {stat['avg_response_time']:.2f}s")
        print(f"  总 tokens: {stat['total_tokens']}")
        print(f"  Tokens/秒: {stat['tokens_per_second']:.1f}")

if __name__ == "__main__":
    # 运行性能测试
    asyncio.run(test_models_performance()) 