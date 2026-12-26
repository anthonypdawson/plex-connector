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

Most commands read the library. Two commands write to the server:
add-location changes a library's folder list, and refresh triggers a
library scan.

Usage:
  python3 plex.py server
      Server name, version, platform and machine id.

  python3 plex.py sections
      List libraries (sections) with type and folder locations.

  python3 plex.py counts
      Item count per library.

  python3 plex.py section <key> [--limit N] [--paths]
      List items in one library (default limit 25). With --paths, each item
      also carries its media file path when Plex has one (tracks, movies,
      episodes; artists and albums have no file of their own).

  python3 plex.py search <query> [--paths]
      Search the whole server for a title.

  python3 plex.py locations <key>
      Show the folder locations configured on one library section.

  python3 plex.py add-location <key> <path>
      Add a folder location to a library section (a Plex server write).
      Prints the section's locations before and after.

  python3 plex.py refresh <key>
      Ask Plex to rescan one library section for new or changed files
      (a Plex server write). Prints the section state after the request.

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
from dynamic_credentials import add_surrogate_to_request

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


def request(method, path, params=None):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url, method=method)
    req.add_header("Accept", "application/json")
    add_surrogate_to_request(req, "custom.plex", allowed_hosts=[HOST])
    with _opener().open(req, timeout=30) as resp:
        body = resp.read()
        if not body:
            # Plex answers successful writes (section edit, refresh) with
            # an empty 200 body.
            return {}
        return json.loads(body.decode("utf-8"))


def get(path, params=None):
    return request("GET", path, params)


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


def _file_of(m):
    for media in m.get("Media", []) or []:
        for part in media.get("Part", []) or []:
            if part.get("file"):
                return part["file"]
    return None


def _item(m, paths=False):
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
    if paths:
        out["file"] = _file_of(m)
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
    items = [_item(m, paths=args.paths) for m in mc.get("Metadata", [])]
    print(
        json.dumps(
            {"totalSize": mc.get("totalSize"), "showing": len(items), "items": items},
            indent=2,
        )
    )


def cmd_search(args):
    mc = container(get("/search", {"query": args.query}))
    items = [_item(m, paths=args.paths) for m in mc.get("Metadata", [])]
    print(json.dumps({"results": len(items), "items": items}, indent=2))


def _section_by_key(key):
    for d in _sections():
        if str(d.get("key")) == str(key):
            return d
    return None


def _locations_of(d):
    return [loc.get("path") for loc in d.get("Location", [])]


def cmd_locations(args):
    d = _section_by_key(args.key)
    if d is None:
        print(json.dumps({"error": "no section with key %s" % args.key}))
        return
    print(
        json.dumps(
            {"title": d.get("title"), "locations": _locations_of(d)}, indent=2
        )
    )


def cmd_add_location(args):
    d = _section_by_key(args.key)
    if d is None:
        print(json.dumps({"error": "no section with key %s" % args.key}))
        return
    before = _locations_of(d)
    if args.path in before:
        print(
            json.dumps(
                {"title": d.get("title"), "already_present": True, "locations": before},
                indent=2,
            )
        )
        return
    # Modern PMS has no locations-only endpoint (POST and PUT on
    # /library/sections/<key>/locations both 404, and location[i] params on
    # the section edit are silently ignored). The encoding that works is
    # the full section edit with one repeated "location" query param per
    # folder, resending the section's own current settings.
    params = [
        ("name", d.get("title")),
        ("type", d.get("type")),
        ("agent", d.get("agent")),
        ("scanner", d.get("scanner")),
        ("language", d.get("language")),
    ] + [("location", loc) for loc in before + [args.path]]
    request("PUT", "/library/sections/%s" % args.key, params)
    after_d = _section_by_key(args.key)
    after = _locations_of(after_d)
    settings_kept = all(
        after_d.get(f) == d.get(f)
        for f in ("title", "type", "agent", "scanner", "language")
    )
    print(
        json.dumps(
            {
                "title": d.get("title"),
                "added": args.path,
                "verified_present": args.path in after,
                "settings_kept": settings_kept,
                "locations": after,
            },
            indent=2,
        )
    )


def cmd_refresh(args):
    request("GET", "/library/sections/%s/refresh" % args.key)
    d = _section_by_key(args.key)
    out = {"refresh_requested": True}
    if d is not None:
        out["title"] = d.get("title")
        out["refreshing"] = d.get("refreshing")
    print(json.dumps(out, indent=2))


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
    p.add_argument("--paths", action="store_true")
    p.set_defaults(func=cmd_section)

    p = sub.add_parser("search")
    p.add_argument("query")
    p.add_argument("--paths", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("locations")
    p.add_argument("key")
    p.set_defaults(func=cmd_locations)

    p = sub.add_parser("add-location")
    p.add_argument("key")
    p.add_argument("path")
    p.set_defaults(func=cmd_add_location)

    p = sub.add_parser("refresh")
    p.add_argument("key")
    p.set_defaults(func=cmd_refresh)

    p = sub.add_parser("recent")
    p.add_argument("--limit", type=int, default=15)
    p.set_defaults(func=cmd_recent)

    sub.add_parser("ondeck").set_defaults(func=cmd_ondeck)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
