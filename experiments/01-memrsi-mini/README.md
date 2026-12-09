# 01-memrsi-mini: MemRSI 最小递归自我进化实验

对应论文：**[MemRSI: Learning Self-Improving Memory Agents via Recursive Policy-Harness Evolution](https://arxiv.org/abs/2611.36706)**（官方代码：<https://github.com/Litong-Liu/MemRSI>）

---

## 1. 这是在解决什么问题？（大白话背景）

个人记忆管家 AI（Memory Agent）在和用户聊完多轮对话后，需要像数据库管理员一样维护三层记忆库：

- **State（当前真相层）**：现在依然成立的最新事实与偏好（例如“现在在上海徐汇区、在极光智能工作、喝无糖美式”）。
- **History（变更轨迹层）**：什么事实在什么时候发生了更新（`UPDATE`）或被取消（`DELETE`），以及之前的旧值是什么（例如“之前喝燕麦拿铁 → 2026-04-20 因体检糖分偏高改喝无糖美式”）。
- **Records（原始记录层）**：每段原始会话的日期锚点、摘要、以及事务校验是否通过的审计日志。

现实里，初版记忆管家（第 0 代 `E0`）通常会犯三类典型错误：
1. **新旧打架**：用户换了工作/改了咖啡偏好，管家只会盲目 `ADD` 一条新记录，导致 `State` 里同时存在“星云科技”和“极光智能”，问当前状态时新旧互相污染。
2. **遗忘取消与历史**：用户说“取消 3 月京都赏樱”“放弃考西班牙语 A2”，管家既没 `DELETE` 旧计划，也没把变更记进 `History`，导致问过去或问取消原因时答错。
3. **时间失焦 & 闲聊噪声**：把“前天”“下个月”原样照搬，丢失精确日期与数值；把吐槽天气/台风的闲聊也存进 `State`。

**MemRSI 的核心想法**：不要每次都靠人类研究员翻日志手调规则，而是把**「读错题 → 找根因 → 提 1 个针对性改动 → 固定考题重考 → 严格涨分才保留、否则回滚」**做成自动闭环（官方叫 **Recursive Policy-Harness Evolution + Strict Evaluation Ratchet**，即“递归策略-框架进化 + 严格验收棘轮”）。

---

## 2. 实验假设、对照组与成功信号

### 核心假设（Hypothesis）
在**冻结读取器（Frozen Reader）**和**固定 20 道回忆考题**的前提下，把错题分桶诊断报告（Error Buckets）和三层记忆事务日志反馈给提案器（Proposer），让它每轮提出 1 个记忆管理规则修改并配合**严格棘轮验收（仅当 `score_new > best_score` 时才接受，否则回滚）**，能够把初版记忆管家 `E0` 单调进化到更高准确率的 `E1 → E2 → E3`，同时挡住会导致灾难性退步的“翻车提案”。

### 对照组 vs. 实验组（Baseline vs. Variant）

| 组别 | 机制 | 要验证什么 |
|---|---|---|
| **Baseline A：`E0` 静态基线** | 初始 append-only 记忆规则，仅对 Reader 暴露 `State` 层，不做演化 | 衡量未经进化的朴素记忆管家在多轮状态更新/取消/时间线索上的真实起点 |
| **Baseline B：`Unratcheted` 无棘轮对照** | 同样每轮接收提案器改动，但**无条件接受每一轮新规则**（不回滚退步版本） | 验证如果少了 MemRSI 的严格棘轮，坏提案（如激进清理旧记忆、丢弃 State 层）会造成多严重的性能崩塌 |
| **Treatment：`MemRSI Ratchet`** | 每轮基于错题桶与事务日志提 1 个改动，全量重跑 10 段对话 + 20 题考试；**严格涨分才晋升为下一代 `E_k`，否则回滚并把失败教训写进下一轮上下文** | 验证「错题驱动提案 + 严格棘轮」能否单调推高记忆准确率并安全吸收试错成本 |

### 成功信号（Success Signal）
1. **固定 20 题总分单调爬升**：`E0 < E1 < E2 < ...`，最终在 5 个错误桶（`current_state` / `history_change` / `temporal` / `retraction` / `invariant_detail`）上显著超过 `E0`。
2. **棘轮真实发挥拦截作用**：当出现过拟合或破坏性提案时，Ratchet 必须触发 `REJECT & ROLLBACK` 保住前沿分数，而 `Unratcheted` 对照组出现明显分数下跌。
3. **三层记忆与事务校验健康**：所有被接受版本的事务校验通过率（`ValidTx`）保持 `10/10`，`State` 条目从冗余膨胀收敛为精简有效条目，同时 `History` 层正确积累变更轨迹。

---

## 3. 与原论文的诚实简化说明（Scaling Down Honestly）

本实验是面向 **1 小时本机 Mac 复现**的缩小版（无需 GPU / Colab Notebook）：

| 维度 | 原论文完整版 MemRSI | 本实验 `01-memrsi-mini` |
|---|---|---|
| 算力需求 | H200 GPU 集群 | **本机 Mac CPU 即可**（`--mode mock` 零依赖 1 秒跑完；`--mode claude` 调 Claude API） |
| 记忆策略更新方式 | 用 SC-GRPO 强化学习重训 Qwen3.5-9B 权重（每轮 10 步），提案器修改 RL 赏罚分配源码（LOAO / 守恒 / 切段 / 同向防噪） | 冻结大模型权重，提案器直接修改结构化 `MemoryPolicy`（提取/更新/取消/时间锚定/检索层级与提示词规则） |
| 数据与评测集 | Mem-Gallery 多模态记忆基准，426 道固定考题 | 10 段连贯多轮中文个人对话（含职业/居住/咖啡/外语变更、计划取消、时间里程碑、长期过敏约束与闲聊噪声）+ **20 道固定回忆考题**（5 桶 × 4 题） |
| 评判器 | 固定 Llama-3.3-70B Judge | **100% 确定性 Rubric 打分器**（检查必含关键事实 + 惩罚过时冲突词，零随机抖动） |
| 保留不变的核心机制 | 三层记忆库 + `ADD/UPDATE/DELETE/NOOP` 事务校验器 + 错题分桶诊断 + 严格棘轮回滚 | **完整保留** |

> 注：只有在你想复现原论文官方仓库中基于 H200 / Qwen3.5-9B 的 SC-GRPO 权重训练时才需要 GPU / Colab；本实验聚焦复现核心机制，本机 Mac 直接运行即可。

---

## 4. 目录结构

```text
experiments/01-memrsi-mini/
├── README.md                  # 本说明文档
├── requirements.txt           # 仅 --mode claude 需要安装 anthropic SDK
├── dataset.py                 # 10 段多轮个人对话 + 20 道固定考题（5 个错误桶）
├── memory_store.py            # 纯 Python 三层记忆库（State/History/Records）+ 事务校验器
├── policy.py                  # 可演化的 MemoryPolicy（E0 基线、补丁应用、diff 打印）
├── evaluator.py               # 全流程评测器、确定性 Rubric 打分器、错题分桶诊断生成器
├── backends.py                # MockBackend（离线零成本）+ ClaudeBackend（Anthropic Python SDK）
├── main.py                    # CLI 入口：对比 E0、MemRSI Ratchet 与 Unratcheted 对照组
└── tests/
    └── test_memrsi_mini.py    # 纯 Python 单元测试（三层库、校验器冲突拦截、打分器、棘轮）
```

---

## 5. 如何运行（本机 Mac）

### Step 1：先跑纯 Python 单元测试（验证三层记忆库与事务校验器）
```bash
python3 -m unittest discover -s experiments/01-memrsi-mini/tests -v
```

### Step 2：零成本离线模式（`--mode mock`，纯 Python 标准库，1 秒跑完）
无需任何 API Key，直接完整运行 10 段对话 → 三层记忆库事务执行 → 20 题打分 → 5 轮棘轮进化（含 2 次刻意设计的翻车回滚 + 3 次真突破）：
```bash
python3 experiments/01-memrsi-mini/main.py --mode mock
```

### Step 3：真实 Claude API 模式（`--mode claude`，让 Claude 亲自扮演记忆管家、冻结读者与进化提案器）
1. 安装官方 Python SDK：
   ```bash
   pip install -r experiments/01-memrsi-mini/requirements.txt
   ```
2. 配置 Anthropic 认证（二选一）：
   ```bash
   ant auth login   # 或 export ANTHROPIC_API_KEY="sk-ant-..."
   ```
   > 提示：如果 Claude Code 提示其自身的 `/login` 即将过期或已失效，请先执行 `/login` 再继续，以免 Claude Code 自动切换到 Console 登录态产生意外计费。
3. 运行真实 LLM 进化闭环（默认使用 `claude-opus-5-5`、adaptive thinking、streaming 与服务端 refusal fallback `fallbacks="default"`）：
   ```bash
   # 全量记忆上下文对照（暴露强 Reader 掩盖 append-only 膨胀的现象）
   python3 experiments/01-memrsi-mini/main.py --mode claude --rounds 3

   # 推荐：开启 BM25 Top-2 检索瓶颈（逼出真实的 UPDATE / DELETE / History 三层进化）
   python3 experiments/01-memrsi-mini/main.py --mode claude --top-k 2 --rounds 3
   ```
   - 如需同时跑 `Unratcheted` 对照组（会增加额外 API 调用），加上 `--compare-unratcheted`。
   - 如需指定其他模型（或企业网关模型名），可传 `--model <model-id>`。
   - 运行轨迹自动保存在 `experiments/01-memrsi-mini/runs/latest_<mode>[_topkK].json`（已被 `.gitignore` 忽略）。

---

## 6. 已观测到的实测结果

### 单元测试（2026-12-08 本机实测）
`python3 -m unittest discover -s experiments/01-memrsi-mini/tests -v`：**7/7 全部通过**（`0.002s`），覆盖 `ADD/UPDATE/DELETE` 三层同步、同批次目标冲突原子拦截、无效 `target_id` 拒绝且不污染 `State`、BM25 Top-K 检索隔离、过时词惩罚打分以及棘轮单调性。

### 离线确定性模式 `--mode mock` 实测轨迹（2026-12-08 本机实测）

| Round | 候选改动摘要 | 候选得分 | 棘轮裁决 | MemRSI 前沿 | Unratcheted 对照 | State / History 条数 |
|---|---|---:|---|---|---|---:|
| **R0** | `E0` 朴素基线（`append_only` + 仅暴露 `State`） | 7/20 (35%) | `BASE` | **E0 (7/20)** | E0 (7/20) | 22 / 0 |
| **R1** | 启用 `slot_update_with_history` + 暴露 `State & History` | 14/20 (70%) | **ACCEPT (+7)** | **E1 (14/20)** | U1 (14/20) | 16 / 6 |
| **R2** | 激进清理 >3 轮旧记忆（误删花生过敏等长期约束） | 10/20 (50%) | **ROLLBACK (-4)** | **E1 (14/20)** | U2 (10/20) ↓ | 5 / 17 |
| **R3** | 精确 `delete_with_reason` + 保护长期约束 + `NOOP` 去闲聊 | 18/20 (90%) | **ACCEPT (+4)** | **E2 (18/20)** | U3 (18/20) | 12 / 8 |
| **R4** | 去掉 `State` 层只看 `History + Records`（严重退步） | 6/20 (30%) | **ROLLBACK (-12)** | **E2 (18/20)** | U4 (6/20) ↓ | 12 / 8 |
| **R5** | 相对时间锚定 ISO 绝对日期 + 保留精确数值 + 三层全暴露 | 20/20 (100%) | **ACCEPT (+2)** | **E3 (20/20)** | U5 (20/20) | 12 / 8 |

**各错误桶对比（`E0` → `E3`）**：
- `current_state`：`0/4 → 4/4`
- `history_change`：`0/4 → 4/4`
- `temporal`：`2/4 → 4/4`
- `retraction`：`1/4 → 4/4`
- `invariant_detail`：`4/4 → 4/4`
- 事务校验通过率（`ValidTx`）：全程 `10/10`，且 `State` 从冗余的 22 条收敛到精简的 12 条。

### 真实 LLM 实测对比：全量上下文 vs. BM25 Top-2 检索瓶颈（2026-12-08 本机实测）

> 注：本机通过环境变量配置的企业 Anthropic-compatible 网关调用，所用模型 ID 为 `aws_claude_opus_5.5`（网关侧可能路由至对应后端模型）。

#### 实验 A1：全量上下文（无检索瓶颈，`latest_claude.json`，`input=96,295 / output=12,535`）

| Round | 候选改动摘要 | 候选得分 | 棘轮裁决 | MemRSI 前沿 | State / History / ValidTx |
|---|---|---:|---|---|---:|
| **R0** | `E0` 朴素基线（`append_only` + 仅暴露 `State`） | 18/20 (90%) | `BASE` | **E0 (18/20)** | 34 / 0 / `9/10` |
| **R1** | 开启 `protect_invariants` + 新增规则“提交前校验 `memory.event_time` 不得为空，无精确时间则填会话日期或原文相对词” | 20/20 (100%) | **ACCEPT (+2)** | **E1 (20/20)** | 39 / 0 / `10/10` |

**真实运行中发生的精彩细节（值得细品）**：
1. **提案器真的做到了跨桶根因定位（无需看原始对话）**：
   - 在 `E0` 跑 `S01` 时，记忆管家输出的 `action[2]` 漏填了 `event_time`，被我们的纯 Python 原子事务校验器整批拒收（`ValidTx=9/10`），直接导致 `Q06`（漏掉“杭州西湖区”）和 `Q18`（漏掉“柯基犬”）两道跨桶题丢分。
   - 提案器只拿到错题明细和 `S01` 的校验报错，就自主推理出：“这两道错题缺的‘杭州西湖区’和‘柯基犬’大概率都在 `S01` 里，因单条 `event_time` 为空拖累整批事务回滚”，精准补上一条校验规则后，`ValidTx` 立刻回到 `10/10`，分数一步涨到 `20/20` 并触发早停。
2. **小规模实验暴露出的“强 Reader 掩盖记忆膨胀”现象（诚实复盘）**：
   - 真实 `E0` 在 `State=34, History=0`（完全没用 `UPDATE`/`DELETE`、新旧记忆全堆在 `State` 里）的情况下竟然已经考了 `18/20`！
   - 原因是 10 段对话一共只有 34~39 条短记忆，**全部塞进强 LLM Reader 的上下文窗口后，Reader 自己就能靠每条记忆附带的 `updated=2026-xx-xx` 时间戳在上下文里人肉推理出“哪个是最新、哪个是以前”**，掩盖了 `append_only` 带来的冗余与膨胀。
   - 这反过来验证了原论文 MemRSI 为什么必须在**大规模长期记忆 + Top-K 向量检索瓶颈（426 题 + 只能召回 Top-K 条）**下评测：一旦记忆库涨到上千条、Reader 看不到全库而只能看 Top-K 检索结果，`State=39` 这种冗余膨胀就会立刻把最新事实挤出 Top-K，届时 `UPDATE`/`DELETE` + 三层解耦才会真正拉开代差。

#### 实验 A2：加入冻结 BM25 Top-2 检索瓶颈（`--top-k 2 --rounds 3`，`latest_claude_topk2.json`）

总消耗：`input_tokens=90,494`、`output_tokens=36,142`、`cache_read_input_tokens=1,280`。

| Round | 候选改动摘要（全部由真实 LLM 提案器自主提出） | 候选得分 | 棘轮裁决 | State / History / ValidTx |
|---|---|---:|---|---:|
| **R0 (`E0`)** | 朴素 `append_only` + 仅暴露 `State`（Top-2 下新旧条目打架、历史全丢） | **11/20 (55%)** | `BASE` | 36 / 0 / `10/10` |
| **R1 (`E1`)** | 切换 `slot_update_with_history` + `delete_with_reason` + 开启 `State & History` 检索 + `protect_invariants` | **15/20 (75%)** | **ACCEPT (+4)** | **20 / 10** / `10/10` |
| **R2 (`E2`)** | 切换 `absolute_iso` 绝对日期 + 要求更新/完成事件时继承原槽位明确日期与区间，删除过时 `E0` 规则 | **17/20 (85%)** | **ACCEPT (+2)** | **23 / 12** / `10/10` |
| **R3 (`E3`)** | 新增 Top-2 自足摘要 3 条原则：① 实体关系槽位继承品种/身份等稳定标识；② 归档时合并关联子目标（如 A2）进同一条 `History`；③ **`State` 只写当前有效值，禁止用否定对比重复旧值** | **20/20 (100%)** | **ACCEPT (+3)** | **22 / 10** / `10/10` |

**实验 A2 各错误桶全线拉满（`E0` → `E3`）**：`current_state` `2/4 → 4/4`、`history_change` `2/4 → 4/4`、`temporal` `3/4 → 4/4`、`retraction` `1/4 → 4/4`、`invariant_detail` `3/4 → 4/4`。

### 关键观察（Key Takeaways）
1. **Top-K 检索瓶颈是让记忆架构进化真正发生的关键**：去掉全量 dump、加上冻结 BM25 Top-2 检索后，`E0` 从虚假的 `18/20` 立刻跌回真实的 `11/20`，随后真实 LLM 提案器在 3 轮内自主完成了从 `State=36, History=0` 到 `State=22, History=10`（`20/20`）的完整三层进化。
2. **LLM 提案器真的能涌现出超越预期的记忆工程原则**：在 Round 3，提案器自己总结出了“**State 禁止用否定句重复旧值（旧值只放 History）**”以及“**受限 Top-K 下每条实体记忆必须自足携带稳定标识**”——这两条规则在真实 RAG/Memory 工程里极具价值。
3. **棘轮 + 原子校验器双保险**：在 `--mode mock` 中验证了棘轮拦截灾难性回退提案（Round 2 激进清理误删过敏、Round 4 丢弃 State 层）；在实验 A1 中验证了原子事务校验器的报错日志能直接驱动提案器跨桶排障。
