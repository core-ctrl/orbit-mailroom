"""
Lightweight Web Dashboard & Human Review Queue for Open Support Desk.

Runs on standard library http.server (Zero external dependencies).
"""

from __future__ import annotations
import json
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from typing import Any, Dict

from src.utils.config_loader import ConfigLoader
from src.utils.database import DatabaseManager
from src.response.factory import get_email_sender

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Open Support Desk — Review Queue</title>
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
  </style>
</head>
<body>
  <div class="header">
    <h1>🛡️ Open Support Desk — Review & Approval Queue</h1>
    <div><span class="badge badge-review">Safe by Default Mode Active</span></div>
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
      const statsRes = await fetch('/api/stats');
      const stats = await statsRes.json();
      document.getElementById('stat-total').textContent = stats.total_tickets || 0;
      document.getElementById('stat-review').textContent = stats.needs_review || 0;
      document.getElementById('stat-approved').textContent = (stats.approved || 0) + (stats.sent || 0);
      document.getElementById('stat-escalated').textContent = stats.escalated || 0;

      const ticketsRes = await fetch('/api/tickets');
      tickets = await ticketsRes.json();
      renderTickets();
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

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(DASHBOARD_HTML.encode("utf-8"))
        elif parsed.path == "/api/stats":
            stats = self.db.get_stats()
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
        else:
            self.send_response(404)
            self.end_headers()


def start_dashboard(port: int = 8080, config_path: str = "config/config.yaml") -> None:
    """Start the HTTP Review Queue Dashboard."""
    config = ConfigLoader(config_path).config
    db = DatabaseManager(config["output"]["database_path"])
    db.init()

    DashboardHandler.db = db
    server = HTTPServer(("0.0.0.0", port), DashboardHandler)
    print(f"\n🚀 Open Support Desk Dashboard running at: http://localhost:{port}")
    print("Press Ctrl+C to stop the dashboard server.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard server.")
        server.server_close()


if __name__ == "__main__":
    start_dashboard()
