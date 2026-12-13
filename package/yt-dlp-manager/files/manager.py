#!/usr/bin/python3
import json
import os
import signal
import socket
import subprocess
import sys
import time
import uuid

from common import (
    TERMINAL, connect_db, get_config, has_storage_mount, list_files, process_alive,
    row_dict, task_log_path, task_summary, update_task, validate_download_dir,
    validate_proxy, validate_task, worker_matches
)

SOCKET_PATH = os.environ.get("YTDLPM_SOCKET", "/var/run/yt-dlp-manager.sock")
WORKER_PATH = "/usr/lib/yt-dlp-manager/worker.py"


def response_error(message):
    return {"error": str(message)}


_VERSION_CACHE = {"checked": 0, "yt_dlp": None, "ffmpeg": None}


def api_status():
    from common import executable_version
    now = time.monotonic()
    if now - _VERSION_CACHE["checked"] > 60 or _VERSION_CACHE["yt_dlp"] is None:
        _VERSION_CACHE["yt_dlp"] = executable_version("yt-dlp", ["--version"])
        _VERSION_CACHE["ffmpeg"] = executable_version("ffmpeg", ["-version"])
        _VERSION_CACHE["checked"] = now
    yt = _VERSION_CACHE["yt_dlp"]
    ff = _VERSION_CACHE["ffmpeg"]
    with connect_db() as db:
        counts = {status: 0 for status in ("queued", "running", "completed", "failed", "cancelled")}
        for row in db.execute("SELECT status, COUNT(*) AS count FROM tasks GROUP BY status"):
            counts[row["status"]] = row["count"]
    return {"ok": True, "yt_dlp": yt, "ffmpeg": ff, "counts": counts}


def api_list(params):
    limit = max(1, min(int(params.get("limit", 50)), 200))
    with connect_db() as db:
        rows = db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return {"tasks": [task_summary(row) for row in rows]}


def api_get(params):
    task_id = params.get("id", "")
    with connect_db() as db:
        row = db.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        raise ValueError("任务不存在")
    return {"task": task_summary(row)}


def api_files(params):
    return {"files": list_files(params.get("limit", 200))}


def api_delete_file(params):
    name = params.get("name", "")
    if (not isinstance(name, str) or not name or len(name) > 255 or
            name in (".", "..") or "/" in name or "\\" in name or
            any(ord(ch) < 32 or ord(ch) == 127 for ch in name)):
        raise ValueError("文件名无效")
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
    os.unlink(target)
    return {"ok": True}


def api_logs(params):
    path = task_log_path(params.get("id", ""))
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()[-200:]
        text = "".join(lines)
        return {"logs": text[-65536:]}
    except FileNotFoundError:
        return {"logs": ""}


def api_settings():
    config = get_config()
    config["download_dir"] = validate_download_dir(config.get("download_dir"))
    config["max_concurrent"] = max(1, min(int(config.get("max_concurrent", 1)), 3))
    config["proxy"] = config.get("proxy", "")
    return {"settings": config}


def api_add(params):
    values = validate_task(params)
    config = get_config()
    values["url"] = values["url"]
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
            raise ValueError("并发数必须是整数")
        if value < 1 or value > 3:
            raise ValueError("并发数只能设置为 1 到 3")
        new_values["max_concurrent"] = str(value)
    if "proxy" in params:
        new_values["proxy"] = validate_proxy(params["proxy"])
    if not new_values:
        raise ValueError("没有需要更新的设置")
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
