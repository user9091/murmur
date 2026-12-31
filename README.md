# Murmur

Murmur turns speech into text on **GNOME Wayland**. Show live subtitles over a video, dictate into another app, or turn a recording into an editable note. [TinyASR](https://github.com/dkaraush/tinyasr) and [Whistle](https://cactuscompute.com/blog/whistle) both run offline after setup. Installing Whistle alone takes about 20 MB of model and runtime downloads.

[Fedora RPM preview](#fedora-rpm-preview) · [Install from source](#quick-start-on-fedora-workstation) · [Use Live Captions](#live-captions-for-videos) · [Customize subtitles](#customize-subtitles) · [Dictate into other apps](#dictate-into-other-apps)

| Choose a model in the header | Dictate with Whistle |
| --- | --- |
| ![Murmur in dark mode with the model menu open, showing TinyASR and Whistle](screenshots/main.png) | ![Murmur in light mode with Whistle selected, a sample transcript and timing statistics](screenshots/whistle.png) |

## Choose a speech model

If you installed a single model, the title bar shows its name and Murmur uses it automatically. With both installed, open the menu beside **Murmur** in the title bar, or go to **Settings → General → Speech model**. Pick a model before recording or opening a file. The global shortcut uses the same selection, even when the editor is closed.

| Model | Language options | When to choose it |
| --- | --- | --- |
| **TinyASR** (default with both) | 94 language, dialect and script choices | Pick a specific language or script from the searchable list. |
| **Whistle** | Dutch, English, French, German, Italian, Polish and Spanish | Choose **Auto-detect** to identify one of these seven languages, or select the language yourself. |

Murmur remembers the last language you picked for each model. Switching models updates the language list and leaves your draft intact. Microphone, vocabulary, history and clipboard settings are shared.

**To compare models**, install both, choose a shared language and open a short recording with **Ctrl+O**. Switch models, select the same language and open the same file again. Murmur appends the second transcript below the first. The timing below the editor is for the latest transcription.

## Fedora RPM preview

Native RPM packages are built for **Fedora 45, x86-64**. They include the compiled engines and model files, so you do not need Rust, GCC, or a model download during setup. DNF resolves the desktop and audio dependencies.

1. Open the [Fedora RPM build workflow](https://github.com/user9091/murmur/actions/workflows/fedora-rpm.yml), select a successful run, and download the artifacts at the bottom of its summary. Sign in to GitHub if prompted. These are temporary CI artifacts, not yet a published GitHub release.
2. Extract the downloaded ZIP archives into the same directory.

| Artifact | Approximate size | What's included |
| --- | ---: | --- |
| `murmur-fedora45-x86_64` | 17 MB | Murmur with Whistle |
| `murmur-tinyasr-fedora45-x86_64` | 1.33 GB | Optional TinyASR engine and its supported language models; requires Murmur |

For Whistle only:

```sh
sudo dnf install ./murmur-1.1.0-1.fc45.x86_64.rpm
```

For both engines, install both RPMs together:

```sh
sudo dnf install ./murmur-1.1.0-1.fc45.x86_64.rpm ./murmur-tinyasr-1.1.0-1.fc45.x86_64.rpm
```

Use the actual filenames from the artifacts if a newer version is available. Close any running Murmur instance, then launch `/usr/bin/murmur` to try the RPM version. The native packages include the live-caption overlay and global dictation features. The build and engine-loading checks passed in a clean Fedora container; interactive GNOME audio and shortcut behavior has not yet been verified in the packaged build.

If you installed Murmur previously from source, the RPM does not overwrite that per-user installation. Its launcher may take precedence in GNOME Activities; use `/usr/bin/murmur` to distinguish the packaged version. Preferences and optional history remain in the same per-user directories.

To remove the RPM version, use `sudo dnf remove murmur` (the optional TinyASR package depends on it). Your per-user settings and history are retained.

## Quick start on Fedora Workstation

These steps are for the native app on x86-64 Fedora Workstation with GNOME, Wayland and PipeWire. The app is in development and is not yet listed on Flathub.

### 1. Install dependencies

Start with the desktop and audio tools. Keep your existing FFmpeg installation if you have one.

```sh
sudo dnf install python3 python3-gobject python3-cairo glib2 gtk4 gtk3 libadwaita \
  pipewire-utils pulseaudio-utils wl-clipboard libevdev xorg-x11-server-Xwayland
command -v ffmpeg >/dev/null || sudo dnf install ffmpeg-free
```

Install the build tools for the models you want. Run both commands if you want both models.

| Model | Fedora command | Download during setup |
| --- | --- | --- |
| Whistle | `sudo dnf install curl gcc libcxx-static libcxxabi-static` | 16.9 MB of weights and a 3.5 MB Cactus runtime |
| TinyASR | `sudo dnf install git cargo rust gcc` | About 1.3 GB of model files plus engine source |

Whistle alone requires no Rust toolchain. TinyASR uses Rust with support for the 2024 edition. If installing TinyASR, allow about 6 GB of space for the checkout, build cache and installed copy.

### 2. Get the source

Download the [source ZIP](https://github.com/user9091/murmur/archive/refs/heads/main.zip), extract it, and open a terminal in the folder containing `prepare.sh`. If you have Git, you can also run the following commands.

```sh
git clone https://github.com/user9091/murmur.git
cd murmur
```

### 3. Choose and try a model

Run as your normal desktop user. The first command also makes the scripts executable after extracting a ZIP.

```sh
chmod +x *.sh murmur.py
./prepare.sh
./murmur.py
```

Choose **1** for Whistle, **2** for TinyASR, or **3** for both. Only the selected engines and models are fetched. Setup checks SHA-256 hashes before using the downloaded model files and Cactus runtime.

To skip the menu, run one of the following commands in place of `./prepare.sh`.

```sh
./prepare.sh whistle
./prepare.sh tinyasr
./prepare.sh both
```

In Murmur, select your spoken language. Click the microphone, wait for **Listening**, say a sentence and click again. Your words appear in the editor. Click **Copy** for the whole transcript, or press **Ctrl+S** to save a text file.

### 4. Install for daily use

Close the trial window and run the installer from the same directory.

```sh
./install.sh
```

Open **Murmur** from GNOME Activities. Enable the global shortcut from this installed copy so GNOME can still launch it if you move the source folder. No administrator access is needed for the app installation.

### Update an existing installation

If you still have the Git checkout where you ran `./prepare.sh`, close Murmur and run these commands in that folder. The installer reuses the prepared models.

```sh
git pull --ff-only
sudo dnf install pulseaudio-utils
./install.sh
```

If you used a ZIP or no longer have the prepared files, follow the [setup steps](#quick-start-on-fedora-workstation) with the latest source. Choose the same model or models to keep using them.

### Change installed models

Close Murmur, update the source and run setup again. For example, to switch from both engines to Whistle only, run the following commands.

```sh
./prepare.sh whistle
./install.sh
```

The installer uses the last successful setup choice. It removes unselected model files from the **installed copy** and keeps preferences and optional history. Existing downloads in the source directory remain cached for reuse. You can delete the extracted source folder after installation to reclaim its space if it contains nothing you need. Run `~/.local/share/murmur-dictation/uninstall.sh` to uninstall without that folder.

## Live captions for videos

Use the native GNOME app to follow a video that has no subtitles, including a browser video or local recording. Murmur listens to the **default sound output**, so it works with headphones and needs no browser extension or microphone. It transcribes speech in the original language. Expect a short delay as words are recognized.

![Floating subtitles with a sample sentence and a close button on the right](screenshots/captions-overlay.png)

1. Choose **TinyASR** or **Whistle** in the title bar if both are installed. Select the language spoken in the video at the bottom of the window. Whistle also offers **Auto-detect**.
2. Click **Live captions** or press **Ctrl+L** in Murmur. When you see **Listening to system audio…**, play the video. You can minimize Murmur and watch in fullscreen.
3. Drag the subtitles to a comfortable spot. Murmur remembers their position separately from the dictation indicator. Double-click the overlay to reset its position.
4. Click **×** on the overlay to stop. You can also click **Stop captions**, press **Ctrl+L** in Murmur, or close Murmur.

**What gets captured?** Other apps and notifications playing through the same output can appear in the subtitles. Mute them if you want to hear only the video. Captions stay on your computer and never go into the editor, clipboard or transcription history.

### Customize subtitles

Click the gear and open **Settings → Live Captions**. The preview works without playing audio. Changes apply to the running overlay immediately and are saved for next time. **Reset** restores all four defaults without moving the overlay.

| Setting | What you can change | Default |
| --- | --- | --- |
| Font size | Choose 14–48 px | 23 px |
| Text color | Click the color swatch to open the picker | White (`#FFFFFF`) |
| Background opacity | Set the panel from transparent (0%) to solid (100%) | 90% |
| Maximum lines | Keep the latest 1–6 lines of speech visible | 2 lines |

| Captions running | Live Captions settings |
| --- | --- |
| ![Murmur showing the Stop captions button and an unchanged draft](screenshots/captions-active.png) | ![Preview of three lines of yellow text over a sunset with the four appearance controls](screenshots/live-captions.png) |

If you change the **model, spoken language or output device**, stop and restart captions to use the new selection.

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
| Start or stop live captions | Ctrl+L |
| Cancel recording | Esc |
| Open an audio file | Ctrl+O |
| Save the editor as text | Ctrl+S |
| Copy the full transcript | Ctrl+Shift+C |
| Open transcription history | Ctrl+H |

## Troubleshooting

- **Whistle setup fails** — install `libcxx-static` and `libcxxabi-static` and rerun `./prepare.sh`. If your system has `libc++.a` and `libc++abi.a` outside `/usr/lib64`, set `LIBCXX_DIR` to the directory containing both archives.
- **Missing language** — check the model menu. Whistle lists its seven supported languages and Auto-detect. Install TinyASR or both models to get the full language and script list.
- **No captions** — use the native app with XWayland and PipeWire’s PulseAudio service. On Fedora, install `pulseaudio-utils` for the `parec` command. Check **GNOME Settings → Sound → Output**, play a clip with speech through that device and restart captions. The compact listening indicator appears during pauses.
- **No microphone audio** — check the input under **GNOME Settings → Sound** and **Murmur → Settings → General**. Wait for the listening indicator. A disconnected selected input must be reselected or changed to the system default.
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
| Preferences, vocabulary, shortcut, caption style and overlay positions | `~/.config/murmur-dictation/` |
| Optional transcription history | `~/.local/state/murmur-dictation/history.sqlite3` |

To uninstall a source installation, clear history first if you want to remove its entries, close Murmur and run `./uninstall.sh` in the source folder. For RPM installations, use the [RPM removal instructions](#fedora-rpm-preview). This removes the installed app and its GNOME shortcut. Preferences, history, exported files and the source folder are retained.

## Desktop integration and testing

Murmur uses the application ID `io.github.user9091.murmur`. The desktop entry and [AppStream metadata](data/io.github.user9091.murmur.metainfo.xml) live in `data/`.

The sandboxed build uses the default audio input, in-window tap or hold controls, the system file chooser and the desktop clipboard. Use **Copy** and paste into another app. Live captions, the global shortcut, automatic insertion, floating indicator and individual microphone selection are native install features. The sandbox was tested with TinyASR. Whistle currently depends on a [prebuilt Cactus runtime](https://huggingface.co/Cactus-Compute/cactus), which is a limitation under [Flathub’s source build requirements](https://docs.flathub.org/docs/for-app-authors/requirements#building-from-source).

| Editor | Vocabulary | History |
| --- | --- | --- |
| ![A note transcribed with TinyASR](screenshots/editor.png) | ![Preferred names and spellings](screenshots/vocabulary.png) | ![Previously saved transcripts](screenshots/recovery.png) |

Run these offline checks from the repository root with the desktop dependencies, AppStream and desktop-file-utils installed.

```sh
python3 -m unittest discover -s tests
desktop-file-validate data/*.desktop
appstreamcli validate --pedantic --no-net data/*.metainfo.xml
```

For distribution packaging, `bash build-tinyasr.sh /path/to/tinyasr` compiles a local checkout of the pinned TinyASR revision offline. Supply its original `models/` directory alongside `libtinyasr.so`. The installer supports a staged installation with `DESTDIR`, `--prefix` and an explicit model choice. It checks the weights and installs the ready-built files without downloading or configuring desktop shortcuts.

## License

Murmur’s code is licensed under the [Apache License 2.0](LICENSE). The AppStream metadata is dedicated to the public domain under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

## Third-party licenses and attribution

These licenses cover the named third-party components. The installer copies the applicable license texts into the app’s `licenses/` directory.

| Component | Source and use in Murmur | License |
| --- | --- | --- |
| Whistle by Cactus Compute | [Model weights, revision 88cb00e](https://huggingface.co/Cactus-Compute/whistle/tree/88cb00eeb8928ddbcd410b491584f938ba030b07). Murmur downloads the original `whistle.cact` without modifying it. | [Apache 2.0](licenses/Cactus-Whistle) |
| Cactus by Cactus Compute | [Linux x86-64 runtime 4.2.2](https://huggingface.co/Cactus-Compute/cactus/tree/d5ad8824d2f5305114f9b2eceb1e7c682b4edfc1/releases/4.2.2/linux-x86_64). The setup script links the upstream `libcactus.a` into a private shared library for the Python binding. | [Apache 2.0](licenses/Cactus-Whistle) |
| LLVM Project | [libc++](https://libcxx.llvm.org/) and [libc++abi](https://libcxxabi.llvm.org/) from Fedora provide the C++ runtime linked into `libwhistle.so`. | [Apache 2.0 with LLVM exceptions and included notices](licenses/LLVM) |
| TinyASR by dkaraush and contributors | [Engine and model files, revision c2e03f2](https://github.com/dkaraush/tinyasr/tree/c2e03f26442ab2e4b9e14c3919a85eede2f86d84) | [Apache 2.0](licenses/TinyASR) |
| Silero Team | [Silero VAD](https://github.com/snakers4/silero-vad) for voice activity detection in TinyASR | [MIT](licenses/Silero-VAD) |

TinyASR also credits [YODAS v3](https://huggingface.co/datasets/espnet/yodas3) (ESPnet, CC BY 3.0) and [kotib.ai](https://kotib.ai/) for contributions to the Uzbek model.
