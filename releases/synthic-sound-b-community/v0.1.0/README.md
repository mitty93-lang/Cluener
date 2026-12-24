# Synthic Sound-B Community v0.1.0

Adam Joseph Rivers, CEO & Founder, Synthicsoft Labs LLC  
First-party attribution: https://github.com/mitty93-lang/NULLIFY

A small local AI-native cue board for the community. Name a short cue, put your own authorized WAV into a dedicated local folder, then explicitly trigger that cue from a browser button, command line or MCP tool. The browser plays the existing local recording after the operator enables sound. The server queues a cue; it does not claim that sound actually reached an audio device.

This is the deliberately simple standalone community starter. It does not include or depend upon a private product's source code, production routes, model-specific adapters, private clips, secrets, automated context recognition, long-form music, DJ functionality, calls or streaming integrations. The existing private implementation and previous Cluener code remain separate and untouched. The starter contains **no audio files, music, generated samples, recordings, executable model code or personal media**. The two cue names in the examples are metadata placeholders, not recordings or download links.

## Who it is for

- Educators, makers and hobbyists wanting a small, locally controlled cue board.
- Developers learning how a named, operator-enabled action can be exposed over a standard MCP stdio interface.
- Users who want to trigger their own short existing local audio clips without a remote service or model provider.

Use only audio you own or have authorization to play. This application does not fetch, create, reconstruct, alter, distribute or extract any audio, nor does it access a device microphone. It plays only explicitly configured local WAV bytes. If a recording is licensed for private use, that does not grant public streaming rights. Nothing is automatically played in a live call, broadcast or stream.

## Features

- Up to 24 named one-shot cues from operator-selected local PCM WAV files, maximum 20 seconds each.
- Accessible responsive browser control board, manual named cue buttons, explicit Enable sound and Stop and disconnect controls.
- One active authorized browser lease at a time. A new enabled browser replaces the previous lease; new sessions start at current cursor rather than replaying old triggers.
- Local operator command line trigger and two stdio MCP tools: list_cues and trigger_cue. The tools expose only names, durations and queue receipts, never file paths, audio bytes or arbitrary commands.
- Fixed literal loopback server, fresh per-run authorization token, per-browser expiring lease and strict bounded input validation.
- No external requests, remote login, telemetry, provider keys, background microphone or arbitrary-file endpoint.
- No run-time Python dependencies beyond standard library and a contemporary browser with Web Audio and PCM WAV support. Node.js or Playwright are optional qualification tools only.

## Installation and preflight

Requires Python 3.10 or newer. Extract the source-only ZIP to a fresh local directory. No Python package install is required for the core server.

    python --version
    python sound_b.py --help
    sha256sum -c SHA256SUMS
    python -B -m unittest -v test_sound_b

On Windows substitute py -3 and Get-FileHash -Algorithm SHA256. Verify the independently supplied package digest, not merely files inside an untrusted archive. Do not deploy this local starter to an externally reachable host or expose its port through a tunnel. It is intentionally single-machine, single-operator.

## Quickstart: use your own local recording

1. Create a new dedicated audio folder. Copy short existing WAV recordings you own or are authorized to use into it. Do not add real private recordings unless you intentionally want them available to the local player. The application does not inspect or modify the original files; it reads only the exact configured names.
2. Copy examples/cues.json into a new local configuration file. Replace victory.wav and milestone.wav with the actual short WAV file names and remove unused entries. Do not include paths, URLs, or unsupported format names in the cue file. For the first test, one entry is sufficient:

       {"cues":[{"name":"victory","file":"your-existing-cue.wav"}]}

3. From the extracted directory, start the board:

       python sound_b.py serve --config cues.json --audio-dir audio --state board-state.json

   On startup the program validates the explicitly selected files and retains their unchanged bytes in memory. The terminal prints a **private localhost URL** containing a one-time per-run token in its fragment, for example a localhost numeric address followed by a secret fragment. Open the actual printed URL in a contemporary local browser. Do not share that URL or state file.

4. Click **Enable sound**. This explicit browser gesture resumes its Web Audio context. The board displays configured names and durations, and no cue fires merely because the page opened. Click a named button. The browser queues that cue, obtains the exact existing WAV bytes from the authorized local server, decodes via its built-in audio API and plays once. Device volume and browser autoplay permission remain under your control.

5. From a separate terminal, after enabling the board, explicitly request a named cue:

       python sound_b.py trigger --state board-state.json victory

The command prints a JSON receipt, for example (seconds depends on your existing clip):

    {"queued":true,"id":1,"name":"victory","seconds":1.0,"status":"queued; audible playback not confirmed"}

Queue acceptance is not proof that the actual sound was heard. If the board is not enabled, the active session has expired, the cue is unknown or the rate limit is reached, the request is held. The local browser shows playback errors. Stop and disconnect stops the current playback, clears pending UI cues and closes its lease. Press Ctrl+C in the server terminal to stop the local board. It normally removes its own state file. It does not remove any audio files.

## MCP stdio setup

The board is a separate local HTTP process. A standard stdio MCP client launches a small connector process. It reads the private state file and uses a fixed numeric loopback connection; it cannot accept a URL, host, file path or arbitrary command from tool arguments.

The implementation supports the legacy MCP initialization lifecycle and protocol revisions 2024-11-05, 2025-03-26, 2025-06-18 and 2025-11-25 with newline-delimited UTF-8 JSON-RPC over stdin/stdout. Modern-only MCP 2026-07-28 stateless clients require a compatible legacy fallback; modern-only support is not included in v0.1.0. Consult your own client's configuration format. Official historical protocol reference: https://modelcontextprotocol.io/specification/2025-11-25

Example metadata only (adjust absolute paths to your local extracted source and the state file):

    {
      "mcpServers": {
        "synthic-sound-b": {
          "command": "python",
          "args": [
            "/ABSOLUTE/PATH/TO/sound_b.py",
            "mcp",
            "--state",
            "/ABSOLUTE/LOCAL/PRIVATE/board-state.json"
          ]
        }
      }
    }

A compatible client launches the connector, negotiates initialize, sends notifications/initialized, and reads tools/list. The server's stdio stdout contains JSON-RPC responses only; startup attribution and errors use stderr. Two available tools:

- list_cues: no arguments; returns only configured cue names and durations.
- trigger_cue: {"name":"victory"}; queue one named local cue for the current explicitly enabled browser. Reports success only for the queue, not audible playback. Includes configured clip duration in seconds. Unknown names, extra path/URL parameters and unavailable local board are rejected.

The MCP tools never inspect your entire audio folder, load arbitrary files, call external tools or automatically listen to a conversation. The operator starts and enables the board. The client invokes named actions explicitly. Request bodies are bounded, no batch JSON-RPC or streaming/audio replies. The bridge is deliberately a minimal two-tool server rather than a complete MCP SDK. See [CUE-EDITING.md](CUE-EDITING.md) for the complete manual editing and audition workflow. See TRANSITION.md and examples/agent-use.md for a standalone conversation transition convention that uses explicit cue intent and the returned duration without extra narration. These are optional instructions for an authorized client, not context recognition inside the server.

## Configuration reference

Required serve options:

- --config PATH: explicit regular JSON file, 64 KiB max, exactly one object key cues containing 1–24 name/file objects.
- --audio-dir DIRECTORY: dedicated existing local folder, not a symbolic link. Only explicitly named direct files are read; no recursion or globbing.
- --state PATH: new private state file; exclusive creation. The state contains the newly minted token and numeric port for this board. Choose a private user directory, never a synced/public folder. On POSIX owner-only 0600; on other systems protect the folder permissions with the local OS.
- --port INTEGER: optional local port, 0 chooses an available ephemeral loopback port. Literal 127.0.0.1 binding, no external listen address option.

Cue IDs use lowercase letters, digits, underscores and hyphens, 1–40 characters starting a letter. Audio filenames are portable simple basenames ending .wav (case-sensitive extension), no path traversal or separators. Regular local PCM WAV, mono/stereo, 1–4 bytes/sample, 8–192 kHz, more than zero frames and no more than 20 seconds. Maximum 8 MiB per file and 32 MiB total. Malformed/unsupported files, duplicate cue names, symlink files, absent assets and non-PCM types reject on startup. The starter does not convert MP3s, full-length tracks or compressed WAV. A single short cue plays once; no loop, gain normalization, crossfade or mixer. Add or remove named files by stopping and restarting with an updated local config.

## Architecture and data handling

    explicit local audio folder + cue metadata
                     -> bounded WAV intake (unchanged bytes in memory)
                     -> literal loopback board / fresh private token
                     -> operator-enabled browser lease
                     -> one-shot cue queue
                     -> local browser Web Audio playback

    compatible MCP stdio client
                     -> two explicit tools
                     -> private state file / fixed loopback HTTP
                     -> name-only queue request

The server listens only on numeric loopback and rejects unexpected Host/Origin headers. Protected paths require the per-run random token. Playback session claims mint a second random lease; only the most recently claimed active lease can read events/audio and a lease expires if polling stops for ten seconds. The browser removes the secret fragment from the address bar, keeps it in page memory only, and sends it via an explicit local header. Static files are allowlisted and local. CSP disallows external scripts, framing and other resources. Requests are bounded, no CORS allowance or external redirects. Trigger rate is four per second; event history is bounded to 32, and an overrun is explicitly skipped without stale replay. Playback events are consumed sequentially and non-looping. A second active board replaces the first lease, but an already playing short cue in the old tab may finish before the poll discovers replacement. Use a single tab.

No persistent audio copy, cue history or telemetry is written. The single ephemeral state file allows a locally launched connector to authenticate to the exact board. It is not an encrypted credential vault, externally exposed access gateway or hardened multi-user boundary. Other programs running with the same OS account and access to the local token are within the trusted operator boundary. Close unauthorized browser tabs and do not share the private startup URL. A crashed process may leave the state file; after confirming the previous local board has stopped, remove only that stale state file and restart. Do not delete a live state file.

The UI, stdio and HTTP server operate only on this computer. There is no direct audio injection into ChatGPT, phone calls, broadcast software, a model's voice channel or streaming targets. For real local cue playback use your own browser and configured authorized WAV file.

## Troubleshooting

- Missing/invalid WAV: check actual regular filename and PCM WAV metadata; use your own existing authorized recording and adjust config. The starter itself does not generate or convert audio.
- Cue request held: check that the server is running, state file corresponds to this run, browser has been explicitly enabled and has not timed out. Reopen the original printed URL if refreshed. Wait after rapid requests.
- No sound: check browser permission, OS audio output and volume; the queue receipt is not proof of audible playback. Enable again if the browser reports an expired session.
- State already exists: verify previous process stopped, then remove its stale state file or choose a fresh private one. No overwrite.
- Local port conflict: omit --port or use 0 to select another. Never expose the service to a public interface.
- MCP client errors: confirm command/path syntax, state path and compatible legacy protocol support. Connector stdout is dedicated JSON-RPC. Use direct CLI trigger for isolating local board behavior.
- No program audio, examples contain metadata only: supply a suitable own short WAV; there is intentionally no sample recording bundled.

## Reproducible qualification and packaging

    python -B -m unittest -v test_sound_b
    node --check web/app.js
    node ui_fixture.cjs
    python package.py ../Synthic-Sound-B-Community-v0.1.0.zip

Eight native tests use actual loopback HTTP and a real child stdio process, verify secret/host/origin/lease checks, unknown paths and malformed configuration, bounds, stale/overrun and duplicate headers, strict UTF-8 rejection for alternate encodings in actual child stdio and local HTTP/configuration/state inputs, state file protection and exact explicit tool dispatch. Transport tests use opaque non-audio byte sentinels and simulated PCM metadata, not playable audio. Node synthetic DOM/AudioContext fixture executes original browser JS to verify one-shot cue flow, no replay and disconnect, without producing sound. Optional browser_check.py uses Playwright and a simulated AudioContext; it requires a functioning local Chromium browser and the separate Playwright developer package. The qualification host's Chromium executable was unavailable, so actual graphical browser interaction and audible speaker playback are not qualified by this package. A real user can run the manual workflow with their own authorized WAV to verify actual playback.

Build writes a deterministic ZIP from manifest-approved contents only, fixed time and sorted paths, no local config, state, audio folder, test environment, or credentials. Compare external SHA-256 of the new ZIP to the published receipt. Source contains no bundled media and no private implementation. Version 0.1.0 is a clean-room local community starter; no earlier Cluener source modified.

## License and attribution

LicenseRef-NULLIFY-Attribution-1.0, exact canonical license included. Adam Joseph Rivers, CEO & Founder, Synthicsoft Labs LLC. Attribution displayed in terminal launch and browser footer. Preserve the complete license and creator attribution. Public license does not confer rights to audio files configured by users; keep those separately authorized. This source is independent, extensible starter code, not a copy of any private feature-rich system.
