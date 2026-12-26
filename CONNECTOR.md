# Plex

- `custom.plex` connects Muse to the user's Plex Media Server through the Plex local API. It authenticates with the registered `api_key` credential, placed in the `X-Plex-Token` header, and calls only `your-server.your-tailnet.ts.net`.

- The server answers at `https://your-server.your-tailnet.ts.net` because `tailscale serve` on the server machine proxies that address to the local Plex at `127.0.0.1:32400` and serves it with a publicly trusted certificate. Requests must go through the Tailscale proxy on port 3130, which the helper builds into its opener.

- One helper exists, at `~/workspace/custom-connectors/custom.plex/bin/plex.py`. Most commands read the library. Two commands write to the server (add-location and refresh, below).

- The helper reads the server address from the `PLEX_MUSE_HOST` environment variable. Set it to the MagicDNS name you registered, or edit the placeholder fallback in the helper.

## Connect

- The connection was registered with `credentials.request_api_access` and these details. Reuse them to reconnect:

```json
{
  "provider": "plex",
  "auth_scheme": "api_key",
  "placement": "custom_header:X-Plex-Token",
  "api_hosts": ["your-server.your-tailnet.ts.net"]
}
```

- Before the first use in a conversation, prove access with a harmless read:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py server
```

- If that call fails with a connection error, check that `tailscale serve` is still running on the server machine. The serve config proxies the root of `https://your-server.your-tailnet.ts.net` to `http://127.0.0.1:32400`.

- To get or rotate the token, run `get_token.py` from this repo. The PIN flow is the preferred method and the Preferences.xml read is the fallback.

## Credentials

- The registered connection holds the credential. Helpers import `/opt/muse/skills/custom-connector-setup/bin/dynamic_credentials.py`, which returns an `hsurr:` surrogate and places it where the provider reads the key. Muse swaps in the real credential only on an approved request to a registered host.

- Never put a key, token, password or cookie in this doc, a helper, a command argument, an environment variable or a log. Never ask the user to paste one in chat.

- Keep redirects disabled on authenticated requests.

- On a 401 or 403, check the request first. Confirm that the helper attached the credential, that the host is registered and that the placement and scopes match.

- Only when a request that carried the credential is still rejected, call `credentials.request_api_access` with the details above and `"reconnect": true`.

## Read the server and its libraries

- Read the server identity. The output gives the friendly name, server version, platform and machine identifier:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py server
```

- List the libraries with their section keys, types and folder locations:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py sections
```

- Count the items in every library. The helper asks each section for a zero-size page and reports its total:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py counts
```

## Browse and search items

- List items from one library by its section key. The output reports the library total and the page returned:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py section <key> --limit 25
```

- Search the whole server by title. A query with no matches returns zero results and is not an error:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py search "<query>"
```

- List recently added items across libraries, newest first. The `addedAt` field is a Unix timestamp:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py recent --limit 15
```

- List On Deck items, the in-progress and up-next entries for the server owner:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py ondeck
```

- Include each item's media file path. Add `--paths` to `section` or `search`; tracks, movies and episodes carry a `file`, while artists and albums return `file: null` because they have no file of their own:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py search "<query>" --paths
```

## Change the server (writes)

- Show one section's configured folder locations:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py locations <key>
```

- Add a folder location to a section. Modern PMS has no locations-only endpoint (POST and PUT on `/library/sections/<key>/locations` both 404, and `location[i]` params are silently ignored); the helper resends the section's own current settings in a full section edit with one repeated `location` query param per folder, then reads the section back and reports whether the new path is present and the section settings (title, type, agent, scanner, language) were kept. Plex answers the edit with an empty 200 body, which the helper treats as success and verifies by the read-back:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py add-location <key> "<path>"
```

- Ask Plex to rescan a section for new or changed files. The command reports the section's `refreshing` state right after the request:

```text
python3 ~/workspace/custom-connectors/custom.plex/bin/plex.py refresh <key>
```

## Recover from errors

- A 401 means the request carried no valid token. Check the placement first, then reconnect only if a request that carried the credential was still rejected.

- A connection failure to the MagicDNS name usually means the server machine is off, its Tailscale is down, or `tailscale serve` was turned off. Check the serve status on the server machine before touching the credential.

- A failed read changed nothing, so reads are safe to retry after the route is fixed. A failed write may or may not have landed; verify with `locations` before repeating one.

## Limits

- The connector reaches one server, the one whose MagicDNS name is registered. A second server needs its own registered host and its own serve setup.

- The helper covers reading the library, adding section locations, and triggering section scans. Playback control and playlist edits are not implemented.

- Use `muse.skill_search` to find other skills and `muse.connector_search` to find other connectors.
