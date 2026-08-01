# Deploying to production (free, all features)

This deploys the **full stack** — Django, Celery worker, Postgres, Redis, Chroma,
and the React frontend — to a free-forever server with automatic HTTPS. Nothing is
removed or simplified.

**Target:** an Oracle Cloud "Always Free" VM + a free DuckDNS subdomain + Caddy for TLS.

---

## Phase 2 — Create the free server & domain

### 2.1  Oracle Cloud account
1. Sign up at https://signup.oraclecloud.com (a card is needed for identity
   verification — you are **not** charged; the resources below are Always Free).
2. Pick a home region near you.

### 2.2  Create the VM (Always Free)
1. Console → **Compute → Instances → Create instance**.
2. **Image:** Canonical **Ubuntu 22.04**.
3. **Shape:** click **Change shape → Ampere (ARM)** → `VM.Standard.A1.Flex`.
   Set **2 OCPU / 12 GB RAM** (comfortably within the free allowance).
   - If ARM says "out of capacity", try again later / another availability domain,
     or use `VM.Standard.E2.1.Micro` (AMD, always available, but only 1 GB RAM —
     tighter; ARM is strongly preferred for this stack).
4. **SSH keys:** choose **Generate a key pair for me** and **download both keys**.
   Keep the private key safe — it's how you log in.
5. Create. Note the instance's **public IP address**.

### 2.3  Open the firewall (ports 80 + 443)
Oracle blocks inbound traffic by default in two places:
- **Security List:** VCN → your subnet → Security List → add **Ingress Rules**:
  source `0.0.0.0/0`, TCP, destination ports **80** and **443**.
- **On the VM** (run after you SSH in, step 3.1):
  ```bash
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
  sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
  sudo netfilter-persistent save
  ```

### 2.4  Free subdomain (DuckDNS)
1. Go to https://www.duckdns.org, sign in (GitHub/Google).
2. Create a subdomain, e.g. `your-name` → gives `your-name.duckdns.org`.
3. Set its IP to your VM's **public IP** and **Update**.

---

## Phase 3 — Deploy

### 3.1  Connect to the VM
```bash
ssh -i /path/to/your-private-key ubuntu@<VM_PUBLIC_IP>
```

### 3.2  Install Docker
```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git
sudo usermod -aG docker $USER
newgrp docker
```

### 3.3  Get the code
```bash
git clone https://github.com/Samikshatiwary/Incident-Diagnosis-Agent.git
cd Incident-Diagnosis-Agent
```

### 3.4  Create the production env
```bash
cp deploy/.env.example deploy/.env
python3 -c "import secrets; print(secrets.token_urlsafe(64))"   # a Django secret key
nano deploy/.env
```
Fill in: `SITE_ADDRESS`, `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` (all your
DuckDNS domain), a strong `DJANGO_SECRET_KEY`, a strong `POSTGRES_PASSWORD`, your
real `GEMINI_API_KEY`, and strong webhook secrets.

### 3.5  Build & start the stack
```bash
docker compose -f docker-compose.prod.yml --env-file deploy/.env up -d --build
```
First build takes several minutes (ARM image builds). Check status:
```bash
docker compose -f docker-compose.prod.yml ps
```

### 3.6  Generate the sample repo + seed the knowledge base
```bash
docker compose -f docker-compose.prod.yml exec web python /sample_buggy_app/build_repo.py
docker compose -f docker-compose.prod.yml exec web python manage.py seed_vector_store
```

### 3.7  Create your admin login
```bash
docker compose -f docker-compose.prod.yml exec web python manage.py createsuperuser
```

### 3.8  Go live
Open **https://your-name.duckdns.org** — Caddy fetches a Let's Encrypt certificate
automatically on first request (give it ~30 seconds). Your project is live. 🎉

---

## Operations

| Task | Command (from the repo dir on the VM) |
|---|---|
| View logs | `docker compose -f docker-compose.prod.yml logs -f web worker` |
| Restart | `docker compose -f docker-compose.prod.yml restart web worker` |
| Update after a git push | `git pull && docker compose -f docker-compose.prod.yml up -d --build` |
| Stop everything | `docker compose -f docker-compose.prod.yml down` |

## Notes
- **Cost:** the VM, Postgres/Redis/Chroma containers, DuckDNS, and Let's Encrypt
  certs are all free. The only external service is the Gemini **free** API tier.
- **Public access + Gemini quota:** anyone can submit incidents, which consumes your
  Gemini free-tier daily quota. No money is at risk (free tier), but heavy use may
  hit the daily limit and show 429s until it resets. Add rate limiting or basic auth
  later if that becomes a problem.
