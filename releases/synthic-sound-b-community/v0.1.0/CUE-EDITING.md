# Prepare a short cue from your own recording

Synthic Sound-B Community v0.1.0 | Adam Joseph Rivers, CEO and Founder, Synthicsoft Labs LLC

This is an independent, manual editing workflow suitable for a person or an authorized assistant operating an ordinary local audio editor. The Community board plays already-prepared, user-supplied short files. It does not provide transcription, editing, music generation, source separation, automatic cue detection, full-track processing or a DJ engine. The instructions do not describe a private or proprietary implementation.

## 1. Select and preserve an authorized source

Use a local recording that you supplied or have authorized access to edit and play. Keep the original untouched, and make a working copy in a separate local editing workspace. Do not fetch protected recordings, supply missing musical material, or recreate a missing phrase. Any transcription or listening must use the actual permitted source. If source access is missing, stop and ask for that recording rather than substitute one.

## 2. Locate a complete moment

Listen to the source from before the intended moment through its ending. If useful, use a source-based local transcription or a manually written timing note to locate a complete line or short self-contained chorus. Check the audio itself: transcription may miss words, instrumental transitions, pauses, the downbeat, or the end of a phrase. For a musical cue, locate the landing or drop and enough preceding and following material for it to make sense without the rest of the recording. For a spoken or nonmusical cue, use the completed phrase and its natural tail instead. Do not copy lyrics into configuration or logs.

## 3. Choose natural edit points

Mark the beginning and ending on complete words, with any needed breath or brief lead-in. Where relevant, align the edit to a natural musical measure or phrase boundary; use the actual source rhythm, not a newly generated musical sequence. Retain the landing and a short existing tail where the selected source permits it. For the Community board, select material that fits a maximum of 20 seconds without clipping words or cutting an important ending. If it cannot fit, use a distinct complete shorter moment or split the authorized source into individually named coherent cues. Each cue is a separate explicit action; no automatic chaining.

## 4. Trim without rebuilding the recording

Trim the working copy to the selected region using your local editor. Do not rearrange or reconstruct missing passages. If needed, apply only tiny anti-click fades to the very start and end, using the existing material; avoid fading over the beginning of a word, attack, or important musical ending. Keep dynamics and phrasing intact. Do not add new music, synthetic speech, or effects.

## 5. Audition the actual result

Listen to the resulting file in the intended playback environment. Verify the first word or musical attack, continuous line, beat or drop, last word, and natural ending. Compare it against the source and move the edit markers if necessary. Check that the audible beginning and ending are free of discontinuity clicks. Check playback loudness and duration using the local editor, and audition any correction before saving. Preserve the original and retain only the source-derived cue. If an assistant cannot actually listen or render audio in its environment, it must report what it verified (for example duration or file validation) rather than say the audible result was confirmed; the user can audition it.

## 6. Export and document a cue

Export the prepared cue as ordinary uncompressed PCM WAV, mono or stereo, 8/16/24/32-bit, 8–192 kHz, no longer than 20 seconds and within the board's per-file and aggregate limits. Read the README for exact supported bounds and startup instructions. Place the approved file under the local audio folder. Use a safe direct basename, such as `celebration.wav`; choose a simple explicit cue name, such as `celebration`. In the board's JSON configuration, put only the cue name and filename; aliases belong to the assistant's explicit local use instructions, not the board schema. Duration is derived from the actual WAV metadata by the local board and included in its cue list and queue receipt. Keep any source, edit notes, or authorization information private; do not distribute the source or cue itself unless separately authorized.

Non-audio metadata example (the filename is a placeholder; no recording is supplied):

```json
{"cues":[{"name":"celebration","file":"celebration.wav"}]}
```

## 7. Verify one-shot and conversational use

Start the local board, open the displayed local URL, and enable sound by deliberate browser interaction. Trigger the configured name once. Confirm that the correct cue plays once and ends naturally, with no repeat or unwanted overlap. Stop if necessary and correct the source edit or cue mapping locally before retesting.

For assistant-driven use, follow [TRANSITION.md](TRANSITION.md): map an explicit cue name or previously agreed alias to one request, keep the expected short playback interval free of overlapping commentary where the client supports it, and resume the prior conversation naturally. A queue receipt proves acceptance and supplies duration, not that a speaker or listener heard it. Only an actual playback audition establishes audible results.

## Outcome

A locally stored, explicitly authorized short cue; its configured name, optional client-side alias, and measured duration; an intact source recording; and a user-auditioned one-shot playback test. The original recording and local private configuration remain outside the community source package.
