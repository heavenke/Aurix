# iPhone 版第三方组件与源码

适用于 iPhone Release。以下链接指向发行包使用的第三方版本及其构建资料。

- [MPVKit 1.1.1 发布页](https://github.com/mpvkit/MPVKit/releases/tag/1.1.1) · [固定源码与构建配方](https://github.com/mpvkit/MPVKit/tree/a92e5605ec66108cb9d11ec8e5d9165feba0b255) · [许可证](https://github.com/mpvkit/MPVKit/blob/a92e5605ec66108cb9d11ec8e5d9165feba0b255/LICENSE)。播放器及媒体库以 iOS arm64 框架随包提供。发行构建在上游媒体库的 VideoToolbox 和视频解码入口使用适配层。
- [AMSMB2 对应源码](https://github.com/amosavian/AMSMB2/tree/1726aaaf7adf63d7d1d2a0c5d1b0e635028215c0) · [许可证](https://github.com/amosavian/AMSMB2/blob/1726aaaf7adf63d7d1d2a0c5d1b0e635028215c0/LICENSE)。随 iPhone 版分发 arm64 动态框架。
- [Pyodide 0.27.7](https://github.com/pyodide/pyodide/releases/tag/0.27.7) · [CPython 3.12.7](https://github.com/python/cpython/tree/v3.12.7)。Python 运行环境和组件版本记录在 IPA 的 `SpiderWeb/pyodide-lock.json`，各组件按对应许可提供。
- [OpenCC 对应资料](../opencc/) · [第三方组件许可总览](../../THIRD_PARTY_NOTICES.md)。

本目录保存 [MPVKit 源码归档](MPVKit-a92e560-source.zip)、[AMSMB2 源码归档](AMSMB2-1726aaaf-source.zip)、[框架构建脚本](prepare_mpv.py)及[文件校验清单](SHA256SUMS)。

iPhone 安装包在 GitHub Release 提供，安装前需要自行签名。
