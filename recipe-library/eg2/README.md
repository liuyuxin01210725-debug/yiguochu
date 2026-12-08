# eg2 · EmbeddingGemma 2 预存相近数据（只读副本）

来源：`~/eg2-yiguochu-vectors-2026-12-08/`（2026-12-08 离线生成，模型 google/embeddinggemma-2）。
这里是逐字节拷贝，只读使用；不要手改。库里新增/改了卡之后，要回到源目录重跑 `build_vectors.py` 再拷过来。

| 文件 | 用途 |
|---|---|
| `top3-neighbors.json` | 每张卡预存「最像的 3 张」（STS 空间，已排除自己）。浏览页详情底部「相近待试」和 `cli.py similar` 读它 |
| `vectors-sts-768.f32` | 109×768 卡对卡向量，小端 float32，已归一化。只给 `cli.py similar` 在预存 Top3 被草稿占位、凑不满 3 张库卡时补位 |
| `vectors-meta.json` | 行号 ↔ 卡 id；`in_browse_index: false` 的是抖音待试草稿（不在浏览页） |

规则：
- 只给人看相近的几张，不显示分数，不自动合并/删除。
- 抖音草稿（`in_browse_index: false`）默认不展示为相近卡。
- 下一刀搜索旁路（未做）：短词（≤3 字）若字面已有命中，去掉字面已出的卡后，向量补出来的容易偏（例：「白菜」补出中式白粥、德式猪油卷心菜饭）。短词只在字面 0 命中时补，或要求补出的卡含该食材/同义词。
