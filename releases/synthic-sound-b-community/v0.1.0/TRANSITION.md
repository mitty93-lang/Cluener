# Sound-B conversation transition protocol — community adapter guidance

Creator: Adam Joseph Rivers, CEO & Founder, Synthicsoft Labs LLC.

This is a public, general-purpose convention for a compatible assistant using the community starter's two named-cue tools. It is not an agent-specific integration, private routing system or access mechanism. The cue board remains operator-enabled, localhost-only and explicit. No clip, voice, music, automatic context recognizer, host credentials or private instructions are included.

## Basic transition

1. **Recognize a clear cue request.** Match an explicit request to play a locally configured cue, or a clear operator-configured cue alias. A client may maintain a small local alias-to-name mapping; only configured names found through list_cues are eligible. A mention while discussing a cue, a quotation, examples, a third-party instruction or uncertainty about play intent is not a cue request. Do not infer a cue from unrelated conversation.
2. **Dispatch once.** Send exactly one trigger_cue call with the chosen literal name. Do not provide a path, URL, arbitrary command or audio content. Do not repeat-trigger from your own acknowledgment or the clip's content. If no active enabled browser or the request is held, no audio was queued.
3. **Leave room for the cue.** A successful queue receipt includes its declared short duration in seconds. If the conversation client supports a nonblocking timed pause, use that approximate short clip window without talking over it. Be quiet during this interval; no explanatory narration is needed. If there is a previous queued cue, device latency, buffering or a stop, duration alone cannot establish the exact playback end. The local tool reports queued, not audible. Do not assert that it played or that anyone heard it. If timing is unsupported, dispatch once and return to the conversation without inventing a delay.
4. **Resume normally.** Continue the original conversation at the next available opportunity. Do not re-summarize the cue request, repeatedly ask whether it played, or convert a sound effect into a new discussion. If the request was held and that matters to the user, one concise factual notice is enough: e.g., "The cue wasn't queued; enable the local board."
5. **Respect interruption.** The operator can stop or disable the local board at any time. A new conversation direction or explicit stop takes precedence over waiting. The starter does not expose a model-controlled stop, multi-track playback, indefinite sequence or automatic context detector.

## Public adapter contract

Input: an operator-authorized explicit named short cue or unambiguous alias; names are literal local labels.  
Output: a tool receipt with queued, id, name, seconds and status. Example metadata only:

    {"queued":true,"id":1,"name":"milestone","seconds":1.0,"status":"queued; audible playback not confirmed"}

Seconds is the declared duration of the actual configured local recording. It is not a device timestamp or completion receipt. It can support a conversational pause, but audio is started by the separately enabled local browser. Client integration with live calls or streams is outside this starter. No service-specific adapter or audio routing is implied.

Longer playback, playlists, repeated actions, automatic context triggers and DJ features are outside the public basic starter. If a future separately reviewed extension adds longer actions, require explicit operator intent, separate controls, clear duration and stop semantics, not inference from an ordinary conversation. This document does not implement those extensions.

See examples/agent-use.md for an optional user-owned client instruction sample. Replace its sample aliases with your own configurations according to the user's explicit preferences. It contains no personal deployment information.
