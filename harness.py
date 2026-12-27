"""uv run --with ollama harness.py '请用工具查一下现在几点'"""
import sys
from datetime import datetime
from ollama import chat


def run(task, *tools, model='qwen3.5:4b-q4_K_M'):
    functions = {tool.__name__: tool for tool in tools}
    messages = [dict(role='user', content=task)]
    for _ in range(10):
        reply = chat(model, messages, tools=tools).message
        if not reply.tool_calls:
            return reply.content
        messages.append(reply)
        for call in reply.tool_calls:
            fn = call.function
            try:
                result = functions[fn.name](**fn.arguments)
            except Exception as error:
                result = f'工具调用失败：{error}'
            messages.append(dict(role='tool', tool_name=fn.name, content=str(result)))
    raise RuntimeError('已达到 10 轮上限')


def now() -> str:
    """查询本机的日期和时间。"""
    return datetime.now().astimezone().isoformat(timespec='seconds')


if __name__ == '__main__':
    print(run(' '.join(sys.argv[1:]) or input('> '), now))
