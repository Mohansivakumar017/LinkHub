# Oracle Cloud Free Tier deployment

This is the recommended low-cost deployment for the complete LinkHub Compose
stack. Oracle's Always Free Ampere A1 shape provides 2 OCPUs and 12 GB RAM,
which is sufficient for PostgreSQL, Redis, the API, workers, scheduler,
frontend, Prometheus, Grafana, and Alertmanager.

Oracle also offers a public IPv4 address and 200 GB of combined Always Free
block volume storage. Use the VM in the tenancy home region and keep the boot
volume at or below the Always Free allocation. Capacity can be unavailable;
retrying a different availability domain is often required.

## Provision the VM

1. Create an Oracle Ampere A1 VM in the home region.
2. Choose Ubuntu 24.04 ARM64 or an equivalent supported Ubuntu ARM64 image.
3. Allocate 2 OCPUs and 12 GB RAM.
4. Use 50 GB boot volume initially.
5. Add your SSH public key.
6. Attach a public IPv4 address.
7. In the OCI Security List, allow inbound TCP 22, 80, and 443 from the
   internet. Restrict TCP 22 to your current public IP when possible.

Do not expose PostgreSQL, Redis, the API, Prometheus, Grafana, or Alertmanager
ports publicly.

## Install Docker

On the VM:

```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
echo "deb [arch=arm64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
newgrp docker
docker run --rm arm64v8/hello-world
```

Create a 2 GB swap file for build and startup bursts:

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## Configure the application

Clone the repository, copy the production environment template, and replace
every secret and public hostname:

```bash
git clone https://github.com/Mohansivakumar017/LinkHub.git
cd LinkHub
cp backend/.env.production.example backend/.env.production
chmod 600 backend/.env.production
```

Set `PUBLIC_DOMAIN`, `PUBLIC_BASE_URL`, `CORS_ORIGINS`,
`PLATFORM_ADMIN_EMAILS`, SMTP settings, database credentials, Redis credentials,
JWT secret, Grafana password, and `ALERT_EMAIL_TO`. `PUBLIC_BASE_URL` and
`CORS_ORIGINS` must use `https://` and the final domain.

Point the domain's DNS A record at the VM public IPv4 address before the first
start. Until the domain is available, use SSH port forwarding for validation:

```bash
ssh -L 8080:127.0.0.1:8080 ubuntu@<VM_PUBLIC_IP>
```

## Start with automatic TLS

Set the domain before starting the edge proxy:

```bash
export PUBLIC_DOMAIN=app.example.com
scripts/production-up.sh backend/.env.production
docker compose \
  --env-file backend/.env.production \
  -f docker-compose.yml \
  -f docker-compose.production.yml \
  -f docker-compose.edge.yml \
  up -d --build
scripts/production-verify.sh backend/.env.production
```

The Caddy edge container terminates HTTPS and proxies to the frontend on
`127.0.0.1:8080`. Caddy obtains and renews certificates after DNS resolves and
ports 80/443 are reachable.

Before a public release, check:

```bash
curl --fail https://app.example.com/api/v1/health
docker compose ps
docker compose logs --no-color --tail=200
```

## Backups

The VM disk is not durable off-host backup storage. Schedule and copy PostgreSQL
and media backups outside the VM. The repository scripts are:

```bash
BACKUP_DIR=/var/lib/linkhub-backups scripts/backup-postgres.sh
BACKUP_DIR=/var/lib/linkhub-backups scripts/backup-media.sh
```

Set `COMPOSE_ENV_FILE=backend/.env.production` when using the production
overlay. Test both restore scripts periodically in an isolated environment.
