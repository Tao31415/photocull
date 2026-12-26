# AGENTS.md

本仓库是 `photocull`：用 Python 写的照片质量评分 CLI，面向开源发布。
给 AI Agent 的约束与项目约定如下。

## 环境与命令（务必先读）

- **环境只用 uv 管理**：不要用 `pip install`、不要手动 `python -m venv`、不要改 `requirements.txt`（不存在）。所有命令以 `uv run ...` 执行。
- 依赖声明在 `pyproject.toml`；改动依赖用 `uv add <pkg>` / `uv add --dev <pkg>`，`uv.lock` 必须一并提交。
- 常用命令：

  ```bash
  uv sync                     # 安装运行 + dev 依赖
  uv sync --extra build       # 额外装 Nuitka，用于打二进制
  uv run pytest               # 单元测试
  uv run ruff check src tests
  uv run ruff format src tests
  uv run mypy src             # strict 模式，必须 0 错误
  make build                  # Nuitka 单文件二进制 → dist/
  ```

## 目录职责

| 路径 | 职责 |
| --- | --- |
| `src/photocull/scoring.py` | 指标测量（`measure`）与打分曲线（`score`） |
| `src/photocull/metadata.py` | EXIF / GPS 提取（纯 Pillow，不依赖 exiftool） |
| `src/photocull/dedupe.py` | dHash 连拍去重 |
| `src/photocull/pipeline.py` | 目录遍历、进程池并发、排序与去重标注 |
| `src/photocull/cli.py` | 命令行入口与 JSON 输出 |
| `src/photocull/models.py` | **对外 JSON 契约**：字段名与层级不要随意改 |
| `tests/` | 纯数学/合成图测试，不依赖真实照片 |
| `docs/` | 评分标定说明与构建说明 |
| `scripts/` | 构建脚本 |

## 关键约定

- **JSON 是公开契约**（`models.py` 的 `schema_version`）。新增字段可以；改名、删字段或改含义必须递增 `schema_version` 并更新 README。
- **不要引入重型 ML 依赖**（torch、tensorflow、onnx、opencv-contrib 等）。当前依赖只有 Pillow、numpy、opencv-python-headless、pillow-heif；二进制体积与启动速度是硬指标。需要新功能先想清楚能否用这几样实现。
- **`measure` 只依赖缩放后的 768px 分析平面**。不要引入原图分辨率相关的数值；阈值必须在 768px 平面下标定。
- **标定纪律**：`scoring.py` 里的 `_curve` 锚点来自真实照片的 p10/p50/p90 分布（见 `docs/SCORING.md`）。改任何指标公式后，必须重新采样标定，并在 `docs/SCORING.md` 更新对应锚点与分布；否则分数会整体偏高或偏低。
- **性能**：扫描瓶颈是磁盘 IO 与 JPEG 解码。默认 4 进程（机械盘约 90 MB/s 读速下足够饱和）；不要随意调大进程数，多进程会抢磁盘反而更慢。分析尺寸保持 768，不要为了"更准"调大。
- **单次解码**：每个文件只能 `Image.open` 一次，`metadata`、`dhash`、`plane` 都从同一个 `Image` 对象取；`im.draft()` 必须在任何像素访问之前调用。
- 测试里的合成图用 `pytest` 生成，不提交真实照片（隐私 + 仓库体积）。
- 提交信息用 Conventional Commits（`feat:`、`fix:`、`docs:`、`chore:`…），与仓库历史保持一致。
- 发布前检查：`uv run pytest && uv run ruff check src tests && uv run mypy src && make build`。
