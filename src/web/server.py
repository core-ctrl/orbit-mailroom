"""
Lightweight Web Dashboard & Human Review Queue for Orbit Mailroom.

Runs on standard library http.server (Zero external dependencies).
"""

from __future__ import annotations
import sys
import json
import urllib.parse
try:
    from http.server import ThreadingHTTPServer as ServerClass
except ImportError:
    from http.server import HTTPServer as ServerClass
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict

from src.utils.config_loader import ConfigLoader
from src.utils.database import DatabaseManager
from src.excel.excel_manager import ExcelManager
from src.queue.job_queue import JobQueue
from src.response.factory import get_email_sender
from src.utils.shutdown import shutdown_coordinator

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Orbit Mailroom — Review Queue</title>
  <style>
    :root {
      --bg: #0f172a; --card: #1e293b; --border: #334155;
      --text: #f8fafc; --muted: #94a3b8; --accent: #38bdf8;
      --success: #22c55e; --warning: #eab308; --danger: #ef4444;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); padding: 24px; line-height: 1.5; }
    .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px; border-bottom: 1px solid var(--border); padding-bottom: 16px; }
    .header h1 { font-size: 24px; font-weight: 700; color: var(--accent); }
    .stats-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 16px; margin-bottom: 24px; }
    .stat-card { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 16px; }
    .stat-card .label { font-size: 13px; color: var(--muted); text-transform: uppercase; font-weight: 600; }
    .stat-card .value { font-size: 28px; font-weight: 700; margin-top: 4px; }
    .main-grid { display: grid; grid-template-columns: 420px 1fr; gap: 24px; }
    .tickets-pane { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 16px; max-height: calc(100vh - 220px); overflow-y: auto; }
    .ticket-item { padding: 14px; border-radius: 6px; border: 1px solid var(--border); margin-bottom: 12px; cursor: pointer; transition: 0.2s; background: #131d31; }
    .ticket-item:hover, .ticket-item.active { border-color: var(--accent); background: #1a2744; }
    .ticket-item .subject { font-weight: 600; font-size: 15px; margin-bottom: 4px; }
    .ticket-item .meta { font-size: 13px; color: var(--muted); display: flex; justify-content: space-between; }
    .badge { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }
    .badge-review { background: #854d0e; color: #fef08a; }
    .badge-approved { background: #14532d; color: #bbf7d0; }
    .badge-escalated { background: #7f1d1d; color: #fecaca; }
    .details-pane { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 24px; display: flex; flex-direction: column; gap: 16px; }
    .field-label { font-size: 12px; font-weight: 700; color: var(--muted); text-transform: uppercase; margin-bottom: 4px; }
    .box { background: #0f172a; border: 1px solid var(--border); border-radius: 6px; padding: 14px; font-size: 14px; white-space: pre-wrap; }
    textarea { width: 100%; height: 200px; background: #0f172a; border: 1px solid var(--border); border-radius: 6px; color: var(--text); padding: 12px; font-family: monospace; font-size: 13px; resize: vertical; }
    .btn-group { display: flex; gap: 12px; margin-top: 8px; }
    button { padding: 10px 18px; border-radius: 6px; border: none; font-weight: 600; font-size: 13px; cursor: pointer; transition: 0.15s; }
    .btn-approve { background: var(--success); color: #fff; }
    .btn-approve:hover { opacity: 0.9; }
    .btn-save { background: var(--accent); color: #000; }
    .btn-reject { background: var(--danger); color: #fff; }
    .runtime-banner {
      background: #1e293b;
      border: 1px solid #38bdf8;
      border-left: 4px solid #38bdf8;
      border-radius: 6px;
      padding: 12px 16px;
      margin-bottom: 20px;
      font-size: 13px;
      color: #f8fafc;
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .runtime-banner a {
      color: #38bdf8;
      text-decoration: underline;
      font-weight: 600;
      margin-left: 4px;
    }
    .runtime-banner a:hover {
      color: #7dd3fc;
    }
    .status-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 12px;
      font-weight: 600;
    }
  </style>
</head>
<body>
  <div class="runtime-banner" id="runtime-notice">
    <span style="font-size: 18px;">⚡</span>
    <span><strong>Running locally:</strong> Mailroom only reads and answers email while this machine is running and awake. When your computer sleeps or closes, email processing pauses. <a href="https://github.com/core-ctrl/orbit-mailroom/blob/main/docs/deploy/vps.md" target="_blank">Deploy to an always-on server for 24/7 operation →</a></span>
  </div>

  <div class="header">
    <h1>🛰️ Orbit Mailroom — Review & Approval Queue</h1>
    <div style="display: flex; align-items: center; gap: 8px;">
      <span class="status-pill" id="engine-status" style="background: #14532d; color: #bbf7d0;">● Engine: Active</span>
      <span class="status-pill" id="last-checked" style="background: #1e293b; color: var(--muted); border: 1px solid var(--border);">Checked: Just now</span>
      <a href="/api/export?format=excel" class="btn-approve" style="text-decoration: none; padding: 6px 12px; font-size: 12px;">📥 Excel</a>
      <a href="/api/export?format=csv" class="btn-save" style="text-decoration: none; padding: 6px 12px; font-size: 12px;">📥 CSV</a>
      <span class="badge badge-review">Safe Mode Active</span>
    </div>
  </div>

  <div class="stats-grid" id="stats">
    <div class="stat-card"><div class="label">Total Tickets</div><div class="value" id="stat-total">-</div></div>
    <div class="stat-card"><div class="label">Needs Review</div><div class="value" id="stat-review">-</div></div>
    <div class="stat-card"><div class="label">Approved / Sent</div><div class="value" id="stat-approved">-</div></div>
    <div class="stat-card"><div class="label">Escalated</div><div class="value" id="stat-escalated">-</div></div>
  </div>

  <div class="main-grid">
    <div class="tickets-pane" id="tickets-list">
      <div style="color: var(--muted); text-align: center; padding: 20px;">Loading tickets...</div>
    </div>

    <div class="details-pane" id="ticket-details">
      <div style="color: var(--muted); text-align: center; margin-top: 100px;">Select a ticket from the left queue to review and approve.</div>
    </div>
  </div>

  <script>
    let tickets = [];
    let currentTicket = null;

    async function loadData() {
      try {
        const statsRes = await fetch('/api/stats');
        const stats = await statsRes.json();
        document.getElementById('stat-total').textContent = stats.total_tickets || 0;
        document.getElementById('stat-review').textContent = stats.needs_review || 0;
        document.getElementById('stat-approved').textContent = (stats.approved || 0) + (stats.sent || 0);
        document.getElementById('stat-escalated').textContent = stats.escalated || 0;

        if (stats.last_checked) {
          const d = new Date(stats.last_checked);
          document.getElementById('last-checked').textContent = 'Checked: ' + d.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
        }

        const ticketsRes = await fetch('/api/tickets');
        tickets = await ticketsRes.json();
        renderTickets();
      } catch (err) {
        console.error('Failed to load dashboard data:', err);
        document.getElementById('engine-status').textContent = '● Engine: Offline';
        document.getElementById('engine-status').style.background = '#7f1d1d';
        document.getElementById('engine-status').style.color = '#fecaca';
      }
    }

    function renderTickets() {
      const list = document.getElementById('tickets-list');
      if (!tickets.length) {
        list.innerHTML = '<div style="color: var(--muted); text-align: center; padding: 20px;">No tickets found.</div>';
        return;
      }
      list.innerHTML = tickets.map(t => `
        <div class="ticket-item ${currentTicket && currentTicket.email_id === t.email_id ? 'active' : ''}" onclick="selectTicket('${t.email_id}')">
          <div class="subject">${escapeHtml(t.subject || 'Support Ticket')}</div>
          <div class="meta">
            <span>${escapeHtml(t.sender || 'Unknown')}</span>
            <span class="badge ${getBadgeClass(t.status)}">${t.status}</span>
          </div>
        </div>
      `).join('');
    }

    function selectTicket(id) {
      currentTicket = tickets.find(t => t.email_id === id);
      renderTickets();
      if (!currentTicket) return;

      const pane = document.getElementById('ticket-details');
      pane.innerHTML = `
        <div style="display: flex; justify-content: space-between; align-items: center;">
          <h2>${escapeHtml(currentTicket.subject)}</h2>
          <span class="badge ${getBadgeClass(currentTicket.status)}">${currentTicket.status}</span>
        </div>
        <div>
          <div class="field-label">Sender & Company</div>
          <div><strong>${escapeHtml(currentTicket.sender)}</strong> &bull; ${escapeHtml(currentTicket.company_name || 'Individual')}</div>
        </div>
        <div>
          <div class="field-label">Extracted Requirement & Category</div>
          <div class="box">${escapeHtml(currentTicket.requirement || currentTicket.subject)}</div>
        </div>
        <div>
          <div class="field-label">Knowledge Base Citations</div>
          <div style="font-size: 13px; color: var(--accent);">${escapeHtml(currentTicket.citations || 'General Knowledge')}</div>
        </div>
        <div>
          <div class="field-label">AI Response Draft (Editable)</div>
          <textarea id="draft-input">${escapeHtml(currentTicket.response_draft || '')}</textarea>
        </div>
        <div class="btn-group">
          <button class="btn-approve" onclick="updateStatus('APPROVED')">✓ Approve Draft</button>
          <button class="btn-save" onclick="saveDraft()">💾 Save Edits</button>
          <button class="btn-reject" onclick="updateStatus('REJECTED')">✕ Reject</button>
        </div>
      `;
    }

    async function updateStatus(status) {
      if (!currentTicket) return;
      const draft = document.getElementById('draft-input').value;
      await fetch(`/api/tickets/${encodeURIComponent(currentTicket.email_id)}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status, draft })
      });
      loadData();
    }

    async function saveDraft() {
      if (!currentTicket) return;
      const draft = document.getElementById('draft-input').value;
      await fetch(`/api/tickets/${encodeURIComponent(currentTicket.email_id)}/status`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status: currentTicket.status, draft })
      });
      alert('Draft saved successfully!');
      loadData();
    }

    function getBadgeClass(status) {
      if (status === 'APPROVED' || status === 'SENT') return 'badge-approved';
      if (status === 'ESCALATED') return 'badge-escalated';
      return 'badge-review';
    }

    function escapeHtml(str) {
      return (str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    }

    loadData();
  </script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    db: DatabaseManager
    queue: JobQueue
    config: Dict[str, Any] = {}

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(DASHBOARD_HTML.encode("utf-8"))
        elif parsed.path == "/healthz":
            # Health check endpoint for containers, orchestrators, and uptime probes.
            # Never requires password authentication.
            db_connected = False
            try:
                if hasattr(self, "db") and self.db is not None:
                    db_connected = bool(self.db.ping())
            except Exception:
                db_connected = False

            # Check if caller is local/internal or presents auth
            client_ip = ""
            if hasattr(self, "client_address") and self.client_address:
                client_ip = self.client_address[0]

            headers = getattr(self, "headers", {}) or {}
            forwarded = headers.get("X-Forwarded-For") or headers.get("X-Real-IP")
            auth_header = headers.get("Authorization") or ""
            is_localhost = client_ip in ("127.0.0.1", "::1", "localhost", "testclient") and not forwarded

            if is_localhost or auth_header:
                # Detailed diagnostic info for localhost or authenticated operators
                q_stats = self.queue.get_queue_stats() if hasattr(self, "queue") and self.queue else {}
                cfg = getattr(self, "config", {})
                ai_cfg = cfg.get("ai", {})
                email_cfg = cfg.get("email", {})
                ai_configured = bool(ai_cfg.get("model") or ai_cfg.get("provider"))
                email_configured = bool(email_cfg.get("username") or email_cfg.get("source") == "json")

                payload = {
                    "status": "ok" if db_connected else "unavailable",
                    "version": cfg.get("app", {}).get("version", "1.2.0"),
                    "database": "connected" if db_connected else "unreachable",
                    "queue": q_stats,
                    "ai_configured": ai_configured,
                    "email_configured": email_configured,
                    "safe_mode": not cfg.get("safety", {}).get("auto_send", False),
                }
            else:
                # Minimal public response to avoid leaking internal operational details
                payload = {
                    "status": "ok" if db_connected else "unavailable",
                }

            self.send_response(200 if db_connected else 503)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode("utf-8"))
        elif parsed.path == "/api/queue":
            q_stats = self.queue.get_queue_stats() if hasattr(self, "queue") and self.queue else {}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(q_stats).encode("utf-8"))
        elif parsed.path == "/api/stats":
            stats = self.db.get_stats() if hasattr(self, "db") and self.db else {}
            from datetime import datetime
            stats["engine_status"] = "online"
            stats["last_checked"] = datetime.now().isoformat()
            if hasattr(self, "queue") and self.queue:
                stats["queue"] = self.queue.get_queue_stats()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(stats).encode("utf-8"))
        elif parsed.path == "/api/tickets":
            tickets = self.db.get_all_tickets()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(tickets).encode("utf-8"))
        elif parsed.path == "/api/export":
            query = urllib.parse.parse_qs(parsed.query)
            fmt = query.get("format", ["excel"])[0].lower()
            excel = ExcelManager()
            if fmt == "csv":
                filepath = excel.export_to_csv(self.db)
                mimetype = "text/csv"
            else:
                filepath = excel.export_from_db(self.db)
                mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            
            with open(filepath, "rb") as f:
                data = f.read()

            self.send_response(200)
            self.send_header("Content-Type", mimetype)
            self.send_header("Content-Disposition", f'attachment; filename="{Path(filepath).name}"')
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        parts = parsed.path.strip("/").split("/")
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "tickets" and parts[3] == "status":
            email_id = urllib.parse.unquote(parts[2])
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body.decode("utf-8")) if body else {}

            new_status = data.get("status", "NEEDS_REVIEW")
            new_draft = data.get("draft")

            self.db.update_ticket_status(email_id, new_status, new_draft)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"success": True}).encode("utf-8"))
        elif len(parts) == 3 and parts[0] == "api" and parts[1] == "queue" and parts[2] == "retry":
            retried = self.queue.retry_all_failed() if hasattr(self, "queue") and self.queue else 0
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"success": True, "retried": retried}).encode("utf-8"))
        elif len(parts) == 3 and parts[0] == "api" and parts[1] == "webhook" and parts[2] == "email":
            import time
            length = int(self.headers.get("Content-Length", 0))
            raw_body = self.rfile.read(length)
            try:
                data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except Exception:
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Invalid JSON body"}).encode("utf-8"))
                return

            sender = data.get("sender") or data.get("from") or data.get("From") or ""
            subject = data.get("subject") or data.get("Subject") or ""
            body = (
                data.get("body")
                or data.get("text")
                or data.get("stripped-text")
                or data.get("body-plain")
                or data.get("html")
                or ""
            )
            email_id = (
                data.get("id")
                or data.get("message_id")
                or data.get("Message-ID")
                or data.get("Message-Id")
                or f"webhook-{int(time.time()*1000)}"
            )

            if not subject and not body:
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Missing required fields: subject or body"}).encode("utf-8"))
                return

            raw_email = {
                "id": str(email_id),
                "sender": str(sender),
                "subject": str(subject),
                "body": str(body),
                "message_id": str(email_id),
                "in_reply_to": data.get("in_reply_to") or data.get("In-Reply-To"),
                "references": data.get("references") or data.get("References"),
                "source": "webhook",
            }

            if hasattr(self, "queue") and self.queue:
                enqueued = self.queue.enqueue(raw_email)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(
                    json.dumps({
                        "status": "enqueued" if enqueued else "duplicate",
                        "email_id": str(email_id),
                    }).encode("utf-8")
                )
            else:
                self.send_response(503)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Queue service unavailable"}).encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()


def start_dashboard(port: int = 8080, config_path: str = "config/config.yaml") -> None:
    """Start the HTTP Review Queue Dashboard."""
    config = ConfigLoader(config_path).config
    db = DatabaseManager(config["output"]["database_path"])
    db.init()
    queue = JobQueue(config["output"]["database_path"])

    DashboardHandler.db = db
    DashboardHandler.queue = queue
    DashboardHandler.config = config
    server = ServerClass(("0.0.0.0", port), DashboardHandler)

    def _shutdown() -> None:
        print("\nShutting down dashboard server...")
        if queue:
            queue.requeue_in_flight_jobs()
        try:
            server.shutdown()
        except Exception:
            pass
        try:
            server.server_close()
        except Exception:
            pass

    shutdown_coordinator.register(_shutdown, name="DashboardServer")
    shutdown_coordinator.install_signal_handlers()

    print(f"\n🚀 Orbit Mailroom Dashboard running at: http://localhost:{port}")
    print("Press Ctrl+C to stop the dashboard server.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard server.")
        _shutdown()


if __name__ == "__main__":
    start_dashboard()

