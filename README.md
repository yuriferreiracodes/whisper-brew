# Whisper Brew

Speak in Portuguese. Whisper Brew types your words in a Windows app.
It works offline on your PC.

## What you need

- A Windows PC with an NVIDIA GPU and CUDA
- A microphone
- Python and the app packages in `.venv/`
- The faster-whisper large-v3-turbo model in `model/`

## How to use it

1. Double-click `start.vbs` and wait for **Ready**.
2. Click where you want to type.
3. Hold **F8** and speak.
4. Let go of **F8**. Your text appears in the app.

You can also click the mic button to start and click it again to stop.

## Privacy

Your voice stays on your PC.
Whisper Brew uses the clipboard to paste your text.
It also saves your text in `whisper_brew.log`. Keep this file private.
