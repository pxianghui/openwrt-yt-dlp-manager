#!/usr/bin/python3
import http.client
import ipaddress
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import time
import urllib.parse
import uuid

DEFAULT_STATE_DIR = "/etc/yt-dlp-manager"
DEFAULT_DOWNLOAD_DIR = "/mnt/yt-dlp"
TERMINAL = ("completed", "failed", "cancelled")
QUALITY = ("best", "1080", "720", "480", "360")
AUDIO_FORMATS = ("mp3", "m4a", "opus")
MODES = ("video", "audio")

# Python zipimport builds can take several seconds to initialize on low-power
# OpenWrt routers. Keep version detection tolerant of cold-start latency.
EXECUTABLE_VERSION_TIMEOUT = 20


def state_dir():
    return os.environ.get("YTDLPM_STATE_DIR", DEFAULT_STATE_DIR)


def db_path():
    return os.path.join(state_dir(), "tasks.sqlite3")


def ensure_state():
    os.makedirs(os.path.join(state_dir(), "logs"), mode=0o700, exist_ok=True)
    try:
        os.chmod(state_dir(), 0o700)
    except OSError:
        pass


def connect_db():
    ensure_state()
    db = sqlite3.connect(db_path(), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA busy_timeout=10000")
    db.execute("""
        CREATE TABLE IF NOT EXISTS tasks (
            id TEXT PRIMARY KEY,
            url TEXT NOT NULL,
            mode TEXT NOT NULL,
            quality TEXT NOT NULL,
            audio_format TEXT NOT NULL,
            playlist INTEGER NOT NULL DEFAULT 0,
            subtitles INTEGER NOT NULL DEFAULT 0,
            thumbnail INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL,
            progress REAL NOT NULL DEFAULT 0,
            downloaded_bytes INTEGER NOT NULL DEFAULT 0,
            total_bytes INTEGER NOT NULL DEFAULT 0,
            speed TEXT NOT NULL DEFAULT '',
            eta TEXT NOT NULL DEFAULT '',
            filename TEXT NOT NULL DEFAULT '',
            error TEXT NOT NULL DEFAULT '',
            worker_pid INTEGER,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        )
    """)
    db.commit()
    return db


def row_dict(row):
    if row is None:
        return None
    result = dict(row)
    result["playlist"] = bool(result.get("playlist"))
    result["subtitles"] = bool(result.get("subtitles"))
    result["thumbnail"] = bool(result.get("thumbnail"))
    return result


def update_task(task_id, **values):
    allowed = {
        "status", "progress", "downloaded_bytes", "total_bytes", "speed",
        "eta", "filename", "error", "worker_pid", "updated_at"
    }
    if not values or any(key not in allowed for key in values):
        raise ValueError("invalid task update")
    values["updated_at"] = int(time.time())
    assignments = ", ".join(key + " = ?" for key in values)
    params = list(values.values()) + [task_id]
    with connect_db() as db:
        db.execute("UPDATE tasks SET " + assignments + " WHERE id = ?", params)


def get_config():
    """Read all manager options in one UCI invocation instead of spawning one process per key."""
    defaults = {
        "download_dir": DEFAULT_DOWNLOAD_DIR,
        "max_concurrent": 1,
        "fragment_concurrency": 3,
        "proxy": "",
        "webdav_port": 5000,
        "webdav_path": "",
        "max_history": 100
    }
    test_config = os.environ.get("YTDLPM_TEST_CONFIG")
    if test_config:
        try:
            with open(test_config, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            defaults.update(data)
            return defaults
        except (OSError, ValueError):
            pass

    prefix = "yt-dlp-manager.main."
    integer_keys = {"max_concurrent", "fragment_concurrency", "webdav_port", "max_history"}
    try:
        result = subprocess.run(
            ["uci", "-q", "show", "yt-dlp-manager.main"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, timeout=3, check=False
        )
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                name, separator, raw_value = line.partition("=")
                if not separator or not name.startswith(prefix):
                    continue
                key = name[len(prefix):]
                if key not in defaults:
                    continue
                try:
                    parts = shlex.split(raw_value, posix=True)
                    if not parts:
                        continue
                    value = parts[0]
                    defaults[key] = int(value) if key in integer_keys else value
                except (ValueError, IndexError):
                    continue
    except (OSError, subprocess.SubprocessError):
        pass
    return defaults


def validate_url(value):
    if not isinstance(value, str) or not value or len(value) > 4096:
        raise ValueError("URL 不能为空，且长度不能超过 4096 个字符")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError("URL 中不能包含控制字符")
    try:
        parsed = urllib.parse.urlsplit(value)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            raise ValueError("仅允许有效的 HTTP 或 HTTPS URL")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("URL 不允许包含用户名或密码")
        if parsed.port is not None and not (1 <= parsed.port <= 65535):
            raise ValueError("URL 端口无效")
    except ValueError as exc:
        raise ValueError("URL 格式无效：" + str(exc))
    return value


def validate_download_dir(value):
    if not isinstance(value, str) or not value.startswith("/") or len(value) > 512:
        raise ValueError("下载目录必须是有效的绝对路径")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError("下载目录包含非法字符")
    if ".." in value.split("/"):
        raise ValueError("下载目录不能包含上级目录跳转")
    path = os.path.normpath(value)
    forbidden = ("/", "/tmp", "/var/run", "/proc", "/sys", "/dev", "/mnt", "/media")
    if path in forbidden or any(path.startswith(item + "/") for item in forbidden if item not in ("/mnt", "/media")):
        raise ValueError("下载目录不能位于系统临时目录或虚拟文件系统")
    if not (path.startswith("/mnt/") or path.startswith("/media/")):
        raise ValueError("下载目录必须位于 /mnt 或 /media 下的挂载存储中")
    # realpath() also resolves existing parent symlinks when the final
    # directory has not been created yet. Check unconditionally so a future
    # mkdir/download cannot escape the intended mounted-storage path.
    if os.path.realpath(path) != path:
        raise ValueError("下载目录路径不能经过符号链接")
    return path


def has_storage_mount(path):
    current = os.path.realpath(path)
    while current and current != "/":
        if (current.startswith("/mnt/") or current.startswith("/media/") or current in ("/mnt", "/media")) and os.path.ismount(current):
            return True
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return False


def validate_proxy(value):
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or len(value) > 512 or any(ord(ch) < 33 for ch in value):
        raise ValueError("代理地址格式无效")
    try:
        parsed = urllib.parse.urlsplit(value)
        if parsed.scheme.lower() not in ("http", "https", "socks5", "socks5h"):
            raise ValueError("代理仅支持 HTTP、HTTPS 或 SOCKS5")
        if not parsed.hostname or parsed.username is not None or parsed.password is not None:
            raise ValueError("代理地址必须包含主机名，暂不支持在地址中嵌入认证信息")
        if parsed.port is not None and not (1 <= parsed.port <= 65535):
            raise ValueError("代理端口无效")
    except ValueError as exc:
        raise ValueError("代理地址格式无效：" + str(exc))
    return value


def validate_task(params):
    url = validate_url(params.get("url"))
    mode = params.get("mode", "video")
    quality = params.get("quality", "best")
    audio_format = params.get("audio_format", "mp3")
    if mode not in MODES:
        raise ValueError("不支持的下载类型")
    if quality not in QUALITY:
        raise ValueError("不支持的画质选项")
    if audio_format not in AUDIO_FORMATS:
        raise ValueError("不支持的音频格式")
    for key in ("playlist", "subtitles", "thumbnail"):
        if key in params and not isinstance(params[key], bool):
            raise ValueError(key + " 必须是布尔值")
    return {
        "url": url,
        "mode": mode,
        "quality": quality,
        "audio_format": audio_format,
        "playlist": int(bool(params.get("playlist", False))),
        "subtitles": int(bool(params.get("subtitles", False))),
        "thumbnail": int(bool(params.get("thumbnail", False)))
    }


def task_log_path(task_id):
    if not re.fullmatch(r"[a-f0-9-]{36}", str(task_id)):
        raise ValueError("任务编号无效")
    return os.path.join(state_dir(), "logs", task_id + ".log")


def process_alive(pid):
    if not isinstance(pid, int) or pid <= 1:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def worker_matches(pid, task_id):
    try:
        with open("/proc/{}/cmdline".format(pid), "rb") as handle:
            command = handle.read(8192)
        return b"worker.py" in command and task_id.encode("ascii") in command
    except OSError:
        return False


def task_summary(row):
    item = row_dict(row)
    if item:
        item.pop("worker_pid", None)
    return item


def storage_status(value, minimum_free=100 * 1024 * 1024, probe_write=True):
    """Describe whether a configured path is safe for media output.

    This function never creates the media directory. A successful write probe
    is created with O_EXCL and immediately removed to detect read-only mounts.
    """
    result = {
        "path": value if isinstance(value, str) else "",
        "ready": False,
        "exists": False,
        "mounted": False,
        "writable": False,
        "free_bytes": 0,
        "reason": ""
    }
    try:
        path = validate_download_dir(value)
    except (TypeError, ValueError) as exc:
        result["reason"] = str(exc)
        return result
    result["path"] = path
    if os.path.islink(path) or not os.path.isdir(path) or os.path.realpath(path) != path:
        result["reason"] = "下载目录不存在或不是安全的真实目录；请先挂载磁盘并手动创建目录"
        return result
    result["exists"] = True
    result["mounted"] = has_storage_mount(path)
    if not result["mounted"]:
        result["reason"] = "下载目录所在路径没有检测到实际挂载的 /mnt 或 /media 存储设备"
        return result
    if probe_write:
        probe = os.path.join(path, ".yt-dlp-manager-write-test-" + str(os.getpid()) + "-" + uuid.uuid4().hex)
        descriptor = None
        try:
            descriptor = os.open(probe, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(descriptor)
            descriptor = None
            os.unlink(probe)
            result["writable"] = True
        except OSError:
            if descriptor is not None:
                try:
                    os.close(descriptor)
                except OSError:
                    pass
            try:
                os.unlink(probe)
            except OSError:
                pass
            result["reason"] = "下载目录不可写或存储设备以只读方式挂载"
            return result
    else:
        result["writable"] = os.access(path, os.W_OK)
        if not result["writable"]:
            result["reason"] = "下载目录不可写或存储设备以只读方式挂载"
            return result
    try:
        result["free_bytes"] = int(shutil.disk_usage(path).free)
    except OSError as exc:
        result["reason"] = "无法读取存储空间：" + str(exc)
        return result
    if result["free_bytes"] < minimum_free:
        result["reason"] = "下载目录剩余空间不足 100 MB"
        return result
    result["ready"] = True
    return result


def require_storage_ready(value, minimum_free=100 * 1024 * 1024):
    status = storage_status(value, minimum_free)
    if not status["ready"]:
        raise ValueError(status["reason"] or "下载存储尚未就绪")
    return status["path"]


def list_files(limit=200, config=None):
    config = config if config is not None else get_config()
    root = validate_download_dir(config.get("download_dir", DEFAULT_DOWNLOAD_DIR))
    if not storage_status(root, probe_write=False)["ready"]:
        return []
    try:
        maximum = max(1, min(int(limit), 500))
    except (TypeError, ValueError):
        maximum = 200
    active_names = set()
    try:
        with connect_db() as db:
            for row in db.execute("SELECT filename FROM tasks WHERE status IN ('queued','running') AND filename != ''"):
                active_names.add(os.path.basename(row["filename"]))
    except (OSError, sqlite3.Error):
        pass
    result = []
    try:
        entries = os.scandir(root)
    except OSError:
        return result
    with entries:
        for entry in entries:
            name = entry.name
            # yt-dlp resume data is operational state, not a completed media
            # file. Never expose it as a deletable item in LuCI.
            if (name.startswith(".") or name.endswith((".part", ".ytdl")) or
                    ".part-Frag" in name or name in active_names):
                continue
            try:
                if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                    continue
                info = entry.stat(follow_symlinks=False)
                result.append({
                    "name": name,
                    "size": info.st_size,
                    "modified": int(info.st_mtime)
                })
            except OSError:
                continue
    result.sort(key=lambda item: (item["modified"], item["name"]), reverse=True)
    return result[:maximum]



def lan_ipv4_address():
    """Return the router's configured LAN IPv4 address without guessing WAN addresses."""
    candidates = []
    try:
        result = subprocess.run(
            ["uci", "-q", "get", "network.lan.ipaddr"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, timeout=2, check=False
        )
        if result.returncode == 0:
            candidates.append(result.stdout.strip())
    except (OSError, subprocess.SubprocessError):
        pass

    # Some vendor firmwares derive LAN addressing from a bridge interface
    # rather than a simple network.lan.ipaddr option.
    try:
        result = subprocess.run(
            ["ip", "-4", "-o", "addr", "show", "dev", "br-lan", "scope", "global"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, timeout=2, check=False
        )
        if result.returncode == 0:
            for line in result.stdout.splitlines():
                fields = line.split()
                if "inet" in fields:
                    candidates.append(fields[fields.index("inet") + 1].split("/", 1)[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        pass

    for value in candidates:
        try:
            address = ipaddress.ip_address(value)
            if isinstance(address, ipaddress.IPv4Address) and not (
                    address.is_unspecified or address.is_loopback or address.is_link_local):
                return str(address)
        except ValueError:
            continue
    return ""


def validate_webdav_path(value):
    """Validate an optional WebDAV URI collection path, not a filesystem path."""
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or len(value) > 512:
        raise ValueError("WebDAV 路径长度无效")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ValueError("WebDAV 路径包含控制字符")
    if not value.startswith("/") or value.startswith("//") or "?" in value or "#" in value or "\\" in value:
        raise ValueError("WebDAV 路径必须是以 / 开头的站点内绝对路径，不能包含查询参数或片段")
    parts = [part for part in value.split("/") if part]
    if not parts or any(part in (".", "..") for part in parts):
        raise ValueError("WebDAV 路径不能指向站点根目录或包含目录跳转")
    return "/" + "/".join(parts)


def webdav_uri_path(config=None):
    """Return the WebDAV URI path mapped to the configured filesystem directory.

    An explicit webdav_path takes precedence. When it is empty, use the
    download directory's final component as a sensible default; WebDAV servers
    commonly expose a shared directory by that name rather than its router
    filesystem mount path.
    """
    config = config if config is not None else get_config()
    download_dir = validate_download_dir(config.get("download_dir", DEFAULT_DOWNLOAD_DIR))
    configured = validate_webdav_path(config.get("webdav_path", ""))
    if configured:
        path = configured
    else:
        name = os.path.basename(download_dir.rstrip("/"))
        if not name:
            raise ValueError("无法从下载目录推导 WebDAV 路径")
        path = "/" + name
    return "/" + "/".join(
        urllib.parse.quote(part, safe="") for part in path.split("/") if part
    ) + "/"


def webdav_status(config=None):
    """Check whether the configured WebDAV TCP endpoint is reachable on the LAN IP.

    The manager does not start or configure a WebDAV daemon. The daemon must
    separately share the current download directory on this port.
    """
    config = config if config is not None else get_config()
    try:
        port = int(config.get("webdav_port", 5000))
    except (TypeError, ValueError):
        port = 0
    if not 1 <= port <= 65535:
        return {"ready": False, "host": "", "port": 0, "base_url": "",
                "reason": "WebDAV 端口必须是 1 到 65535 之间的整数"}

    host = lan_ipv4_address()
    if not host:
        return {"ready": False, "host": "", "port": port, "base_url": "",
                "reason": "无法读取路由器 LAN IPv4 地址"}
    try:
        uri_path = webdav_uri_path(config)
    except (TypeError, ValueError):
        return {"ready": False, "host": host, "port": port, "base_url": "",
                "reason": "WebDAV 目录映射路径无效"}
    # Probe the exact WebDAV collection URI, independently of the router's
    # filesystem mount path (for example /mnt/usb/yt-dlp -> /yt-dlp/).
    base_url = "http://{}:{}/".format(host, port)
    connection = http.client.HTTPConnection(host, port, timeout=0.6)
    try:
        # A 207 response confirms the target collection. An authentication
        # challenge is also accepted so the browser can prompt for credentials.
        connection.request("PROPFIND", uri_path, body='<?xml version="1.0" encoding="utf-8"?><D:propfind xmlns:D="DAV:"><D:allprop/></D:propfind>',
                            headers={"Depth": "0", "Content-Type": "application/xml"})
        response = connection.getresponse()
        headers = {key.lower(): value for key, value in response.getheaders()}
        # Only a Multi-Status response confirms the requested collection.
        # A generic DAV/Allow header on a 404 or 405 response merely proves
        # that the server supports WebDAV somewhere, not at this URI.
        is_webdav = response.status == 207
        needs_auth = response.status in (401, 403) and bool(headers.get("www-authenticate"))
        if not (is_webdav or needs_auth):
            return {"ready": False, "host": host, "port": port, "base_url": "",
                    "reason": "该端口有 HTTP 响应，但未确认是可用的 WebDAV 服务"}
    except (OSError, http.client.HTTPException):
        return {"ready": False, "host": host, "port": port, "base_url": "",
                "reason": "WebDAV 服务未在该 LAN 地址和端口上响应"}
    finally:
        connection.close()
    return {"ready": True, "host": host, "port": port, "base_url": base_url,
            "reason": ""}


def webdav_directory_url(config=None, status=None):
    """Build the WebDAV collection URL for the configured download directory.

    The WebDAV URI namespace is configured independently from the router
    filesystem path. By default, the final download-directory component is
    used; set webdav_path when the server publishes a different alias.
    This URL is independent of any individual task's filename.
    """
    config = config if config is not None else get_config()
    status = status if status is not None else webdav_status(config)
    if not status.get("ready"):
        return ""
    try:
        root = validate_download_dir(config.get("download_dir", DEFAULT_DOWNLOAD_DIR))
        if (not os.path.isdir(root) or os.path.islink(root) or
                os.path.realpath(root) != root or not has_storage_mount(root)):
            return ""
        uri_path = webdav_uri_path(config)
        return status["base_url"].rstrip("/") + uri_path
    except (OSError, TypeError, ValueError, KeyError):
        return ""


def executable_version(binary, args):
    path = shutil.which(binary)
    if not path:
        return {"installed": False, "version": ""}
    try:
        result = subprocess.run(
            [path] + args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=EXECUTABLE_VERSION_TIMEOUT,
            check=False
        )
        return {
            "installed": result.returncode == 0,
            "version": result.stdout.strip()[:120]
        }
    except (OSError, subprocess.SubprocessError):
        return {"installed": False, "version": ""}
