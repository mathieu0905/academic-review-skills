# 论文插图选图索引

[七张原图选图册](selected.pdf)按以下顺序排列，每页可点击出处。PNG 从相应论文 PDF 裁出，保留作者图内元素，仅供视觉研究。给 ImageGen 传单张 PNG，不传索引、整篇论文或拼图。引用实际论文图时另核对授权与署名。

## 视觉候选

按故事挑图。先看原图能否在目标栏宽下表达一个动作和一个结果，再决定是否选用。用户认可的图优先于这里的排序。

### 1. SWE-bench

[ICLR 2024 · Fig. 1 · PDF 第 1 页](https://arxiv.org/pdf/2310.06770v3#page=1)

**代码变动如何影响测试**。深色输入、居中补丁、右侧对齐测试。只保留改变结论的测试行，避免照搬整套界面。

![SWE-bench](../assets/references/selected/swe-bench.png)

### 2. From Suspicious Signals to Crashes

[FSE 2026 · Fig. 1 · PDF 第 2 页](https://arxiv.org/pdf/2611.41393v1#page=2)

**一次操作为何引发故障**。相同尺度的关键帧沿时间推进，跳过重复步骤，末端贴近触发代码。无实测截图时用经核对的状态与代码，标明示意。

![From Suspicious Signals to Crashes](../assets/references/selected/crash-trace.png)

### 3. Empowering Autonomous Debugging Agents

[FSE 2026 · Fig. 2 · PDF 第 4 页](https://arxiv.org/pdf/2604.24212v1#page=4)

**同一任务的两条调试轨迹**。以相同输出为起点，用对应行定位首次分歧。借鉴对齐方式，避免照搬长对话和阴影。

![Empowering Autonomous Debugging Agents](../assets/references/selected/debug-traces.png)

### 4. COFFE

[FSE 2025 · Fig. 1 · PDF 第 4 页](https://arxiv.org/pdf/2502.02827v1#page=4)

**改动作用域有什么不同**。等宽代码和测试并列，利用留白和行内高亮定位不同之处。只保留读者判断所需的几行。

![COFFE](../assets/references/selected/coffe.png)

### 5. MotorEase

[ICSE 2024 · Fig. 2 · PDF 第 4 页](https://arxiv.org/pdf/2403.13690v1#page=4)

**读者应该看屏幕哪里**。对位裁剪，用局部标注引导视线。适合有真实截图的场景，避免在小屏上堆字。

![MotorEase](../assets/references/selected/motorease.png)

### 6. ViBR

[FSE 2026 · Fig. 2 · PDF 第 3 页](https://arxiv.org/pdf/2604.19905v1#page=3)

**连续帧怎样进入系统**。把输入序列压成层叠帧，关键状态展开。只借用主次比例和帧序列，避免复刻全部模块色块。

![ViBR](../assets/references/selected/vibr.png)

### 7. Faster Speculative Decoding

[ACL 2025 · Fig. 1 · PDF 第 1 页](https://aclanthology.org/2025.acl-long.486.pdf#page=1)

**同一操作在两种机制下有何不同**。对齐重复单元，结果符号靠近发生变化的对象。适合比较执行与跳过，无需复制原模型结构。

![Faster Speculative Decoding](../assets/references/selected/speculative.png)

## 流程与叙事备查

下列旧图保留作路径、分支或案例组织参考。除非用户明确喜欢某图的视觉风格，否则不要把它的配色、框线、箭头密度当作默认样式。旧投稿图也按此区分。

| 读者需要看懂什么 | 首选图 | 可借鉴的设计 |
| --- | --- | --- |
| 反馈如何改变下一轮操作 | [GPTDroid](#gptdroid) | 外圈是执行循环，内部支路携带记忆 |
| 主流程如何从辅助材料取信息 | [InputBlaster](#inputblaster) | 横向主线与下方数据来源分离 |
| 多个模块如何共享状态 | [DroidAgent](#droidagent) | 用一条任务轨迹解释读写关系 |
| 系统从哪些输入产生何种产物 | [HomeTrans](#hometrans) | 三条输入路径汇合，回路标出具体缺陷 |
| 为什么常规测试发现不了错误 | [Kotatsu](#kotatsu) | 固定一条阅读记录，解释两种代码行为 |

## GPTDroid

[ICSE 2024 · Figure 2 · PDF 第 3 页](https://arxiv.org/pdf/2310.15780#page=3)。从 APK 开始，沿外圈走完一次交互，再看内部路径影响哪一步。适合需要把执行和反馈分开的图。

![GPTDroid 的执行与记忆回路](../assets/references/gptdroid.png)

## InputBlaster

[ICSE 2024 · Figure 3 · PDF 第 4 页](https://arxiv.org/pdf/2310.15657#page=4)。主流程从左到右，案例库从下方供给。窄栏只保留必要的中间产物，避免照搬原图密度。

![InputBlaster 的横向过程和辅助数据路径](../assets/references/inputblaster.png)

## DroidAgent

[ICST 2024 · Figure 1 · PDF 第 4 页](https://arxiv.org/pdf/2311.08649#page=4)。左边给出一次任务的具体过程，右边组织模块及状态。可借鉴其空间分区，读写方向还应配合箭头或文字区分。

![DroidAgent 的示例、执行模块和记忆](../assets/references/droidagent.png)

## HomeTrans

项目成图，来自 HomeTrans 提交 f217759 的 figures/framework-vector.pdf。蓝色节点表示处理过程，橙色箭头将具体缺陷反馈给编辑者。参考其正交连线、原生图形和输入汇合方式。

![HomeTrans 框架图](../assets/references/framework-vector.png)

## Kotatsu

项目成图，来自同一提交的 figures/history-example.pdf。两侧是真实设备截图，中间是代码行为说明。读者能直接核对书名和进度。其他项目须使用自己的实测记录，缺少截图的分支明确标为示意。

![Kotatsu 阅读记录案例](../assets/references/history-example.png)
