# R11 路由器实机验收清单

> 适用版本：**luci-app-yt-dlp-manager 0.2.0-r11**
>
> 目标设备：JDCloud RE-SS-01 / ImmortalWRT SNAPSHOT / **aarch64_cortex-a53**
>
> R11 `0.2.0-r11` 已安装在设备上。2026-12-15 已通过重新导出有效 YouTube Cookies 后的 LuCI 视频下载测试，并确认下载速度实时更新。本文记录已通过项目及后续验收步骤；未实际测试的项目仍保持待验收状态。

## 1. 当前基线

- R11 `0.2.0-r11` 源代码验证和 OpenWrt 24.10.5 `aarch64_cortex-a53` SDK/IPK 构建均已通过。
- 源代码验证包含 41 项 Python 单元测试，以及 JSON、Shell、LuCI JavaScript 检查。
- R11 包已由设备管理员安装到 RE-SS-01；yt-dlp `2026.12.12`、QuickJS 可用，FFmpeg/ffprobe 当前未安装。
- 2026-12-15：首次 LuCI YouTube 测试因旧 Cookie 返回 `LOGIN_REQUIRED`；重新导出 Cookie 后，同一视频已通过 LuCI 正常下载，任务速度能够实时更新。
- 本次实机结果确认 YouTube 登录 Cookie 传递与实时速度显示；百分比、ETA、实时日志、取消/续传及其他网站仍需分别验收。
- 之前已有一条 YouTube 360p HLS 命令行完整下载记录：270.58 MiB，50 分 54 秒，yt-dlp 退出码 0；当时未安装 FFmpeg。
- 当前最重要的是验证 LuCI 新建任务后，页面、rpcd/ubus、manager、worker、yt-dlp 和外置存储之间的真实工作链路。

## 2. 安全注意事项

1. 先确认下载目录真实挂载在外置存储上。不要为了测试而卸载正在使用的磁盘。
2. 不要删除已有重要视频、Cookie 或 .part / .ytdl 续传文件。
3. 取消测试只使用专门的测试视频；验证删除功能时，只删除本轮创建的小型测试文件。
4. Cookie 是登录凭据。不要读取 Cookie 文件内容，不要把 Cookie 内容、完整日志或账号信息上传到 GitHub。
5. 不要在下载过程中修改下载目录或重启路由器进行破坏性测试。
6. 不要把“ubus 返回正常”当成“视频下载成功”，也不要把命令行下载成功当成“LuCI 页面验收通过”。

## 3. 第一阶段：确认安装版本和运行依赖

通过 SSH 登录路由器，执行：

~~~sh
echo "===== LuCI package ====="
opkg status luci-app-yt-dlp-manager 2>/dev/null | grep -E '^(Package|Version|Architecture|Status):'

echo "===== QuickJS package ====="
opkg status qjs-runtime 2>/dev/null | grep -E '^(Package|Version|Architecture|Status):'

echo "===== downloader and runtime ====="
command -v yt-dlp
yt-dlp --version
command -v qjs
qjs -v 2>&1 | head -n 2
python3 -c 'import requests, urllib3; print("requests", requests.__version__); print("urllib3", urllib3.__version__)'

echo "===== optional media tools ====="
command -v ffmpeg || true
command -v ffprobe || true

echo "===== service ====="
/etc/init.d/yt-dlp-manager status
ps w | grep '[m]anager.py'
~~~

验收标准：

- 更新后 LuCI 包版本应为 0.2.0-r11。
- 应用包架构为 all。
- QuickJS 如已安装，应能找到 /usr/bin/qjs。
- requests 和 urllib3 能正常导入。
- manager 服务进程存在。
- FFmpeg/ffprobe 未安装时，页面显示未安装是正确状态，不应将其误报为 LuCI 故障。

## 4. 第二阶段：用 ubus 验证后台接口

依次执行：

~~~sh
echo "===== status ====="
ubus call ytdlp status '{}'

echo "===== settings ====="
ubus call ytdlp settings '{}'

echo "===== task list ====="
ubus call ytdlp list '{"limit":10}'

echo "===== file list ====="
ubus call ytdlp files '{"limit":20}'
~~~

验收标准：

- status 返回环境、任务统计、存储和资源信息。
- settings 返回当前下载目录、任务并发、分片并发和代理配置。
- list 返回任务记录，初始为空也属于正常情况。
- files 返回已完成文件列表；没有文件时可以返回空数组。
- 如果返回“下载服务暂不可用”、连接 socket 失败或 unknown rpc method，先记录完整错误文本（不要包含 Cookie），不要继续把问题归因于 yt-dlp 网站解析。

## 5. 第三阶段：核对外置存储

先查看 UCI 当前配置：

~~~sh
uci show yt-dlp-manager
~~~

确认 download_dir 与实际挂载目录一致。设备此前使用过 /mnt/sdb1/yt-dlp，但以当前 UCI 实际值为准。

将下面路径替换为上述实际目录：

~~~sh
DOWNLOAD_DIR="$(uci -q get yt-dlp-manager.main.download_dir)"
echo "Download directory: $DOWNLOAD_DIR"
df -h "$DOWNLOAD_DIR"
mount | grep -E ' /mnt| /media'
~~~

验收标准：

- 下载目录已经存在。
- 路径位于 /mnt 或 /media 下。
- 该路径确实位于已挂载的外置存储上，而不是根文件系统 overlay。
- 目录可写并有足够剩余空间。
- LuCI 页面能够显示存储就绪状态和剩余空间。

不要通过卸载当前磁盘来模拟失败状态。

## 6. 第四阶段：LuCI 页面和短视频下载

在 LuCI 中打开“yt-dlp 下载管理”页面。

先做页面静态检查：

- 页面能够正常显示，不出现 RPC 错误。
- yt-dlp、QuickJS、Requests、urllib3 的状态与 SSH 检查一致。
- FFmpeg/ffprobe 未安装时应明确显示未安装。
- 下载存储路径和剩余容量合理。
- 任务列表、文件列表和服务设置区域都能显示。

然后选择一个可公开访问、时长较短的普通视频作为测试对象：

1. URL 使用完整的 https:// 地址。
2. 下载类型选择“视频”。
3. 首次测试选择 360p 或 480p。
4. 暂时不要勾选播放列表、字幕和封面，以减少变量。
5. 点击“加入下载队列”。

验收标准：

- 新任务出现在任务列表中。
- 状态从“排队中”转为“下载中”。
- 任务进度持续变化，而不是只在页面首次加载时显示一次。
- 速度和 ETA 显示合理；初始阶段显示“计算中”或“未知”可以接受。
- 下载进程 CPU/RAM 数据经过采样后出现。
- 任务完成后显示“已完成”，退出状态和实际文件大小应合理。

建议先用小文件完成基础功能验收，再测试长视频。不要一开始就用数百 MiB 的文件做所有测试。

## 7. 第五阶段：实时日志和轮询

在正在运行的任务上点击“日志”。

验收标准：

- 日志窗口能够读取已有日志。
- 下载过程中新日志能够增量追加，不需要关闭再打开。
- 日志滚动到底部时跟随新内容。
- 用户向上查看旧日志时，不应被强制滚回底部。
- 任务结束后显示结束状态并停止持续轮询。
- 关闭日志窗口后，日志轮询应停止。
- 日志中不得出现 Cookie、Authorization 或代理认证值。

R10 页面设计的目标刷新节奏：

| 数据 | 目标刷新周期 |
|---|---:|
| 下载任务列表 | 2 秒 |
| 系统状态及资源 | 15 秒 |
| 下载文件列表 | 30 秒 |
| 打开的任务日志 | 3 秒 |

允许存在少量网络与浏览器调度延迟。

## 8. 第六阶段：关闭浏览器后继续下载

使用一个时长适中的测试视频：

1. 确认任务正在下载。
2. 关闭 LuCI 浏览器标签页，不点击取消。
3. 等待一段时间。
4. 重新打开 LuCI 页面。
5. 检查原任务状态和最终文件。

验收标准：

- 浏览器关闭不会停止后端 manager 或 worker。
- 重新打开页面后能读到同一任务的最新状态。
- 如果任务已经结束，状态应为“已完成”或实际失败状态。
- 不应因为页面重新加载而创建重复任务。

## 9. 第七阶段：取消和续传

仅使用专门的测试视频，不要对重要下载执行本项。

1. 添加一个时长较长的测试视频。
2. 等待任务确实开始，并产生部分下载数据。
3. 点击“取消”。
4. 确认状态变成“已取消”。
5. 检查下载文件列表，不应把 .part、.ytdl 或分片临时文件显示为完成文件。
6. 如需验证续传，再次添加完全相同的 URL，保持下载目录和输出命名逻辑不变。
7. 查看任务日志，确认 yt-dlp 是否识别并使用已有临时数据。

验收标准：

- 取消后任务停止。
- 任务记录保留取消状态。
- 后端不主动删除续传文件。
- 临时文件不会出现在已完成文件列表。
- 重新下载时由 yt-dlp 自己判断是否能够续传；不能仅凭文件存在就认定续传成功。

## 10. 第八阶段：设置持久化

先记录当前设置，不要随意改成未知代理或不存在的下载目录。

~~~sh
uci show yt-dlp-manager
~~~

在 LuCI 设置区保存一组确认安全的设置：

- 下载目录：保持当前已挂载的真实目录。
- 最大并发任务数：先设为 1。
- 最大分片并发数：先设为 3。
- 代理：保持当前有效代理，或保持空值。

保存后：

1. 页面显示保存成功。
2. 页面从后台重新读取保存值。
3. 手动刷新页面。
4. 再执行 uci show yt-dlp-manager。

验收标准：LuCI 页面、ubus settings 和 UCI 三处的值一致。

不要在本轮基础验收中同时提高任务并发和分片并发。先完成默认值下的稳定性测试。

## 11. 第九阶段：文件管理

验收标准：

- 文件列表显示已完成文件名、大小和修改时间。
- 隐藏 .part、.ytdl、.part-Frag* 等临时文件。
- 正在下载或排队任务关联的文件不可被删除。
- 删除前有确认提示。
- 删除操作只能作用于配置的下载目录中的普通文件。
- 不允许通过 ../、符号链接或其他路径形式越界删除。

只使用本轮创建的小型测试文件验证删除。不要用已有重要文件测试删除功能。

## 12. 第十阶段：Cookie 和权限检查

只检查文件元信息，不读取文件内容：

~~~sh
for f in /etc/yt-dlp-manager/cookies.txt /etc/yt-dlp-manager/youtube-cookies.txt; do
    [ -e "$f" ] || continue
    stat -c '%a %U:%G %n' "$f"
done
~~~

验收标准：

- 未配置 Cookie 时，页面应显示“未配置（可选）”。
- 配置后，页面只显示文件安全状态，不显示 Cookie 内容。
- Cookie 文件应为 root 所有，权限严格为 600。
- `configured: true` 和 `safe: true` 只代表文件存在且权限/格式检查通过，不代表 YouTube 登录会话有效。
- YouTube 出现“Sign in to confirm you're not a bot”时，应从能正常播放目标视频的已登录浏览器重新导出 Netscape Cookie；不要上传或分享 Cookie 文件。
- R11 有 Cookie 时让 yt-dlp 自动选择支持登录的 YouTube 客户端；无 Cookie 时才保留 `web_safari` 兼容配置。
- 日志中不能出现 Cookie 或 Authorization 值。
- 不要上传 Cookie 文件或包含 Cookie 内容的日志。

可在路由器上先独立验证 Cookie 是否被 YouTube 接受（仅解析信息，不下载媒体）：

~~~sh
yt-dlp --cookies /etc/yt-dlp-manager/cookies.txt --simulate --skip-download "https://www.youtube.com/watch?v=替换为视频ID"
~~~

如果此命令仍返回“Sign in to confirm you're not a bot”，先重新导出浏览器 Cookie；如果命令成功而 LuCI 任务失败，再检查插件版本和页面任务日志。

rpcd ACL 的非 root 用户测试应使用单独测试账号完成；不要为了测试修改现有管理员账号权限。

## 13. 第十一阶段：跨网站兼容

YouTube 已于 2026-12-15 通过 R11 LuCI 实机下载测试（重新导出有效 Cookie 后成功），下载速度实时更新也已确认。非 YouTube 网站仍需要经过 LuCI 页面验证。

**共用 Cookie 文件说明：** 当前 worker 对所有网站任务都传递同一个 `/etc/yt-dlp-manager/cookies.txt`。Netscape 格式文件可以包含多个域名的 Cookie，因此可以共用一个文件，但必须包含对应网站自己的有效 Cookie；仅导出 YouTube Cookie 不会自动登录其他网站。合并多个导出文件时只保留一个 Netscape 文件头，再合并 Cookie 记录。Cookie 是登录凭据，不要提交到仓库或发送给他人。

建议顺序：

1. YouTube 普通短视频。
2. 一个非 YouTube、yt-dlp 有对应 extractor 的普通公开视频。
3. 有字幕的视频。
4. 有封面的视频。
5. 一个播放列表（限制为小范围或短列表）。

不要把登录、地理限制、验证码、DRM 或网站临时 TLS 故障直接归咎于 LuCI。需要结合任务日志区分网站 extractor、网络代理、JavaScript challenge、存储和插件本身的问题。

## 14. FFmpeg 尚未完成时的预期行为

在 FFmpeg 和 ffprobe 尚未安装的状态下：

- 同时包含音视频的单一格式可以正常下载。
- 只提供分离视频流和音频流的网站，可能无法获得最佳画质或给出需要 FFmpeg 的明确错误。
- 音频提取任务应明确提示需要 FFmpeg 和 ffprobe。
- YouTube VOD 的原生 HLS 路径有既往实机命令行测试记录，但不代表所有直播或复杂 HLS 都能工作。
- 不得把上述限制判定为 R10 页面损坏。

FFmpeg 安装成功后，再单独做分离音视频合并、MP3/M4A/Opus 提取、ffprobe 检测和成品播放验证。

## 15. 结果记录模板

| 项目 | 结果 |
|---|---|
| 路由器固件版本 | 待填写 |
| LuCI 包版本 | 待填写 |
| yt-dlp 版本 | 待填写 |
| QuickJS 版本 | 待填写 |
| Requests / urllib3 版本 | 待填写 |
| FFmpeg / ffprobe 状态 | 待填写 |
| 下载目录及挂载情况 | 待填写 |
| 测试网站和视频时长 | 待填写 |
| 任务是否完成 | 待填写 |
| 进度、速度、ETA 是否刷新 | 待填写 |
| 实时日志是否刷新 | 待填写 |
| CPU / RAM 是否显示 | 待填写 |
| 关闭页面后是否继续 | 待填写 |
| 取消和续传结果 | 待填写 |
| 设置保存结果 | 待填写 |
| 文件列表及删除结果 | 待填写 |
| YouTube LuCI 下载 | **通过（2026-12-15，重新导出有效 Cookie 后）** |
| 下载速度实时更新 | **通过（2026-12-15）** |
| 非 YouTube 网站结果 | 待填写 |
| 问题及对应日志 | 待填写 |

只有关键功能有实际设备证据时，才将对应条目标记为“通过”。源码单元测试通过不替代这份实机验收。
