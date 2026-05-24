#!/usr/bin/env python3
"""Small Cloudflare for SaaS helper.

Reads CLOUDFLARE_API_TOKEN from the environment. It never stores the token.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import urllib.parse
import urllib.request


API = "https://api.cloudflare.com/client/v4"


def token() -> str:
    value = os.environ.get("CLOUDFLARE_API_TOKEN", "").strip()
    if not value:
        raise SystemExit("Set CLOUDFLARE_API_TOKEN first.")
    return value


def request(method: str, path: str, payload: dict | None = None) -> dict:
    data = None
    headers = {
        "Authorization": f"Bearer {token()}",
        "Content-Type": "application/json",
    }
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return json.loads(body)
        except json.JSONDecodeError:
            return {"success": False, "errors": [{"message": body}], "messages": []}


def print_json(obj: dict) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def zones(_: argparse.Namespace) -> None:
    print_json(request("GET", "/zones?per_page=100"))


def dns_list(args: argparse.Namespace) -> None:
    query = urllib.parse.urlencode({"name": args.name, "type": args.type} if args.type else {"name": args.name})
    print_json(request("GET", f"/zones/{args.zone}/dns_records?{query}"))


def dns_upsert(args: argparse.Namespace) -> None:
    query = urllib.parse.urlencode({"name": args.name, "type": args.type})
    existing = request("GET", f"/zones/{args.zone}/dns_records?{query}")
    payload = {
        "type": args.type,
        "name": args.name,
        "content": args.content,
        "ttl": 1,
        "proxied": args.proxied,
    }
    records = existing.get("result") or []
    if records and args.type != "TXT":
        result = request("PUT", f"/zones/{args.zone}/dns_records/{records[0]['id']}", payload)
    elif args.type == "TXT" and any(r.get("content") == args.content for r in records):
        result = {"success": True, "messages": ["TXT already exists"], "result": records}
    else:
        result = request("POST", f"/zones/{args.zone}/dns_records", payload)
    print_json(result)


def fallback_get(args: argparse.Namespace) -> None:
    print_json(request("GET", f"/zones/{args.zone}/custom_hostnames/fallback_origin"))


def custom_get(args: argparse.Namespace) -> None:
    query = urllib.parse.urlencode({"hostname": args.hostname})
    print_json(request("GET", f"/zones/{args.zone}/custom_hostnames?{query}"))


def custom_create(args: argparse.Namespace) -> None:
    payload: dict = {
        "hostname": args.hostname,
        "ssl": {"method": "txt", "type": "dv", "bundle_method": "ubiquitous"},
    }
    if args.custom_origin_server:
        payload["custom_origin_server"] = args.custom_origin_server
    print_json(request("POST", f"/zones/{args.zone}/custom_hostnames", payload))


def validation_txt(args: argparse.Namespace) -> None:
    query = urllib.parse.urlencode({"hostname": args.hostname})
    result = request("GET", f"/zones/{args.zone}/custom_hostnames?{query}")
    items = result.get("result") or []
    if not items:
        raise SystemExit(f"Custom hostname not found: {args.hostname}")
    item = items[0]
    records: list[tuple[str, str]] = []
    ownership = item.get("ownership_verification") or {}
    if ownership.get("type") == "txt" and ownership.get("name") and ownership.get("value"):
        records.append((ownership["name"], ownership["value"]))
    ssl = item.get("ssl") or {}
    for rec in ssl.get("validation_records") or []:
        if rec.get("txt_name") and rec.get("txt_value"):
            pair = (rec["txt_name"], rec["txt_value"])
            if pair not in records:
                records.append(pair)
    if args.apply:
        for name, value in records:
            dns_args = argparse.Namespace(
                zone=args.public_zone,
                type="TXT",
                name=name,
                content=value,
                proxied=False,
            )
            dns_upsert(dns_args)
        return
    for name, value in records:
        print(
            "python3 scripts/cf_saas.py dns-upsert "
            f"--zone {args.public_zone} --type TXT "
            f"--name {shell_quote(name)} --content {shell_quote(value)}"
        )


def entry_set(args: argparse.Namespace) -> None:
    dns_args = argparse.Namespace(
        zone=args.zone,
        type="CNAME",
        name=args.name,
        content=args.target,
        proxied=False,
    )
    dns_upsert(dns_args)


def target_check(args: argparse.Namespace) -> None:
    targets = args.target or []
    if args.targets_file:
        with open(args.targets_file, "r", encoding="utf-8") as fh:
            targets.extend(line.strip() for line in fh if line.strip() and not line.lstrip().startswith("#"))
    if not targets:
        raise SystemExit("Provide --target or --targets-file.")
    for target in targets:
        print(f"== {target} ==")
        run_probe(["dig", "+short", target, "CNAME"], check=False)
        run_probe(["dig", "+short", target, "A"], check=False)
        run_probe(["dig", "+short", target, "AAAA"], check=False)
        if args.host:
            for idx in range(args.repeat):
                url = f"https://{args.host}{args.path}"
                fmt = "status=%{http_code} remote_ip=%{remote_ip} connect=%{time_connect} tls=%{time_appconnect} ttfb=%{time_starttransfer} total=%{time_total}\\n"
                cmd = [
                    "curl",
                    "-sS",
                    "-o",
                    "/dev/null",
                    "-w",
                    fmt,
                    "--max-time",
                    str(args.timeout),
                    "--connect-to",
                    f"{args.host}:443:{target}:443",
                    url,
                ]
                print(f"probe {idx + 1}: ", end="")
                run_probe(cmd, check=False, inline=True)


def run_probe(cmd: list[str], check: bool = True, inline: bool = False) -> None:
    try:
        completed = subprocess.run(cmd, text=True, capture_output=True, check=check, timeout=60)
    except FileNotFoundError:
        print(f"missing command: {cmd[0]}")
        return
    except subprocess.CalledProcessError as exc:
        output = (exc.stdout or "") + (exc.stderr or "")
        print(output.strip())
        return
    except subprocess.TimeoutExpired:
        print("timeout")
        return
    output = ((completed.stdout or "") + (completed.stderr or "")).strip()
    if inline:
        print(output)
    elif output:
        for line in output.splitlines():
            print("  " + line)


def shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def main() -> int:
    parser = argparse.ArgumentParser(description="Cloudflare for SaaS helper")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("zones")
    p.set_defaults(func=zones)

    p = sub.add_parser("dns-list")
    p.add_argument("--zone", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--type")
    p.set_defaults(func=dns_list)

    p = sub.add_parser("dns-upsert")
    p.add_argument("--zone", required=True)
    p.add_argument("--type", required=True, choices=["A", "AAAA", "CNAME", "TXT"])
    p.add_argument("--name", required=True)
    p.add_argument("--content", required=True)
    p.add_argument("--proxied", action="store_true")
    p.set_defaults(func=dns_upsert)

    p = sub.add_parser("fallback-get")
    p.add_argument("--zone", required=True)
    p.set_defaults(func=fallback_get)

    p = sub.add_parser("custom-get")
    p.add_argument("--zone", required=True)
    p.add_argument("--hostname", required=True)
    p.set_defaults(func=custom_get)

    p = sub.add_parser("custom-create")
    p.add_argument("--zone", required=True)
    p.add_argument("--hostname", required=True)
    p.add_argument("--custom-origin-server")
    p.set_defaults(func=custom_create)

    p = sub.add_parser("validation-txt")
    p.add_argument("--zone", required=True, help="Provider/SaaS zone ID")
    p.add_argument("--public-zone", required=True, help="Zone ID where TXT records should be published")
    p.add_argument("--hostname", required=True)
    p.add_argument("--apply", action="store_true", help="Create missing TXT records instead of printing commands")
    p.set_defaults(func=validation_txt)

    p = sub.add_parser("entry-set")
    p.add_argument("--zone", required=True, help="Provider/SaaS zone ID")
    p.add_argument("--name", required=True, help="SaaS entry hostname, e.g. sin-customers.example.tech")
    p.add_argument("--target", required=True, help="Optimized CNAME target, e.g. saas.sin.fan")
    p.set_defaults(func=entry_set)

    p = sub.add_parser("target-check")
    p.add_argument("--target", action="append", help="Optimized CNAME target to inspect; repeat for multiple targets")
    p.add_argument("--targets-file", help="File with one target per line")
    p.add_argument("--host", help="Public hostname to probe while preserving Host/SNI")
    p.add_argument("--path", default="/")
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--timeout", type=int, default=10)
    p.set_defaults(func=target_check)

    args = parser.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
