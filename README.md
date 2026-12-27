# Mini Harness

**用 70 行 Python 看懂 Agent 如何发现并改正自己的错误。**

模型决定下一步做什么。Mini Harness 只提供一个 Bash 工具，负责执行命令，把输出交还给模型，直到模型交出答案或达到运行上限。

[读完整源码](./harness.py) · [直接看循环](./harness.py#L33-L55) · [在本地运行](#在本地运行) · [运行边界](#运行边界)

## 程序跑通了，答案却错了

请 Agent 算出 1 到 100 的和，先让它原样运行这行代码。

```python
print(sum(range(1, 100)))
```

终端输出 `4950`，退出码是 `0`。即使算对了，退出码也会是 `0`。**Agent 还需要看到什么，才能发现漏掉了 100？**

<details>
<summary>展开一次实际运行的三轮记录</summary>

仓库记录的这次运行使用 Qwen3.5 4B。下表省略了命令细节，其他模型的步骤可能不同。

| 轮次 | 模型做的事 | 下一轮能看到的结果 |
| --- | --- | --- |
| 1 | 写出 `sum.py` 并运行 | 退出码 `0`，输出 `4950` |
| 2 | 把上界改为 `101`，重跑并读回 `answer.txt` | 退出码仍为 `0`，文件里是 `5050` |
| 3 | 返回最终回答 | 循环结束，导出 `sum.py` 和 `answer.txt` |

关键在于第 1 轮结束时，原始目标和真实输出同时留在上下文里。模型可以拿两者做比较。代码里没有写死 `5050`，也没有专门检查求和的规则。

</details>

## 在本地运行

需要 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和一个支持工具调用的 OpenAI 兼容接口。uv 会为这次运行安装 [BashKit](https://github.com/everruns/bashkit)，无需手动建虚拟环境。

```bash
git clone https://github.com/EmberRavager/mini-harness.git
cd mini-harness
```

在 Bash 中配置接口密钥，已有环境变量可以跳过。输入时终端不回显。

```bash
read -rs -p "API key: " OPENAI_API_KEY
echo
export OPENAI_API_KEY
```

<details>
<summary>使用本地模型或其他兼容服务</summary>

在同一终端中设置下面的变量。`OPENAI_BASE_URL` 填接口根地址，程序会追加 `/chat/completions`。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `OPENAI_MODEL` | `gpt-4.1-mini` | 服务端可用且支持工具调用的模型 ID |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | 兼容服务的接口根地址 |
| `OPENAI_API_KEY` | 无 | 默认服务需要密钥。免鉴权的本地服务可以省略 |

切换服务前确认密钥属于目标服务。使用免鉴权服务时，可先执行 `unset OPENAI_API_KEY`。

</details>

复制这条命令，留意终端里以 `$` 开头的工具调用。

```bash
uv run --with bashkit==0.25.0 harness.py \
  '把 print(sum(range(1, 100))) 原样写入 sum.py 并运行。
目标是求 1 到 100（含 100）的和。
如果算错了，修正脚本并重跑，把程序输出重定向到 answer.txt，读回验证。'
```

**怎么验收**　打开终端最后打印的 `mini-*` 目录。检查 `sum.py` 是否把 100 算进求和范围，再看 `answer.txt` 里是否为 `5050`。只有最终回答、没有文件时，检查模型实际发出的命令。

## 顺着一次调用读源码

```mermaid
flowchart TD
    A[任务和历史消息] --> B{模型请求工具吗}
    B -->|是| C[BashKit 执行命令]
    C --> D[按调用 ID 写回结果]
    D --> A
    B -->|否| E[导出文件并返回回答]
```

从 [`run()`](./harness.py#L33-L55) 开始。每轮只向模型发一次请求。一条回复可以包含多个工具调用，Harness 逐个执行，用 `tool_call_id` 把结果配回对应的请求。

| 想弄清什么 | 读哪里 |
| --- | --- |
| 模型怎么知道能用哪个工具？ | [系统提示与 Bash 参数](./harness.py#L10-L15) |
| 模型回复被截断时，为什么不能接着执行？ | [请求与结束原因检查](./harness.py#L18-L30) |
| 一条失败的命令如何影响下一轮？ | [执行与结果回填](./harness.py#L40-L54) |
| 虚拟目录里的文件如何到达本机？ | [文件导出](./harness.py#L58-L66) |

再试一次，把任务换成「解释为什么 `range(1, 100)` 不包含 100」。比较两次输出中出现的命令，看看模型何时选择直接回答。

## 运行边界

- 每次启动都从空的 `/work` 开始。宿主项目文件不会自动载入，下一次运行也不会继承历史。
- 命令在 BashKit 的虚拟环境中执行，默认断网，支持部分 Python 功能。**任务和工具反馈会发给你配置的模型服务**，请勿放入密钥或私人数据。
- 最多请求模型 10 轮，每条命令限时 10 秒，每次工具反馈保留前 8,000 个字符。达到轮次上限仍需调用工具，或模型请求异常中断时，不会导出文件。

## 延伸阅读

[Pi 的执行循环](https://github.com/earendil-works/pi/blob/main/packages/agent/src/agent-loop.ts) · [mini-SWE-agent](https://github.com/SWE-agent/mini-swe-agent) · [Claude Code 的工作原理](https://code.claude.com/docs/en/how-claude-code-works) · [OpenAI 拆解 Codex 的执行循环](https://openai.com/index/unrolling-the-codex-agent-loop/)

作者 [sleep](https://github.com/EmberRavager)
