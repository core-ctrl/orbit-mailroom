import time
import threading
import urllib.request
import pytest
from src.web.server import ServerClass, DashboardHandler
from src.utils.database import DatabaseManager


def test_dashboard_concurrent_requests(tmp_path):
    """Verify that ThreadingHTTPServer serves concurrent requests without blocking."""
    db_path = str(tmp_path / "test_threaded.db")
    db = DatabaseManager(db_path)
    db.init()

    DashboardHandler.db = db
    # Bind to localhost on an ephemeral port (0)
    server = ServerClass(("127.0.0.1", 0), DashboardHandler)
    host, port = server.server_address

    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()

    time.sleep(0.2)  # Give server a moment to start

    def make_request():
        url = f"http://{host}:{port}/api/stats"
        req = urllib.request.urlopen(url, timeout=5)
        assert req.status == 200
        data = req.read()
        assert b"total_tickets" in data

    threads = [threading.Thread(target=make_request) for _ in range(5)]
    start = time.time()
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
    elapsed = time.time() - start

    server.shutdown()
    server.server_close()

    # 5 concurrent requests should complete nearly instantaneously
    assert elapsed < 3.0

