# TempoHub 网易云歌词 v1.1.1

当前 Halo PixelBar 固件的歌词页协议修复版。

## 修复内容

- 使用官方 Hz 客户端的 5 字节歌词场景指令 `[组, 3, 0, 开启, 显示模式]`，替换旧版 9 字节屏幕指令。
- 修复设备确认收到歌词文本、但屏幕仍停留在时钟、壁纸或其他页面的问题。
- 兼容没有返回 `CM_EF` 设置确认的固件：发送场景指令后主动查询，再校验歌词页和文本传输状态。
- 保留网易云逐行歌词、播放进度、歌词偏移、设备连接恢复和文本来源 14。
- 安装后使用独立 `_internal` 运行库；卸载官方 TempoHub 后补丁仍可运行。
- 关闭启动后的自动更新检查。

## 验证范围

- v1.1.1 启动后在 Halo PixelBar 实际设备上显示逐行歌词，用户已验收通过。
- Python 回归：补丁归档 4 项、启动 9 项、独立安装 3 项、设备显示 6 项。
- 安装器构建成功，并核对关键资源与 payload 已进入安装包。

## 运行要求

- Windows。
- 首次生成补丁副本时，需要已安装官方 EDIFIER TempoHub 1.3.4；生成完成后可在独立目录运行。
- 设备：花再 Halo PixelBar（USB `VID_2D99&PID_A160`）。
- 网易云音乐运行时可开启 `--remote-debugging-port=9222` 以读取精确播放进度。

## 安装与更新

运行 `TempoHub-NetEase-Installer-v1.1.1.exe`。安装器默认写入
`%LOCALAPPDATA%\TempoHubNetEase-v1.1.1`，不会覆盖已有版本目录。

更新前退出补丁相关窗口并保留旧版本目录。本版提供两个带版本号的桌面快捷方式：

- **EDIFIER TempoHub - 歌词显示设置 v1.1.1**
- **EDIFIER TempoHub - 网易云歌词 v1.1.1**

## 下载文件

| 文件 | 用途 |
| --- | --- |
| `TempoHub-NetEase-Installer-v1.1.1.exe` | Windows 安装器，生成独立补丁副本 |
| `TempoHub-NetEase-v1.1.1-source-docs.zip` | 源码、中文文档与构建说明 |
| `SHA256SUMS-v1.1.1.txt` | 上述文件的 SHA-256 校验值 |

本项目与 EDIFIER、花再和网易云音乐无关联；仓库不分发官方程序或官方运行库。
