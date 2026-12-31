# Murmur

Murmur turns speech into text on **GNOME Wayland**. Dictate in the editor, transcribe an audio file, or use a global shortcut to paste speech into another app. Choose between [TinyASR](https://github.com/dkaraush/tinyasr) and [Whistle](https://cactuscompute.com/blog/whistle). Both run offline after setup.

| Choose a model in the header | Dictate with Whistle |
| --- | --- |
| ![Murmur in dark mode with the model menu open, showing TinyASR and Whistle](screenshots/main.png) | ![Murmur in light mode with Whistle selected, a sample transcript and timing statistics](screenshots/whistle.png) |

## Choose a speech model

Open the menu beside **Murmur** in the title bar, or go to **Settings → General → Speech model**. Pick a model before recording or opening a file. The global shortcut uses the same selection, even when the editor is closed.

| Model | Language options | When to choose it |
| --- | --- | --- |
| **TinyASR** (default) | 94 language, dialect and script choices | Pick a specific language or script from the searchable list. |
| **Whistle** | Dutch, English, French, German, Italian, Polish and Spanish | Choose **Auto-detect** to identify one of these seven languages, or select the language yourself. |

Murmur remembers the last language you picked for each model. Switching models updates the language list and leaves your draft intact. Microphone, vocabulary, history and clipboard settings are shared.

**Compare the two models** by choosing a language both support and opening a short recording with **Ctrl+O**. Switch models, select the same language and open the same file again. Murmur appends the second transcript below the first. The timing below the editor is for the latest transcription.

## Quick start on Fedora Workstation

Murmur targets x86-64 Linux with GNOME, Wayland and PipeWire. These instructions were tested on Fedora Workstation. Use a recent Rust toolchain supporting the 2024 edition. Initial setup downloads about 1.3 GB of TinyASR models, the 16.9 MB Whistle model and the Cactus runtime. Allow about 6 GB of free space for the checkout, build cache and installed copy.

### 1. Install dependencies

Run this in a terminal on Fedora. If you already have a working FFmpeg installation, keep it.

```sh
sudo dnf install git curl cargo rust gcc libcxx-static libcxxabi-static \
  python3 python3-gobject python3-cairo \
  glib2 gtk4 gtk3 libadwaita pipewire-utils wl-clipboard libevdev \
  xorg-x11-server-Xwayland
command -v ffmpeg >/dev/null || sudo dnf install ffmpeg-free
```

### 2. Get the source

Choose **Code → Download ZIP** on GitHub, extract the archive and open a terminal in the folder containing `prepare.sh`. Alternatively, clone the repository using its **Code → HTTPS** URL and enter the project directory.

### 3. Build and try it

Run the following commands as your normal desktop user. The first one makes the scripts executable if you downloaded a ZIP.

```sh
chmod +x prepare.sh murmur.py install.sh uninstall.sh
./prepare.sh
./murmur.py
```

The setup script checks the SHA-256 digests of the Whistle weights and Cactus runtime archive before linking `libwhistle.so` locally. It also compiles the pinned TinyASR source with Cargo and verifies its 39 files against `models.sha256`. Downloaded models and generated libraries stay out of Git.

**Updating an existing TinyASR install?** Close Murmur, install the new dependencies above, update the source and run `./prepare.sh` followed by `./install.sh`. The setup script reuses verified model files. Your preferences and history are preserved.

In Murmur, select your spoken language. Click the microphone, wait for **Listening**, say a sentence and click again. Your words appear in the editor. Click **Copy** for the whole transcript, or press **Ctrl+S** to save a text file.

### 4. Install for daily use

Close the trial window and run the installer from the same directory.

```sh
./install.sh
```

Open **Murmur** from GNOME Activities. Enable the global shortcut from this installed copy so GNOME can still launch it if you move the source folder. No administrator access is needed for the app installation.

## Dictate into other apps

1. Click the gear, open **Shortcuts** and enable **Global shortcut**. The default is **Super+Shift+D**. To change it, click the pencil, press a new combination and choose **Save**.
2. Choose **Tap to speak** or **Hold to speak**. Tap starts on the first press and finishes on the second. Hold records while you hold the keys. Release all keys when finished.
3. Put the cursor in any field that accepts paste, such as a chat, document, email or search box. Use the shortcut, wait for **Listening**, then speak. Keep the same field focused until your text appears.

![The floating indicator while listening, transcribing and reporting the result](screenshots/indicator.png)

Drag the indicator to reposition it. It remembers the screen and position. Double-click to reset it. If the microphone takes a moment to start, **Starting…** appears until audio arrives. The indicator shows no transcript. GNOME notifications provide a fallback when XWayland is unavailable.

Dictation started in another app stays out of the Murmur editor. Automatic paste sends **Ctrl+V**, or **Ctrl+Shift+V** in recognized terminals. Murmur never sends Enter. If it detects a window change, it skips insertion. A five-minute limit stops global recording and copies the result without pasting.

## Settings

| General | Shortcuts | Vocabulary |
| --- | --- | --- |
| ![General settings showing Whistle and Auto-detect under Speech input](screenshots/general.png) | ![Shortcut recorder and recording modes](screenshots/shortcuts.png) | ![Custom names and replacement phrases](screenshots/vocab.png) |

- **Microphone** follows the system default unless you choose a specific input. Refresh the list after connecting a new device.
- **Restore after automatic paste** puts the previous clipboard item back after dictation. It preserves one format per item, so rich formatting can be lost. If the previous item is unreadable or larger than 32 MiB, Murmur skips automatic insertion. **Auto-copy in Murmur** copies each new passage from the editor.
- **Save transcription history** is off by default. Turn it on before dictating to retain your last 50 completed dictations and file transcriptions locally. Murmur saves the new passage before attempting to paste.
- **Statistics** show audio duration, processing time and an estimated word count. For live speech, finish time runs from stopping to final text. For files it includes decoding. Pasting time is excluded.
- **Vocabulary** accepts one term per line. Use `TinyASR` to preserve spelling or `gee tee kay = GTK` to replace a spoken phrase. The first 32 distinct preferred terms guide recognition. All entries apply to matching text.

## Recover text after a missed paste

Open Murmur and press **Ctrl+H** or click the clock beside the gear. If history was enabled, the latest passage appears first. Search for a phrase, click **Copy**, then paste it into the intended field. Use the trash button to remove an entry. **Clear all** removes every entry, including ones hidden by a search. Turning history off stops future saves and leaves existing entries available.

![Searchable transcription history with sample entries and individual Copy and Delete buttons](screenshots/history.png)

## Keyboard shortcuts in Murmur

| Action | Keys |
| --- | --- |
| Dictate | Ctrl+Space |
| Cancel recording | Esc |
| Open an audio file | Ctrl+O |
| Save the editor as text | Ctrl+S |
| Copy the full transcript | Ctrl+Shift+C |
| Open transcription history | Ctrl+H |

## Troubleshooting

- **Whistle setup fails** — install `libcxx-static` and `libcxxabi-static` and rerun `./prepare.sh`. If your system has `libc++.a` and `libc++abi.a` outside `/usr/lib64`, set `LIBCXX_DIR` to the directory containing both archives.
- **Missing language** — check the model menu. Whistle lists its seven supported languages and Auto-detect. Switch to TinyASR to see the full language and script list.
- **No sound** — check the input under **GNOME Settings → Sound** and **Murmur → Settings → General**. Wait for the listening indicator. A disconnected selected input must be reselected or changed to the system default.
- **Shortcut does nothing** — launch the installed app, toggle **Global shortcut** off and on, and try an unused key combination. GNOME can reserve system shortcuts.
- **Hold mode unavailable** — global Hold needs existing permission to query the state of the chosen keys on Linux input devices. Try Tap mode. The installer does not change device permissions.
- **Text did not appear** — automatic insertion requires access to `/dev/uinput`. Some apps block paste or use different keys. Murmur cannot confirm that the destination accepted the paste. Turn off clipboard restoration to keep future results available for manual paste, or enable history for recovery.
- **File will not open** — check that FFmpeg can decode the audio format and that the file is local.

## Privacy and removal

Audio stays in memory. Murmur only opens the selected input when dictation starts. It buffers incoming audio while the model loads. A shortcut launched with the editor closed keeps the app and hidden indicator ready for up to three minutes after a dictation. The microphone and shortcut key checks stop between recordings. Murmur does not install a login service.

Closing the editor discards unsaved edits. Optional history contains text, time and source type. It excludes audio, filenames, clipboard contents, edits and cancelled recordings. The database is unencrypted and restricted to the current user. Clipboard managers may retain copied text independently.

| Local data | Default location |
| --- | --- |
| Installed app | `~/.local/share/murmur-dictation/` |
| Preferences, vocabulary, shortcut and indicator position | `~/.config/murmur-dictation/` |
| Optional transcription history | `~/.local/state/murmur-dictation/history.sqlite3` |

To uninstall, clear history first if you want to remove its entries, close Murmur and run `./uninstall.sh` in the source folder. This removes the installed app and its GNOME shortcut. Preferences, history, exported files and the source folder are retained.

## Third-party licenses and attribution

These licenses cover the named third-party components. The installer copies the license texts into the app’s `licenses/` directory.

| Component | Source and use in Murmur | License |
| --- | --- | --- |
| Whistle by Cactus Compute | [Model weights, revision 88cb00e](https://huggingface.co/Cactus-Compute/whistle/tree/88cb00eeb8928ddbcd410b491584f938ba030b07). Murmur downloads the original `whistle.cact` without modifying it. | [Apache 2.0](licenses/Cactus-Whistle) |
| Cactus by Cactus Compute | [Linux x86-64 runtime 4.2.2](https://huggingface.co/Cactus-Compute/cactus/tree/d5ad8824d2f5305114f9b2eceb1e7c682b4edfc1/releases/4.2.2/linux-x86_64). The setup script links the upstream `libcactus.a` into a private shared library for the Python binding. | [Apache 2.0](licenses/Cactus-Whistle) |
| LLVM Project | [libc++](https://libcxx.llvm.org/) and [libc++abi](https://libcxxabi.llvm.org/) from Fedora provide the C++ runtime linked into `libwhistle.so`. | [Apache 2.0 with LLVM exceptions and included notices](licenses/LLVM) |
| TinyASR by dkaraush and contributors | [Engine and model files, revision c2e03f2](https://github.com/dkaraush/tinyasr/tree/c2e03f26442ab2e4b9e14c3919a85eede2f86d84) | [Apache 2.0](licenses/TinyASR) |
| Silero Team | [Silero VAD](https://github.com/snakers4/silero-vad) for voice activity detection in TinyASR | [MIT](licenses/Silero-VAD) |

TinyASR also credits [YODAS v3](https://huggingface.co/datasets/espnet/yodas3) (ESPnet, CC BY 3.0) and [kotib.ai](https://kotib.ai/) for contributions to the Uzbek model.
