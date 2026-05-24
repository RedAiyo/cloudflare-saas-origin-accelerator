---
name: cloudflare-saas-origin-accelerator
description: Configure, audit, or troubleshoot Cloudflare for SaaS fallback-origin acceleration for self-hosted services behind nginx, including dual-domain setups, custom hostnames, optimized/preferred CNAME targets such as saas.sin.fan, DNS/TXT validation, Cloudflare Origin CA SSL, and service deployment patterns such as Sub2API. Use when the user asks to "回源加速", "SaaS 回源", "Cloudflare for SaaS", "优选域名", "优选CNAME", "fallback origin", nginx reverse proxy plus SSL, or to reproduce an existing accelerated origin configuration.
---

# Cloudflare SaaS Origin Accelerator

Explicit invocation: use `$cloudflare-saas-origin-accelerator` when the user wants to call this skill directly from a prompt or skill picker. The UI metadata in `agents/openai.yaml` exposes a default prompt for that invocation.

## Core Model

Use this skill to guide any self-hosted web, API, admin panel, static site, websocket, or Docker/systemd service from an origin host to a Cloudflare for SaaS accelerated public hostname:

1. Identify the existing service or deploy the requested service, preferably bound to `127.0.0.1`.
2. Put nginx in front of it with a dedicated `server_name`.
3. Give nginx a valid origin-side certificate, usually Cloudflare Origin CA when traffic is expected to arrive from Cloudflare.
4. In the SaaS/provider zone, configure a fallback origin such as `proxy-fallback.example.tech`.
5. Choose or accept an optimized/preferred CNAME target such as `saas.sin.fan`, then point a provider-zone SaaS entry hostname such as `sin-customers.example.tech` to it as DNS-only.
6. In the customer/public zone, create the public hostname as a DNS-only CNAME to the SaaS entry hostname or directly to the optimized CNAME when the chosen pattern requires that.
7. In Cloudflare for SaaS, create a custom hostname for the public hostname and publish the required TXT records.
8. Verify origin, Cloudflare edge HTTPS, optimized target resolution, and an appropriate service endpoint. Use `/health` only when the service provides one; otherwise verify `/`, login page, static asset, or an API route.

Never write user API tokens, admin passwords, private keys, or generated secrets into the skill or final answer. Store secrets in root-only files on the target host when needed.

## Reference Selection

- For the tutorial-derived dual-domain pattern and corrections, read `references/cloudflare-saas-pattern.md`.
- For optimized/preferred CNAME target input, detection, and examples such as `saas.sin.fan`, read `references/optimized-cname-targets.md`.
- For generic service onboarding and partially configured services such as `admin.example.com`, read `references/service-onboarding-patterns.md`.
- For the concrete Sub2API/nginx deployment pattern, read `references/sub2api-nginx-pattern.md` only when deploying or fixing Sub2API.
- For repeatable Cloudflare API operations, inspect or run `scripts/cf_saas.py`.

## Discovery Checklist

Collect or discover these before changing anything:

- SSH access to the origin host and whether sudo is available.
- Public hostname to serve, such as `sub2api.customer.example`.
- SaaS zone and fallback origin zone, such as `provider.example`.
- Optimized/preferred CNAME target, if the user has one, such as `saas.sin.fan`; otherwise ask for a target or test the existing SaaS entry target.
- SaaS entry hostname that should point to the optimized target, such as `sin-customers.provider.example`.
- Existing reference configuration, if the user says "same as the other accelerated origins".
- Service status: existing nginx server block, static root, local port/process/container, systemd unit, or whether to deploy a new service.
- Cloudflare token permissions: Zone Read, DNS Read/Edit, SSL and Certificates Read/Edit, Zone Settings Read. Rulesets permissions are optional unless changing rules.
- Whether the target hostname already has DNS records or a custom hostname.

Prefer read-only checks first:

```bash
ssh <origin-alias> 'hostname && whoami && sudo nginx -T 2>/tmp/nginx_err >/tmp/nginx.out; tail -n +1 /tmp/nginx_err'
ssh <origin-alias> 'sudo ss -lntp; sudo docker ps --format "table {{.Names}}\t{{.Image}}\t{{.Ports}}\t{{.Status}}"'
```

For a partially configured hostname, build a layer map before editing:

```text
public DNS -> SaaS entry CNAME -> optimized CNAME target -> Cloudflare custom hostname -> fallback/custom origin -> nginx server_name -> local upstream/static root -> service response
```

## Implementation Flow

### 1. Prepare SSH Access

If no key exists, generate a host-specific key and store an SSH alias. Give the user only the public key and the safe append command:

```bash
mkdir -p ~/.ssh && chmod 700 ~/.ssh
printf '%s\n' '<public-key>' >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

### 2. Identify Or Deploy The Service

If the service already exists, do not redeploy it. Identify its nginx site, local upstream, static root, and validation endpoint:

```bash
ssh <origin-alias> 'sudo nginx -T 2>/dev/null | grep -n "server_name .*example.com\|proxy_pass\|root "'
ssh <origin-alias> 'curl -fsSI http://127.0.0.1:<port>/ || true'
```

If the service is static, preserve the `root`, cache headers, and existing certbot-managed blocks unless there is a clear reason to replace them. If it is a reverse proxy, preserve websocket headers and long timeouts where needed.

If deploying Sub2API specifically, use the official Docker Compose local-directory pattern and bind it to localhost:

```bash
mkdir -p /opt/sub2api
cd /opt/sub2api
curl -sSL https://raw.githubusercontent.com/Wei-Shaw/sub2api/main/deploy/docker-deploy.sh | bash
sed -i 's/^BIND_HOST=.*/BIND_HOST=127.0.0.1/' .env
sed -i 's/^SERVER_PORT=.*/SERVER_PORT=8080/' .env
docker compose up -d
```

Generate admin credentials yourself, do not rely on log scraping when avoidable, and save them in a root-only file on the server.

### 3. Configure Nginx

For API gateways, Codex/Claude-compatible gateways, and Sub2API, enable underscores in headers in the nginx `http` block:

```nginx
underscores_in_headers on;
```

Create or adapt a dedicated server block for the public hostname. Use Cloudflare Origin CA when the public route is through Cloudflare. Replace the upstream and validation path for the actual service:

```nginx
server {
    listen 80;
    listen [::]:80;
    server_name app.example.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name app.example.com;

    ssl_certificate /etc/ssl/cloudflare/app-origin.pem;
    ssl_certificate_key /etc/ssl/cloudflare/app-origin.key;
    ssl_protocols TLSv1.2 TLSv1.3;

    client_max_body_size 256m;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
        proxy_buffering off;
    }
}
```

Always run `nginx -t` before reloading.

If an existing Let’s Encrypt certificate works and the route is not strictly Cloudflare-only, it is fine to keep it. Use Origin CA when the service will always be reached through Cloudflare and long-lived origin certificates are preferred.

### 4. Configure Cloudflare And Optimized CNAME Target

Use `scripts/cf_saas.py` with `CLOUDFLARE_API_TOKEN` set, or equivalent `curl`.

Typical sequence:

1. Verify token and list zones.
2. Confirm the SaaS zone fallback origin.
3. Detect the current SaaS entry target and compare candidate optimized CNAME targets if the user provides any.
4. Create or update the provider-zone SaaS entry CNAME as DNS-only, for example `sin-customers.example.tech -> saas.sin.fan`.
5. Create or update public DNS CNAME as DNS-only, for example `app.customer.example -> sin-customers.example.tech`.
6. Create the custom hostname in the SaaS zone with `ssl.method=txt` and `ssl.type=dv`.
7. Publish `_cf-custom-hostname.<host>` TXT if Cloudflare returns ownership verification.
8. Publish all `_acme-challenge.<host>` TXT values from `ssl.validation_records`.
9. Poll until `status=active` and ideally `ssl.status=active`.

Optimized target helper commands:

```bash
# Resolve and optionally probe a preferred target. --host should be an active or test custom hostname.
scripts/cf_saas.py target-check --target saas.sin.fan --host app.example.com --path /

# Write the provider-zone SaaS entry CNAME to the preferred target as DNS-only.
scripts/cf_saas.py entry-set --zone <provider-zone-id> --name sin-customers.example.tech --target saas.sin.fan
```

If Cloudflare rotates ACME TXT values while validation is pending, add the new TXT value; do not delete older values until the certificate is active.

The helper can print the needed TXT upsert commands from the current custom-hostname API response:

```bash
scripts/cf_saas.py validation-txt --zone <provider-zone-id> --public-zone <public-zone-id> --hostname sub2api.example.com
```

### 5. Verify

Verify in layers:

```bash
# Origin service
ssh <origin-alias> 'curl -fsSI http://127.0.0.1:8080/ || true'

# Nginx on origin by Host header
ssh <origin-alias> 'curl -ksSI --resolve app.example.com:443:127.0.0.1 https://app.example.com/'

# Public Cloudflare edge
curl -fsSI https://app.example.com/

# Optimized CNAME chain
dig +short app.example.com CNAME
dig +short <saas-entry-hostname> CNAME
dig +short <optimized-target> A

# Certificate presented to clients
echo | openssl s_client -servername app.example.com -connect app.example.com:443 2>/dev/null | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

## Safety Rules

- Back up nginx files before editing.
- Do not run destructive git or filesystem commands.
- Do not expose origin service ports publicly unless the user requests it.
- Do not leave Cloudflare API tokens in shell history, scripts, or final messages.
- Recommend token rotation if a user pasted a token into chat.
- Avoid changing Cloudflare Rulesets unless the token has explicit permission and the user requested rule changes.
- Keep DNS CNAMEs involved in the SaaS customer hostname DNS-only unless the established configuration says otherwise.
