#!/usr/bin/python3
import json
import os
import signal
import socket
import subprocess
import sys
import time
import threading
import uuid

from common import (
    TERMINAL, connect_db, get_config, has_storage_mount, list_files, process_alive,
    require_storage_ready, row_dict, storage_status, task_log_path, task_summary,
    update_task, validate_download_dir, validate_proxy, validate_task, webdav_file_url,
    webdav_status, worker_matches
)

SOCKET_PATH = os.environ.get("YTDLPM_SOCKET", "/var/run/yt-dlp-manager.sock")
WORKER_PATH = "/usr/lib/yt-dlp-manager/worker.py"


def response_error(message):
    return {"error": str(message)}


_VERSION_CACHE = {
    "checked": 0,
    "refreshing": False,
    "yt_dlp": None,
    "ffmpeg": None,
    "ffprobe": None,
    "quickjs": None,
    "requests": None,
    "urllib3": None
}
_VERSION_CACHE_LOCK = threading.Lock()
_VERSION_CACHE_TTL = 600
_PROCESS_USAGE_SAMPLES = {}
_SYSTEM_CPU_SAMPLE = None


def _system_resources():
    """Read device CPU, memory and load directly from /proc; spawn no helper processes."""
    global _SYSTEM_CPU_SAMPLE
    result = {
        "cpu_percent": None,
        "memory_total_bytes": 0,
        "memory_used_bytes": 0,
        "memory_available_bytes": 0,
        "load_1m": None,
        "cpu_cores": max(1, os.cpu_count() or 1)
    }

    try:
        memory = {}
        with open("/proc/meminfo", "r", encoding="ascii") as handle:
            for line in handle:
                key, separator, value = line.partition(":")
                if separator and key in ("MemTotal", "MemAvailable"):
                    memory[key] = int(value.strip().split()[0]) * 1024
        total = memory.get("MemTotal", 0)
        available = memory.get("MemAvailable", 0)
        if total > 0:
            result["memory_total_bytes"] = total
            result["memory_available_bytes"] = available
            result["memory_used_bytes"] = max(0, total - available)
    except (OSError, ValueError, IndexError):
        pass

    try:
        with open("/proc/loadavg", "r", encoding="ascii") as handle:
            result["load_1m"] = float(handle.read().split()[0])
    except (OSError, ValueError, IndexError):
        pass

    try:
        with open("/proc/stat", "r", encoding="ascii") as handle:
            fields = handle.readline().split()
        if fields and fields[0] == "cpu" and len(fields) >= 5:
            counters = [int(value) for value in fields[1:9]]
            total_ticks = sum(counters)
            idle_ticks = counters[3] + counters[4]
            now = time.monotonic()
            previous = _SYSTEM_CPU_SAMPLE
            if previous is not None:
                delta_total = total_ticks - previous[0]
                delta_idle = idle_ticks - previous[1]
                if delta_total > 0:
                    result["cpu_percent"] = round(
                        max(0.0, min(100.0, (delta_total - delta_idle) * 100.0 / delta_total)), 1
                    )
            _SYSTEM_CPU_SAMPLE = (total_ticks, idle_ticks, now)
    except (OSError, ValueError, IndexError):
        pass

    return result


def _read_process_group_usage(worker_pids):
    """Sample CPU time and RSS for worker + yt-dlp child processes in each worker process group."""
    wanted = {int(pid) for pid in worker_pids if pid and int(pid) > 1}
    if not wanted:
        _PROCESS_USAGE_SAMPLES.clear()
        return {}

    totals = {pid: [0, 0] for pid in wanted}
    try:
        entries = os.scandir("/proc")
    except OSError:
        return {}

    with entries:
        for entry in entries:
            if not entry.name.isdigit():
                continue
            try:
                with open(os.path.join("/proc", entry.name, "stat"), "r", encoding="ascii") as handle:
                    raw = handle.read()
                # comm is parenthesized and may itself contain spaces or ')'.
                fields = raw[raw.rfind(")") + 2:].split()
                process_group = int(fields[2])
                if process_group not in wanted:
                    continue
                cpu_ticks = int(fields[11]) + int(fields[12])
                resident_pages = max(0, int(fields[21]))
                totals[process_group][0] += cpu_ticks
                totals[process_group][1] += resident_pages
            except (OSError, ValueError, IndexError):
                continue

    now = time.monotonic()
    ticks_per_second = float(os.sysconf("SC_CLK_TCK"))
    page_size = int(os.sysconf("SC_PAGE_SIZE"))
    cpu_count = float(max(1, os.cpu_count() or 1))
    result = {}
    for pid in wanted:
        cpu_ticks, resident_pages = totals[pid]
        previous = _PROCESS_USAGE_SAMPLES.get(pid)
        cpu_percent = None
        if previous is not None:
            elapsed = now - previous[1]
            if elapsed > 0 and cpu_ticks >= previous[0]:
                # Normalize against all router cores so the result is 0..100%.
                cpu_percent = round(
                    max(0.0, min(100.0, (cpu_ticks - previous[0]) * 100.0 /
                                 ticks_per_second / elapsed / cpu_count)), 1
                )
        _PROCESS_USAGE_SAMPLES[pid] = (cpu_ticks, now)
        result[pid] = {
            "cpu_percent": cpu_percent,
            "memory_bytes": resident_pages * page_size
        }

    for pid in list(_PROCESS_USAGE_SAMPLES):
        if pid not in wanted:
            _PROCESS_USAGE_SAMPLES.pop(pid, None)

    return result


def _module_status(module):
    try:
        result = subprocess.run(
            [sys.executable, "-c", "import " + module + "; print(getattr(" + module + ", '__version__', '已安装'))"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, timeout=5, check=False
        )
        return {"installed": result.returncode == 0,
                "version": result.stdout.strip()[:80] if result.returncode == 0 else ""}
    except (OSError, subprocess.SubprocessError):
        return {"installed": False, "version": ""}


def _cookie_status():
    state = os.environ.get("YTDLPM_STATE_DIR", "/etc/yt-dlp-manager")
    for name in ("cookies.txt", "youtube-cookies.txt"):
        path = os.path.join(state, name)
        if not os.path.lexists(path):
            continue
        if os.path.islink(path):
            return {"configured": True, "safe": False, "file": name, "reason": "不能使用符号链接"}
        try:
            info = os.stat(path, follow_symlinks=False)
            safe = os.path.isfile(path) and (info.st_mode & 0o077) == 0 and 0 < info.st_size <= 4 * 1024 * 1024 and (os.geteuid() != 0 or info.st_uid == 0)
            return {"configured": True, "safe": safe, "file": name,
                    "reason": "" if safe else "文件权限、类型或大小不符合安全要求"}
        except OSError:
            return {"configured": True, "safe": False, "file": name, "reason": "无法读取 Cookie 文件"}
    return {"configured": False, "safe": False, "file": "", "reason": ""}


def _refresh_version_cache():
    """Probe optional tools in a background thread so a status RPC never blocks on startup."""
    from common import executable_version
    import shutil

    try:
        values = {
            "yt_dlp": executable_version("yt-dlp", ["--version"]),
            "ffmpeg": executable_version("ffmpeg", ["-version"]),
            "ffprobe": executable_version("ffprobe", ["-version"]),
            "quickjs": {"installed": bool(shutil.which("qjs")), "version": ""},
            "requests": _module_status("requests"),
            "urllib3": _module_status("urllib3")
        }
    except Exception:
        values = {
            "yt_dlp": {"installed": False, "version": ""},
            "ffmpeg": {"installed": False, "version": ""},
            "ffprobe": {"installed": False, "version": ""},
            "quickjs": {"installed": False, "version": ""},
            "requests": {"installed": False, "version": ""},
            "urllib3": {"installed": False, "version": ""}
        }
    with _VERSION_CACHE_LOCK:
        _VERSION_CACHE.update(values)
        _VERSION_CACHE["checked"] = time.monotonic()
        _VERSION_CACHE["refreshing"] = False


def _schedule_version_refresh():
    now = time.monotonic()
    with _VERSION_CACHE_LOCK:
        if _VERSION_CACHE["refreshing"]:
            return True
        if _VERSION_CACHE["checked"] and now - _VERSION_CACHE["checked"] <= _VERSION_CACHE_TTL:
            return False
        _VERSION_CACHE["refreshing"] = True
    try:
        thread = threading.Thread(target=_refresh_version_cache, name="yt-dlp-version-check", daemon=True)
        thread.start()
    except RuntimeError:
        with _VERSION_CACHE_LOCK:
            _VERSION_CACHE["refreshing"] = False
        return False
    return True


def api_status():
    _schedule_version_refresh()
    with _VERSION_CACHE_LOCK:
        versions = {key: _VERSION_CACHE[key] for key in
                    ("yt_dlp", "ffmpeg", "ffprobe", "quickjs", "requests", "urllib3")}
        version_checking = _VERSION_CACHE["refreshing"]
    with connect_db() as db:
        counts = {status: 0 for status in ("queued", "running", "completed", "failed", "cancelled")}
        for row in db.execute("SELECT status, COUNT(*) AS count FROM tasks GROUP BY status"):
            counts[row["status"]] = row["count"]
    config = get_config()
    return {
        "ok": True,
        **versions,
        "version_checking": version_checking,
        "cookies": _cookie_status(),
        "storage": storage_status(config.get("download_dir"), probe_write=False),
        "webdav": webdav_status(config),
        "resources": _system_resources(),
        "counts": counts
    }


def api_list(params):
    limit = max(1, min(int(params.get("limit", 50)), 200))
    with connect_db() as db:
        rows = db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()

    config = get_config()
    dav = webdav_status(config)
    active_pids = {
        int(row["worker_pid"]) for row in rows
        if row["status"] == "running" and row["worker_pid"]
    }
    usage = _read_process_group_usage(active_pids)
    tasks = []
    for row in rows:
        task = task_summary(row)
        pid = row["worker_pid"]
        task["resource"] = usage.get(int(pid)) if pid and row["status"] == "running" else None
        task["webdav_url"] = (webdav_file_url(task.get("filename", ""), config=config, status=dav)
                              if row["status"] == "completed" else "")
        tasks.append(task)

    return {"tasks": tasks}


def api_get(params):
    task_id = params.get("id", "")
    with connect_db() as db:
        row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise ValueError("任务不存在")
    return {"task": task_summary(row)}


def api_files(params):
    config = get_config()
    # Listing is a read-only operation. Do not create/delete a disk probe on every UI refresh.
    return {"files": list_files(params.get("limit", 200), config=config),
            "storage": storage_status(config.get("download_dir"), probe_write=False)}


def api_delete_file(params):
    name = params.get("name", "")
    if (not isinstance(name, str) or not name or len(name) > 255 or
            name in (".", "..") or name.startswith(".") or "/" in name or "\\" in name or
            name.endswith((".part", ".ytdl")) or ".part-Frag" in name or
            any(ord(ch) < 32 or ord(ch) == 127 for ch in name)):
        raise ValueError("文件名无效或属于下载中的临时文件")
    root = validate_download_dir(get_config().get("download_dir"))
    if not os.path.isdir(root) or os.path.islink(root) or os.path.realpath(root) != root:
        raise ValueError("下载目录不存在或不是安全目录")
    if not has_storage_mount(root):
        raise ValueError("未检测到下载目录所在的挂载存储")
    target = os.path.join(root, name)
    if os.path.islink(target) or not os.path.isfile(target) or os.path.realpath(target) != target:
        raise ValueError("只允许删除下载目录中的普通文件")
    if os.path.commonpath([root, target]) != root:
        raise ValueError("文件路径超出下载目录")
    with connect_db() as db:
        active = db.execute("SELECT filename FROM tasks WHERE status IN ('queued','running') AND filename != ''").fetchall()
    if any(os.path.basename(row["filename"]) == name for row in active):
        raise ValueError("文件仍属于活动下载任务，暂时不能删除")
    os.unlink(target)
    return {"ok": True}


def api_logs(params):
    task_id = params.get("id", "")
    path = task_log_path(task_id)
    try:
        offset = int(params.get("offset", 0))
    except (TypeError, ValueError):
        raise ValueError("日志偏移量无效")
    if offset < 0:
        raise ValueError("日志偏移量不能为负数")
    try:
        with open(path, "rb") as handle:
            size = os.fstat(handle.fileno()).st_size
            reset = offset > size
            if reset:
                offset = 0
            handle.seek(offset)
            chunk = handle.read(65536)
            next_offset = handle.tell()
    except FileNotFoundError:
        size, reset, chunk, next_offset = 0, False, b"", 0
    with connect_db() as db:
        row = db.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()
    if row is None:
        raise ValueError("任务不存在")
    return {
        "logs": chunk.decode("utf-8", errors="replace"),
        "next_offset": next_offset,
        "size": size,
        "reset": reset,
        "terminal": row["status"] in TERMINAL,
        "status": row["status"],
        "updated_at": int(time.time())
    }


def api_settings():
    config = get_config()
    config["download_dir"] = validate_download_dir(config.get("download_dir"))
    config["max_concurrent"] = max(1, min(int(config.get("max_concurrent", 1)), 3))
    config["fragment_concurrency"] = max(1, min(int(config.get("fragment_concurrency", 3)), 4))
    config["webdav_port"] = int(config.get("webdav_port", 5000))
    config["proxy"] = config.get("proxy", "")
    return {"settings": config, "storage": storage_status(config["download_dir"], probe_write=False),
            "webdav": webdav_status(config)}


def api_add(params):
    values = validate_task(params)
    config = get_config()
    require_storage_ready(config.get("download_dir"))
    now = int(time.time())
    task_id = str(uuid.uuid4())
    with connect_db() as db:
        total = db.execute("SELECT COUNT(*) FROM tasks WHERE status IN ('queued','running')").fetchone()[0]
        if total >= 50:
            raise ValueError("任务队列已达到 50 个上限，请等待部分任务完成")
        try:
            history_limit = max(20, min(int(config.get("max_history", 100)), 500))
        except (TypeError, ValueError):
            history_limit = 100
        old_rows = db.execute(
            "SELECT id FROM tasks WHERE status IN ('completed','failed','cancelled') ORDER BY updated_at DESC LIMIT -1 OFFSET ?",
            (history_limit,)
        ).fetchall()
        for old in old_rows:
            try:
                os.unlink(task_log_path(old["id"]))
            except OSError:
                pass
            db.execute("DELETE FROM tasks WHERE id = ?", (old["id"],))
        db.execute("""
            INSERT INTO tasks
            (id,url,mode,quality,audio_format,playlist,subtitles,thumbnail,status,created_at,updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (task_id, values["url"], values["mode"], values["quality"],
              values["audio_format"], values["playlist"], values["subtitles"],
              values["thumbnail"], "queued", now, now))
    return {"ok": True, "id": task_id, "status": "queued"}


def api_cancel(params):
    task_id = params.get("id", "")
    with connect_db() as db:
        row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise ValueError("任务不存在")
        task = row_dict(row)
        if task["status"] in TERMINAL:
            return {"ok": True, "status": task["status"]}
        pid = task.get("worker_pid")
        if task["status"] == "running" and pid and worker_matches(pid, task_id):
            try:
                os.killpg(pid, signal.SIGTERM)
            except OSError:
                pass
        update_task(task_id, status="cancelled", worker_pid=None, error="用户取消任务")
    return {"ok": True, "status": "cancelled"}


def api_remove(params):
    task_id = params.get("id", "")
    with connect_db() as db:
        row = db.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise ValueError("任务不存在")
        if row["status"] not in TERMINAL:
            raise ValueError("只能删除已结束的任务记录")
        db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    try:
        os.unlink(task_log_path(task_id))
    except OSError:
        pass
    return {"ok": True}


def api_update_settings(params):
    current = get_config()
    new_values = {}
    if "download_dir" in params:
        new_values["download_dir"] = validate_download_dir(params["download_dir"])
    if "max_concurrent" in params:
        try:
            value = int(params["max_concurrent"])
        except (TypeError, ValueError):
            raise ValueError("并发任务数必须是整数")
        if value < 1 or value > 3:
            raise ValueError("并发任务数只能设置为 1 到 3")
        new_values["max_concurrent"] = str(value)
    if "fragment_concurrency" in params:
        try:
            value = int(params["fragment_concurrency"])
        except (TypeError, ValueError):
            raise ValueError("分片并发数必须是整数")
        if value < 1 or value > 4:
            raise ValueError("分片并发数只能设置为 1 到 4")
        new_values["fragment_concurrency"] = str(value)
    if "proxy" in params:
        new_values["proxy"] = validate_proxy(params["proxy"])
    if "webdav_port" in params:
        try:
            port = int(params["webdav_port"])
        except (TypeError, ValueError):
            raise ValueError("WebDAV 端口必须是整数")
        if port < 1 or port > 65535:
            raise ValueError("WebDAV 端口必须是 1 到 65535")
        new_values["webdav_port"] = str(port)
    if not new_values:
        raise ValueError("没有需要更新的设置")
    target_dir = new_values.get("download_dir", current.get("download_dir"))
    require_storage_ready(target_dir)
    for key, value in new_values.items():
        result = subprocess.run(["uci", "set", "yt-dlp-manager.main." + key + "=" + str(value)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                text=True, timeout=5, check=False)
        if result.returncode != 0:
            raise RuntimeError("写入 UCI 配置失败：" + result.stderr.strip()[:200])
    result = subprocess.run(["uci", "commit", "yt-dlp-manager"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            text=True, timeout=5, check=False)
    if result.returncode != 0:
        raise RuntimeError("提交 UCI 配置失败：" + result.stderr.strip()[:200])
    return api_settings()


METHODS = {
    "status": lambda p: api_status(),
    "list": api_list,
    "get": api_get,
    "files": api_files,
    "delete_file": api_delete_file,
    "logs": api_logs,
    "settings": lambda p: api_settings(),
    "add": api_add,
    "cancel": api_cancel,
    "remove": api_remove,
    "update_settings": api_update_settings
}


def dispatch(request):
    if not isinstance(request, dict):
        raise ValueError("请求必须是 JSON 对象")
    method = request.get("method")
    params = request.get("params", {})
    if method not in METHODS or not isinstance(params, dict):
        raise ValueError("未知方法或参数格式错误")
    return METHODS[method](params)


def handle_client(client):
    client.settimeout(15)
    data = bytearray()
    while len(data) <= 65536:
        chunk = client.recv(4096)
        if not chunk:
            break
        data.extend(chunk)
        if b"\n" in chunk:
            break
    if len(data) > 65536:
        raise ValueError("请求过大")
    request = json.loads(bytes(data).split(b"\n", 1)[0].decode("utf-8"))
    result = dispatch(request)
    client.sendall((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))


def recover_tasks():
    with connect_db() as db:
        rows = db.execute("SELECT id, worker_pid FROM tasks WHERE status='running'").fetchall()
        for row in rows:
            pid = row["worker_pid"]
            if pid and process_alive(pid) and worker_matches(pid, row["id"]):
                continue
            # yt-dlp keeps partial downloads by default; queue again to resume them.
            db.execute("UPDATE tasks SET status='queued', worker_pid=NULL, updated_at=? WHERE id=?",
                       (int(time.time()), row["id"]))
        db.commit()


def schedule_workers():
    config = get_config()
    try:
        concurrency = max(1, min(int(config.get("max_concurrent", 1)), 3))
    except (TypeError, ValueError):
        concurrency = 1
    with connect_db() as db:
        running = db.execute("SELECT id, worker_pid FROM tasks WHERE status='running'").fetchall()
        active = 0
        for row in running:
            if row["worker_pid"] and process_alive(row["worker_pid"]) and worker_matches(row["worker_pid"], row["id"]):
                active += 1
            else:
                db.execute("UPDATE tasks SET status='queued', worker_pid=NULL, updated_at=? WHERE id=?",
                           (int(time.time()), row["id"]))
        db.commit()
        available = max(0, concurrency - active)
        queued = db.execute("SELECT id FROM tasks WHERE status='queued' ORDER BY created_at ASC LIMIT ?",
                            (available,)).fetchall()
    for row in queued:
        task_id = row["id"]
        try:
            process = subprocess.Popen(
                [sys.executable, WORKER_PATH, task_id],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True
            )
            # The worker may start and even finish before Popen() returns.
            # Claim only a still-queued row so the parent cannot overwrite a
            # terminal state written by a fast worker.
            with connect_db() as db:
                db.execute(
                    "UPDATE tasks SET status='running', worker_pid=?, error='', updated_at=? "
                    "WHERE id=? AND status='queued'",
                    (process.pid, int(time.time()), task_id)
                )
        except OSError as exc:
            update_task(task_id, status="failed", worker_pid=None, error="无法启动下载工作进程：" + str(exc))


def serve():
    os.makedirs(os.path.dirname(SOCKET_PATH), exist_ok=True)
    try:
        os.unlink(SOCKET_PATH)
    except OSError:
        pass
    recover_tasks()
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(SOCKET_PATH)
    os.chmod(SOCKET_PATH, 0o600)
    server.listen(16)
    server.settimeout(1)
    try:
        while True:
            schedule_workers()
            try:
                client, _ = server.accept()
            except socket.timeout:
                continue
            with client:
                try:
                    handle_client(client)
                except Exception as exc:
                    try:
                        client.sendall((json.dumps(response_error(exc), ensure_ascii=False) + "\n").encode("utf-8"))
                    except OSError:
                        pass
    finally:
        server.close()
        try:
            os.unlink(SOCKET_PATH)
        except OSError:
            pass


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] != "serve":
        sys.exit("usage: manager.py serve")
    serve()
