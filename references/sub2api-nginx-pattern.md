# Sub2API + Nginx Pattern

This reference captures a working Sub2API deployment shape. Treat concrete hostnames as examples unless the user explicitly asks to reuse them.

## Service

Use official Sub2API Docker Compose local-directory deployment:

```text
/opt/sub2api/
  docker-compose.yml
  .env
  ADMIN_CREDENTIALS.txt
  data/
  postgres_data/
  redis_data/
```

Important settings:

```env
BIND_HOST=127.0.0.1
SERVER_PORT=8080
ADMIN_EMAIL=admin@<public-hostname>
ADMIN_PASSWORD=<generated-secret>
```

Run:

```bash
cd /opt/sub2api
docker compose up -d
docker compose ps
curl -fsS http://127.0.0.1:8080/health
```

Store admin credentials in a root-only file:

```bash
sudo chown root:root /opt/sub2api/ADMIN_CREDENTIALS.txt /opt/sub2api/.env
sudo chmod 600 /opt/sub2api/ADMIN_CREDENTIALS.txt /opt/sub2api/.env
```

## Nginx

Add to `http` block:

```nginx
underscores_in_headers on;
```

Use a dedicated server block per public hostname. Bind to local Sub2API:

```nginx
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
client_max_body_size 256m;
```

Avoid `listen 443 ssl http2;` if other default 443 server blocks already define protocol options and nginx warns about redefinition. Plain `listen 443 ssl;` still works with the distro's HTTP/2 behavior when configured elsewhere; if HTTP/2 is required globally, set it consistently across server blocks.

## Origin SSL

Generate a Cloudflare Origin CA certificate for the public hostname and fallback origin name, for example:

```text
DNS:sub2api.customer.example
DNS:proxy-fallback.provider.example
```

Store:

```text
/etc/ssl/cloudflare/sub2api-origin.pem
/etc/ssl/cloudflare/sub2api-origin.key
```

Set `root:root` and `0600`.

## Working Cloudflare Shape

Example:

```text
provider.example fallback origin: proxy-fallback.provider.example
sub2api.customer.example CNAME sin-customers.provider.example proxied=false
custom hostname: sub2api.customer.example in provider.example, custom_origin_server omitted
```

The custom hostname can be `active` while `ssl.status` is still `pending_validation`. Public HTTPS may still pass when a wildcard certificate already covers the public zone. Continue publishing rotated ACME TXT values until the dedicated custom-hostname certificate is active.
