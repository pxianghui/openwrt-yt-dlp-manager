#!/usr/bin/python3
import json
import os
import shutil
import subprocess
import sys
import time
import stat
import re
import urllib.parse
import signal

from common import connect_db, get_config, has_storage_mount, state_dir, task_log_path, update_task, validate_download_dir, validate_proxy

PROGRESS_PREFIX = "__YTDLPM_PROGRESS__"
LOG_LIMIT = 1024 * 1024


def read_task(task_id):
    with connect_db() as db:
        row = db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise RuntimeError("任务记录不存在")
    return dict(row)


def append_log(path, line):
    try:
        if os.path.exists(path) and os.path.getsize(path) > LOG_LIMIT:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("[日志已截断，保留后续输出]\n")
        with open(path, "a", encoding="utf-8", errors="replace") as handle:
            handle.write(sanitize_log_line(line.rstrip("\n")) + "\n")
    except OSError:
        pass


def cookie_file():
    """Return a validated private Netscape cookie jar, preferring the generic path."""
    path = os.path.join(state_dir(), "cookies.txt")
    if not os.path.lexists(path):
        path = os.path.join(state_dir(), "youtube-cookies.txt")
    if not os.path.lexists(path):
        return None
    if os.path.islink(path):
        raise RuntimeError("网站 Cookie 文件不能是符号链接")
    try:
        info = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("网站 Cookie 路径必须是普通文件")
        if os.geteuid() == 0 and info.st_uid != 0:
            raise RuntimeError("网站 Cookie 文件必须由 root 用户拥有")
        if stat.S_IMODE(info.st_mode) & 0o077:
            raise RuntimeError("网站 Cookie 文件权限不安全，请执行 chmod 600")
        if info.st_size <= 0 or info.st_size > 4 * 1024 * 1024:
            raise RuntimeError("网站 Cookie 文件为空或超过 4 MB")
        with open(path, "rb") as handle:
            header = handle.readline(256).strip()
        if header not in (b"# Netscape HTTP Cookie File", b"# HTTP Cookie File"):
            raise RuntimeError("网站 Cookie 文件必须使用 Netscape 格式")
    except OSError as exc:
        raise RuntimeError("无法读取网站 Cookie 文件：" + str(exc))
    return path


def format_selector(quality, ffmpeg_available=True):
    # Without FFmpeg, request a single muxed format instead of separate
    # video/audio streams that yt-dlp cannot merge on the router.
    if not ffmpeg_available:
        if quality == "best":
            return "best"
        return "best[height<={0}]".format(quality)
    if quality == "best":
        return "bestvideo*+bestaudio/best"
    # Keep both the split-stream and progressive fallbacks under the user's
    # selected height cap. An unrestricted /best fallback could exceed it.
    return "bv*[height<={0}]+ba/b[height<={0}]".format(quality)


def build_command(task, config, download_dir):
    binary = shutil.which("yt-dlp")
    if not binary:
        raise RuntimeError("找不到 yt-dlp，请先安装官方 yt-dlp 软件包")
    command = [
        binary,
        "--newline", "--progress",
        "--progress-template", "download:" + PROGRESS_PREFIX + "%(progress)j",
        "--print", "after_move:filepath",
        "--socket-timeout", "45",
        "--retries", "10",
        "--extractor-retries", "10",
        "--fragment-retries", "10",
        "--retry-sleep", "http:exp=1:20",
        "--retry-sleep", "extractor:exp=1:20",
        "--retry-sleep", "fragment:exp=1:20",
        "--concurrent-fragments", str(max(1, min(int(config.get("fragment_concurrency", 3)), 4))),
        "--output",
        os.path.join(download_dir, "%(title).200B [%(id)s].%(ext)s")
    ]
    if not task["playlist"]:
        command.append("--no-playlist")

    # Let yt-dlp choose its authentication-aware YouTube clients when a
    # signed-in cookie jar is available. Without cookies, keep the tested
    # Safari HLS profile as a no-FFmpeg compatibility fallback.
    cookies = cookie_file()
    youtube_url = is_youtube_url(task["url"])
    if youtube_url and not cookies:
        command.extend(["--extractor-args", "youtube:player_client=web_safari"])

    # QuickJS is optional and additive to yt-dlp's normal JS runtime discovery.
    if shutil.which("qjs"):
        command.extend(["--js-runtimes", "quickjs"])

    ffmpeg_available = bool(shutil.which("ffmpeg"))
    if task["mode"] == "audio":
        if not ffmpeg_available or not shutil.which("ffprobe"):
            raise RuntimeError("音频提取需要安装 FFmpeg 和 ffprobe；当前固件未检测到完整组件")
        command.extend(["--extract-audio", "--audio-format", task["audio_format"], "--audio-quality", "0"])
    else:
        command.extend(["--format", format_selector(task["quality"], ffmpeg_available)])

    # The tested router needs native HLS for YouTube VOD without FFmpeg.
    # Do not force it on unrelated sites or generic live-HLS streams.
    if is_youtube_url(task["url"]) and not ffmpeg_available:
        command.extend(["--downloader", "m3u8:native"])

    if task["subtitles"]:
        command.extend(["--write-subs", "--write-auto-subs", "--sub-langs", "all,-live_chat"])
    if task["thumbnail"]:
        command.append("--write-thumbnail")

    proxy = validate_proxy(config.get("proxy", ""))
    if proxy:
        command.extend(["--proxy", proxy])
    if cookies:
        command.extend(["--cookies", cookies])
    command.extend(["--", task["url"]])
    return command


def is_youtube_url(value):
    try:
        host = (urllib.parse.urlsplit(value).hostname or "").lower()
    except ValueError:
        return False
    return host == "youtube.com" or host.endswith(".youtube.com") or host in ("youtu.be", "www.youtu.be")


def missing_ffmpeg_error(message):
    lowered = (message or "").lower()
    return "ffmpeg" in lowered and any(
        phrase in lowered for phrase in ("not found", "not installed", "could not find", "cannot find")
    )


def native_hls_fallback_command(command):
    """Add an HLS-native fallback without moving yt-dlp options after '--'."""
    try:
        separator = command.index("--")
    except ValueError:
        raise ValueError("yt-dlp 命令缺少参数结束符")
    return command[:separator] + ["--downloader", "m3u8:native"] + command[separator:]


def execute_command(command, task_id, path):
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8",
        errors="replace", bufsize=1
    )
    last_line = ""
    for line in process.stdout:
        line = line.rstrip("\r\n")
        if line.startswith(PROGRESS_PREFIX):
            try:
                update_progress(task_id, json.loads(line[len(PROGRESS_PREFIX):]))
            except (ValueError, TypeError, json.JSONDecodeError):
                pass
            continue
        if line:
            # yt-dlp's progress hook may report a temporary pre-merge name.
            # --print after_move:filepath gives the final path after post-processing.
            try:
                root = validate_download_dir(get_config().get("download_dir"))
                candidate = os.path.abspath(line)
                if (candidate.startswith(root.rstrip("/") + "/") and
                        os.path.commonpath([root, candidate]) == root and
                        os.path.isfile(candidate) and not os.path.islink(candidate) and
                        os.path.realpath(candidate) == candidate):
                    update_task(task_id, filename=candidate[:512])
                    continue
            except (OSError, TypeError, ValueError):
                pass
            last_line = line
            append_log(path, sanitize_log_line(line))
    if process.stdout is not None:
        process.stdout.close()
    return process.wait(), last_line


def sanitize_log_line(line):
    # Defense-in-depth: never persist authentication headers or cookie values.
    return re.sub(
        r"(?i)(set-cookie|cookie|authorization|proxy-authorization)(\s*[:=]\s*)[^\r\n]*",
        r"\1\2[REDACTED]",
        line
    )


def friendly_error(message, ffmpeg_available, mode):
    text = message or ""
    lowered = text.lower()
    if not ffmpeg_available and mode == "video" and (
            "requested format is not available" in lowered or
            "no video formats found" in lowered or
            "format is not available" in lowered):
        return ("该网站当前没有可直接下载的合并音视频格式。此路由器未安装 FFmpeg，"
                "无法合并分离的视频流和音频流；请安装与固件架构匹配的 FFmpeg，"
                "或降低画质后重试。")
    if "unsupported url" in lowered:
        return "yt-dlp 当前无法识别此网站链接（Unsupported URL）；该站点可能尚未受支持，或链接格式不正确。"
    if "drm" in lowered and ("protected" in lowered or "cannot" in lowered):
        return "检测到 DRM 保护媒体，插件不会尝试绕过 DRM。"
    if "login" in lowered or "cookies" in lowered or "authentication" in lowered:
        return "该网站可能需要登录或 Cookie。请检查该站点的 Netscape Cookie 文件及账号权限。"
    if "ffmpeg" in lowered and ("not found" in lowered or "not installed" in lowered):
        return "此格式需要 FFmpeg（用于合并音视频或处理媒体），但当前路由器未检测到 FFmpeg。"
    return text[:500] if text else "yt-dlp 下载失败，请查看任务日志。"


def update_progress(task_id, data):
    downloaded = int(data.get("downloaded_bytes") or 0)
    total = int(data.get("total_bytes") or data.get("total_bytes_estimate") or 0)
    progress = (downloaded * 100.0 / total) if total > 0 else 0.0
    update_task(
        task_id,
        progress=max(0.0, min(progress, 100.0)),
        downloaded_bytes=downloaded,
        total_bytes=total,
        speed=str(data.get("speed") or ""),
        eta=str(data.get("eta") or ""),
        filename=str(data.get("filename") or "")[:512]
    )


def wait_for_registration(task_id, timeout=10):
    """Do not let a fast worker finish before the manager records its PID."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            task = read_task(task_id)
        except RuntimeError:
            return False
        if task.get("status") == "cancelled":
            return False
        if task.get("status") == "running" and int(task.get("worker_pid") or 0) == os.getpid():
            return True
        time.sleep(0.05)
    return False


def run(task_id):
    task = read_task(task_id)
    config = get_config()
    download_dir = validate_download_dir(config.get("download_dir"))
    if not os.path.isdir(download_dir) or os.path.islink(download_dir) or os.path.realpath(download_dir) != download_dir:
        raise RuntimeError("下载目录必须是已存在的真实目录，请先挂载存储设备并创建目录")
    if not has_storage_mount(download_dir):
        raise RuntimeError("未检测到 /mnt 或 /media 下的实际挂载存储，已阻止向路由器闪存写入媒体文件")
    if not os.access(download_dir, os.W_OK):
        raise RuntimeError("下载目录不可写")
    if shutil.disk_usage(download_dir).free < 100 * 1024 * 1024:
        raise RuntimeError("下载目录剩余空间不足 100 MB")
    path = task_log_path(task_id)
    ffmpeg_available = bool(shutil.which("ffmpeg"))
    command = build_command(task, config, download_dir)
    update_task(task_id, status="running", worker_pid=os.getpid(), error="")
    append_log(path, "开始下载任务")
    append_log(path, "下载目录：" + download_dir)
    return_code, last_line = execute_command(command, task_id, path)
    if (return_code != 0 and not ffmpeg_available and
            not is_youtube_url(task["url"]) and missing_ffmpeg_error(last_line)):
        append_log(path, "当前网站的 HLS 下载器需要 FFmpeg；自动尝试原生 HLS 下载器作为兜底")
        retry_command = native_hls_fallback_command(command)
        return_code, last_line = execute_command(retry_command, task_id, path)
    current = read_task(task_id)
    if current.get("status") == "cancelled" or return_code == -signal.SIGTERM:
        update_task(task_id, status="cancelled", worker_pid=None,
                    error="用户取消任务", speed="", eta="")
        append_log(path, "任务已取消；未删除 .part/.ytdl 恢复文件")
    elif return_code == 0:
        update_task(task_id, status="completed", progress=100.0,
                    worker_pid=None, error="", speed="", eta="")
        append_log(path, "下载完成")
    else:
        message = friendly_error(sanitize_log_line(last_line), ffmpeg_available, task["mode"])
        update_task(task_id, status="failed", worker_pid=None,
                    error=message[:500], speed="", eta="")
        append_log(path, "下载失败，退出状态码：{}".format(return_code))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(2)
    task_id = sys.argv[1]
    try:
        if not wait_for_registration(task_id):
            sys.exit(0)
        run(task_id)
    except Exception as exc:
        try:
            update_task(task_id, status="failed", worker_pid=None, error=str(exc)[:500])
            append_log(task_log_path(task_id), "任务失败：" + str(exc))
        except Exception:
            pass
        sys.exit(1)

