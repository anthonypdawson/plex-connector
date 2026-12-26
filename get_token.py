#!/usr/bin/env python3
"""Get a Plex token (X-Plex-Token) for the Muse Plex connector.

Two methods:

  PIN flow (preferred, the default)
      Creates a PIN at plex.tv, prints an approval URL, and waits while
      you sign in and approve it in your browser. When plex.tv reports
      the approval, the token is printed here. No password is ever typed
      into this script, and the token is printed only to your terminal.

  Preferences.xml fallback (--from-file)
      Reads PlexOnlineToken from a local Plex Media Server
      Preferences.xml and prints it. Use this on the server machine when
      the PIN flow is not an option.

Either way, finish by pasting the printed token into Muse's secure
credential page for the custom.plex connector. Do not paste it into a
chat, a file, or a shell history if you can avoid it.

Usage:
  python3 get_token.py
      PIN flow. Waits up to 5 minutes for approval.

  python3 get_token.py --no-wait
      PIN flow, but only create the PIN and print the approval URL.

  python3 get_token.py --from-file [path]
      Read the token from Preferences.xml. With no path, the standard
      location for your operating system is used.
"""

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

PRODUCT = "Muse Plex Connector Setup"
VERSION = "1.0"
PINS_URL = "https://plex.tv/api/v2/pins"
CLIENT_ID_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".plex_client_id")
POLL_SECONDS = 3
TIMEOUT_SECONDS = 300


def client_id():
    """Return the persistent client identifier, creating it on first run."""
    try:
        with open(CLIENT_ID_FILE, "r", encoding="utf-8") as f:
            value = f.read().strip()
        if value:
            return value
    except OSError:
        pass
    value = str(uuid.uuid4())
    with open(CLIENT_ID_FILE, "w", encoding="utf-8") as f:
        f.write(value + "\n")
    return value


def plex_headers(cid):
    return {
        "Accept": "application/json",
        "X-Plex-Product": PRODUCT,
        "X-Plex-Version": VERSION,
        "X-Plex-Client-Identifier": cid,
        "X-Plex-Device": "Muse",
        "X-Plex-Platform": "Muse",
    }


def request_json(method, url, cid, data=None):
    req = urllib.request.Request(url, data=data, method=method)
    for name, value in plex_headers(cid).items():
        req.add_header(name, value)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def print_token(token, source):
    print()
    print("Your Plex token (from %s):" % source)
    print()
    print("    " + token)
    print()
    print("Paste it into Muse's secure credential page for the")
    print("custom.plex connector. That page is the only place it belongs.")


def pin_flow(no_wait):
    cid = client_id()
    body = urllib.parse.urlencode({"strong": "true"}).encode("utf-8")
    pin = request_json("POST", PINS_URL, cid, data=body)
    pin_id = pin.get("id")
    code = pin.get("code")
    if not pin_id or not code:
        print("plex.tv did not return a PIN id and code: %s" % pin, file=sys.stderr)
        return 1
    query = urllib.parse.urlencode(
        {
            "clientID": cid,
            "code": code,
            "context[device][product]": PRODUCT,
        }
    )
    print("PIN created. Id: %s  Code: %s" % (pin_id, code))
    print()
    print("Open this URL, sign in to Plex, and approve the sign-in:")
    print()
    print("    https://app.plex.tv/auth#?%s" % query)
    print()
    if no_wait:
        print("Not waiting (--no-wait). The PIN expires, so approve it soon")
        print("and run without --no-wait if you need the token printed.")
        return 0
    print("Waiting up to %d minutes for approval..." % (TIMEOUT_SECONDS // 60))
    deadline = time.time() + TIMEOUT_SECONDS
    while time.time() < deadline:
        time.sleep(POLL_SECONDS)
        check = request_json("GET", "%s/%s" % (PINS_URL, pin_id), cid)
        token = check.get("authToken")
        if token:
            print_token(token, "the plex.tv PIN flow")
            return 0
    print("Timed out waiting for approval. Run the script again for a new PIN.",
          file=sys.stderr)
    return 1


def default_preferences_path():
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA", "")
        return os.path.join(base, "Plex Media Server", "Preferences.xml")
    if sys.platform == "darwin":
        return os.path.expanduser(
            "~/Library/Application Support/Plex Media Server/Preferences.xml"
        )
    return "/var/lib/plexmediaserver/Library/Application Support/Plex Media Server/Preferences.xml"


def file_flow(path):
    path = path or default_preferences_path()
    if not os.path.isfile(path):
        print("No Preferences.xml at %s" % path, file=sys.stderr)
        print("Pass the path explicitly: --from-file <path>", file=sys.stderr)
        return 1
    root = ET.parse(path).getroot()
    token = root.get("PlexOnlineToken")
    if not token:
        print("PlexOnlineToken not found in %s" % path, file=sys.stderr)
        print("The server may not be signed in. Sign in on the server first.",
              file=sys.stderr)
        return 1
    print_token(token, path)
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="Get a Plex token for the Muse Plex connector"
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="PIN flow only: create the PIN and print the URL, do not poll",
    )
    parser.add_argument(
        "--from-file",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="read PlexOnlineToken from Preferences.xml instead of the PIN flow",
    )
    args = parser.parse_args()
    if args.from_file is not None:
        return file_flow(args.from_file or None)
    return pin_flow(args.no_wait)


if __name__ == "__main__":
    sys.exit(main())
