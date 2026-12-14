# -*- coding: utf-8 -*-
"""web/server.py 端口独占：同一端口只允许一个服务；第二次启动必须明确报错退出。"""
import os
import pathlib
import socket
import subprocess
import sys
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVER = ROOT / "web" / "server.py"


def _free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _env():
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    return env


class TestServerPortExclusive(unittest.TestCase):
    def test_second_start_fails_with_clear_error(self):
        port = _free_port()
        first = subprocess.Popen(
            [sys.executable, str(SERVER), "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(ROOT), env=_env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def stop_first():
            if first.poll() is None:
                first.kill()
            try:
                first.wait(timeout=10)
            except Exception:  # noqa: BLE001
                pass
            for pipe in (first.stdout, first.stderr):
                try:
                    pipe.close()
                except Exception:  # noqa: BLE001
                    pass

        self.addCleanup(stop_first)
        # 等服务真正监听
        deadline = time.time() + 15
        ready = False
        while time.time() < deadline:
            if first.poll() is not None:
                break
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    ready = True
                    break
            except OSError:
                time.sleep(0.15)
        self.assertTrue(ready, "first server did not start listening")
        # 第二次启动同一端口：必须失败（退出码 2）并给出明确信息
        second = subprocess.run(
            [sys.executable, str(SERVER), "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(ROOT), env=_env(), capture_output=True, timeout=20)
        out = (second.stdout + second.stderr).decode("utf-8", errors="replace")
        self.assertEqual(second.returncode, 2, out)
        self.assertIn("PORT_IN_USE", out)
        self.assertIn("已被占用", out)
        self.assertIn("同一端口只允许一个", out)
        self.assertIn("不会自动结束其他进程", out)
        self.assertTrue(first.poll() is None, "first server should still be running")

    def test_port_occupied_by_foreign_socket_fails(self):
        port = _free_port()
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", port))
        blocker.listen(1)
        self.addCleanup(blocker.close)
        res = subprocess.run(
            [sys.executable, str(SERVER), "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(ROOT), env=_env(), capture_output=True, timeout=20)
        out = (res.stdout + res.stderr).decode("utf-8", errors="replace")
        self.assertEqual(res.returncode, 2, out)
        self.assertIn("PORT_IN_USE", out)

    def test_start_ui_bat_reports_failure_without_killing(self):
        bat = (ROOT / "web" / "start_ui.bat").read_text(encoding="utf-8")
        self.assertIn("--port %PORT%", bat)
        self.assertIn("if errorlevel 1", bat)
        self.assertIn("启动失败", bat)
        self.assertIn("不会自动结束其他进程", bat)
        self.assertNotIn("taskkill", bat.lower())
        self.assertNotIn("wmic", bat.lower())
        self.assertNotIn("kill", bat.lower())

    def test_main_returns_2_on_port_error_without_network(self):
        # 端口占用时 main() 在绑定阶段返回 2（不启动 serve_forever）
        port = _free_port()
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", port))
        s.listen(1)
        self.addCleanup(s.close)
        r = subprocess.run(
            [sys.executable, "-c",
             "import sys; sys.argv=['server.py','--port','%d']; "
             "import web.server as s; raise SystemExit(s.main())" % port],
            cwd=str(ROOT), env=_env(), capture_output=True, timeout=20)
        out = (r.stdout + r.stderr).decode("utf-8", errors="replace")
        self.assertEqual(r.returncode, 2, out)
        self.assertIn("PORT_IN_USE", out)


if __name__ == "__main__":
    unittest.main()
