# Neural Codebase Explorer 中文实现详解

Neural Codebase Explorer 是一款在本机运行的 Python 代码检索与探索工具。开发者可以导入源码，用函数名、文件名或行为描述查找实现，再打开搜索结果对应的文件和行号。系统只读取导入的代码，不运行其中的脚本，也不修改原仓库。

**当前进度**　仓库导入、索引持久化、三种检索方式、源码预览和交互式探索均已实现。第 11 阶段已在 Windows 11 独立环境中完成安装和自动化浏览器流程。检索基准已完成源码核验和重新计分，仍为暂定结果。原生选择对话框的人工验收和可选解释模型实测仍未完成。

首次使用可直接阅读[运行与演示](#run)。希望理解实现时，建议先读[一次查询的完整过程](#example)，再查看[索引](#index)、[检索算法](#retrieval)、[反馈学习](#learning)和[实验结果](#benchmark)。

<a id="example"></a>

## 1. 一次查询的完整过程

假设你接手了一个预测项目，想知道「预测前在哪里对输入做归一化？」普通示例的界面预填了对应的英文查询 `Where do we normalize inputs before forecasting?`。下文沿用这个查询，便于复现。

1. 在普通应用中导入 `sample_python_repo`。后端创建索引任务，读取 Python 文件并提取函数、方法、类和模块级代码。
2. 索引完成后，选择一种检索方式。知道函数名时可以用 BM25，按行为描述查找时可以选用配备 Jina 的 Dense 或 Hybrid。
3. 在结果中打开 `normalize_inputs`。普通样例的目标位置是 [forecast.py 第 1–5 行](../fixtures/sample_python_repo/forecast.py#L1-L5)。

```python
def normalize_inputs(values, mean, scale):
    """Normalize inputs before forecasting using the training mean and scale."""
    if scale == 0:
        raise ValueError("Scale must be nonzero.")
    return [(value - mean) / scale for value in values]
```

这里可以直接读出计算过程。函数先排除缩放系数为零的情况，再将每个值减去训练均值并除以缩放系数。继续看同一文件的 [Forecast.predict](../fixtures/sample_python_repo/forecast.py#L13-L16)，可以看到预测方法如何调用它。前一处回答「怎么算」，后一处回答「在哪里用」。

如果你在编辑器里给文件开头加了十行注释，但还没重新索引，应用仍会显示原快照中的第 1–5 行。新版本发布以后，再用旧结果打开源码会收到版本冲突提示。这样可以避免把旧行号标在新文件的错误位置。

## 2. 系统架构和模块分工

```mermaid
flowchart TD
    UI["React 与 TypeScript 界面"] --> API["FastAPI 接口"]
    API --> Worker["后台索引任务"]
    Worker --> Capture["本地目录或公开 GitHub 归档"]
    Capture --> Parse["Tree-sitter 解析与代码分块"]
    Parse --> Encode["离线编码器或 Jina"]
    Encode --> Vectors["Qdrant 持久化向量"]
    Parse --> Meta["SQLite 保存源码、分块和任务"]
    Vectors --> Snapshot["完成发布的内存快照"]
    Meta --> Snapshot
    API --> Search["查询与排序"]
    Snapshot --> Search
    Search --> Results["排名、片段和版本信息"]
    Results --> UI
    Snapshot --> Explore["源码预览、地图和相似代码"]
    Explore --> UI
```

后端入口 [create_app](../backend/app/main.py) 负责组装服务。调用方可以注入文件扫描器、Git 导入器、向量编码器、重排器和解释服务。普通测试可以用小型样例和受控实现验证错误处理，不需要下载模型或访问外部服务。

| 模块 | 主要职责 | 对外提供的数据或能力 |
| --- | --- | --- |
| [ingestion](../backend/app/ingestion/) | 获取文件、解析语法、提取上下文、切分长定义 | 已读取的文件、代码块和诊断记录 |
| [workers](../backend/app/workers/indexing_worker.py) | 排队、计算版本、调度编码、发布快照 | 任务状态及当前可查询的快照 |
| [storage](../backend/app/storage/) | 管理 SQLite 和本地 Qdrant，恢复与清理版本 | 可跨进程重启恢复的索引数据 |
| [ml](../backend/app/ml/) | 文档编码、查询编码、设备选择和可选重排 | 向量、候选分数和设备状态 |
| [retrieval](../backend/app/retrieval/) | BM25、余弦相似度、排名融合和结果分组 | 可定位到具体代码行的有序结果 |
| [exploration](../backend/app/exploration/) | 聚合符号向量、生成地图、寻找近邻 | 二维坐标、分组及相似片段 |
| [learning](../backend/app/learning/) | 管理反馈会话、训练、验证和切换排序模型 | 当前排序、候选模型及验证指标 |
| [rag](../backend/app/rag/) | 组装证据、调用可选模型、校验引用 | 带来源的解释或证据不足提示 |
| [benchmark](../backend/app/benchmark/) | 固定实验数据、执行检索、计算指标 | 预测记录、对比表和失败案例 |
| [frontend/src](../frontend/src/) | 导入、轮询、搜索、源码预览及交互探索 | 用户可操作的页面和状态提示 |

<a id="index"></a>

## 3. 从仓库到可搜索的索引

### 3.1 导入和任务调度

前端向 `POST /api/repos` 提交仓库来源。服务接受后返回 HTTP 202、仓库标识 `repo_id` 和任务标识 `job_id`。前端通过 `GET /api/jobs/{job_id}` 查询进度。同一仓库已有待处理任务时，重复提交会返回原任务，避免重复构建。

| 来源 | 后端如何获取源码 | 如何标记源码版本 |
| --- | --- | --- |
| 本地目录 `local` | 只允许读取 `NCE_WORKSPACE` 内的路径，默认工作区为 `fixtures/` | 根据已接收的相对路径和文件内容摘要计算 `snapshot:…`，本地目录无需 Git 历史 |
| 公开仓库 `public_git` | 解析 GitHub 默认分支的当前提交，下载受大小和时间限制的归档，核对文件内容与 Git 对象 | 保留实际提交 SHA，结果可链接到该提交的具体行 |

索引由单个后台线程执行。常规任务依次经过 `QUEUED → SCANNING → PARSING → EMBEDDING → INDEXING → COMPLETED`。远程任务在扫描前增加 `CLONING` 阶段，该阶段下载提交归档。失败时状态变为 `FAILED`。如果版本未变，任务可跳过重新编码。

扫描器会过滤隐藏目录、依赖目录、已知敏感文件名、部分生成文件、非 UTF-8 文本和疑似二进制文件。Windows 实现通过父目录句柄打开子项，并检查重解析点和目录联接。文件名规则无法识别正常源码里写入的所有密钥，工作区应仅包含允许索引的项目。

当前公开导入接口只支持 GitHub 公开仓库的默认分支。基准工具另有固定提交的内部入口。详见[公开仓库导入说明](public-git-imports.md)。

### 3.2 语法解析和分块

[chunker.py](../backend/app/ingestion/chunker.py) 使用 Tree-sitter 解析 Python 语法树。这里的「符号」指可独立检索的代码单元，例如函数、类、方法或一段模块级语句。「代码块」是模型实际处理的一段连续源码。一个符号可以对应多个块。

解析器保留装饰器，识别异步函数、方法和嵌套类。类定义保留完整类体，类中的方法也单独建立索引。因此，搜索整个类的职责和搜索某个方法的实现都能找到相应源码。顶层连续语句按定义边界、空行和纯注释间隔分组。

[splitting.py](../backend/app/ingestion/splitting.py) 按完整物理行切分，每块最多 80 行且不超过 4,096 个 UTF-8 字节。超长定义的片段共享 `symbol_id`，各自拥有独立的 `chunk_id`。如果某一行本身超过字节上限，系统记录遗漏，并从下一行继续切分。任何一个片段都不会跨过被省略的行。

[context.py](../backend/app/ingestion/context.py) 将文件路径、语言、符号名、签名、直接父类的声明和最多四条顶层导入组织成不超过 1,024 字节的上下文。它只读取语法信息，不加载导入的包。源码字节限制与模型的词元上限分别生效。

### 3.3 代码块的数据结构

核心数据结构沿用[提案第 6 节](../neural_codebase_explorer_proposal.md)的约定，实际字段见 [CodeChunk](../backend/app/schemas/code_chunk.py)。

| 字段 | 用途 |
| --- | --- |
| `repo_id`、`commit_sha`、`index_version` | 区分仓库、源码版本以及基于某套配置生成的索引 |
| `file_path`、`language` | 记录仓库相对路径和源码语言 |
| `symbol_id`、`symbol_name` | 识别逻辑符号，展示限定名称，例如 `Forecast.predict` |
| `chunk_id`、`chunk_type` | 识别具体片段，类型包括函数、方法、类、模块块和分片 |
| `start_line`、`end_line` | **从 1 开始，首尾两行都包含在内**。第 1–5 行共五行 |
| `code`、`content_hash` | 保存原始片段及内容摘要，用于展示和一致性检查 |
| `embedding_text` | 保存结构上下文和代码片段，供向量编码与 BM25 共用 |

例如，方法签名只写在长方法开头，命中的片段可能在方法末尾。各片段共享的上下文能让模型看到方法名和签名，界面则只展示该片段真实覆盖的源码行。

### 3.4 诊断、发布与恢复

扫描报告记录哪些文件没有进入索引。解析报告记录语法错误、遗漏的定义和过长的行。两类报告各保留最多 100 条样例，同时保留完整分类计数。可恢复的语法错误不会阻止同一文件中的有效定义进入索引。

界面将 **Indexed source details** 与 **Last indexing attempt** 分开显示。前者描述当前可查的版本，后者描述最近一次尝试。即使新任务失败，用户也能查看失败原因，同时继续查询旧版本。

[索引工作线程](../backend/app/workers/indexing_worker.py)根据源码版本、已接收文件、分块规则和编码器配置计算 `index_version`。相同内容配合不同模型会生成不同索引版本。发布采用以下顺序。

1. 构建候选快照，检查向量数量、维度和数值有效性。
2. 将候选向量写入按仓库与版本隔离的本地 Qdrant 存储。
3. 在 SQLite 事务中保存源码、片段、诊断、任务完成状态和活动版本指针。
4. 事务成功后，在状态锁保护下切换内存快照，再清理过期数据。

发布前失败时，旧快照继续提供查询。重启后，服务从 SQLite 和 Qdrant 恢复已完成的索引，再根据保存的文本重建 BM25 倒排索引，无需重新读取工作目录或调用文档编码器。被中断的任务会标为失败，可再次导入重试。详见[存储与恢复](storage.md)。

<a id="retrieval"></a>

## 4. 三种检索方式与可选重排

**检索方式与编码器是两项独立配置。** 界面中的 Dense 表示按向量相似度排序，实际向量由后端选择的编码器生成。默认配置使用离线词元哈希。要复现预训练语义检索，需要启用 Jina 并用它建立索引。

| 需求 | 建议方式 | 主要依据 |
| --- | --- | --- |
| 已知 `normalize_inputs` 或 `forecast.py` | BM25 lexical | 标识符、路径和查询词的匹配程度 |
| 只知道「预测前对观测值进行标准化」这类行为 | Dense + Jina | 查询与源码在向量空间中的相似度 |
| 问题既含明确的 API 名称，又描述了行为 | Hybrid + Jina | 词法排名和向量排名共同提供的证据 |

### 4.1 BM25 词法检索

[分词器](../backend/app/retrieval/tokenization.py)对代码和查询执行相同的 Unicode 规范化与大小写处理。它保留完整标识符，也按照下划线、驼峰、缩写和数字边界拆词。例如 `normalize_inputs` 产生 `normalize_inputs`、`normalize` 和 `inputs`。这样，准确输入函数名和只记得部分单词都可以匹配。

[BM25Index](../backend/app/retrieval/lexical.py) 在每个快照内建立倒排表，记录每个词出现在哪些片段中以及出现次数。查询时每个不同的查询词只计一次。罕见词通常获得更大权重，重复命中的收益逐渐降低，较长代码块会受到长度校正。当前参数为 `k1 = 1.5`、`b = 0.75`。

BM25 查询不调用向量模型。即使后端改用了另一种编码器，已有快照仍可进行词法搜索。完整索引任务仍会生成文档向量。详见[词法检索说明](lexical-search.md)。

### 4.2 Dense 向量检索

[Embedder 接口](../backend/app/ml/embedding_service.py)将批量编码源码的 `embed_documents` 和编码单次查询的 `embed_query` 分开，允许模型使用不同的任务提示。

| 编码器 | 输出维度 | 工作方式与适用范围 |
| --- | ---: | --- |
| `offline-feature-hash` | 256 | 把长度至少为三个字符的词元映射到固定位置并计数。用于无下载演示和测试，主要反映词元重合 |
| `jinaai/jina-code-embeddings-0.5b` | 896 | 使用固定版本的预训练模型，查询和文档分别加提示，最多 2,048 个词元。已验证 CPU 缓存推理 |

[DenseIndex](../backend/app/retrieval/dense.py) 对向量做 L2 归一化。查询时计算查询向量与每个有效文档向量的点积。对单位向量而言，该值等于余弦相似度。零查询向量不产生候选，零文档向量被跳过。

Qdrant 在这里负责持久化。实际检索在内存中逐个计算当前快照内的相似度。因此查询成本随片段数量和向量维度增长。索引与当前编码器配置不匹配时，Dense 和 Hybrid 会要求重新索引，避免比较不同向量空间的数据。

### 4.3 Hybrid 混合检索

[混合检索](../backend/app/retrieval/hybrid.py)默认从 Dense 和 BM25 各取前 50 个尚未按符号分组的代码块。两种算法分值尺度不同，[倒数排名融合](../backend/app/retrieval/fusion.py)（Reciprocal Rank Fusion，RRF）使用排名位置计分。

每个列表对同一代码块贡献 `1 / (k + 排名)`，排名从 1 开始，缺席贡献为零。默认 `k = 60`。下面是用于解释公式的假设排名。

| 代码块 | BM25 名次 | Dense 名次 | RRF 得分 |
| --- | ---: | ---: | ---: |
| A | 2 | 1 | 1/62 + 1/61 ≈ 0.03252 |
| B | 1 | 4 | 1/61 + 1/64 ≈ 0.03202 |
| C | 未入选 | 2 | 1/62 ≈ 0.01613 |

A 在两份列表中都靠前，因此排在 B 前面。如果两个列表分别命中了同一长函数的开头和结尾，两段代码有不同的 `chunk_id`，不能直接把两段的票数加在一起。

融合后，[结果分组器](../backend/app/retrieval/grouping.py)按分数降序排列。平分时依次使用文件路径、起始行和片段标识决定顺序。每个符号只保留得分最高的片段，完全相同的文件行范围也只保留一次，然后继续从后面的候选补足结果。类与方法即使部分重叠也可以同时出现。

候选窗口和排名常数分别由 `NCE_DENSE_CANDIDATES`、`NCE_LEXICAL_CANDIDATES`、`NCE_RRF_K` 控制。它们属于检索策略，调整后无需重新编码文档。详见[混合检索说明](hybrid-search.md)。

### 4.4 Qwen 神经重排

启用可选的 [Qwen3-Reranker-0.6B](../backend/app/ml/reranker.py) 后，Hybrid 先请求最多 `max(20, top_k)` 个分组候选。重排模型联合读取问题和每段候选代码，重新评分，再截取用户要求的结果数。初选时遗漏的代码无法靠此步骤找回。

[检索服务](../backend/app/retrieval/service.py)保留原排名、原分数、耗时和设备信息。模型未配置时无法请求神经重排。已配置但实际评分异常时，服务返回原混合排序并说明原因。当前已通过注入分数和随机初始化小模型验证接口，预训练 Qwen 权重的真实效果与延迟仍待测试。

## 5. 前端交互和接口协作

[React 主界面](../frontend/src/main.tsx)管理仓库选择、导入、查询方式和诊断信息。[SearchSession](../frontend/src/search-session.ts) 负责跟踪搜索和源码预览请求。用户切换仓库、改写问题或关闭预览后，先前请求即使较晚返回，也不能覆盖新页面状态。[索引轮询](../frontend/src/indexing.ts)遇到网络中断时可以恢复对同一任务的监控。

### 5.1 从请求到源码预览

导入请求示例，发送到 `POST /api/repos`。

```json
{
  "source_type": "local",
  "source": "sample_python_repo"
}
```

任务完成后，把下例中的仓库标识替换为接口实际返回的值，向 `POST /api/search` 发起搜索。

```json
{
  "repo_id": "<导入返回的 repo_id>",
  "query": "Where do we normalize inputs before forecasting?",
  "mode": "hybrid",
  "top_k": 5
}
```

响应中包含 `index_version`、`results` 和 `latency_ms`。每条结果含文件路径、符号名、分数、原始片段和起止行。前端用响应中的版本和结果中的路径访问 `GET /api/repos/{repo_id}/source?path=forecast.py&index_version=…`，从返回的完整文件中高亮命中范围。

后端只接受快照中已有的精确路径。文件不存在时返回 HTTP 404，指定版本已失效时返回 HTTP 409。检索接口的 `top_k` 默认值为 10，可设为 1–50。接口定义见[后端数据结构](../backend/app/schemas/search.py)、[前端类型与请求](../frontend/src/api.ts)及 [API 文档](api-contract.md)。

### 5.2 探索面板

| 面板 | 主要接口 | 用户能看到什么 |
| --- | --- | --- |
| Map | `GET /api/repos/{repo_id}/map` | 仓库符号在二维空间中的位置和当前命中项 |
| Similar | `POST /api/similar` | 与所选符号相近的其他实现和可打开的具体片段 |
| Compare | `POST /api/compare` | 同一问题在 BM25、Dense、Hybrid 和可用的神经重排中的名次 |
| Models | `GET /api/ml/status`、`GET/POST /api/rankers` | 模型版本、执行设备、训练记录及激活和回滚操作 |

**地图如何生成。** [符号聚合器](../backend/app/exploration/symbols.py)将同一符号各片段的向量相加后归一化。至少存在八个互不相同的非零向量时，[地图模块](../backend/app/exploration/map.py)尝试用 UMAP 生成二维坐标，用 HDBSCAN 在原始高维向量上聚类。样本不足或投影不可用时，页面会注明使用环形布局，此时点间距离没有语义含义。地图按仓库和索引版本缓存，换查询只更新高亮。

**相似代码如何选择。** [近邻模块](../backend/app/exploration/neighbors.py)直接比较原始空间里的符号向量，排除自身和重复位置，再为每个相邻符号选出与出发点最接近的有效片段。二维图上的视觉距离可能失真，近邻排序不依赖该坐标。地图和近邻都不能证明两个函数之间存在调用关系。

**如何读对比表。** [比较服务](../backend/app/retrieval/comparison.py)对同一版本的同一问题只编码一次，复用词法与向量候选。前端按符号对齐各列，同时保留各方法真正命中的片段。因此同一个函数在不同列打开的行号可能不同。共享计算也意味着各阶段时间不能当作独立运行每种搜索模式的耗时。

<a id="learning"></a>

## 6. 用户反馈如何改变排序

Hybrid 模式支持两种时间尺度的调整。一次投票可以立即改变当前列表的顺序。积累足够多的不同问题后，系统还能训练一个供后续搜索选择使用的线性排序模型。两者都不会修改 Jina 的模型参数。

### 6.1 当前会话中的即时调整

启用反馈后，后端为当前查询保存候选、向量、特征和初始顺序。前端只为明确的 **Useful**、**Not useful** 和 **Undo** 操作向 `POST /api/feedback` 发送标签，取值依次为 1、−1 和 0。打开源码不会被记作认可。会话有效期为 30 分钟，服务最多保留 96 个会话。

例如，用户想找实际计算过程，给 `normalize_inputs` 标记「有用」，给只负责调用它的 `Forecast.predict` 标记「无用」。[反馈模块](../backend/app/learning/feedback.py)采用 Rocchio 风格的调整方法。

```text
调整后的方向 = 单位查询向量 + 0.75 × 正例平均向量 − 0.35 × 负例平均向量
```

缺少某一类票时跳过对应项。通常先按正例、未投票、负例分组，组内按「新相似度名次 + 0.5 × 原名次」从小到大排序。调整范围限于本次展示的候选。没有投票或查询向量为零时保留原顺序。

### 6.2 从偏好对训练长期排序模型

[学习服务](../backend/app/learning/service.py)根据仓库、编码器配置、分块版本、混合检索参数和重排器版本区分训练配置。反馈存入独立的 `learning.sqlite3`。反馈记录保存数值特征、标签和归一化查询的摘要，不保存查询原文或代码正文。用于源码预览的原始文件仍保存在索引数据库中。

对于同一问题，只有同一次结果展示中同时出现正例和负例，才能构成有效训练组。重复搜索同一问题不会增加独立问题数量。每条候选有八个特征。

| 特征 | 表示的信息 |
| --- | --- |
| 1、2 | 当前片段在 BM25 和 Dense 原始列表中的排名倒数 |
| 3、4 | 混合检索得分、查询中是否包含符号短名 |
| 5、6 | 神经重排得分、神经重排是否实际生效 |
| 7、8 | 片段是否出现在混合结果中、初始候选名次的倒数 |

[训练器](../backend/app/learning/trainer.py)把正例和负例配对，对每一对计算特征差 `x正 − x负`，用带 L2 正则化的逻辑回归学习八个权重。模型通过 `score = w · x` 为候选打分。每组内的配对权重按配对数量归一化，避免一个获得很多投票的问题主导训练。

初次训练至少需要 30 个合格问题组，其中至少 24 组用于训练、6 组用于验证。按首次分配的组序号每五组留一组验证，避免重复问题跨集合。后续通常新增 10 组后再训练。

| 验证结果 | 模型状态与处理 |
| --- | --- |
| 验证 nDCG 严格提高，且正负样本的排序一致率没有下降 | 标记为 `ready`，用户可在 Models 中手动激活 |
| 与原模型打平，或未同时满足两项条件 | 标记为 `inconclusive`，继续使用原排序 |
| 训练失败 | 标记为 `failed`，保留已有模型 |

激活后还需在搜索时选择使用已激活的排序器。撤销投票会更新标签，已经完成的训练不会随之撤销。若要恢复旧排序，可以回滚模型或恢复基线。由于用户通常只看到部分候选，这里的验证指标存在选择偏差，不能代表整个仓库上的检索质量。

## 7. 可选的源码问答与引用校验

解释功能采用检索增强生成（RAG）。默认 `NCE_LLM_PROVIDER=disabled`，搜索和源码导航均可独立运行。当前适配器只向本机回环地址上的 Ollama 服务发起请求，需单独配置已安装的模型并明确允许发送源码。独立演示模式会关闭解释功能。

1. `GET /api/explanations` 返回配置状态。用户点击 **Explain** 后，`POST /api/ask` 根据问题、检索方式和指定索引版本重新检索证据。
2. 服务在同一快照上核对代码块、文件和行号。默认选择前 5 条结果，最多 8 条。证据 JSON 上限为 24,000 个 UTF-8 字节，放不下的整段跳过。
3. 模型按结构化格式返回最多 8 条陈述，每条需包含 1–3 个引用及源码原文。后端核对引用是否来自已发送的片段、行号是否越界、引文是否出现在指定行内。
4. 引用不合法时拒绝整份回答。缺乏证据或模型有效拒答时返回 `insufficient_evidence`。界面允许用户点击已通过校验的引用，打开真实源码。

引用检查能验证「这句话引用的代码是否存在」，仍需人工判断「这段代码能否支持该结论」。目前只完成了注入式提供方测试，真实模型兼容性、解释质量和拒答表现留待第 11 阶段验证。参见[解释功能的配置和限制](explanations.md)。

<a id="benchmark"></a>

## 8. 检索实验与结果解读

### 8.1 实验设计

项目固定了 ItsDangerous、Schedule、MarkupSafe 三个公开 Python 仓库的具体提交。共纳入 31 个文件、556 个代码块、513 个逻辑符号。60 个问题按仓库各分配 20 个，涵盖行为描述、概念、精确符号、配置和代码导航。开发集 18 题，预留测试集 42 题。

评估工具对每个问题分别运行 BM25、Jina Dense 和 Hybrid，每种方法预热后记录三次耗时，共 540 条计时数据。测量范围包括 Dense 和 Hybrid 的查询编码，排除 HTTP 和页面渲染。三种方法使用同一批代码和相关性标注。

| 指标 | 读法 |
| --- | --- |
| Recall@5 | 每题所有已标为相关的符号里，有多大比例出现在前五名，再对问题求平均 |
| MRR@10 | 每题取前十名中首个相关结果的名次倒数，未命中记零，再求平均 |
| nDCG@10 | 根据相关性等级和排名给前十项计分，与理想排序比较。高相关结果越靠前，得分通常越高 |
| p50、p95 | 分别表示中位延迟和第 95 百分位延迟，单位为毫秒 |

### 8.2 已保存的 CPU 实测数据

[第 11 阶段指标](../experiments/results/phase11-source-audit/comparison.md)使用同一批预测和耗时记录，根据新增的一条相关性标注重新计分。下表保留原始运行结果。

**下表来自真实的检索运行。相关性标签仍为草稿，质量指标均为暂定结果。** 下表汇总全部 60 个问题，包括开发集。普通自动化测试不会重新执行该实验。

| 方法 | Recall@5 | MRR@10 | nDCG@10 | p50（毫秒） | p95（毫秒） |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | 65.00% | 0.5008 | 0.5489 | 0.36 | 0.60 |
| Jina Dense | 78.61% | 0.6855 | 0.7295 | 171.73 | 194.81 |
| Hybrid | 82.50% | 0.7036 | 0.7329 | 170.66 | 196.97 |

按这批草稿标签，Hybrid 的平均 Recall@5 比 BM25 高 17.50 个百分点，比 Dense 高 3.89 个百分点。82.50% 表示平均召回比例，不能理解为 82.50% 的问题都在第一名找到了正确答案。BM25 的中位延迟最低。Dense 和 Hybrid 的中位延迟相近，单次实验中的微小差异不足以判断谁更快。

只看预留的 42 题时，Hybrid 的 Recall@5 为 79.76%，高于 Dense 的 76.59%。但两者的 nDCG@10 分别为 0.7156 和 0.7189。这个差异说明「前五名覆盖了更多目标」和「最有用的目标排得更靠前」需要分别评估。

该次实验在模型已加载后为三个仓库构建索引，分别用时 183.83 秒、304.47 秒和 84.50 秒。按未取整记录合计 572.79 秒，主要耗时来自文档编码。首次下载、GitHub 获取源码和日常查询都不包含在这项索引计时里。

### 8.3 为什么还需要人工复核

一个实际案例来自 ItsDangerous。某题希望找到 `HMACAlgorithm.get_signature`，混合检索把包含该方法的类排在第 2 名，目标方法排在第 10 名。草稿只给方法计分。如果用户可以通过类定义直接找到目标实现，是否应给类部分分数，需要依据问题意图人工判断。

默认评估流程拒绝未复核的标签。当前保存的实验显式允许了草稿评分。仅修订相关性标注时可用已有预测重新计分，若问题文本或数据划分发生变化则应重新运行检索。三个小型仓库也不足以代表所有项目。

相关材料包括[实验复现步骤](../experiments/README.md)、[人工复核清单](../experiments/review.md)、[完整指标表](../experiments/results/provisional-jina/evaluation/comparison.md)、[失败案例](../experiments/results/provisional-jina/evaluation/failure-notes.md)和[第 8 阶段报告](phases/phase-08-benchmark.md)。

<a id="run"></a>

## 9. 在 Windows 11 上运行

以下命令都从项目根目录执行。普通应用与独立演示使用不同的端口、数据目录和样例。两个样例的目录名均为 `sample_python_repo`，源码内容不同。

| 项目 | 普通应用 | 独立 ML 演示 |
| --- | --- | --- |
| 前端 | [localhost:5173](http://localhost:5173) | [127.0.0.1:5177](http://127.0.0.1:5177) |
| 后端端口 | 8000 | 8017 |
| 可导入范围 | 工作区内的本地目录、公开 GitHub 仓库 | 仅允许内置演示仓库 |
| 默认样例的目标函数 | [forecast.py](../fixtures/sample_python_repo/forecast.py#L1-L5) | [prepare_features.py](../demo/workspace/sample_python_repo/prepare_features.py#L1) |
| 模拟投票 | 无回放接口 | 支持 30 个问题的模拟反馈 |
| 启动脚本默认数据位置 | `.local/data-windows` | `.local/demo-runs` 下独立目录 |

### 9.1 首次安装与普通应用

需要 Python 3.11 及以上版本、Node.js 22.12 及以上版本和 npm。新环境首次安装依赖时需要访问软件包仓库。

```powershell
python dev.py setup
python dev.py doctor
```

在两个 PowerShell 窗口中分别启动后端与前端。

```powershell
# 窗口一
python dev.py backend
```

```powershell
# 窗口二
python dev.py frontend
```

打开普通应用，依次选择 **Index folder → Search → Open source**。等待任务完成后再搜索。可以用 `normalize_inputs` 测试 BM25，再用预填问题观察其他方法。接口调试可打开 [FastAPI 文档](http://127.0.0.1:8000/docs)。

默认环境无需模型下载、API 密钥、Docker 或独立数据库服务。如需导入自己的项目，请在启动后端前将 `NCE_WORKSPACE` 设为允许导入的绝对目录，同时用 `NCE_DATA_DIR` 为该工作区指定独立的数据目录。修改导入的代码后需要再次索引。

### 9.2 使用现有 Jina 缓存演示

以下命令适用于已有 `.local/phase1-backend` 环境和 `.local/models` 模型缓存的机器。新机器请先阅读[模型安装与验证说明](embedding-validation.md)。`--cached-ml` 只使用现有缓存。

```powershell
# 窗口一
python dev.py --env .local/phase1-backend --demo --cached-ml backend
```

```powershell
# 窗口二
python dev.py --demo frontend
```

1. 打开演示页，选择 **Index sample**。演示仓库包含 5 个 Python 文件、35 个符号。
2. 选择 **Hybrid** 并提交预填问题。打开 `normalize_inputs`，检查 `prepare_features.py` 的高亮范围。
3. 在 **Map** 中选中一个符号，用 **Similar** 查找相关实现，再用 **Compare** 查看各方法实际命中的片段。
4. 对同一问题的不同结果分别选择 **Useful** 和 **Not useful**，观察排序并尝试 **Undo**。
5. 在 **Models** 中选择 **Replay simulated feedback**。查看训练集、验证集、偏好一致率和 nDCG。只有通过验证的候选模型才能手动激活。

[第 17 阶段记录](phases/phase-17-demo.md)显示，缓存的 CPU Jina 对演示仓库建索引用时 8.81 秒，包含编码器启动。10 次预热后带反馈的混合查询中位耗时为 73.33 毫秒。该样例规模和计时方式与第 8 节不同，两组数字不能直接比较。

在这次 Jina 模拟实验中，基线与新模型在 6 组验证样本上的偏好一致率和 nDCG 都为 1.0，因此系统保留基线。若要演示激活和回滚，可以先停止演示后端，保持 `NCE_EMBEDDING_BACKEND` 未设置，再运行以下命令并重新索引样例。

```powershell
python dev.py --env .local/phase1-backend --demo --fresh backend
```

此命令采用默认离线编码器，创建新的独立演示目录并保留旧目录。此前自动化测试在该配置下得到过可激活的候选模型。模拟投票只能用来验证训练、激活和回滚流程。更多操作见[演示指南](ml-demo.md)。

## 10. 验证情况、容量限制与交付进度

### 10.1 自动化检查

在本文对应的已有 Windows 环境中，使用以下命令执行常规检查。新安装的默认环境可用 `python dev.py check`。

```powershell
python dev.py --env .local/phase1-backend check
```

| 检查项 | 已记录结果 |
| --- | --- |
| 后端 Pytest | 333 项通过，4 项跳过，5 项未选中 |
| 后端与启动脚本 Ruff | 通过 |
| 前端测试 | 34 项通过 |
| TypeScript 类型检查和 Vite 生产构建 | 通过 |

常规检查包括导入、解析、结果分组、持久化、异常恢复、接口、前端状态和模拟学习流程。它不自动下载预训练权重，也不会代替真实模型测试、浏览器人工验收和基准标注复核。

### 10.2 当前容量和运行边界

| 资源 | 当前上限或约束 |
| --- | --- |
| 源码语言 | Python，扫描符合规则的 `.py` 文件 |
| 单个源文件 | 128 KiB |
| 单仓库 | 最多 500 个已接收文件、4 MiB 已接收源码、2,000 个代码块 |
| 每个数据目录 | 最多 8 个仓库、32 条任务历史，使用一个后端进程 |
| 后台索引 | 同一时刻执行一个索引任务 |
| 公开仓库 | GitHub 默认分支，不支持私有仓库或用户指定分支 |

### 10.3 阶段进展和待验收事项

| 阶段 | 已有成果 | 待确认事项 |
| --- | --- | --- |
| 0–5 | 应用骨架、Jina CPU 推理、持久化、Python 分块和 GitHub 导入 | 全新 Windows 11 环境的完整安装与导入流程 |
| 6–8 | BM25、Dense、Hybrid 的同快照对比与可复现实验 | 人工复核 60 个问题的相关性判断，再计算正式指标 |
| 9–10A | 可选源码问答、异常恢复和 Windows 原生扫描 | 真实解释服务的接口、引用、拒答和回答质量 |
| 12–15 | 可选神经重排、仓库地图、相似代码和方法对比 | 预训练 Qwen 的速度与质量，地图和源码导航的人工体验 |
| 16–17 | 显式反馈、排序模型训练、激活与回滚、隔离演示 | 真实用户反馈能否改善检索，GPU 推理是否可用 |
| 11 最终交付 | Windows 11 独立安装、自动化浏览器流程、源码核验、暂定指标和[交付报告](delivery.md)已完成 | 原生选择对话框人工验收、可选模型实测 |

此前演示机的 Windows 应用程序控制阻止了可选 CUDA 运行库加载，启动器改用 CPU 完成推理。Linux、macOS 和 WSL 不在本次最终验收范围内。最新进度以[路线图](../ROADMAP.md)与[各阶段报告](phases/README.md)为准。
