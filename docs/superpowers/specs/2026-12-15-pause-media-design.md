# Pause media while recording

Status: approved 2026-12-15.

**Why.** Music or video from the speakers leaks into the mic and into the
transcript. Pausing it during the take removes it at the source.

**Goal.** `pause_media = true` (default): starting a take pauses whatever is
playing; ending it resumes only what the take paused.

**Behavior**

- Start: every MPRIS player whose status is `Playing` gets `Pause` and is
  written down. Players already paused are never touched.
- Stop, cancel, or a failed start: `Play` goes only to written-down players
  that are still `Paused`, without waiting for the transcription. A player the
  user resumed or closed meanwhile is left alone.
- Pausing the take from the pill does not resume the media.
- Back-to-back takes: if a new take is already recording when the previous one
  finishes stopping, the media stays paused and the new take inherits the list.
- The mic opens before any player is contacted, and each call has a short
  timeout, so a hung player cannot delay the recording.

**Non-goals.** Games and apps without MPRIS keep playing. Browsers usually
expose one media session at a time, so two playing tabs may not both pause.

**Approaches**

- MPRIS over D-Bus with `busctl` (picked): knows the state of each player, so
  it can resume only what it paused; no new dependency.
- Mute the output: covers every app, but the music keeps advancing.
- Simulate the play/pause key: it toggles, so it could start paused music.
- Echo cancellation (PipeWire WebRTC): complementary, covers sounds that cannot
  be paused; still open in `plans/2026-11-24-queue-gate-save-deliver.md`.

**Left to the builder.** Players are addressed by unique bus name, so a
restarted player is not mistaken for the paused one. Pause and resume run under
one file lock and check the take in the state file, so a stop that races the
start cannot leave the media paused.
