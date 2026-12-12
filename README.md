# BioScope · 点一下，看懂一个基因

> 给所有人用的生物计算工具：不需要你会看 DNA 序列

**在线体验**：http://47.99.114.48/bioscope/

---

## 这个项目解决什么问题

大多数生物信息学工具都假设你**已经有序列文件**、**会写代码**、**懂 ORF/RSCU/GC-skew** 这些术语。

但普通人关心的是完全不同的问题：

> 「我听说过的这个病，到底是怎么回事？」  
> 「为什么说它是遗传的？」  
> 「基因出错，错在哪一个字母上？」

**普通人不可能记得住 DNA 序列，也不该需要记住。**

所以 BioScope 的主入口是一个**疾病卡片墙**：

```
点「镰状细胞贫血」
        ↓
后端自动从 NCBI RefSeq 拉取真实 HBB 基因序列（NM_000518.5）
        ↓
执行 ORF 预测 / 密码子分析 / 突变位点解析
        ↓
返回大白话解读：「这段基因有 628 个字母…第 6 个氨基酸从谷氨酸变成了缬氨酸…」
```

技术细节（GC 含量、RSCU、酶切位点）默认**折叠收起**——想看的人点开，不想看的人永远不用看到。

---

## 功能

### 疾病探索（主入口，面向所有人）

内置 10 种常见遗传病，每条都有真实的基因序列与医学依据：

| 疾病 | 基因 | 遗传方式 | 科普要点 |
|---|---|---|---|
| 镰状细胞贫血 | HBB | 常染色体隐性 | 一个字母错，整个蛋白变形 |
| 囊性纤维化 | CFTR | 常染色体隐性 | 氯离子通道失效，粘液变稠 |
| 苯丙酮尿症 | PAH | 常染色体隐性 | 新生儿筛查必查，饮食可控 |
| 早发老年痴呆 | APP | 常染色体显性 | Aβ 淀粉样斑块 |
| 亨廷顿舞蹈病 | HTT | 常染色体显性 | CAG 重复扩增，越传越长 |
| 遗传性乳腺癌 | BRCA1 | 常染色体显性 | DNA 修复失效 → 合成致死可靶向 |
| 家族性高胆固醇血症 | LDLR | 常染色体显性 | 天生胆固醇高，有药可治 |
| 甲型血友病 | F8 | X 连锁隐性 | 男性高发，可替代治疗 |
| 地中海贫血 | HBB | 常染色体隐性 | 南方高发，孕前筛查重要 |
| 软骨发育不全 | FGFR3 | 常显（80% 新生突变）| 不是所有遗传病都来自父母 |

**每个疾病页面包含**：

1. **通俗解读**（主体）：这是什么病、基因在哪一步出错、为什么会遗传
2. **5 张洞察卡**：基因有多大 / GC 含量意味着什么 / 能造多少氨基酸 / 关键突变 / 遗传方式
3. **技术细节（折叠）**：NCBI 登录号、完整序列指标、突变位点表、ORF、基因序列彩色展示

### 序列分析（专业模式，6 项）

| 功能 | 算法 | 生物学意义 |
|---|---|---|
| **基础统计** | 碱基计数 + 分子量计算 | 序列长度、GC 含量、GC-skew、熔解温度 |
| **GC 分布曲线** | 滑窗统计 | 观察序列的 GC 富集区域 |
| **ORF 预测** | 6 框扫描（双链） | 找出所有可能的蛋白编码区 |
| **密码子偏好** | RSCU 指数 | 判断基因的表达倾向与密码子使用偏好 |
| **酶切位点** | 模式匹配（含反链） | 18 种常用限制性内切酶的识别位置 |
| **碱基组成** | 频率统计 | A/T/G/C 占比可视化 |

### 序列比对（3 种算法）

| 算法 | 复杂度 | 特点 |
|---|---|---|
| **Needleman-Wunsch** | O(m×n) 时间与空间 | 全局比对，仿射空位罚分 |
| **Smith-Waterman** | O(m×n) | 局部比对，找到最优相似片段 |
| **Hirschberg** | O(m×n) 时间 / **O(n) 空间** | 分治实现，内存降低 400 倍 |

### 快速评估

| 技术 | 用途 |
|---|---|
| **Myers 位并行编辑距离** | 2000bp 序列 **17ms** 出结果（对比朴素 DP 的 61 秒，快 3600 倍）|
| **k-mer 锚点预筛** | BLAST 思路，快速定位共享片段 |

---

## 技术亮点

### 1. 位并行算法（核心创新）

传统动态规划需要 O(m×n) 次操作。Myers 算法用**位运算**把一列 DP 压缩到整数的位里：

```python
# 核心：用位运算一次更新整列
xv = eq | mv
xh = (((eq & pv) + pv) ^ pv) | eq
ph = mv | ~(xh | pv)
mh = pv & xh
```

**实测性能对比**：

| 序列长度 | 朴素 DP | 位并行 | 加速比 |
|---|---|---|---|
| 200 bp | 55.6 ms | 0.47 ms | **118×** |
| 400 bp | 219.5 ms | 1.12 ms | **196×** |
| 600 bp | 660.2 ms | 1.78 ms | **371×** |
| 2000 bp | 约 61 秒 | 17.6 ms | **约 3500×** |
| 5000 bp | — | 85.0 ms | — |

### 2. Hirschberg 线性空间

标准 Needleman-Wunsch 需要 O(m×n) 空间。800×800 的比对要占 62.7 MB。

Hirschberg 用分治法降到 O(n)：

| 序列 | NW 内存 | Hirschberg 内存 | 节省 |
|---|---|---|---|
| 400×400 | 11.3 MB | 0.1 MB | **105×** |
| 800×800 | 62.7 MB | 0.1 MB | **426×** |

### 3. 智能路由

后端根据序列长度自动选择算法：

```
长度 ≤ 300        → 完整 DP（精确）
300 < 长度 ≤ 1500 → k-mer 锚点 + 局部 DP
不相似序列         → 直接跳过（k-mer Jaccard < 1%）
超长序列          → 位并行快速评估
```

### 4. 性能保护

- 序列长度硬限制（分析 50kb / 比对 2kb）
- 后端内存上限 400MB（systemd `MemoryMax`）
- CPU 配额 150%（`CPUQuota`）
- 超长序列自动截断并提示

---

## 算法正确性验证

项目包含完整的单元测试（`tests/test_algorithms.py`），9 项测试全部通过：

```
✅ 相同序列 → 一致性 100%，无空位
✅ 单碱基替换 → 得分 = 7×(+5) + 1×(−4) = 31（精确匹配）
✅ 单碱基插入 → 正确识别 1 个 indel（ACGT-ACGT vs ACGTAACGT）
✅ Hirschberg 与 NW 结果一致
✅ ATG→M / GCC→A / TAA→* 翻译正确
✅ ORF 预测：识别出 96bp 的完整阅读框
✅ EcoRI 位点 GAATTC 精确定位到第 4 位
✅ GC 含量 50% 精确计算
✅ k-mer Jaccard 100%（相同序列）
```

运行测试：

```bash
python tests/test_algorithms.py
```

**真实数据验证**：用人类 β-珠蛋白基因（HBB）CDS 测试：

```
输入：444 bp 的 HBB 编码序列
输出：
  - 长度 444 bp / GC 55.86% / 分子量 137.6 kDa
  - ORF：444 bp，编码 147 个氨基酸 ✅（与已知的 HBB 蛋白长度一致）
  - GC3s：64.86%（人类基因偏好 GC 结尾 ✅）
  - 酶切位点：HaeIII × 4 等 4 种
  - 耗时：1.7 ms
```

---

## 快速开始

### 本地运行

```bash
cd bioscope
pip install flask
python backend/app.py
# 打开 http://127.0.0.1:5000
```

### 生产部署

```bash
# 创建虚拟环境
python3 -m venv venv
./venv/bin/pip install flask gunicorn

# 启动服务
./venv/bin/gunicorn --workers 1 --threads 4 --bind 127.0.0.1:5000 \
    --chdir backend app:app
```

nginx 反向代理配置：

```nginx
location ^~ /bioscope/ {
    proxy_pass http://127.0.0.1:5000/;
    proxy_set_header Host $host;
    proxy_read_timeout 60s;
    client_max_body_size 2m;
}
```

> 注意：必须用 `^~` 前缀，否则会被 nginx 的 `~* \.(css|js)$` 正则规则抢走。

---

## API 文档

### GET /api/diseases

返回疾病列表（用于首页卡片墙）。

```json
{
  "ok": true,
  "diseases": [
    {
      "id": "sickle-cell",
      "name": "镰状细胞贫血",
      "alias": "镰刀型贫血、Sickle Cell Anemia",
      "gene": "HBB",
      "gene_full": "血红蛋白 β 链基因",
      "chromosome": "11 号染色体",
      "inheritance": "常染色体隐性遗传",
      "tags": ["单碱基突变", "经典分子病", "血红蛋白"]
    }
  ]
}
```

### GET /api/disease/{id}

疾病详情。**核心特性：自动从 NCBI 实时拉取真实基因序列并分析。**

```json
{
  "ok": true,
  "disease": { "...疾病完整信息（含 plain 通俗解读、technical 突变位点）..." },
  "sequence_source": {
    "database": "NCBI RefSeq",
    "accession": "NM_000518.5",
    "url": "https://www.ncbi.nlm.nih.gov/nuccore/NM_000518.5",
    "header": "NM_000518.5 Homo sapiens hemoglobin subunit beta (HBB), mRNA",
    "fetched": true,
    "cached": false
  },
  "sequence_length": 628,
  "sequence_preview": "ACATTTGCTTCTGACACA...",
  "basic": { "gc_content": 51.27, "length": 628 },
  "longest_orf": { "length_nt": 444, "length_aa": 147, "protein_preview": "MVHLTPEEK..." },
  "insights": [
    { "icon": "length", "title": "基因有多大", "text": "这段基因有 628 个「字母」..." },
    { "icon": "gc", "title": "GC 含量 51%（适中）", "text": "在 100 个「字母」里，约有 51 个是 G 或 C..." },
    { "icon": "protein", "title": "能造出约 147 个氨基酸的蛋白质", "text": "..." },
    { "icon": "mutation", "title": "致病的关键改动", "text": "谷氨酸 → 缬氨酸..." },
    { "icon": "inherit", "title": "常染色体隐性遗传", "text": "..." }
  ],
  "elapsed_ms": 521.2
}
```

> 首次请求需从 NCBI 拉取（约 500-2600ms），之后走本地缓存（7 天），响应 < 10ms。

### POST /api/analyze

分析 DNA 序列。

**请求**：

```json
{
  "sequence": "ATGGTGCATCTG...",
  "type": "dna"
}
```

**响应**（节选）：

```json
{
  "ok": true,
  "sequence_length": 444,
  "basic": {
    "gc_content": 55.86,
    "molecular_weight": 137600,
    "tm_wallace": 1384
  },
  "orfs": [{ "start": 0, "end": 444, "length_nt": 444, "length_aa": 147 }],
  "codon": { "total_codons": 148, "gc3s": 64.86 },
  "restriction": [{ "enzyme": "HaeIII", "site": "GGCC", "count": 4 }],
  "elapsed_ms": 1.7
}
```

### POST /api/align

比对两条序列。

**请求**：

```json
{
  "seq1": "ATGCGATCGTAG...",
  "seq2": "ATGCGATCGTAG...",
  "method": "auto"
}
```

`method` 可选：`auto`（默认）、`nw`、`sw`、`hirschberg`

**响应**（节选）：

```json
{
  "ok": true,
  "algorithm": "Needleman-Wunsch（全局比对）",
  "score": 296,
  "identity": 98.36,
  "aligned_seq1": "ATGCGATCGTAGCTAG...",
  "aligned_seq2": "ATGCGATCGTAGCTAG...",
  "quick": {
    "edit_distance": 1,
    "estimated_similarity": 98.36
  },
  "elapsed_ms": 3.9
}
```

### GET /api/examples

返回内置示例序列（HBB 基因、EGFR 片段等）。

### GET /api/health

健康检查，返回服务状态与可用内存。

---

## 项目结构

```
bioscope/
├── backend/
│   ├── app.py              Flask API 服务
│   ├── bio_core.py         序列分析核心（统计 / ORF / 密码子 / 酶切）
│   ├── align.py            三种比对算法（NW / SW / Hirschberg）
│   ├── align_engine.py     高性能引擎（位并行 / k-mer / 智能路由）
│   └── align_fast.py       实验性 numpy 加速版
├── frontend/
│   ├── index.html          单页应用
│   ├── style.css           深色科技风样式
│   └── app.js              前端逻辑（无框架）
├── tests/
│   ├── test_algorithms.py  算法正确性验证（9 项）
│   └── bench.py            性能基准测试
└── README.md
```

---

## 资源占用

| 项目 | 实测值 |
|---|---|
| 服务常驻内存 | 约 45 MB |
| 单请求峰值内存 | 约 80 MB（1600bp 比对）|
| 1000bp 比对耗时 | 45 ms |
| 441bp 分析耗时 | 1.2 ms |
| 部署服务器 | 2 核 / 1.7GB 内存 / 30GB 磁盘 |

在 1.7GB 内存的服务器上运行稳定，实测可用内存 1.1GB。

---

## 设计取舍

### 为什么不用 Biopython？

Biopython 提供了现成的序列比对实现，但：

1. **教学价值**：手写算法能真正理解动态规划、空位罚分、分治优化
2. **可控性**：能针对性能瓶颈做位并行这类底层优化
3. **依赖精简**：整个后端只有 Flask 一个依赖，部署简单

### 为什么不装 numpy？

numpy 能加速数值计算，但：

- 序列比对的核心瓶颈是**循环依赖**（DP 的 cell 依赖左侧和上侧），向量化收益有限
- 实测 numpy 版只比纯 Python 快 1.1 倍（因为回溯仍需循环）
- 位并行算法才是正确解法，比 numpy 快 100+ 倍

---

## 已知限制

| 限制 | 说明 |
|---|---|
| 序列长度上限 50kb | 防止超长序列耗尽内存 |
| 比对长度上限 2kb | 精确 DP 的 O(m×n) 空间限制 |
| 仅支持 DNA 序列 | RNA 会被自动转成 DNA（U→T） |
| 不做序列数据库检索 | 没有 BLAST 那样的参考库比对 |
| 无用户系统 | 结果不保存，刷新即丢失 |

---

## 数据来源

- 示例序列：人类 HBB 基因（GenBank NM_000518）、EGFR 外显子 21
- 遗传密码表：NCBI 标准遗传密码
- 限制性内切酶：REBASE 数据库常用酶列表
- 氨基酸分子量：标准残基质量表

---

## 许可

MIT License

本项目所有代码为原创实现，用于生物计算课程作业与开源学习。
