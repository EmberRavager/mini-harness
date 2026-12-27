# Mini Harness

**用 [70 行 Python](./harness.py) 看懂一个 Agent 如何决定下一步。** 只有一个工具 `bash`，读写文件、修改代码和运行脚本都通过它完成。

问「为什么 `range(1, 100)` 不包含 100？」，模型可以直接解释。换成「运行这段代码，算错就改」，它就能看到第一次运行的结果 `4950`，修改脚本，再运行一次验证 `5050`。

```mermaid
flowchart LR
    A([用户任务]) --> B[模型决定下一步]
    B -->|无需工具| C([返回答案])
    B -->|请求工具| D[执行 Bash 命令]
    D --> E[记录输出或错误]
    E -->|带上结果再问模型| B
```

模型选择行动，**Harness** 负责提供工具、执行命令、维护上下文和控制循环何时停止。

## 跑一次

准备 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和一个支持工具调用的 OpenAI 兼容接口。首次运行时，uv 会自动安装唯一的依赖 [BashKit](https://github.com/everruns/bashkit)。

```bash
git clone https://github.com/EmberRavager/mini-hraness.git
cd mini-hraness

# 在 Bash 中粘贴密钥并按回车，输入时不会显示字符。已配置密钥可跳过。
read -rs OPENAI_API_KEY
echo
export OPENAI_API_KEY
```

在终端里试试这个故意写错的例子。

```bash
uv run --with bashkit==0.25.0 harness.py \
  '把 print(sum(range(1, 100))) 原样写入 sum.py 并运行。
目标是求 1 到 100（含 100）的和。
如果算错了，修正脚本并重跑，把程序输出重定向到 answer.txt，读回验证。'
```

<details>
<summary>切换模型或接入其他兼容服务</summary>

在运行命令前，按需设置以下环境变量。

| 环境变量 | 默认值 | 用途 |
| --- | --- | --- |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | 接口根地址，程序会追加 `/chat/completions` |
| `OPENAI_MODEL` | `gpt-4.1-mini` | 服务端提供的模型名 |
| `OPENAI_API_KEY` | 无 | 默认接口必填，免鉴权的本地服务可省略 |

</details>

## 模型看到了什么

终端中以 `$` 开头的行是模型请求执行的命令。用 Qwen3.5 4B 实测时，这个任务花了三轮。不同模型选择的命令和轮数可能不同。

| 轮次 | 模型的选择 | Harness 返回的结果 |
| --- | --- | --- |
| 1 | 写入 `sum.py`，运行 `python sum.py` | 退出码为 0，输出为 `4950` |
| 2 | 把上界改为 `101`，重跑并读回 `answer.txt` | 退出码为 0，输出为 `5050` |
| 3 | 给出最终回答 | 把两个文件导出到当前目录的 `mini-*` 文件夹 |

**两次执行的退出码都是 0。** 第一次脚本运行成功，却漏加了 100。模型能发现这个差别，是因为下一轮同时看到了原始目标和实际输出。是否需要修正，由模型根据反馈判断。

## 从哪一行开始读

先看 [`run()`](./harness.py#L33-L55)。每轮只请求模型一次。一条回复可以包含多次工具调用，程序按顺序执行，用 `tool_call_id` 把每个结果和原请求配对，再把整段对话交给模型。

- [`SYSTEM` 和 `BASH`](./harness.py#L10-L15) 告诉模型何时动手、如何验证，以及工具接受什么参数。
- [`chat()`](./harness.py#L18-L30) 用 Python 标准库发送 HTTP 请求。模型回复被截断时停止执行。
- [`save()`](./harness.py#L58-L66) 在模型给出最终回答时，导出虚拟工作区里的文件。

## 运行边界

- **一次启动处理一个任务。** 每次从空的虚拟目录 `/work` 开始，宿主项目文件不会自动载入，下次启动也不会继承对话。
- **命令在 BashKit 中运行。** 虚拟终端默认断网，支持部分 Python 功能。模型请求仍会发送到配置的服务，请勿在问题或工具输出中放入密钥。
- **每个任务最多请求模型 10 次。** 单次命令限时 10 秒，每条工具反馈最多保留 8,000 个字符。达到轮次上限仍需继续，或模型请求中途失败时，文件不会导出。

## 延伸阅读

[Pi 的 Agent Loop](https://github.com/earendil-works/pi/blob/main/packages/agent/src/agent-loop.ts) · [mini-SWE-agent](https://github.com/SWE-agent/mini-swe-agent) · [Claude Code 的工作原理](https://code.claude.com/docs/en/how-claude-code-works) · [OpenAI 拆解 Codex 的执行循环](https://openai.com/index/unrolling-the-codex-agent-loop/)

作者 [sleep](https://github.com/EmberRavager)
