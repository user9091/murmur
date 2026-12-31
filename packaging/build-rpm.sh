#!/usr/bin/env bash
# Run ./prepare.sh first. Building an RPM also needs rpm-build and desktop-file-utils.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
test -f libtinyasr.so || { echo "Run ./prepare.sh first." >&2; exit 1; }
sha256sum --check --quiet models.sha256
desktop-file-validate packaging/local.murmur.Dictation.desktop
mkdir -p .build/rpm/tmp
rpmbuild -bb --define "_tmppath $PWD/.build/rpm/tmp" --define "_topdir $PWD/.build/rpm" \
    --define "_buildhost localhost" --define "source_tree $PWD" \
    packaging/murmur-dictation.spec
