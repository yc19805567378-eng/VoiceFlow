# Windows downloads and first launch

[简体中文](windows.zh-CN.md) · [Project home](../README.md) · [GitHub releases](https://github.com/yc19805567378-eng/VoiceFlow/releases)

**v0.99 Beta (build R46)** · [Release page](https://github.com/yc19805567378-eng/VoiceFlow/releases/tag/R46). Click the file names below for direct downloads.

## Requirements

- 64-bit x64 Windows 10 or Windows 11 and a working microphone.
- The planned portable core includes the CPU runtime. Select at least one matching model package. Neither Python nor the CUDA Toolkit is required for the portable build.
- NVIDIA acceleration is optional. It requires a compatible GPU/driver and the matching model-specific runtime archive. A CPU-only installation remains available.
- Extract to a writable folder. Ensure enough temporary disk space for both downloaded archives and the extracted application.

## Which files do I need?

Start with **core + SenseVoice** for the smallest download, or **core + Qwen3-ASR** (about 1.88 GiB) if you prefer Qwen. Add a matching GPU package for NVIDIA acceleration.

| Asset | Local ZIP size | Use |
| --- | ---: | --- |
| [`VoiceFlow-R46-core.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-core.zip) | 51.6 MiB | Required application and CPU runtime |
| [`VoiceFlow-R46-SenseVoice.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-SenseVoice.zip) | 414.8 MiB | SenseVoice model |
| [`VoiceFlow-R46-Qwen3-ASR.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-Qwen3-ASR.zip) | 1,868.5 MiB | Qwen3-ASR model |
| [`VoiceFlow-R46-GPU-SenseVoice.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-GPU-SenseVoice.zip) | 1,390.0 MiB | Optional NVIDIA runtime for SenseVoice |
| [`VoiceFlow-R46-GPU-Qwen3-ASR.zip`](https://github.com/yc19805567378-eng/VoiceFlow/releases/download/R46/VoiceFlow-R46-GPU-Qwen3-ASR.zip) | 717.4 MiB | Optional NVIDIA runtime for Qwen3-ASR |

For a first CPU-only trial, use the core and SenseVoice ZIPs, about 466.4 MiB combined. The NVIDIA archives contain only runtime files, so an NVIDIA installation also needs the core and its model ZIP. The two GPU archives share some runtime components.

## Extraction and first use

1. Use the direct links above or open **Assets** on the R46 release page. GitHub's **Source code (zip)** and **Code → Download ZIP** are source archives, not the portable application.
2. Create one new folder and extract the core, one or more model packages, and the optional matching GPU package into the same directory. Merge same-version folders and preserve their paths. Do not put each ZIP into a separate child folder.
3. Keep `VoiceFlow.exe`, its DLLs and the `asr`, `models` and `runtime` directories together. Never copy just the EXE.
4. Double-click `VoiceFlow.exe`. Open settings by double-clicking the tray icon, choose a microphone and installed model, then select **Save and apply**. Wait until the model status reports idle.
5. Open Notepad, place the caret in the editing area, and press **Ctrl + Shift + Space** to start listening. Say “今天天气不错”, pause, and check the recognized text. Press the same shortcut again to stop. If changed, use the shortcut shown in settings.

The tray menu also offers `Ctrl + Alt + H` to toggle the floating recorder and compact ball. Exit from the tray menu.

## Adjust the recorder

![Recording shortcut, microphone and noise reduction](images/record.png)

Try microphone noise reduction if typing or fan noise interferes. Compare the same sentence with it on and off. Increase the pause setting if sentences split too early, or shorten it for quicker short phrases. The 800 ms preset measures silence. Recognition takes additional time.

For audible feedback, choose a recording event, enable its sound and use the preview button.

![Event sounds in dark mode](images/night.png)

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `VoiceFlow.exe` is missing | The downloaded file may be the source archive. Download the core and one model using the table above. |
| No model appears | Verify the matching model ZIP was extracted beside the EXE. Rescan models from the tray menu. |
| Audio is captured but no text appears | Check the Windows microphone permission and input level, then select the active physical microphone in settings. |
| Text appears in history but is not typed | Focus the target editor and check the text injection mode. Paste mode uses the Windows clipboard. |
| GPU package still uses CPU | Install the runtime matching the selected model, check the NVIDIA driver and available VRAM, and set inference to automatic. Busy or low-memory GPUs may fall back to CPU. |

Compare the result for each downloaded ZIP with the matching entry in the [R46 ZIP checksums](R46-SHA256SUMS.txt). Run this example in the download folder.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\VoiceFlow-R46-core.zip
```

Speech recognition runs locally. Industry-pack updates connect to the selected pack source. Remove recordings, recognized text and personal dictionary content before submitting a diagnostic report.


Testing so far covers the development machine. Clean Windows 10/11 validation is pending. Game chat support varies. Try Notepad first to check recognition and text entry.
