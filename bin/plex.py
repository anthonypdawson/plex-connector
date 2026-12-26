#!/usr/bin/env python3
"""Plex Media Server helper for Muse. Uses the registered custom.plex credential.

The server is reached over the user's Tailscale network at
https://<PLEX_MUSE_HOST> (tailscale serve on the server machine proxies it
to the local Plex on 127.0.0.1:32400, with a publicly trusted certificate).
Requests must go through the Tailscale proxy (port 3130); the credential is
swapped in only for https requests to the registered MagicDNS host.

Set the PLEX_MUSE_HOST environment variable to your server's MagicDNS
name, for example your-server.your-tailnet.ts.net, or edit the placeholder
below.

Usage:
  python3 plex.py server
      Server name, version, platform and machine id.

  python3 plex.py sections
      List libraries (sections) with type and folder locations.

  python3 plex.py counts
      Item count per library.

  python3 plex.py section <key> [--limit N]
      List items in one library (default limit 25).

  python3 plex.py search <query>
      Search the whole server for a title.

  python3 plex.py recent [--limit N]
      Recently added items across libraries (default limit 15).

  python3 plex.py ondeck
      On Deck: in-progress and up-next items.
"""

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response

# Placeholder. Set PLEX_MUSE_HOST to your server's MagicDNS name, or
# replace this fallback with it.
HOST = os.environ.get("PLEX_MUSE_HOST", "your-server.your-tailnet.ts.net")
BASE = "https://" + HOST


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise RuntimeError("redirect refused, verify the endpoint")


def _opener():
    proxy = os.environ["HTTPS_PROXY"].rsplit(":", 1)[0] + ":3130"
    return urllib.request.build_opener(
        NoRedirect(), urllib.request.ProxyHandler({"https": proxy})
    )


def get(path, params=None):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, method="GET")
    req.add_header("Accept", "application/json")
    add_surrogate_to_request(req, "custom.plex", allowed_hosts=[HOST])
    with _opener().open(req, timeout=30) as resp:
        return read_json_response(resp)


def container(data):
    return data.get("MediaContainer", {})


def cmd_server(_args):
    mc = container(get("/"))
    keys = (
        "friendlyName",
        "version",
        "platform",
        "platformVersion",
        "machineIdentifier",
        "myPlexUsername",
        "transcoderActiveVideoSessions",
    )
    print(json.dumps({k: mc.get(k) for k in keys if k in mc}, indent=2))


def _sections():
    mc = container(get("/library/sections"))
    return mc.get("Directory", [])


def cmd_sections(_args):
    out = []
    for d in _sections():
        out.append(
            {
                "key": d.get("key"),
                "title": d.get("title"),
                "type": d.get("type"),
                "locations": [loc.get("path") for loc in d.get("Location", [])],
            }
        )
    print(json.dumps(out, indent=2))


def cmd_counts(_args):
    out = []
    for d in _sections():
        mc = container(
            get(
                "/library/sections/%s/all" % d.get("key"),
                {"X-Plex-Container-Start": 0, "X-Plex-Container-Size": 0},
            )
        )
        out.append(
            {
                "key": d.get("key"),
                "title": d.get("title"),
                "type": d.get("type"),
                "items": mc.get("totalSize"),
            }
        )
    print(json.dumps(out, indent=2))


def _item(m):
    out = {"title": m.get("title"), "type": m.get("type")}
    if m.get("year"):
        out["year"] = m.get("year")
    if m.get("parentTitle"):
        out["show"] = m.get("parentTitle")
    if m.get("grandparentTitle"):
        out["show"] = m.get("grandparentTitle")
    if m.get("librarySectionTitle"):
        out["library"] = m.get("librarySectionTitle")
    if m.get("addedAt"):
        out["addedAt"] = m.get("addedAt")
    return out


def cmd_section(args):
    mc = container(
        get(
            "/library/sections/%s/all" % args.key,
            {
                "X-Plex-Container-Start": 0,
                "X-Plex-Container-Size": args.limit,
            },
        )
    )
    items = [_item(m) for m in mc.get("Metadata", [])]
    print(
        json.dumps(
            {"totalSize": mc.get("totalSize"), "showing": len(items), "items": items},
            indent=2,
        )
    )


def cmd_search(args):
    mc = container(get("/search", {"query": args.query}))
    items = [_item(m) for m in mc.get("Metadata", [])]
    print(json.dumps({"results": len(items), "items": items}, indent=2))


def cmd_recent(args):
    mc = container(
        get(
            "/library/recentlyAdded",
            {"X-Plex-Container-Start": 0, "X-Plex-Container-Size": args.limit},
        )
    )
    items = [_item(m) for m in mc.get("Metadata", [])]
    print(json.dumps({"items": items}, indent=2))


def cmd_ondeck(_args):
    mc = container(get("/library/onDeck"))
    items = [_item(m) for m in mc.get("Metadata", [])]
    print(json.dumps({"items": items}, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Plex Media Server helper")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("server").set_defaults(func=cmd_server)
    sub.add_parser("sections").set_defaults(func=cmd_sections)
    sub.add_parser("counts").set_defaults(func=cmd_counts)

    p = sub.add_parser("section")
    p.add_argument("key")
    p.add_argument("--limit", type=int, default=25)
    p.set_defaults(func=cmd_section)

    p = sub.add_parser("search")
    p.add_argument("query")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("recent")
    p.add_argument("--limit", type=int, default=15)
    p.set_defaults(func=cmd_recent)

    sub.add_parser("ondeck").set_defaults(func=cmd_ondeck)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
