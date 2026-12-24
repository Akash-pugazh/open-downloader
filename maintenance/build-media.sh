#!/usr/bin/env bash
# Build shared libraries once for ffmpeg and ffprobe instead of shipping two static copies.
# Linux prerequisites: Debian/Ubuntu MinGW-w64 x86_64 GCC/binutils, make, NASM, pkg-config, curl, Perl.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
src=$root/target/media-src
work=$root/target/media-work
prefix=$work/prefix
out=$root/target/windows-media
host=x86_64-w64-mingw32
jobs=${JOBS:-8}
mkdir -p "$src" "$work" "$prefix" "$out"

source_archive() {
    local name=$1 url=$2 hash=$3
    if [[ ! -f $src/$name ]]; then
        curl -fLsS --retry 3 "$url" -o "$src/$name.part"
        mv "$src/$name.part" "$src/$name"
    fi
    printf '%s  %s\n' "$hash" "$src/$name" | sha256sum -c -
    tar -xzf "$src/$name" -C "$work"
}
source_archive ffmpeg-commit.tar.gz https://codeload.github.com/FFmpeg/FFmpeg/tar.gz/74e4393595cf2b5857f0da925c4e0dd74ea306e5 4ae3618b0d38a14bb8f86a6b90de63c4b6b55d4de8e812a4900d07d2188b54de
source_archive lame-3.100.tar.gz https://deb.debian.org/debian/pool/main/l/lame/lame_3.100.orig.tar.gz ddfe36cab873794038ae2c1210557ad34857a4b6bdc515785d1da9e175b1da1e
source_archive opus-1.5.2.tar.gz https://downloads.xiph.org/releases/opus/opus-1.5.2.tar.gz 65c1d2f78b9f2fb20082c38cbe47c951ad5839345876e46941612ee87f9a7ce1
source_archive zlib-1.3.1.tar.gz https://zlib.net/fossils/zlib-1.3.1.tar.gz 9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23
cd "$work/lame-3.100"
./configure --host="$host" --prefix="$prefix" --disable-shared --enable-static --disable-frontend --disable-gtktest --disable-decoder
make -j"$jobs" install
cd "$work/opus-1.5.2"
./configure --host="$host" --prefix="$prefix" --disable-shared --enable-static --disable-extra-programs --disable-doc
make -j"$jobs" install
cd "$work/zlib-1.3.1"
CHOST=$host ./configure --static --prefix="$prefix"
make -j"$jobs" install
cd "$work/FFmpeg-74e4393595cf2b5857f0da925c4e0dd74ea306e5"
# Do not let FFmpeg's version probe pick up the parent application's git tag.
cp RELEASE FF_VERSION
export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
./configure --prefix=/media --target-os=mingw32 --arch=x86_64 --cross-prefix="$host-" \
    --pkg-config=pkg-config --extra-cflags=-I../prefix/include --extra-ldflags='-L../prefix/lib -static-libgcc' \
    --disable-autodetect --disable-debug --disable-doc --disable-ffplay --disable-avdevice \
    --disable-static --enable-shared --enable-small --disable-pthreads --enable-w32threads \
    --enable-schannel --enable-zlib --enable-libmp3lame --enable-libopus
make -j"$jobs" prefix="$prefix" install
cp "$prefix/bin/ffmpeg.exe" "$prefix/bin/ffprobe.exe" "$prefix/bin/"*.dll "$out/"
# The MinGW POSIX runtime is not part of a clean Windows installation.
cp "$("$host-gcc" -print-file-name=libwinpthread-1.dll)" "$out/"
cp "$(dirname "$(command -v "$host-gcc")")/../share/doc/mingw-w64-common/copyright" "$out/MinGW-LICENSE.txt"
cp COPYING.LGPLv2.1 "$out/FFmpeg-LICENSE.txt"
cp "$work/lame-3.100/COPYING" "$out/LAME-LICENSE.txt"
cp "$work/opus-1.5.2/COPYING" "$out/Opus-LICENSE.txt"
cp "$work/zlib-1.3.1/LICENSE" "$out/zlib-LICENSE.txt"
cp "$root/maintenance/build-media.sh" "$out/"
# Ship exact source archives and build instructions alongside the executable.
mkdir -p "$root/target/dist"
tar -cf "$root/target/dist/Media-Sources.tar" -C "$root" maintenance/build-media.sh \
    target/media-src/{ffmpeg-commit,lame-3.100,opus-1.5.2,zlib-1.3.1}.tar.gz
