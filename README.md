# Plex connector for Muse

A custom connector that lets Muse inspect a Plex Media Server library
on your home network: list the libraries, count and browse their items,
search titles, and see what was recently added and what is On Deck. The
helper only reads. It never changes anything on the server.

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

## Setup, in order

### 1. Serve Plex over Tailscale

On the machine running Plex Media Server, with Tailscale up and HTTPS
enabled for your tailnet:

```text
tailscale serve --bg http://127.0.0.1:32400
tailscale serve status
```

Note the MagicDNS name it prints. You will use it twice below.

This survives reboots. The `--bg` form saves the serve configuration
in the Tailscale daemon's own state instead of tying it to your
terminal session, and the Tailscale service starts automatically at
boot, so the address comes back on its own after a restart. Run the
command once and forget it. The one link outside Tailscale's control
is Plex itself, which has to be running for the proxy to answer.

### 2. Get a Plex token

Run the helper in this repo:

```text
python3 get_token.py
```

It creates a PIN at plex.tv and prints an approval URL. Open the URL,
sign in, and approve. The script polls until plex.tv confirms and then
prints your token once, to your terminal only. If the PIN flow does not
work for you, `python3 get_token.py --from-file` reads the token from
the server's own Preferences.xml instead.

### 3. Register the credential in Muse

Ask Muse to set up a custom connector for Plex as an API key
connection with:

- Host: your MagicDNS name, for example `your-server.your-tailnet.ts.net`
- Placement: `custom_header:X-Plex-Token`

Muse will show you a secure credential page. Paste the token from
step 2 into that page. The token goes into Muse's vault and is never
stored in these files.

### 4. Install the connector files

Copy this repo's files into place:

- `CONNECTOR.md` and `connector.yaml` go to
  `~/workspace/custom-connectors/custom.plex/`
- `bin/plex.py` and `get_token.py` go to
  `~/workspace/custom-connectors/custom.plex/bin/`

Then tell the helper where your server lives, either by setting the
`PLEX_MUSE_HOST` environment variable to your MagicDNS name or by
editing the placeholder fallback at the top of `bin/plex.py`.

### 5. Prove it

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py server
```

Your server name and version should come back. If you get a connection
error, check `tailscale serve status` on the server machine. If you
get a 401, the token or the placement is wrong, so redo steps 2 and 3.

## Commands

```text
python3 plex.py server                 Server name, version and platform
python3 plex.py sections               Libraries with keys, types and folders
python3 plex.py counts                 Item count per library
python3 plex.py section <key>          Items in one library (add --limit N)
python3 plex.py search "<query>"       Search the whole server by title
python3 plex.py recent                 Recently added items (add --limit N)
python3 plex.py ondeck                 On Deck for the server owner
```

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
