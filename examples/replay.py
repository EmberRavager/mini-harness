"""Run the real Harness against a scripted local model; no API key needed."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess
import sys
import threading

HARNESS = Path(__file__).resolve().parents[1] / "harness.py"
TASK = "先读缺失文件，再修正求和脚本，保存并读回 1 到 100 的正确结果。"


def tool_reply(*calls):
    return "tool_calls", {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {"id": call_id, "type": "function", "function": {
                "name": "bash", "arguments": json.dumps({"command": command})
            }}
            for call_id, command in calls
        ],
    }


def text_reply(content, finish_reason="stop"):
    return finish_reason, {"role": "assistant", "content": content}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run_scripted_model(task, steps, cwd):
    """Replace only the model endpoint; execute the real CLI in an isolated cwd."""
    requests, errors = [], []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            try:
                require(self.path == "/v1/chat/completions", "unexpected API path")
                # Never echo a credential, even when a regression sends one.
                require("Authorization" not in self.headers, "unexpected API credential")
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                index = len(requests)
                require(index < len(steps), "unexpected additional model request")
                require(request["model"] == "local-replay", "unexpected model")
                require(request["messages"][0]["role"] == "system", "system message missing")
                require(request["messages"][1] == {"role": "user", "content": task},
                        "original task missing from context")
                require(len(request["tools"]) == 1 and
                        request["tools"][0]["function"]["name"] == "bash", "Bash tool missing")
                requests.append(request)
                finish, message = steps[index](request["messages"])
                body = {"id": f"replay-{index + 1}", "object": "chat.completion",
                        "created": 0, "model": "local-replay",
                        "choices": [{"index": 0, "message": message,
                                     "finish_reason": finish}]}
                status = 200
            except Exception as error:
                errors.append(str(error))
                body, status = {"error": "replay request did not match fixture"}, 400
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    # Bind only to loopback, on an OS-assigned free port; close even on failures.
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            env = dict(os.environ, OPENAI_MODEL="local-replay",
                       OPENAI_BASE_URL=f"http://127.0.0.1:{server.server_port}/v1",
                       NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
            env.pop("OPENAI_API_KEY", None)
            result = subprocess.run([sys.executable, str(HARNESS), task],
                                    cwd=cwd, env=env, text=True, capture_output=True,
                                    timeout=40)
        finally:
            server.shutdown()
            thread.join()
    require(not errors, "local replay failed: " + "; ".join(errors))
    return result, requests


def observed(messages, call_id):
    last = messages[-1]
    require(last.get("role") == "tool" and last.get("tool_call_id") == call_id,
            f"missing result for {call_id}")
    require(messages[-2]["tool_calls"][-1]["id"] == call_id,
            f"tool request and result do not match: {call_id}")
    return last["content"]


def demo():
    def first(messages):
        return tool_reply(("read-missing", "cat reports/missing.txt"))

    def second(messages):
        result = observed(messages, "read-missing")
        require(result.startswith("退出码 1\n") and "missing.txt" in result,
                "expected the real shell to report a missing file")
        return tool_reply(("run-wrong", "mkdir -p reports && "
                           "printf '%s\\n' 'print(sum(range(1, 100)))' > reports/sum.py && "
                           "python reports/sum.py"))

    def third(messages):
        require(observed(messages, "run-wrong").strip() == "退出码 0\n4950",
                "expected the first script to run successfully but compute 4950")
        return tool_reply(("correct-and-check", "printf '%s\\n' 'print(sum(range(1, 101)))' "
                           "> reports/sum.py && python reports/sum.py > reports/answer.txt && "
                           "cat reports/answer.txt"))

    def fourth(messages):
        require(observed(messages, "correct-and-check").strip() == "退出码 0\n5050",
                "expected the corrected script to compute and read back 5050")
        return text_reply("已修复并核对：5050，见 reports/answer.txt。")

    cwd = Path.cwd()
    result, requests = run_scripted_model(TASK, [first, second, third, fourth], cwd)
    require(result.returncode == 0, result.stdout + result.stderr)
    require(len(requests) == 4, "expected four model requests")
    paths = [Path(line.removeprefix("输出目录 ")) for line in result.stdout.splitlines()
             if line.startswith("输出目录 ")]
    require(len(paths) == 1 and paths[0].parent == cwd.resolve(), "export directory missing")
    require((paths[0] / "reports" / "answer.txt").read_bytes() == b"5050\n",
            "exported answer.txt does not contain 5050")
    require((paths[0] / "reports" / "sum.py").read_bytes() == b"print(sum(range(1, 101)))\n",
            "exported script differs from the corrected source")

    print("本地固定模型回复：不是实时模型能力测试。")
    for number, request in enumerate(requests[1:], start=1):
        print(f"第 {number} 次命令的真实 Bash 工具反馈：")
        print(request["messages"][-1]["content"].rstrip())
    print(result.stdout, end="")
    print("PASS：已验证 4 轮 HTTP 请求、失败反馈、4950→5050 和真实导出文件。")


if __name__ == "__main__":
    demo()
