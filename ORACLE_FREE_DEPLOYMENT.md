# Oracle Always Free deployment

This deployment runs Django in Docker on an Oracle Always Free Compute VM and
uses the Neon PostgreSQL database already provisioned for this project. The
database keeps rentals and payments durable when the VM or app container restarts.

## 1. Create the free VM

Create an Oracle Cloud Free Tier account and provision an **Always Free** Ampere
A1 Ubuntu ARM64 VM. The Always Free allowance currently covers up to 2 OCPUs and
12 GB RAM across A1 instances. If the console reports no host capacity, retry a
different availability domain or later. Kenya's Oracle region is not live yet;
choose a nearby available region such as Johannesburg if offered for your account.

Create an SSH key pair and save the private key securely. In the VM's network
security list, allow inbound TCP ports **22**, **80**, and **443**. Do not open the
PostgreSQL port; the app connects outbound to Neon.

## 2. Point a hostname to the VM

Use a domain you own or a free DNS hostname such as DuckDNS. Point its A record
to the VM's public IPv4 address. Caddy will request and renew an HTTPS
certificate automatically after DNS resolves and ports 80 and 443 are reachable.

## 3. Install Docker and fetch the app

SSH into the VM, install Docker Engine and the Docker Compose plugin using
Docker's official Ubuntu instructions, then clone this repository:

```bash
git clone <repository-url> bike-rental-system
cd bike-rental-system
cp oracle.env.example .env
```

Edit `.env` on the VM. Set `DOMAIN` to the DNS name, set the matching host and
HTTPS origin, and generate a new `DJANGO_SECRET_KEY`. Copy the PostgreSQL
connection string from the `bike-rental-db` Neon resource in Vercel's dashboard
into `DATABASE_URL`. Keep `.env` private and do not commit it.

Set a strong `PORTAL_ADMIN_PASSWORD` for the initial manager account. The app
will run migrations and create the `manager` superuser when the container first
starts. After confirming you can sign in at `/login/`, remove
`PORTAL_ADMIN_PASSWORD` from `.env` and restart the service. The stored account
password will remain valid.

## 4. Start the app

```bash
docker compose up -d --build
docker compose logs -f web
```

Open `https://<your-hostname>/login/`, then use the manager portal at
`/manager/`. Caddy stores certificates in its named Docker volume and renews
them automatically.

## Data and backups

The project currently uses Neon for PostgreSQL, so do not point `DATABASE_URL`
at the VM's local SQLite file. The newly created Neon database is empty. If you
need existing rentals from Render or a local database, export and import them
before switching staff to this deployment. Set up regular Neon backups or
periodic database exports before using the system for live rental records.

Oracle Always Free compute has regional capacity limits and is self-managed:
you are responsible for VM updates, SSH key safety, and database backups. The
application itself can stay running on the VM instead of idling to zero.
