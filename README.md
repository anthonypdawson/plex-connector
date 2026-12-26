# Plex connector for Muse

A custom connector that lets Muse inspect a Plex Media Server library
on your home network: list the libraries, count and browse their items,
search titles, and see what was recently added and what is On Deck. Most
commands only read. Two of them write: `add-location` changes a
library's folder list, and `refresh` triggers a library scan. Both are
covered below.

## Why the tailscale serve step is the whole trick

Muse's credential vault only swaps a saved credential into a request
that goes over HTTPS to a registered host whose certificate is publicly
trusted. A Plex server at home is plain HTTP on a private IP address, so
the vault cannot help with it directly, and pasting your token into a
chat is not an option either.

`tailscale serve` fixes that. Run it on the machine that hosts Plex and
it publishes the local Plex port under the machine's MagicDNS name, for
example `your-server.your-tailnet.ts.net`, with a real Let's Encrypt
certificate. Tailnet only, not the public internet. Register that name
as the connector host and the vault works with a box on your home
network exactly the way it works with a cloud API.

The pattern is not Plex specific. Any home service with an HTTP API and
a token can be connected to Muse the same way: serve it over
`tailscale serve`, register the MagicDNS name, and store the token in
the vault.

## Setup

Give Muse this repo's link and ask it to install the Plex connector.
That is the whole install. There is no connector store and no settings
pane for third-party connectors in Muse. Muse reads the repo, puts
the files where custom connectors live, and walks you through the two
steps only you can do.

### What only you can do

1. Serve Plex over Tailscale. On the machine running Plex Media
   Server, with Tailscale up and HTTPS enabled for your tailnet:

   ```text
   tailscale serve --bg http://127.0.0.1:32400
   tailscale serve status
   ```

   Note the MagicDNS name it prints, for example
   `your-server.your-tailnet.ts.net`. Muse needs it to register the
   connector.

   This survives reboots. The `--bg` form saves the serve
   configuration in the Tailscale daemon's own state instead of tying
   it to your terminal session, and the Tailscale service starts
   automatically at boot, so the address comes back on its own after
   a restart. Run the command once and forget it. The one link
   outside Tailscale's control is Plex itself, which has to be
   running for the proxy to answer.

2. Hand Muse a Plex token when it asks. Muse will show you a secure
   credential page, and the token goes into that page and nowhere
   else. To get the token, run the helper from this repo (Muse can
   fetch it for you):

   ```text
   python3 get_token.py
   ```

   It creates a PIN at plex.tv and prints an approval URL. Open the
   URL, sign in, and approve. The script polls until plex.tv confirms
   and then prints your token once, to your terminal only. Paste it
   into Muse's page. If the PIN flow does not work for you,
   `python3 get_token.py --from-file` reads the token from the
   server's own Preferences.xml instead.

### What Muse does with the link

- Copies `CONNECTOR.md` and `connector.yaml` into
  `~/workspace/custom-connectors/custom.plex/` and the helpers into
  that folder's `bin/`.
- Registers the credential as an API key connection with your
  MagicDNS name as the host and `custom_header:X-Plex-Token` as the
  placement, then shows you the secure page from step 2 above.
- Points the helper at your server, either through the
  `PLEX_MUSE_HOST` environment variable or the fallback value at the
  top of `bin/plex.py`.
- Proves the install with a first read:

  ```text
  python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py server
  ```

  Your server name and version should come back. A connection error
  means the serve step needs another look. A 401 means the token or
  the placement is wrong.

## Commands

```text
python3 plex.py server                 Server name, version and platform
python3 plex.py sections               Libraries with keys, types and folders
python3 plex.py counts                 Item count per library
python3 plex.py section <key>          Items in one library (add --limit N)
python3 plex.py search "<query>"       Search the whole server by title
python3 plex.py locations <key>        Folder locations on one library
python3 plex.py add-location <key> <path>   Add a folder to a library (writes)
python3 plex.py refresh <key>          Rescan one library (writes)
python3 plex.py recent                 Recently added items (add --limit N)
python3 plex.py ondeck                 On Deck for the server owner
```

Add `--paths` to `section` or `search` and each item also carries its
media file path, when Plex has one. Tracks, movies and episodes have a
file; artists and albums return `file: null` because they have no file
of their own.

The two write commands deserve a plain note, because earlier versions
of this connector were read-only. `locations` only reads: it prints the
folders a library is configured with. `add-location` changes that list
on the server, and `refresh` asks the server to rescan a library for
new or changed files. Modern Plex has no locations-only endpoint, so
`add-location` resends the section's own current settings in a full
section edit with one repeated `location` parameter per folder, then
reads the section back and reports whether the new folder is present
and the settings were kept.

## How it works

`bin/plex.py` builds each request with Muse's dynamic credential
helper, which places a surrogate where the `X-Plex-Token` header goes.
Muse swaps in the real token only on the way to your registered
MagicDNS host, and the helper sends the request through Muse's
Tailscale proxy (port 3130) so it can reach your tailnet. Redirects are
refused, so an authenticated request can never wander off to another
host.

## Files

- `bin/plex.py` is the library helper Muse calls.
- `get_token.py` gets your Plex token by the PIN flow or from
  Preferences.xml. It writes one small file, `.plex_client_id`, beside
  itself, holding a random client identifier for the PIN flow.
- `CONNECTOR.md` is the doc Muse reads to operate the connector.
- `connector.yaml` is the connector descriptor.
