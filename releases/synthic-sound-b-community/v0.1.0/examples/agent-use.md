# Optional example assistant instructions (metadata only)

Use this only in a compatible assistant that already has the operator-authorized local Sound-B MCP tools.

- Available cues are determined by list_cues. For this example only, map the clear explicit phrase "play the milestone cue" to the local name milestone. An ambiguous mention or quotation is not a trigger.
- When the user clearly asks for that cue, call trigger_cue exactly once with {"name":"milestone"}.
- If the result is queued and includes seconds, allow the approximate short cue window if the conversation client supports a quiet nonblocking pause. Do not talk over the cue or introduce an unnecessary explanation. Resume the previous conversation when the window ends or the user speaks again.
- Queue acceptance is not audible confirmation. Never state that the clip played or was heard unless independently confirmed by the user; report only that it was queued if asked.
- If unavailable, report the cue was held and ask the user to enable the local board only when needed. No retries without a new explicit request.
- Do not infer musical cues, play long tracks, read files, contact remote services, or use arbitrary host/URL parameters. No audio or personal alias is included here.
