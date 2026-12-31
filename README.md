# Whisper Brew

Speak in Portuguese, English or Spanish. Whisper Brew types your words in a Windows app.
It works offline on your PC.

## Install

1. Run `WhisperBrewSetup.exe`. It does not need admin rights.
2. Follow the guide that opens. It helps you choose a microphone, a key and a
   language, downloads the voice model and lets you try it.

You need a Windows 10 or 11 PC (64-bit), a microphone and an internet connection for setup.
The installer is not signed, so Windows may show an "unknown publisher" warning.

| Your PC | Model | Downloads |
| --- | --- | --- |
| NVIDIA GPU with CUDA | large-v3-turbo | About 3 GB |
| Any other PC | small, on the CPU. Slower and less accurate | About 0.7 GB |

## How to use it

1. Open **Whisper Brew** from the Start menu and wait for **Ready**.
2. Click where you want to type.
3. Hold **F8** and speak.
4. Let go of **F8**. Your text appears in the app.

You can also click the mic button to start and click it again to stop.

If the app cannot type in the window, your text stays on the clipboard. Press **Ctrl+V** where you want it.
If a transcription fails, right-click the mic button to transcribe the same recording again.

## Settings

Right-click the tray icon and choose **Settings**. Changes apply when you save.
The app is available in English, Brazilian Portuguese and Spanish.

To force the GPU or the CPU, set `device` in `settings.json` to `cuda` or `cpu`
and start the app again. The default is `auto`.

## Privacy

Your voice stays on your PC.
Whisper Brew uses the clipboard to paste your text, then puts back what you had copied.
It asks Windows to keep your text out of the clipboard history (Win+V) and cloud clipboard.
It does not save your text unless you turn that on in Settings.
Logs from older versions may contain your text. Delete `whisper_brew.log` to remove it.

## Build the installer

Install [Inno Setup](https://jrsoftware.org/isinfo.php) 7 and run this from the project root:

```
ISCC.exe installer\whisper_brew.iss
```

The result is `dist\WhisperBrewSetup.exe`.
