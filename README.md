# photocull

> 快速、可解释的照片筛选 CLI：给每张照片打技术分与美学分，并输出带完整元信息的 JSON。

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)

旅行回来一千多张照片，想挑出能看的几十张。photocull 用 Pillow + numpy + OpenCV 在本地跑完，
每一项分数都能追溯到具体测量值；不需要 GPU、不下载模型权重。

- **快**：分析平面固定为 768px，JPEG 用 libjpeg DCT 缩放解码（`Image.draft`），多进程并发
- **小**：Nuitka 单文件二进制内置全部依赖，无运行时环境要求
- **可解释**：总分之外输出 9 个分项分 + 原始测量指标，JSON 里能查每个数字怎么来的
- **带元信息**：拍摄时间、相机、镜头、光圈、快门、ISO、焦距、GPS 坐标、目录、文件名
- **连拍去重**：dHash 感知哈希，重复帧自动标记 `duplicate_of`

## 安装

### 从源码

```bash
git clone https://github.com/Tao31415/photocull.git
cd photocull
uv sync
uv run photocull --help
```

### 预编译二进制

从 [Releases](https://github.com/Tao31415/photocull/releases) 下载对应平台的单文件：

```bash
chmod +x photocull-macos-arm64
./photocull-macos-arm64 ~/Pictures/旅行
```

## 使用

```bash
# 扫描目录，完整 JSON 报告写到文件
photocull ~/Pictures/川西 --json report.json

# 选总分最高的 20 张复制到精选目录（自动跳过连拍重复帧）
photocull ~/Pictures/川西 --top 20 --copy-to ~/Pictures/精选

# 复制所有 4 分以上的照片
photocull ~/Pictures/川西 --min-score 4 --copy-to ~/Pictures/精选

# JSON 打到 stdout，便于管道处理
photocull ~/Pictures/川西 --stdout-json | jq '.photos[0:5] | .[] | {filename, score: .scores.total}'
```

### 参数

| 参数 | 说明 |
| --- | --- |
| `--json PATH` | 写入完整 JSON 报告（未指定时输出到 stdout） |
| `--stdout-json` | 同时把 JSON 打到 stdout |
| `--top N` | 选总分最高的 N 张唯一照片用于 `--copy-to` |
| `--min-score X` | `--copy-to` 的分数阈值（默认 4.0） |
| `--copy-to DIR` | 把选中的照片复制到目录 |
| `--workers N` | 进程数（默认 4，机械盘已饱和） |
| `--dedupe-threshold N` | 连拍判定的 dHash 汉明距离（默认 10；越小越严格） |
| `--no-dedupe` | 关闭连拍去重 |
| `--no-recursive` | 不进入子目录 |
| `--quiet` | 不打印 stderr 汇总表 |

### JSON 结构

```json
{
  "schema_version": 1,
  "tool": { "name": "photocull", "version": "0.1.0" },
  "root": "/Users/me/Pictures/川西",
  "generated_at": "2026-12-26T19:00:00",
  "counts": { "total": 751, "scored": 751, "failed": 0, "duplicates": 309, "unique": 442, "above_min": 51 },
  "config": { "min_score": 4.0, "workers": 4, "dedupe": true, "dedupe_threshold": 10 },
  "photos": [
    {
      "path": "/Users/me/Pictures/川西/DCIM/DJI_001/DJI_20261029090048_0036_D.JPG",
      "filename": "DJI_20261029090048_0036_D.JPG",
      "dir": "/Users/me/Pictures/川西/DCIM/DJI_001",
      "size_bytes": 21544960,
      "mtime": "2026-10-29T09:00:52",
      "meta": {
        "captured_at": "2026-10-29T09:00:48",
        "camera": { "make": "DJI", "model": "PP-041", "lens": "20mm f/2", "software": "10.02.01.14" },
        "exposure": { "f_number": 2.0, "exposure_time": "1/400s", "iso": 100,
                      "focal_length_mm": 7.08, "focal_length_35mm": 20,
                      "exposure_bias": 0.0, "flash": false },
        "gps": { "lat": null, "lon": null, "altitude_m": 0.0 },
        "width": 7680, "height": 4320, "orientation": 1, "color_space": null
      },
      "scores": {
        "total": 4.31,
        "technical": { "sharpness": 4.62, "exposure": 4.10, "dynamic_range": 3.2,
                       "noise": 2.4, "level": 4.8 },
        "aesthetic": { "composition": 4.30, "color": 4.55, "balance": 4.20, "reflection": 0.8 }
      },
      "metrics": { "laplacian_var": 784.9, "tenengrad": 15000.0, "mean_luma": 95.7,
                   "tilt_degrees": 0.2, "noise_sigma": 0.9, "mirror_score": 0.05,
                   "thirds_energy": 0.59, "detail": 0.17, "saturation": 0.40,
                   "p01": 20, "p99": 226, "clipped_black": 0.0, "clipped_white": 0.0009 },
      "flags": [],
      "notes": ["reflection", "thirds"],
      "phash": 12345678901234567890,
      "duplicate_of": null,
      "error": null
    }
  ]
}
```

`gps` 的经纬度为 `null` 表示相机没有定位成功（例如 DJI 写入的 `GPSStatus=V`），
不是解析失败。`duplicate_of` 不为 `null` 时指向保留的那一张的文件名。
`flags` 是扣分项（`soft` / `exposure` / `noisy` / `tilted`），`notes` 是加分标签
（`reflection` / `thirds` / `top-pick`）。

## 评分维度

技术类占 60%，美学类占 40%，倒影另有最高 0.25 的加分。标定细节见 [docs/SCORING.md](docs/SCORING.md)。

| 维度 | 测量方式 | 说明 |
| --- | --- | --- |
| sharpness | OpenCV Laplacian 方差 + Tenengrad | 对焦是否实 |
| exposure | 亮度均值 / 标准差 / 裁切比例 | 是否欠曝过曝 |
| dynamic_range | 1%–99% 分位跨度 | 明暗层次 |
| noise | 最平坦 10% 块的标准差 | 传感器噪点（不被细纹理误导） |
| level | Hough 近水平长线的中位角 | 地平线是否歪 |
| composition | 三分线梯度能量 + Canny 边缘密度 | 构图 |
| color | 平均 HSV 饱和度 | 是否过淡过艳 |
| balance | 亮度均值偏离 122 的程度 | 整体平衡 |
| reflection | 上下镜像相似度 | 倒影/水岸 |

## 构建二进制

需要 Python 3.11+、[uv](https://docs.astral.sh/uv/) 与 C 编译器（macOS 用 clang）。

```bash
uv sync --extra build
./scripts/build.sh          # macOS / Linux
pwsh scripts/build.ps1      # Windows
```

说明见 [docs/BUILD.md](docs/BUILD.md)。

## 开发

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format src tests
uv run mypy src
```

## 项目结构

```text
src/photocull/
├── cli.py        # 命令行入口
├── pipeline.py   # 目录遍历、并发、排序、去重标注
├── scoring.py    # 指标测量（OpenCV）与打分曲线
├── metadata.py   # EXIF / GPS 提取（纯 Pillow）
├── dedupe.py     # dHash 连拍去重
└── models.py     # JSON 数据模型（对外契约）
```

## 路线图

- [x] v0.1 技术 + 美学打分，EXIF/GPS 元信息，JSON 输出，连拍去重
- [ ] v0.2 场景自适应权重（风光 / 人像 / 夜景）
- [ ] v0.3 可选语义分（需要额外模型，单独构建，不进入主二进制）

## 许可证

[MIT](LICENSE)
