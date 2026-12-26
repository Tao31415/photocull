# Changelog

## [0.1.0] - 2026-12-26

### Added

- 照片质量评分 CLI `photocull`：技术类（锐度、曝光、动态范围、噪点、水平）与美学类（构图、色彩、平衡、倒影）分项打分。
- 完整 EXIF 元数据提取：拍摄时间、相机/镜头、光圈/快门/ISO/焦距、GPS 经纬度与海拔、目录、文件名、大小、修改时间。
- JSON 报告输出（`schema_version: 1`），带原始测量指标与标定参数。
- 连拍去重：dHash 汉明距离阈值可调，重复帧在报告中标记 `duplicate_of`。
- 支持 JPEG / PNG / WebP / TIFF / BMP，以及通过 pillow-heif 支持 HEIC。
- 目录扫描支持多进程并发（默认 4 进程），分析平面固定长边 768px。
- Nuitka 单文件二进制构建脚本与 GitHub Actions CI / Release 工作流。
