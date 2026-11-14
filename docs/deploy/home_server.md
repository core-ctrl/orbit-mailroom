# Deploying Orbit Mailroom on a Home Server or Raspberry Pi

Running Orbit Mailroom on a dedicated home server (Raspberry Pi 4/5, Intel NUC, Beelink mini PC, or repurposed old desktop) is a great choice for hobbyists, freelancers, and privacy-sensitive homelab users who want 24/7 automation without monthly cloud hosting fees.

---

## Hardware Requirements

- **Device:** Raspberry Pi 4 (4GB or 8GB), Raspberry Pi 5, or any x86_64 mini PC.
- **Storage:** High-endurance microSD card, USB 3.0 SSD, or NVMe drive (minimum 16GB free).
- **Operating System:** Raspberry Pi OS 64-bit, Ubuntu Server, Debian 12, or Alpine Linux.
- **Architecture:** Orbit Mailroom's Dockerfile natively builds for both `linux/arm64` (Apple Silicon & Raspberry Pi) and `linux/amd64`.

---

## 1. Install Docker & Docker Compose

On your Raspberry Pi or Linux home server:

```bash
# Install Docker via convenience script
curl -fsSL https://get.docker.com | sudo sh

# Add your user to the docker group
sudo usermod -aG docker $USER
newgrp docker

# Verify Docker version
docker compose version
```

---

## 2. Clone and Configure Mailroom

```bash
git clone https://github.com/core-ctrl/orbit-mailroom.git
cd orbit-mailroom

cp .env.example .env
nano .env
```

---

## 3. Run with Automatic Restart

Orbit Mailroom's `docker-compose.yml` includes `restart: unless-stopped`. This ensures the container starts automatically when your home server boots or recovers from a power outage:

```bash
docker compose up -d
```

### Local AI Inference on Homelab:
If your home server has 8GB+ RAM, you can run Ollama locally on the same machine:
```bash
docker compose --profile local up -d
docker exec -it orbit-mailroom-ollama ollama pull llama3.2:1b
```

---

## 4. Remote Access to the Web Review Queue

By default, Orbit Mailroom's web dashboard binds safely to `127.0.0.1:8080`. To access the Review Queue securely from your phone or laptop outside your home network, consider:

1. **Tailscale (Recommended):** Install Tailscale on your home server and your laptop/phone to access `http://<tailscale-ip>:8080` securely without port forwarding.
2. **Cloudflare Tunnel:** Expose the web review queue behind Cloudflare Zero Trust authentication.
3. **Local LAN Access:** Edit `docker-compose.yml` to bind to `0.0.0.0:8080` if accessing strictly within your private home Wi-Fi network.

---

## 5. Important Homelab Considerations

- **Power & Sleep Settings:** Ensure your server's OS does not enter sleep or hibernation mode (`sudo systemctl mask sleep.target suspend.target hibernate.target`).
- **Disk Endurance:** If using a Raspberry Pi on a standard microSD card, consider logging to an SSD or using a High Endurance card, as SQLite and ChromaDB write logs and embeddings to disk.
- **Not for Serverless:** Never try running this on Vercel or Netlify; home servers provide the persistent local storage and continuous process execution that serverless architectures lack.

