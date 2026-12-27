"""启动 Docker 和 Ollama 后运行
uv run --with ollama harness.py '写一个 sum.py，算出 1 到 100 的和并运行验证'
"""
import subprocess
import sys
import tarfile
import tempfile
from ollama import chat


def run(task, *tools, model='qwen3.5:4b-q4_K_M'):
    functions = {tool.__name__: tool for tool in tools}
    messages = [dict(role='system', content='在空的 /work 中用工具完成任务。用相对路径，运行代码验证后再报告结果。'),
                dict(role='user', content=task)]
    for _ in range(10):
        reply = chat(model, messages, tools=tools).message
        if not reply.tool_calls:
            return reply.content
        messages.append(reply)
        for call in reply.tool_calls:
            fn = call.function
            try:
                print(f'→ {fn.name}', flush=True)
                result = functions[fn.name](**fn.arguments)
            except Exception as error:
                result = f'工具调用失败：{error}'
            messages.append(dict(role='tool', tool_name=fn.name, content=str(result)))
    raise RuntimeError('已达到 10 轮上限')


def sandbox(task):
    # 每个任务使用一个断网容器，所有工具共享 /work，不挂载宿主目录。
    box = subprocess.check_output([
        'docker', 'run', '-d', '--rm', '--init', '--network=none', '--read-only',
        '--user=65534:65534', '--cap-drop=ALL', '--security-opt=no-new-privileges',
        '--cpus=1', '--memory=256m', '--pids-limit=64', '--ulimit=nproc=64',
        '--ulimit=cpu=12', '--ulimit=fsize=8388608', '--tmpfs=/tmp:size=16m',
        '--tmpfs=/work:size=16m,mode=1777,nr_inodes=512', '-w', '/work',
        'python:3.12-slim', 'sleep', '600'], text=True).strip()

    def execute(*args):
        limit = 'ulimit -v 262144; timeout -k 1 10 "$@" 2>&1 | head -c 8192'
        cmd = ['docker', 'exec', box, 'bash', '-o', 'pipefail', '-c', limit, '--', *args]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=15, text=True, errors='replace')
        return f'退出码 {result.returncode}\n{result.stdout}'

    def read(path: str):
        """读取文本文件的前 8 KiB。"""
        return execute('cat', '--', path)

    def write(path: str, content: str):
        """创建或覆盖文本文件。"""
        return execute('bash', '-c', 'printf %s "$2" > "$1"', '--', path, content)

    def edit(path: str, old: str, new: str):
        """把文件中唯一一处 old 替换为 new。"""
        return execute('python', '-I', '-c', """
import sys
from pathlib import Path
path, old, new = sys.argv[1:]
text = Path(path).read_text()
if not old or text.count(old) != 1:
    sys.exit('请提供唯一匹配的原文')
Path(path).write_text(text.replace(old, new))
""", path, old, new)

    def bash(command: str):
        """执行 Bash 命令，可用 python 运行脚本，限时 10 秒。"""
        return execute('bash', '-c', '--', command)

    try:
        answer = run(task, read, write, edit, bash)
        # 只导出普通文件，跳过符号链接和设备。
        folder = tempfile.mkdtemp(prefix='mini-', dir='.')
        with subprocess.Popen(['docker', 'exec', box, 'tar', 'cf', '-', '.'], stdout=subprocess.PIPE) as proc:
            with tarfile.open(fileobj=proc.stdout, mode='r|') as archive:
                for entry in archive:
                    if entry.isfile():
                        archive.extract(entry, folder, filter='data')
        if proc.returncode:
            raise RuntimeError('导出文件失败')
        print(f'输出目录 {folder}')
        return answer
    finally:
        subprocess.run(['docker', 'rm', '-f', box], stdout=subprocess.DEVNULL, check=True)


if __name__ == '__main__':
    print(sandbox(' '.join(sys.argv[1:]) or input('> ')))
