# eg2 · EmbeddingGemma 2 预存相近数据（只读副本）

来源：`~/eg2-yiguochu-vectors-2026-12-08/`（2026-12-08 离线生成，模型 google/embeddinggemma-2）。
这里是逐字节拷贝，只读使用；不要手改。库里新增/改了卡之后，要回到源目录重跑 `build_vectors.py` 再拷过来。

| 文件 | 用途 |
|---|---|
| `top3-neighbors.json` | 每张卡预存「最像的 3 张」（STS 空间，已排除自己）。浏览页详情底部「相近待试」和 `cli.py similar` 读它 |
| `vectors-sts-768.f32` | 109×768 卡对卡向量，小端 float32，已归一化。只给 `cli.py similar` 在预存 Top3 被草稿占位、凑不满 3 张库卡时补位 |
| `vectors-doc-768.f32` | 109×768 检索向量（query↔卡）。浏览搜索「意思相近」旁路用 |
| `vectors-meta.json` | 行号 ↔ 卡 id；`in_browse_index: false` 的是抖音待试草稿（不在浏览页） |
| `similar_server.py` | 本机按需小接口：`127.0.0.1:8766/similar?q=`（query 前缀 → doc 向量） |

规则：
- 只给人看相近的几张，不显示分数，不自动合并/删除。
- 抖音草稿（`in_browse_index: false`）默认不展示为相近卡。
- 搜索旁路短词（≤3 字）：字面已有命中时不补（避免「白菜」补出中式白粥、德式猪油卷心菜饭）；短词仅字面 0 命中时请求。

## 启动意思相近接口

仓库根目录 `./start.command` 会一并拉起（写 `similar.log`）。也可单独：

```bash
EG2_SIMILAR_PORT=8766 EG2_IDLE_EXIT_SEC=600 \
  ~/probe-embeddinggemma2/.venv/bin/python \
  "/Users/liuyuxin/Documents/一锅出/recipe-library/eg2/similar_server.py"
```

自检：`curl -s 'http://127.0.0.1:8766/health'`；查词：`curl -sG 'http://127.0.0.1:8766/similar' --data-urlencode 'q=想喝点热粥'`。
空闲约 10 分钟无请求会退出（不常驻占内存）。只绑 127.0.0.1，手机局域网默认用不上。
