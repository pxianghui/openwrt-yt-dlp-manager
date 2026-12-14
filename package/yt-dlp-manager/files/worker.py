#!/usr/bin/python3
import json
import os
import shutil
import subprocess
import sys
import time
import stat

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
            handle.write(line.rstrip("\n") + "\n")
    except OSError:
        pass


def youtube_cookie_file():
    """Return a validated private YouTube cookie file, if configured."""
    path = os.path.join(state_dir(), "youtube-cookies.txt")
    if not os.path.lexists(path):
        return None
    if os.path.islink(path):
        raise RuntimeError("YouTube Cookie 文件不能是符号链接")
    try:
        info = os.stat(path, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("YouTube Cookie 路径必须是普通文件")
        if stat.S_IMODE(info.st_mode) & 0o077:
            raise RuntimeError("YouTube Cookie 文件权限不安全，请执行 chmod 600")
        if info.st_size <= 0 or info.st_size > 4 * 1024 * 1024:
            raise RuntimeError("YouTube Cookie 文件为空或超过 4 MB")
        with open(path, "rb") as handle:
            header = handle.readline(256).strip()
        if header not in (b"# Netscape HTTP Cookie File", b"# HTTP Cookie File"):
            raise RuntimeError("YouTube Cookie 文件必须使用 Netscape 格式")
    except OSError as exc:
        raise RuntimeError("无法读取 YouTube Cookie 文件：" + str(exc))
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
        binary, "--newline", "--progress",
        "--progress-template", "download:" + PROGRESS_PREFIX + "%(progress)j",
        "--no-warnings", "--output",
        os.path.join(download_dir, "%(title).200B [%(id)s].%(ext)s")
    ]
    if not task["playlist"]:
        command.append("--no-playlist")
    # yt-dlp enables Deno by default, not QuickJS. Explicitly select QuickJS
    # when the separately packaged qjs runtime is installed on OpenWrt.
    if shutil.which("qjs"):
        command.extend(["--js-runtimes", "quickjs"])
    ffmpeg_available = bool(shutil.which("ffmpeg"))
    if task["mode"] == "audio":
        if not ffmpeg_available or not shutil.which("ffprobe"):
            raise RuntimeError("音频提取需要安装 FFmpeg（ffmpeg 和 ffprobe）")
        command.extend(["--extract-audio", "--audio-format", task["audio_format"], "--audio-quality", "0"])
    else:
        command.extend(["--format", format_selector(task["quality"], ffmpeg_available)])
    if task["subtitles"]:
        command.extend(["--write-subs", "--write-auto-subs", "--sub-langs", "all,-live_chat"])
    if task["thumbnail"]:
        command.append("--write-thumbnail")
    proxy = validate_proxy(config.get("proxy", ""))
    if proxy:
        command.extend(["--proxy", proxy])
    cookies = youtube_cookie_file()
    if cookies:
        command.extend(["--cookies", cookies])
    command.extend(["--", task["url"]])
    return command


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
    command = build_command(task, config, download_dir)
    update_task(task_id, status="running", worker_pid=os.getpid(), error="")
    append_log(path, "开始下载任务")
    append_log(path, "下载目录：" + download_dir)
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
            last_line = line
            append_log(path, line)
    if process.stdout is not None:
        process.stdout.close()
    return_code = process.wait()
    if return_code == 0:
        update_task(task_id, status="completed", progress=100.0,
                    worker_pid=None, error="", speed="", eta="")
        append_log(path, "下载完成")
    else:
        update_task(task_id, status="failed", worker_pid=None,
                    error=(last_line or "yt-dlp 退出，状态码 {}".format(return_code))[:500],
                    speed="", eta="")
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

