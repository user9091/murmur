Name:           murmur
Version:        1.1.0
Release:        1%{?dist}
Summary:        Offline dictation and live desktop captions for GNOME
License:        Apache-2.0 AND MIT AND CC0-1.0 AND Apache-2.0 WITH LLVM-exception
URL:            https://github.com/user9091/murmur
Source0:        murmur-%{version}.tar
ExclusiveArch:  x86_64
%global debug_package %{nil}
%global _binary_payload w3.zstdio

BuildRequires:  python3
BuildRequires:  python3-gobject
BuildRequires:  gtk4
BuildRequires:  libadwaita
BuildRequires:  desktop-file-utils
BuildRequires:  libappstream-glib
Requires:       python3
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       glib2
Requires:       gtk4
Requires:       gtk3
Requires:       libadwaita
Requires:       pipewire-utils
Requires:       pulseaudio-utils
Requires:       wl-clipboard
Requires:       libevdev
Requires:       xorg-x11-server-Xwayland
Requires:       /usr/bin/ffmpeg

%description
Murmur provides offline speech recognition, a GNOME dictation editor,
global dictation shortcuts and live captions from desktop audio.
This package includes the Whistle engine. Install murmur-tinyasr
for the additional TinyASR engine and language models.

%package tinyasr
Summary:        TinyASR engine and language models for Murmur
Requires:       %{name}%{?_isa} = %{version}-%{release}

%description tinyasr
Optional TinyASR runtime and the full checksum-verified set of language
models supported by Murmur. The main application is required.

%prep
%setup -q

%build
# Engine artifacts in Source0 were built by the pinned setup scripts
# in the Fedora build environment, before entering rpmbuild.

%install
DESTDIR=%{buildroot} bash install.sh --prefix %{_prefix} both

%check
desktop-file-validate %{buildroot}%{_datadir}/applications/io.github.user9091.murmur.desktop
cd %{buildroot}%{_prefix}/lib/murmur
python3 -B -c "import engine; assert engine.MODELS == ('TinyASR', 'Whistle'); engine.api(); engine.whistle.Whistle()"

%files
%license LICENSE
%dir %{_prefix}/lib/murmur
%{_prefix}/lib/murmur/.murmur-install
%{_prefix}/lib/murmur/*.py
%{_prefix}/lib/murmur/*.svg
%{_prefix}/lib/murmur/*.css
%{_prefix}/lib/murmur/*.json
%{_prefix}/lib/murmur/libwhistle.so
%{_prefix}/lib/murmur/whistle.cact
%dir %{_prefix}/lib/murmur/licenses
%{_prefix}/lib/murmur/licenses/LICENSE
%{_prefix}/lib/murmur/licenses/Cactus-Whistle
%{_prefix}/lib/murmur/licenses/LLVM
%dir %{_datadir}/licenses/io.github.user9091.murmur
%{_datadir}/licenses/io.github.user9091.murmur/LICENSE
%{_datadir}/licenses/io.github.user9091.murmur/Cactus-Whistle
%{_datadir}/licenses/io.github.user9091.murmur/LLVM
%{_bindir}/murmur
%{_datadir}/applications/io.github.user9091.murmur.desktop
%{_datadir}/icons/hicolor/scalable/apps/io.github.user9091.murmur.svg
%{_datadir}/metainfo/io.github.user9091.murmur.metainfo.xml

%files tinyasr
%{_prefix}/lib/murmur/libtinyasr.so
%{_prefix}/lib/murmur/models/
%{_prefix}/lib/murmur/licenses/TinyASR
%{_prefix}/lib/murmur/licenses/Silero-VAD
%{_datadir}/licenses/io.github.user9091.murmur/TinyASR
%{_datadir}/licenses/io.github.user9091.murmur/Silero-VAD

%changelog
* Thu Dec 31 2026 Murmur Contributors <noreply@github.com> - 1.1.0-1
- Initial Fedora native package with optional TinyASR models.
