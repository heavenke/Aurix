![极光聚合 Aurix](docs/brand/banner.png)

# 极光聚合 · Aurix

<p align="center">
  <a href="https://www.aurix-tv.com/"><strong>🌌 极光聚合官网正式上线 · www.aurix-tv.com</strong></a><br>
  界面预览 · 使用指南 · 应用下载
</p>

极光聚合是一款支持直播和点播的多媒体聚合播放器，提供 Android 与 iOS 版本。

# 设备要求

## Android

Android 版基于原生 Android TV 开发，采用 Material Design 3 视觉风格，适用于 Android TV、机顶盒、手机、平板和车机，支持遥控器、PC 键盘与触屏操作。

Android 5.0+，ARM64/ARM32 架构。

[下载最新 Android 安装包](https://github.com/heavenke/Aurix/releases/latest/download/Aurix-v1.2.5.261228-release-signed.apk) · [更新日志](CHANGELOG.md)

## iOS（iPhone）

iOS 版提供直播、频道节目单、媒体库浏览和点播。**当前仅支持 iPhone，暂未上架 App Store，安装需自行签名。**

iOS 17+

[下载 iPhone 安装包](https://github.com/heavenke/Aurix/releases/tag/ios-v1.0.5.261228) · [查看 iPhone 实机截图](#iphone-实机截图)

## 配置与使用教程

[📖 图文配置与使用教程（GitHub Wiki）](https://github.com/heavenke/Aurix/wiki) · [官网使用指南](https://www.aurix-tv.com/guide/getting-started)

从安装和首次向导开始，了解直播、节目单、台标、点播来源、分类排序、播放操作与日志导出。

## 功能

- **媒体聚合**　接入影视服务器、挂载网盘、聚合存储(OpenList)，支持多站点、二级媒体库、搜索、筛选及自定义首页分类，支持后台刮削、自带 NFO 和封面海报补全。
- **直播观看**　M3U/TXT 混合聚合，收藏、数字选台、多线路切换，EPG节目单支持 XMLTV、DIYP、超级直播格式与台标接口。
- **快速换台**　专项适配 rtp2httpd HTTP TS/FCC，保留完整地址参数，协调输入连接和画面交接。效果依服务端 FCC 能力、网络与终端解码性能而定。[rtp2httpd](https://github.com/stackia/rtp2httpd)
- **统一播放**　统一播放直播、回放与点播，提供自动／硬解／软解、双渲染、续播、音轨、字幕、倍速与原始比例，支持回放与时移(要求直播源支持回看)。
- **杜比视界**　支持杜比视界的设备可播放杜比视界片源(*仅支持单层杜比视界)。
- **杜比全景声**　自动识别并优先选择 Atmos 音轨。
- **色彩映射**　支持点播 HDR10／HLG 与杜比视界转 SDR，流畅度受设备性能影响。
- **便捷操作**　扫码或本机 WebUI 配置，手机竖屏浏览、横屏播放，支持触控手势设置、清晰焦点与操作引导，支持点播长按临时 2× 快进(可在点播设置中调整倍率)。
- **持续更新**　支持在线更新，长期维护。

## 已支持媒体来源列表

- **影视服务器:**　飞牛影视、Emby、Jellyfin
- **网盘挂载:**　夸克网盘、百度网盘、115网盘、天翼云盘、迅雷网盘、光鸭云盘
- **兼容点播源:**　TVBox(Json/Python)·iOS仅有限支持(某些特性仅Android支持)
- **其它类型:**　OpenList、WebDav、SMB共享

## 界面

### Android 实机截图

#### 电视

| 大画面·双栏 | 频道墙·网格 |
| --- | --- |
| <img src="images/preview/tv-cinema.png" alt="电视 · 大画面·双栏" width="480"> | <img src="images/preview/tv-wall.png" alt="电视 · 频道墙·网格" width="480"> |

| 观影台·频道带 | 直播频道面板 |
| --- | --- |
| <img src="images/preview/tv-luna.png" alt="电视 · 观影台·频道带" width="480"> | <img src="images/preview/tv-channels.png" alt="电视 · 直播频道面板" width="480"> |

| 全屏直播 | 影片详情 |
| --- | --- |
| <img src="images/preview/tv-fullscreen.png" alt="电视 · 全屏直播" width="480"> | <img src="images/preview/tv-detail.png" alt="电视 · 影片详情" width="480"> |

#### 平板

| 直播首页 | 影片详情 |
| --- | --- |
| <img src="images/preview/tablet-live.png" alt="平板 · 直播首页" width="480"> | <img src="images/preview/tablet-detail.png" alt="平板 · 影片详情" width="480"> |

#### 手机

| 直播首页 | 影片详情 | 添加媒体源 |
| --- | --- | --- |
| <img src="images/preview/phone-live.jpg" alt="Android 手机 · 直播首页" width="280"> | <img src="images/preview/phone-detail.jpg" alt="Android 手机 · 影片详情" width="280"> | <img src="images/preview/phone-add.jpg" alt="Android 手机 · 添加媒体源" width="280"> |

### iPhone 实机截图

| 直播首页 | 影片详情 | 添加媒体库 |
| --- | --- | --- |
| <img src="images/preview/iphone-live.png" alt="iPhone · 直播首页" width="280"> | <img src="images/preview/iphone-detail.png" alt="iPhone · 影片详情" width="280"> | <img src="images/preview/iphone-add.png" alt="iPhone · 添加媒体库" width="280"> |

| 全屏直播 | 直播频道面板 |
| --- | --- |
| <img src="images/preview/iphone-controls.png" alt="iPhone · 全屏直播" width="480"> | <img src="images/preview/iphone-channels.png" alt="iPhone · 直播频道面板" width="480"> |

## 致谢

- 播放器内核使用了[MPV](https://github.com/mpv-player/mpv) 开源内核。
- 部份网盘接口使用了[OpenList](https://github.com/OpenListTeam/OpenList) 驱动。
- TVBox 爬虫采用了[takagen99](https://github.com/takagen99/Box) 大佬维护的TVBox仓库中部份代码。
- 海报墙和播控面板借鉴了[飞牛播放器/飞牛TV](https://fnnas.com)。

# 关于
| --- | --- |
极光聚合主体架构是自行设计, 部份实现由AI辅助开发。

极光聚合只提供解码播放功能, 媒体内容由用户自行配置的来源提供。

本应用主体版权归「极光聚合」所有并保留全部权利，未经授权不得进行逆向破解及收费分发。

第三方组件适用各自许可证，相关修改、调试与库替换权利见下方许可说明。

反馈时请附设备、Android 或 iOS 系统版本、解码／渲染方式及复现步骤，最好能提供调试日志。

------------------------------

# 支持开发者

* 如果您觉得极光好用, 愿意请我喝一杯咖啡的话,可以打赏, 🙏万分感谢!

![赞赏码](images/appreciation.png)


[第三方组件说明](THIRD_PARTY_NOTICES.md) · [第三方源码与替换材料](third-party/) · [库替换说明](Library-replacement.md)

Copyright © 2026 Aurix All Rights Reserved.
