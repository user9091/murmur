# Build with packaging/build-rpm.sh from a prepared Murmur tree.
%global debug_package %{nil}
%global _build_id_links none
%global _binary_payload w1.zstdio
%global appid local.murmur.Dictation
%global appdir %{_libexecdir}/%{name}
Name:           murmur-dictation
Version:        1.0.0
Release:        1
Summary:        Offline dictation and file transcription for GNOME Wayland
License:        LicenseRef-Murmur AND Apache-2.0 AND MIT
URL:            https://github.com/user9091/murmur
ExclusiveArch:  x86_64
# Private library and Python sources are shipped as-is. No build-time host paths.
AutoReqProv:    no
Requires:       python3 >= 3.10
Requires:       python3-gobject, python3-cairo
Requires:       libadwaita >= 1.5
Requires:       gtk4 >= 4.14
Requires:       gtk3, glib2, pipewire-utils, wl-clipboard, libevdev
Requires:       /usr/bin/ffmpeg
Requires:       /bin/sh
Requires:       glibc >= 2.34
Requires:       libgcc, gnome-settings-daemon, xorg-x11-server-Xwayland

%description
Dictate in Murmur or paste into other applications with a GNOME shortcut.
Includes the TinyASR speech engine and offline models. Optional history,
custom vocabulary and microphone selection are available in Settings.

%install
set -eu
cd "%{source_tree}"
dest="%{buildroot}%{appdir}"
install -d "$dest/models" "%{buildroot}%{_bindir}"
install -m 0644 clipboard.py engine.py history.py hold.py indicator.py insertion.py \
    murmur.py settings_ui.py shortcut.py languages.json style.css Murmur.svg "$dest/"
install -m 0755 libtinyasr.so "$dest/"
while read -r checksum file; do
    install -m 0644 "$file" "$dest/models/"
done < models.sha256
(
    cd "$dest"
    sha256sum --check --quiet "%{source_tree}/models.sha256"
)
cat > "%{buildroot}%{_bindir}/%{name}" <<'LAUNCH'
#!/bin/sh
exec /usr/bin/python3 -B %{appdir}/murmur.py "$@"
LAUNCH
chmod 0755 "%{buildroot}%{_bindir}/%{name}"
install -Dm 644 packaging/%{appid}.desktop "%{buildroot}%{_datadir}/applications/%{appid}.desktop"
install -Dm 644 Murmur.svg "%{buildroot}%{_datadir}/icons/hicolor/scalable/apps/%{appid}.svg"
install -d "%{buildroot}%{_datadir}/licenses/%{name}" "%{buildroot}%{_docdir}/%{name}/screenshots"
install -m 644 licenses/TinyASR licenses/Silero-VAD "%{buildroot}%{_datadir}/licenses/%{name}/"
install -m 644 README.md "%{buildroot}%{_docdir}/%{name}/"
install -m 644 screenshots/*.png "%{buildroot}%{_docdir}/%{name}/screenshots/"

%files
%defattr(-,root,root,-)
%{_bindir}/%{name}
%{appdir}/
%{_datadir}/applications/%{appid}.desktop
%{_datadir}/icons/hicolor/scalable/apps/%{appid}.svg
%license %{_datadir}/licenses/%{name}/
%doc %{_docdir}/%{name}/
