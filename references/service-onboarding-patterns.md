# Service Onboarding Patterns

Use this reference when the target is not Sub2API or when the service is already partially configured.

## Service Types

Static site:

```nginx
server_name app.example.com;
root /var/www/app;
index index.html;
location / { try_files $uri $uri/ =404; }
```

Local HTTP service:

```nginx
server_name app.example.com;
location / { proxy_pass http://127.0.0.1:8000; }
```

Websocket or streaming service:

```nginx
proxy_http_version 1.1;
proxy_set_header Upgrade $http_upgrade;
proxy_set_header Connection "upgrade";
proxy_buffering off;
proxy_read_timeout 3600s;
```

Admin panel:

- Keep authentication and application redirects intact.
- Prefer preserving the existing `server_name`, `proxy_pass`, and security headers.
- Verify with the login page or a known unauthenticated endpoint rather than assuming `/health`.

## Partially Configured Host Audit

For a hostname such as `admin.customer.example`, audit each layer:

```bash
# Origin nginx
sudo nginx -T 2>/dev/null | grep -n -A40 -B5 'server_name admin.customer.example'

# Local upstream
sudo ss -lntp
curl -fsSI http://127.0.0.1:8000/ || true

# Public edge
curl -fsSI https://admin.customer.example/

# DNS
dig +short admin.customer.example CNAME
dig +short admin.customer.example A

# Edge certificate
echo | openssl s_client -servername admin.customer.example -connect admin.customer.example:443 2>/dev/null | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

Then compare it with the expected SaaS chain:

```text
admin.customer.example
  -> DNS-only CNAME to SaaS entry/optimized hostname
  -> Cloudflare for SaaS custom hostname in provider zone
  -> fallback origin or custom_origin_server
  -> origin nginx server_name admin.customer.example
  -> local upstream/static root
```

If the hostname is currently an orange-cloud A record directly to the origin, convert only if the user wants SaaS fallback-origin acceleration. Preserve direct DNS if it is intentionally bypassing the SaaS path.

## Reusing Existing Nginx

When an existing site is already correct at nginx level:

1. Back up the site file.
2. Add or replace SSL certificate paths only if the current certificate cannot satisfy the Cloudflare-origin route.
3. Keep existing proxy headers, cache headers, redirects, and security headers.
4. Run `nginx -t`.
5. Test with `--resolve <host>:443:127.0.0.1`.

## Choosing The Validation Endpoint

- API gateway: `/health`, `/v1/models`, or an unauthenticated API route.
- Admin panel: `/`, `/login`, or another public page.
- Static site: `/` plus a known asset path.
- Websocket service: HTTP landing page plus websocket handshake if practical.

Do not report failure solely because `/health` returns 404 when the service has no health endpoint.

## Cloudflare Custom Hostname Choices

Use fallback origin when the public hostname should route like the rest of the SaaS-backed hostnames. Set `custom_origin_server` only for a host-specific upstream such as `chat2-origin.example.tech` or `cpa-origin.example.tech`.

For customer/public hostnames, keep the CNAME DNS-only unless the existing pattern says otherwise.
