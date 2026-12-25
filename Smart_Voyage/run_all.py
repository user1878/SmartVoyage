"""
一键启动所有 MCP 服务和 A2A 服务。
用法：python run_all.py
按 Ctrl+C 优雅停止所有子进程。
"""
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

# ===== 1. 路径配置 =====
PROJECT_ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable
LOG_DIR = PROJECT_ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

# ===== 2. 服务定义（顺序即启动顺序，被依赖的放前面）=====
SERVICES = [
    # ---- MCP 服务（A2A 依赖它们，必须最先启动）----
    {"name": "mcp_ticket",  "script": PROJECT_ROOT / "mcp_server" / "mcp_ticket_server.py",  "port": 8001},
    {"name": "mcp_weather", "script": PROJECT_ROOT / "mcp_server" / "mcp_weather_server.py", "port": 8002},
    {"name": "mcp_order",   "script": PROJECT_ROOT / "mcp_server" / "mcp_order_server.py",   "port": 8003},
    # ---- A2A 服务（按依赖顺序：weather/ticket 在前，order 最后）----
    {"name": "a2a_weather", "script": PROJECT_ROOT / "a2a_server" / "weather_server.py", "port": 5005},
    {"name": "a2a_ticket",  "script": PROJECT_ROOT / "a2a_server" / "ticket_server.py",  "port": 5006},
    {"name": "a2a_order",   "script": PROJECT_ROOT / "a2a_server" / "order_server.py",   "port": 5007},
]

# ===== 3. 工具函数 =====
def wait_port(host: str, port: int, timeout: float = 30.0) -> bool:
    """轮询等待端口可连接，超时返回 False。"""
    start = time.time()
    while time.time() - start < timeout:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def build_env() -> dict:
    """把项目根目录加入 PYTHONPATH，保证子进程能 import config、create_logger。"""
    env = os.environ.copy()
    root = str(PROJECT_ROOT)
    env["PYTHONPATH"] = root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONUNBUFFERED"] = "1"   # 日志实时刷盘，不积压
    env["PYTHONIOENCODING"] = "utf-8"  # ← 新增：强制子进程 stdout/stderr 用 UTF-8
    return env


def start_service(svc: dict, env: dict):
    """启动单个服务，stdout/stderr 重定向到 logs/<name>.log。"""
    log_path = LOG_DIR / f"{svc['name']}.log"
    log_file = open(log_path, "a", encoding="utf-8")
    log_file.write(f"\n{'='*60}\n启动 {svc['name']} @ {time.strftime('%Y-%m-%d %H:%M:%S')}\n{'='*60}\n")
    log_file.flush()

    kwargs = {
        "cwd": str(PROJECT_ROOT),
        "env": env,
        "stdout": log_file,
        "stderr": subprocess.STDOUT,
    }
    # Windows 下创建独立进程组，避免 Ctrl+C 只杀主进程、子进程变孤儿
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    proc = subprocess.Popen([PYTHON, str(svc["script"])], **kwargs)
    print(f"[启动] {svc['name']:12s} pid={proc.pid:6d}  {svc['script'].name}")
    return proc, log_file


def stop_process(proc: subprocess.Popen, name: str):
    """优雅终止进程，失败则强杀。"""
    if proc.poll() is not None:
        return
    print(f"[停止] {name} pid={proc.pid}")
    try:
        if sys.platform == "win32":
            # Windows 上 terminate() 不会连带子进程树，用 taskkill /T /F 兜底
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        else:
            proc.send_signal(signal.SIGINT)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
    except Exception as e:
        print(f"[停止] {name} 时出错: {e}")


# ===== 4. 主流程 =====
def main():
    env = build_env()
    running = []  # [(name, proc, log_file)]

    try:
        for svc in SERVICES:
            proc, log_file = start_service(svc, env)
            running.append((svc["name"], proc, log_file))

            print(f"[等待] {svc['name']} 端口 {svc['port']} 就绪 ...")
            if wait_port("127.0.0.1", svc["port"], timeout=30):
                print(f"[就绪] {svc['name']} 端口 {svc['port']} 可连接")
            else:
                print(f"[警告] {svc['name']} 端口 {svc['port']} 30s 内未就绪，继续启动后续服务")

        print(f"\n所有服务已启动。日志目录: {LOG_DIR}")
        print("按 Ctrl+C 停止所有服务。\n")

        # 监控循环：任一服务意外退出就打印退出码
        while True:
            time.sleep(2)
            for name, proc, log_file in running:
                code = proc.poll()
                if code is not None:
                    print(f"[退出] {name} 已退出，退出码={code}")
                    # 关闭日志句柄，避免累积
                    try:
                        log_file.close()
                    except Exception:
                        pass

    except KeyboardInterrupt:
        print("\n[中断] 收到 Ctrl+C，正在停止所有服务 ...")
    finally:
        # 逆序停止，先停 A2A 再停 MCP
        for name, proc, log_file in reversed(running):
            stop_process(proc, name)
            try:
                log_file.close()
            except Exception:
                pass
        print("[完成] 所有服务已停止。")


if __name__ == "__main__":
    main()