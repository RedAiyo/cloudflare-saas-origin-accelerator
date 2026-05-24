# Optimized CNAME Targets

Use this reference when the user asks to fill, choose, compare, or verify a Cloudflare preferred/optimized CNAME target such as `saas.sin.fan`.

## What The Target Does

An optimized CNAME target is a third-party or self-maintained hostname that resolves to selected Cloudflare edge addresses, often using GeoDNS/GSLB to steer users toward better routes. In the local deployment, the SaaS entry looked like:

```text
sin-customers.provider.example CNAME saas.sin.fan     proxied=false
app.customer.example           CNAME sin-customers... proxied=false
admin.customer.example         CNAME sin-customers... proxied=false
```

The linux.do examples describe using a preferred CNAME such as `saas.sin.fan` and keeping the accelerated public hostname or SaaS entry as a CNAME to that target. One accessible reproduction notes the prerequisites include any HTTPS site and an optimized CNAME such as `saas.sin.fan`, then sets the service hostname CNAME to that optimized domain.

## Inputs To Ask Or Discover

- Preferred target: for example `saas.sin.fan`, `cnae.top`, or a user-owned optimized hostname.
- SaaS entry hostname: for example `sin-customers.example.tech`.
- Public hostname to test through the target: for example `admin.customer.example`.
- Whether the user wants to reuse the existing target or switch to a new one.

If the user does not provide a target, inspect the existing SaaS entry DNS first:

```bash
dig +short sin-customers.example.tech CNAME
dig +short sin-customers.example.tech A
```

## Detection Checklist

Run these checks before and after writing the target:

```bash
# Show CNAME chain and edge IPs.
dig +short sin-customers.example.tech CNAME
dig +short saas.sin.fan CNAME
dig +short saas.sin.fan A
dig +short saas.sin.fan AAAA

# Probe a target while preserving public Host/SNI.
curl -fsSI --connect-to admin.customer.example:443:saas.sin.fan:443 https://admin.customer.example/
```

Or use the bundled helper:

```bash
scripts/cf_saas.py target-check --target saas.sin.fan --host admin.customer.example --path /login/
```

Interpretation:

- DNS should return at least one A or AAAA record, directly or through CNAME.
- HTTP status should match the expected service behavior, such as `200` login page or `302` to login.
- `cf-ray` and `server: cloudflare` in headers confirm Cloudflare edge handling.
- Compare multiple targets by total time and start-transfer time, but treat local test latency as only one vantage point.

## Writing The Target

Set the provider-zone SaaS entry CNAME to the chosen optimized target and keep it DNS-only:

```bash
scripts/cf_saas.py entry-set --zone <provider-zone-id> --name sin-customers.example.tech --target saas.sin.fan
```

Equivalent Cloudflare DNS record:

```json
{"type":"CNAME","name":"sin-customers.example.tech","content":"saas.sin.fan","ttl":1,"proxied":false}
```

Then point public/customer hostnames to the SaaS entry:

```json
{"type":"CNAME","name":"app.customer.example","content":"sin-customers.example.tech","ttl":1,"proxied":false}
```

## Pitfalls

- Do not orange-cloud the public/customer CNAME or SaaS entry CNAME unless the established design explicitly requires it.
- Do not assume a target is good globally. GeoDNS behavior depends on resolver and user network.
- Some DNS resolvers may not fully preserve the target provider's GeoDNS/GSLB policy. Prefer testing from the user's region or using third-party multi-location tools when speed matters.
- If a candidate target stops resolving or causes 52x responses, roll the SaaS entry CNAME back to the last known good target.
- Keep fallback origin active; the optimized target controls edge ingress, not origin reachability.
