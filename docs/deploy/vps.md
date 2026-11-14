# Deploying Orbit Mailroom on a VPS (Recommended for 24/7)

Hosting Orbit Mailroom on a Virtual Private Server (VPS) is the **recommended approach for 24/7 production use**. It gives you full control over uptime, is cost-effective ($4–$10/month), and supports Docker Compose out of the box.

---

## Recommended VPS Providers

- **Hetzner Cloud** (CX22 / CPX11 — great European/US pricing, ~$4/mo)
- **DigitalOcean** (Basic Droplet with Docker — ~$6/mo)
- **Linode / Akamai** (Nanode / 2GB Shared Linode — ~$5–$12/mo)
- **Oracle Cloud Free Tier** (Always-Free ARM Compute — 4 OCPUs, 24GB RAM — $0)

---

## ⚠️ Persistent Storage Requirement

> [!IMPORTANT]
> Orbit Mailroom relies on local SQLite (`data/emails.db`) for ticket state, review queues, and conversation threads, plus ChromaDB (`data/chroma_db/`) for knowledge retrieval.
>
> On a VPS, your server's root disk persists by default. When using Docker, **persistent named volumes** (`orbit_mailroom_data`, `orbit_mailroom_config`, `orbit_mailroom_logs`) ensure your database and vector index are preserved across container updates and restarts.

---

## Quickstart: Docker Compose Deployment

### 1. Provision your VPS and install Docker
SSH into your clean Ubuntu 22.04 or 24.04 server and install Docker with Docker Compose:

```bash
# Update and install Docker
sudo apt-get update
sudo apt-get install -y ca-certificates curl gnupg
curl -fsSL https://get.docker.com | sudo sh

# Verify installation
docker compose version
```

### 2. Clone Orbit Mailroom
```bash
git clone https://github.com/core-ctrl/orbit-mailroom.git
cd orbit-mailroom
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` and fill in your email and AI credentials:

```bash
cp .env.example .env
nano .env
```

Key environment variables:
```env
# Email (IMAP / SMTP)
EMAIL_ACCOUNT=support@yourdomain.com
EMAIL_PASSWORD=your_app_specific_password

# AI Provider (e.g. OpenAI or Ollama)
AI_PROVIDER=openai
OPENAI_API_KEY=sk-...your-key...

# Safe by default
AUTO_SEND=false
```

### 4. Launch with Docker Compose

**Option A: Cloud AI (OpenAI / Anthropic / Groq)**
```bash
docker compose up -d
```

**Option B: Bundled Local Ollama (100% Offline AI on VPS)**
```bash
docker compose --profile local up -d
# Pull desired model into container
docker exec -it orbit-mailroom-ollama ollama pull llama3.2:1b
```

**Option C: Production HTTPS with Caddy Reverse Proxy**
```bash
# Edit Caddyfile with your domain:
# replace {$DOMAIN:localhost} or set DOMAIN=mailroom.yourdomain.com in .env
docker compose --profile proxy up -d
```

### 5. Check Health & Logs
```bash
# Check container health status
docker ps

# Check logs in real-time
docker compose logs -f mailroom

# Probe healthcheck endpoint
curl http://127.0.0.1:8080/healthz
```

---

## Why Serverless (Vercel, Netlify) is NOT Supported

> [!WARNING]
> **Vercel and Netlify are not suitable for Orbit Mailroom.**
> - Serverless platforms run short-lived, ephemeral execution functions that terminate after 10–60 seconds.
> - They provide no persistent local disk for SQLite and ChromaDB vector embeddings.
> - They cannot maintain long-lived background workers or persistent IMAP IDLE connections.
>
> For 24/7 reliability, run Mailroom on an always-on server (VPS, PaaS container, or home server).

