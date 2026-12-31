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

Use English for code, comments, logs, documentation, commits and pull requests.
The interface supports English, Brazilian Portuguese and Spanish. Put all interface
text in i18n.py in the three languages. In settings.json, ui_language controls the
interface, language controls Whisper recognition and initial_prompt helps it
recognize technical terms.

## Before a pull request

Run these checks from the project root and fix any failures.

```bash
python -m compileall -q -x .venv .
python -m unittest
git diff --check
git diff --cached --check
```

The unit tests also run on GitHub for each pull request. For changes to recording,
focus, clipboard or the hotkey, also run the end-to-end checks on Windows. They use
the real model and windows, and a Windows voice instead of the microphone.

```bash
python e2e.py
```

For behavior changes, test on Windows with a microphone, the local model
and an NVIDIA GPU with CUDA. Use a disposable text editor and sample speech.

- Delete settings.json, start the app and complete the first-run guide.
- Start the app and wait for the ready state.
- Hold F8, speak, then release. Check that the text reaches the intended window.
- Start and stop with the floating button and the tray menu.
- Check a short tap, a change of focus and an unavailable microphone.
- Check that the microphone stops and that the next recording works.

Report any checks you could not run. Never present a syntax check as a
successful hardware test.

## Installer

installer/setup.ps1 installs Python and the locked packages in the app folder.
Add new Python files to installer/whisper_brew.iss. After an installer change,
test a clean install, the first start and an uninstall.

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

Keep inference local. The app uses faster-whisper large-v3-turbo with CUDA
and float16, or the small model on the CPU with int8 when CUDA is unavailable.
For model or decoding changes, compare the same sample phrases before and after. Report transcription time and recognition errors separately.

## Privacy and secrets

Never commit keys, local environment files, virtual environments, model
weights, recordings, transcripts or logs. Log recognized text only
when log_transcripts is on. Treat whisper_brew.log and settings.json as private.
Use synthetic examples in issues and pull requests. Keep audio and transcripts off external services.
