# Murmur

Murmur turns speech into text on **GNOME Wayland**. Dictate a note, transcribe an audio file, or use a global shortcut to paste speech into a text field in another app. [TinyASR](https://github.com/dkaraush/tinyasr) runs locally. Once setup is complete, transcription works offline.

| Dictation and editing | Searchable history |
| --- | --- |
| ![Murmur with a sample transcript, audio length, finish time and word count](screenshots/main.png) | ![Optional history with search and per-entry Copy buttons](screenshots/history.png) |

## Download and install on Fedora Workstation

**[Download Murmur 1.0.0 for Fedora x86-64](https://github.com/user9091/murmur/releases/download/v1.0.0/murmur-dictation-1.0.0-1.x86_64.rpm)** · [Release notes and SHA-256 checksum](https://github.com/user9091/murmur/releases/tag/v1.0.0)

The RPM includes the compiled engine and all 39 compressed model files, about 1.3 GB. Use it on GNOME Wayland with PipeWire. No compiler, Git checkout or separate model download is needed.

1. Download the **.rpm** asset. Open a terminal in the folder containing it.
2. Install it with DNF. Fedora will resolve the desktop and audio dependencies. The RPM is unsigned. You can verify its checksum first by downloading `SHA256SUMS` into the same folder and running `sha256sum -c SHA256SUMS`.

   ```sh
   sudo dnf install ./murmur-dictation-1.0.0-1.x86_64.rpm
   ```

3. Open **Murmur** from Activities or run `murmur-dictation`. Choose a language, click the microphone, wait for **Listening**, speak and click again. To dictate in other apps, enable **Settings → Shortcuts → Global shortcut**.

If you previously installed from source, turn off the global shortcut, close Murmur and run the old copy’s `uninstall.sh` before switching to the RPM. This prevents the per-user launcher from taking precedence and preserves your preferences. Re-enable the shortcut from the new app.

To remove the RPM, disable the global shortcut, close Murmur and run `sudo dnf remove murmur-dictation`. Preferences and history stay in your account.

## Build from source instead

Murmur targets x86-64 Linux with GNOME, Wayland and PipeWire. These instructions were tested on Fedora Workstation. Use a recent Rust toolchain supporting the 2024 edition. Initial setup downloads about 1.3 GB of compressed language models. Allow about 6 GB of free space for the checkout, build cache and installed copy.

### 1. Install dependencies

Run this in a terminal on Fedora. If you already have a working FFmpeg installation, keep it.

```sh
sudo dnf install git cargo rust gcc python3 python3-gobject python3-cairo \
  glib2 gtk4 gtk3 libadwaita pipewire-utils wl-clipboard libevdev \
  xorg-x11-server-Xwayland
command -v ffmpeg >/dev/null || sudo dnf install ffmpeg-free
```

### 2. Get the source

On this GitHub page, choose **Code → Download ZIP**, extract the archive and open a terminal inside the extracted folder beside `prepare.sh`. You can also clone with the URL from **Code → HTTPS**.

### 3. Build and try it

Run the following commands as your normal desktop user. The first one makes the scripts executable if you downloaded a ZIP.

```sh
chmod +x prepare.sh murmur.py install.sh uninstall.sh
./prepare.sh
./murmur.py
```

The setup script fetches the pinned TinyASR source, compiles the native library with Cargo and verifies all 39 model files against `models.sha256`. The language menu offers 94 language, dialect and script choices. Only the selected speech model loads.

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
| ![Microphone, language, clipboard, history and feedback](screenshots/general.png) | ![Shortcut recorder and recording modes](screenshots/shortcuts.png) | ![Custom names and replacement phrases](screenshots/vocab.png) |

- **Microphone** follows the system default unless you choose a specific input. Refresh the list after connecting a new device.
- **Restore after automatic paste** puts the previous clipboard item back after dictation. It preserves one format per item, so rich formatting can be lost. If the previous item is unreadable or larger than 32 MiB, Murmur skips automatic insertion. **Auto-copy in Murmur** copies each new passage from the editor.
- **Save transcription history** is off by default. Turn it on before dictating to retain your last 50 completed dictations and file transcriptions locally. Murmur saves the new passage before attempting to paste.
- **Statistics** show audio duration, processing time and an estimated word count. For live speech, finish time runs from stopping to final text. For files it includes decoding. Pasting time is excluded.
- **Vocabulary** accepts one term per line. Use `TinyASR` to preserve spelling or `gee tee kay = GTK` to replace a spoken phrase. The first 32 distinct preferred terms guide recognition. All entries apply to matching text.

## Recover text after a missed paste

Open Murmur and press **Ctrl+H** or click the clock beside the gear. If history was enabled, the latest passage appears first. Search for a phrase, click **Copy**, then paste it into the intended field. Use the trash button to remove an entry. **Clear all** removes every entry, including ones hidden by a search. Turning history off stops future saves and leaves existing entries available.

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

For source installations, close Murmur, obtain the new source and rerun `./prepare.sh` and `./install.sh`. To uninstall, clear history first if you want to remove its entries, close Murmur and run `./uninstall.sh` in the source folder. This removes the installed app and its GNOME shortcut. Preferences, history, exported files and the source folder are retained.

## Build the Fedora package

After running `./prepare.sh`, install `rpm-build` and `desktop-file-utils` and run `./packaging/build-rpm.sh` as a normal user. The RPM is written to `.build/rpm/RPMS/x86_64/`.

## Engine and attribution

The build uses [TinyASR revision c2e03f2](https://github.com/dkaraush/tinyasr/tree/c2e03f26442ab2e4b9e14c3919a85eede2f86d84). The native library, weights and local build cache are excluded from Git. TinyASR and its model files use [Apache 2.0](licenses/TinyASR). [Silero VAD](https://github.com/snakers4/silero-vad) uses the [MIT license](licenses/Silero-VAD). Upstream credits [YODAS v3](https://huggingface.co/datasets/espnet/yodas3) (ESPnet, CC BY 3.0) and [kotib.ai](https://kotib.ai/) for contributions to the Uzbek model.
