#!/bin/sh
# Decks installer for a Raspberry Pi 2B on DietPi or Raspberry Pi OS (Debian Bookworm, 32-bit armhf).
#
#   sudo sh pi/install.sh            (run from the project folder you copied to the Pi)
#   TZ_NAME=Europe/London sudo -E sh pi/install.sh     (pick your own time zone; default Asia/Kuwait)
#
# Safe to run again. Every system file it edits is copied to <file>.decks.bak the first time.
# It was assembled from the steps done by hand on a working Pi; read it before you run it.
set -eu

APP=/opt/taskboard
HERE=$(cd "$(dirname "$0")/.." && pwd)
TZ_NAME=${TZ_NAME:-Asia/Kuwait}
DEB_BASE=https://archive.raspberrypi.com/debian/pool/main/libc/libcec
DEB_VER=6.0.2-2+rpt2   # the last libcec that still talks to the Pi's own HDMI-CEC; newer packages dropped it

[ "$(id -u)" = 0 ] || { echo "Run as root: sudo sh pi/install.sh" >&2; exit 1; }
[ -f "$HERE/taskboard.py" ] || { echo "Run this from the project folder (taskboard.py not found)" >&2; exit 1; }

say() { printf '\n== %s\n' "$*"; }
backup() { [ -e "$1.decks.bak" ] || cp "$1" "$1.decks.bak"; }
add_line() { grep -qxF "$2" "$1" || echo "$2" >> "$1"; }                  # add_line FILE LINE
set_kv() { if grep -q "^$2=" "$1"; then sed -i "s|^$2=.*|$2=$3|" "$1"; else echo "$2=$3" >> "$1"; fi; }  # set_kv FILE KEY VALUE

say "1/7 Packages"
apt-get update
apt-get install -y python3-pil fonts-roboto fonts-dejavu-core fonts-material-design-icons-iconfont \
    iputils-ping curl libp8-platform2 libraspberrypi0

say "2/7 App files in $APP"
mkdir -p "$APP"
cp -r "$HERE/taskboard.py" "$HERE/decks" "$HERE/ui.html" "$APP/"
chmod +x "$APP/taskboard.py"

say "3/7 HDMI-CEC tool (old libcec build, kept next to the system one in /opt/libcec-old)"
if [ ! -x /opt/libcec-old/cec-client ]; then
    tmp=$(mktemp -d)
    for p in cec-utils libcec6; do
        curl -fsSL -o "$tmp/$p.deb" "$DEB_BASE/${p}_${DEB_VER}_armhf.deb"
        dpkg-deb -x "$tmp/$p.deb" "$tmp/x"
    done
    mkdir -p /opt/libcec-old/lib
    cp "$tmp/x/usr/bin/cec-client" /opt/libcec-old/
    cp -a "$tmp"/x/usr/lib/arm-linux-gnueabihf/libcec.so* /opt/libcec-old/lib/
    rm -r "$tmp"
fi
LD_LIBRARY_PATH=/opt/libcec-old/lib timeout 20 /opt/libcec-old/cec-client -l 2>&1 | grep -E "libCEC version|Found devices" || true

say "4/7 Service and the 'tv' helper"
cp "$HERE/pi/tv" /usr/local/bin/tv
chmod +x /usr/local/bin/tv
cp "$HERE/pi/taskboard.service" /etc/systemd/system/taskboard.service
systemctl daemon-reload
systemctl enable taskboard.service

say "5/7 Time zone: $TZ_NAME (the TV schedule and the clock use it)"
timedatectl set-timezone "$TZ_NAME" || echo "could not set the time zone; set it yourself with: timedatectl set-timezone <Area/City>"

say "6/7 Boot settings (fast boot, a clean framebuffer, no text over the picture)"
CFG=/boot/firmware/config.txt; [ -f "$CFG" ] || CFG=/boot/config.txt
backup "$CFG"
for l in hdmi_force_hotplug=1 boot_delay=0 framebuffer_depth=32 framebuffer_ignore_alpha=1 dtoverlay=vc4-kms-v3d,noaudio; do
    add_line "$CFG" "$l"
done
CMD=/boot/firmware/cmdline.txt; [ -f "$CMD" ] || CMD=/boot/cmdline.txt
backup "$CMD"
sed -i 's/ *console=serial0,115200//' "$CMD"
for tok in console=tty1 logo.nologo quiet loglevel=3 consoleblank=0 vt.global_cursor_default=0; do
    case " $(cat "$CMD") " in *" $tok "*) ;; *) sed -i "1s/\$/ $tok/" "$CMD" ;; esac
done
if [ -f /boot/dietpi.txt ]; then   # DietPi only
    backup /boot/dietpi.txt
    set_kv /boot/dietpi.txt AUTO_SETUP_BOOT_WAIT_FOR_NETWORK 0   # do not hold boot for the network
    set_kv /boot/dietpi.txt AUTO_SETUP_SWAPFILE_SIZE 0
    set_kv /boot/dietpi.txt CONFIG_SERIAL_CONSOLE_ENABLE 0
    set_kv /boot/dietpi.txt CONFIG_CHECK_DIETPI_UPDATES 0
    set_kv /boot/dietpi.txt CONFIG_CHECK_APT_UPDATES 0
    set_kv /boot/dietpi.txt CONFIG_NTP_MODE 3                    # keep time sync running after boot
fi

say "7/7 Switch off services nothing here needs"
systemctl mask serial-getty@ttyAMA0.service 2>/dev/null || true
systemctl disable dpkg-db-backup.timer systemd-pstore.service 2>/dev/null || true

echo
echo "Done. Reboot to start Decks:  sudo reboot"
echo "Then open  http://$(hostname -I 2>/dev/null | awk '{print $1}')/  from your phone or computer."
