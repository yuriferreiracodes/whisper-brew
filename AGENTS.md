# Rules for Whisper Brew

Whisper Brew is a Windows app for local voice typing. Hold F8 to record and
release it to transcribe. The floating button and tray menu toggle recording.
Run start.vbs to start whisper_brew.py with the local Windows virtual environment.

## Code

Keep the code simple. Use the existing queue for transcription and Qt signals
for UI updates. Keep model loading and inference off the UI thread. Close the
microphone on stop and on failure. Check how each change affects the recording
state, window focus and clipboard. Avoid new dependencies without a clear need.

## Design

Keep the floating microphone small and readable at different Windows display
scales. It must not take focus from the target app. Keep the button and tray
in sync. Use the existing Qt drawing code and inline SVG. Use red for recording
and amber for transcription. Keep errors distinct from active recording.

## Languages

Use English for code, comments, UI labels, logs, documentation, commits and
pull requests. Speech recognition defaults to Portuguese. Use LABELS for status messages. LANGUAGE controls
Whisper recognition. INITIAL_PROMPT helps it recognize technical terms.

## Before a pull request

Run these checks from the project root and fix any failures.

```bash
python -m py_compile whisper_brew.py
git diff --check
git diff --cached --check
```

For behavior changes, test on Windows with a microphone, the local model
and an NVIDIA GPU with CUDA. Use a disposable text editor and sample speech.

- Start the app and wait for the ready state.
- Hold F8, speak, then release. Check that the text reaches the intended window.
- Start and stop with the floating button and the tray menu.
- Check a short tap, a change of focus and an unavailable microphone.
- Check that the microphone stops and that the next recording works.

Report any checks you could not run. Never present a syntax check as a
successful hardware test.

## Pull requests

Open each pull request against main. Keep one purpose per pull request.
Use this description template.

```markdown
## Why
Explain why this change is needed.

## Changes
Describe what changed.

## Acceptance Criteria
- Given: Initial context.
- When: An action occurs.
- Then: Expected behavior.

## Testing
Describe what you tested and what remains unverified.

## Impact
Describe effects on users, privacy, performance and compatibility.
```

## Commits

Use an English imperative title such as "Fix microphone cleanup".
Explain why the change is needed in the body.

## Model and performance

Keep inference local. The current model uses faster-whisper with CUDA and
float16. For model or decoding changes, compare the same sample phrases
before and after. Report transcription time and recognition errors separately.

## Privacy and secrets

Never commit keys, local environment files, virtual environments, model
weights, recordings, transcripts or logs. The current whisper_brew.log contains
recognized text. Treat it as private. Use synthetic examples in issues and
pull requests. Keep audio and transcripts off external services.
