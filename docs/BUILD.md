# 构建二进制

二进制用 [Nuitka](https://nuitka.net/) 编译成单文件，目标：**小体积、快速启动、无运行时依赖**。

## 一键构建

```bash
uv sync --extra build
./scripts/build.sh        # macOS / Linux
./scripts/build.ps1       # Windows
```

产物：`dist/photocull`（Windows 为 `dist/photocull.exe`）。

## 体积与启动速度的关键选项

| 选项 | 作用 |
| --- | --- |
| `--onefile` | 打包成单个文件，便于分发 |
| `--onefile-tempdir-spec={CACHE_DIR}/photocull/{VERSION}` | 解压到固定缓存目录，**第二次启动不再解压**，启动时间明显缩短 |
| `--standalone` | 内置 Python 运行时与依赖，不依赖用户环境 |
| `--python-flag=no_site,no_asserts,no_docstrings` | 去掉 `site` 初始化、断言和 docstring，减小体积并加快启动 |
| `--lto=yes` | 链接时优化，体积与速度都更好（需要 clang） |
| `--nofollow-import-to=...` | 排除 `unittest`、`pydoc`、`doctest` 等无用标准库模块 |
| `--jobs` | 并行编译，缩短构建时间 |

## 依赖体积构成

| 依赖 | 说明 |
| --- | --- |
| Python 运行时 | Nuitka 内置，约 5–8 MB |
| numpy | 约 8–12 MB，指标计算的核心 |
| opencv-python-headless | 只用到 `cv2.Laplacian`、`Sobel`、`Canny`、`HoughLinesP`、`resize`，Nuitka 会裁剪部分但仍有开销 |
| Pillow + pillow-heif | 解码与 EXIF，体积较小 |

如果后续想进一步压体积，可以把 opencv 换成 numpy 手写实现（体积可降到约一半），
代价是 Hough 检测要自己写，维护成本高——目前不改。

## 运行时性能说明

- 分析平面固定缩放长边 768px，JPEG 用 `Image.draft()` 让 libjpeg 直接按 DCT 比例解码，
  33 MP 的图解码耗时约 0.1–0.2 秒。
- 性能瓶颈是**磁盘读取**（机械盘约 90 MB/s），不是 CPU；默认 4 进程即可打满读速。
- 如有 SSD 可用 `--workers 6` 或 `8` 加速。
