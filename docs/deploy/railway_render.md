# Deploying Orbit Mailroom on Render, Railway, or Fly.io

Platform-as-a-Service (PaaS) providers let you deploy Orbit Mailroom without managing Linux packages or security updates. However, Mailroom has **two critical requirements** that must be configured properly:

1. **A Persistent Disk / Volume** (Mandatory)
2. **An Always-On Service** (Free tiers that sleep are not suitable)

---

## ⚠️ Two Critical Requirements

### 1. Persistent Disk / Volume is Required
Orbit Mailroom stores all ticket audit history, conversation threads, and queue jobs in SQLite (`/app/data/emails.db`), and its semantic search index in ChromaDB (`/app/data/chroma_db`).
- **Without a persistent volume:** Every time your service restarts or redeploys, all tickets, knowledge embeddings, and conversation histories will be wiped clean.
- **Action:** Mount a persistent volume to `/app/data` (minimum 5 GB recommended).

### 2. Disable Auto-Sleep (Always-On Plan Required)
Many PaaS free tiers (e.g., Render free web service) put containers to sleep after 15 minutes without incoming HTTP traffic.
- **Problem:** If the container sleeps, Mailroom cannot poll IMAP inboxes, maintain an IDLE connection, or draft replies.
- **Action:** Use a paid/starter plan ($5–$7/mo) that keeps your background worker or web service running 24/7.

---

## Deploying on Railway

1. **Fork or Connect Repo:** In the Railway dashboard, create a new project and link `core-ctrl/orbit-mailroom`.
2. **Add a Persistent Volume:**
   - Go to your service **Settings** -> **Volumes**.
   - Add a volume with mount path: `/app/data`.
3. **Set Environment Variables:**
   - `EMAIL_ACCOUNT`: your support email address
   - `EMAIL_PASSWORD`: app-specific password
   - `AI_PROVIDER`: `openai` (or `groq`, `openrouter`)
   - `OPENAI_API_KEY`: `sk-...`
   - `AUTO_SEND`: `false` (keep false until verified)
   - `PORT`: `8080`
4. **Deploy:** Railway builds the multi-stage `Dockerfile` automatically and routes traffic to port 8080.

---

## Deploying on Render

1. **Create Web Service or Background Worker:**
   - Link your GitHub repo to Render.
   - Choose **Docker** runtime.
2. **Instance Type:** Choose **Starter** ($7/mo) or higher. Do NOT use the Free tier because it sleeps on idle.
3. **Attach Disk:**
   - Scroll to **Disks** -> **Add Disk**.
   - Name: `mailroom-data`
   - Mount Path: `/app/data`
   - Size: `5 GB` or larger.
4. **Environment Variables:**
   - Configure credentials matching `.env.example`.
5. **Health Check Path:** Set `/healthz`.

---

## Deploying on Fly.io

1. **Create App:**
   ```bash
   fly launch --no-deploy
   ```
2. **Create Persistent Volume:**
   ```bash
   fly volumes create mailroom_data --size 5 --region ord
   ```
3. **Configure `fly.toml`:**
   Ensure the `[mounts]` section points to `/app/data`:
   ```toml
   [mounts]
     source = "mailroom_data"
     destination = "/app/data"
   ```
4. **Set Secrets & Deploy:**
   ```bash
   fly secrets set EMAIL_ACCOUNT=... EMAIL_PASSWORD=... OPENAI_API_KEY=...
   fly deploy
   ```

---

## 🚫 Why Vercel and Netlify Are Not Suitable

> [!WARNING]
> **Do NOT deploy Orbit Mailroom to Vercel or Netlify.**
> - Vercel and Netlify run short-lived serverless functions designed for stateless frontend web requests (Next.js, static HTML).
> - They have no persistent disk storage for SQLite or ChromaDB.
> - They terminate execution after a few seconds and cannot run background queue worker loops or persistent IMAP connections.

