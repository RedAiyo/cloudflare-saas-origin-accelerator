# Cloudflare SaaS Origin Accelerator Skill

A Codex skill for configuring, auditing, and troubleshooting Cloudflare for SaaS fallback-origin acceleration for self-hosted services behind nginx. It covers dual-domain SaaS patterns, custom hostnames, DNS/TXT validation, Cloudflare Origin CA SSL, optimized CNAME targets such as `saas.sin.fan`, and service onboarding examples including Sub2API.

## Usage

Invoke it explicitly with:

```text
$cloudflare-saas-origin-accelerator
```

Typical tasks:

- Configure a new public hostname through Cloudflare for SaaS.
- Audit a partially configured service from DNS to nginx to upstream health.
- Compare or apply optimized/preferred CNAME targets.
- Deploy or fix a localhost-bound service behind nginx and Cloudflare Origin CA.

## Install

Clone or copy this repository into your Codex skills directory, for example:

```bash
git clone https://github.com/RedAiyo/cloudflare-saas-origin-accelerator.git \
  ~/.codex/skills/cloudflare-saas-origin-accelerator
```

Then restart Codex or reload skills if your client supports it.

## Secrets

Do not commit Cloudflare API tokens, admin passwords, SSH private keys, or generated credentials. The helper script reads `CLOUDFLARE_API_TOKEN` from the environment and does not persist it.
