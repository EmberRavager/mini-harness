# Mini Harness

**从语言模型到能动手做事的 Agent，中间多了什么？**

Mini Harness 用 [70 行 Python](./harness.py) 搭了一个最小的编程 Agent。跟着它做一次任务，你就能分清模型、工具、上下文各自的作用，弄懂 Harness 怎样把它们连起来。

[读核心循环](./harness.py#L33-L55) · [跟着例子走一遍](#跟着一个任务走三轮) · [在本地运行](#在本地运行) · [运行边界](#运行边界)

## 你可能已经做过 Harness 的工作

想象你在聊天框里请模型帮忙修一个脚本。它让你运行 `python sum.py`。你切到终端，敲下命令，把输出复制回聊天框。模型看完，改了一行代码，请你再跑一次。

现在把你刚才做的那几步交给一个程序。**它接住模型发出的工具请求，执行命令，把结果放回对话，再请模型决定下一步。** 这个围绕模型运转的程序，就是这里的 **Harness**。

## 一个最小的 Agent 由什么组成

| 组成部分 | 在这个例子里做什么 | 在代码里找 |
| --- | --- | --- |
| 模型 | 根据目标和已有信息，选择请求工具，或者直接给出回答 | [`chat(messages)`](./harness.py#L18-L30) |
| 工具和工作区 | Bash 在 `/work` 里读写文件、运行脚本，返回输出 | [创建工作区](./harness.py#L33-L35) · [执行命令](./harness.py#L48-L51) |
| 上下文 | 保存原始任务、模型提出的操作和每次操作的结果 | [`messages` 的变化](./harness.py#L36-L54) |
| Harness | 把上面三者接起来，安排下一轮调用，限制轮数，结束时导出文件 | [`run()`](./harness.py#L33-L55) · [`save()`](./harness.py#L58-L66) |

这里的 **Agent** 指这一整套能围绕目标反复行动、观察和调整的系统。你可以先读懂这个最小版本，再去看更复杂的编程助手。

## 跟着一个任务走三轮

给 Agent 一段代码，请它先原样运行。目标是求 1 到 100 的和，必要时修正脚本，把正确结果写进 `answer.txt`。

```python
print(sum(range(1, 100)))
```

第一轮，终端输出 `4950`，退出码是 `0`。Python 顺利跑完了，可是 `range` 没把 100 算进去。**谁会发现这个问题？**

下面是仓库原有的一次 Qwen3.5 4B 运行记录，省略了具体的命令参数。

```mermaid
sequenceDiagram
    participant H as Harness
    participant M as 模型
    participant B as Bash 工具
    H->>M: 目标、原始代码和可用工具
    M-->>H: 请求写入并运行 sum.py
    H->>B: 执行命令
    B-->>H: 退出码 0，输出 4950
    H->>M: 带上原始目标和刚才的结果再问一次
    M-->>H: 请求把上界改为 101，重跑并读回文件
    H->>B: 执行命令
    B-->>H: 退出码 0，文件内容 5050
    H->>M: 把这次结果也加入对话
    M-->>H: 给出最终回答
```

这一次，**模型发现了错误**。Harness 没有求和公式，也没有写死 `5050`。它让模型在第二轮同时看到「要算到 100」和「实际输出 4950」。模型也可能漏掉错误，所以还要检查交付的文件。

## 读懂循环，先找三行代码

打开 [`run()` 的 23 行代码](./harness.py#L33-L55)，找到下面三行。这里保留原句，略去中间的分支和参数处理。

```python
reply = chat(messages)
result = shell.execute_sync(command)
messages.append(dict(role='tool', tool_call_id=call['id'], content=text[:8000]))
```

1. **问模型。** [第 38 行](./harness.py#L38-L41)得到回复。如果没有工具请求，程序导出文件，返回回答。
2. **执行请求。** [第 50 行](./harness.py#L43-L51)才真正运行命令。一轮可以请求多个操作，程序依次执行。
3. **把观察结果交回去。** [第 54 行](./harness.py#L54)把输出和请求编号配对，追加到 `messages`。循环回到第 38 行，模型这次能看到新的信息。

试着回答一个问题。脚本已经写好了，模型为什么还要请求读取 `answer.txt`？

<details>
<summary>展开看文件和上下文的区别</summary>

文件存在 Bash 的工作区里，模型只能看到本轮请求发给它的内容。把输出重定向到文件后，终端可能没有显示那个数字。再执行一次 `cat answer.txt`，Harness 就能把文件内容带回对话，让模型据此核对。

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

### 不用密钥，先看一次真正的工具反馈

如果还没有模型接口，可以先运行本地固定回复实验：

```bash
uv run --with bashkit==0.25.0 examples/replay.py
```

它不调用外部模型，也不需要或发送你的 API Key。一个仅绑定本机回环地址的固定响应服务扮演模型；**真实的 70 行 Harness、HTTP 请求和 BashKit 命令照常运行**。先看缺失文件的非零退出码，再看脚本算出 `4950`、纠正后算出 `5050`，最后检查终端打印的 `mini-*` 中 `reports/sum.py` 与 `reports/answer.txt`。显示 `PASS` 才表示本次实际读回的文件内容及四轮请求通过校验。固定响应是可重复的教学实验，不代表真实模型具备同样的纠错能力。

同一实验也进入了回归测试，覆盖直接回复、多工具结果关联、未完成响应与轮次上限：

```bash
uv run --with bashkit==0.25.0 -- python -m unittest discover -s tests -v
```

### 把循环改成只跑一轮

在本地副本里，把[第 37 行](./harness.py#L37)的 `range(10)` 改为 `range(1)`，再试一次。先猜猜，文件能写进去吗？模型能看到执行结果吗？

<details>
<summary>看预测，再与自己的运行对照</summary>

如果第一轮请求了工具，命令依然会执行，文件也可能已经写进虚拟工作区。但循环没有第二轮了，模型看不到这次工具反馈，程序会报轮次超限，也不会导出文件。如果模型第一轮就直接回答，则会正常结束。试完记得把上限改回来。

</details>

## 运行边界

- 每次启动都从空的 `/work` 开始。宿主项目文件不会自动载入，下一次运行也不会继承历史。
- 命令在 BashKit 的虚拟环境中执行，默认断网，支持部分 Python 功能。**任务和工具反馈会发给你配置的模型服务**，请勿放入密钥或私人数据。
- 最多请求模型 10 轮，每条命令限时 10 秒，每次工具反馈保留前 8,000 个字符。达到轮次上限仍需调用工具，或模型请求异常中断时，不会导出文件。

## 延伸阅读

[Pi 的执行循环](https://github.com/earendil-works/pi/blob/main/packages/agent/src/agent-loop.ts) · [mini-SWE-agent](https://github.com/SWE-agent/mini-swe-agent) · [Claude Code 的工作原理](https://code.claude.com/docs/en/how-claude-code-works) · [OpenAI 拆解 Codex 的执行循环](https://openai.com/index/unrolling-the-codex-agent-loop/)

作者 [sleep](https://github.com/EmberRavager)
