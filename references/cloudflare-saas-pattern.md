# Cloudflare for SaaS Pattern

This reference captures the dual-domain "SaaS 回源加速" pattern described by the linux.do tutorial at `https://linux.do/t/topic/875921`, with corrections and operational notes from a working deployment.

## Roles

- Public/customer hostname: the hostname users will visit, for example `sub2api.customer.example`.
- SaaS/provider zone: the zone where Cloudflare for SaaS is configured, for example `provider.example`.
- Fallback origin: a DNS name in the SaaS zone that resolves to the origin server, for example `proxy-fallback.provider.example`.
- SaaS entry or optimized hostname: the CNAME target used by public/customer DNS, for example `sin-customers.provider.example`.
- Optimized CNAME target: the preferred target used by the SaaS entry, for example `saas.sin.fan`.
- Origin server: the machine running nginx and the backend service.

## Working DNS Shape

Provider/SaaS zone:

```text
proxy-fallback.example.tech     A/CNAME -> origin server or origin target    proxied=true
customers.example.tech          CNAME   -> proxy-fallback.example.tech       proxied=true
sin-customers.example.tech      CNAME   -> optimized/third-party CDN host    proxied=false
```

Public/customer zone:

```text
app.customer.example            CNAME   -> sin-customers.example.tech        proxied=false
_cf-custom-hostname.app...      TXT     -> value from custom hostname API
_acme-challenge.app...          TXT     -> one or more values from SSL validation records
```

The public/customer DNS record should normally be DNS-only. If it is proxied in its own zone, Cloudflare may reject or misroute the custom hostname and certificate validation.

## Cloudflare API Sequence

1. List zones and capture the zone IDs.
2. In the provider zone, ensure fallback origin exists:

```http
GET /client/v4/zones/{provider_zone_id}/custom_hostnames/fallback_origin
```

3. In the provider zone, create or update the SaaS entry CNAME to the chosen optimized target:

```json
{"type":"CNAME","name":"sin-customers.example.tech","content":"saas.sin.fan","ttl":1,"proxied":false}
```

4. In the public zone, create CNAME:

```json
{"type":"CNAME","name":"app.customer.example","content":"sin-customers.example.tech","ttl":1,"proxied":false}
```

5. In the provider zone, create the custom hostname:

```json
{
  "hostname": "app.customer.example",
  "ssl": {
    "method": "txt",
    "type": "dv",
    "bundle_method": "ubiquitous"
  }
}
```

6. Publish `ownership_verification` TXT if returned.
7. Publish every TXT in `ssl.validation_records`.
8. Poll the custom hostname until `status=active` and `ssl.status=active`.

`status=active` means Cloudflare verified ownership and routes the hostname. `ssl.status=active` means the dedicated edge certificate has finished issuing. If the customer hostname is covered by an existing wildcard edge certificate, browser HTTPS may work before the custom hostname SSL status flips to active.

## Corrections And Pitfalls

- Cloudflare may rotate ACME challenge values while `ssl.status=pending_validation`; add the new value and keep old values until active.
- `_cf-custom-hostname` ownership TXT and `_acme-challenge` certificate TXT are separate validations.
- Cloudflare Origin CA certificates are trusted by Cloudflare to origin, not by normal browsers. Use them only on the origin side behind Cloudflare.
- If the service uses headers with underscores, nginx needs `underscores_in_headers on;`.
- If the custom hostname uses the provider zone fallback origin, `custom_origin_server` can be omitted. Add `custom_origin_server` only when a hostname should override fallback.
- Treat optimized CNAME targets as replaceable inputs. Test the target and keep the SaaS entry DNS-only.
- Rulesets permissions are not required for the basic DNS/custom-hostname flow.
- Full SSL mode is usually enough; Strict requires the origin certificate to be valid for the hostname from Cloudflare's perspective.

## Token Permissions

Minimum for this workflow:

```text
Zone / Zone / Read
Zone / DNS / Read
Zone / DNS / Edit
Zone / SSL and Certificates / Read
Zone / SSL and Certificates / Edit
Zone / Zone Settings / Read
```

Add Rulesets Read/Edit only when changing cache, origin, transform, or configuration rules.
