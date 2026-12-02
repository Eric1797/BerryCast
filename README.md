# Decks: a smart display for an old TV, on a Raspberry Pi 2B

Decks turns a Raspberry Pi 2B and any HDMI TV into a good-looking, always-on display: a task board, a week of
weather over a dark map, network device status, live aircraft over Kuwait, and a photo slideshow with transitions.
You control it from a phone or computer in the browser. It can also switch the TV on and off over HDMI-CEC, put the
Pi into a low-power sleep, sync tasks with Google Tasks, and show a message or picture on the TV on demand.

It is one small Python program (Pillow only, no browser on the Pi) that draws straight to the Linux framebuffer.
That is why it boots to a picture in about 19 seconds and idles at under 1% CPU on a 900 MHz Pi 2B with no heatsink.

> [!WARNING]
> **For home and private local networks only.** The web UI, the HTTP API and the cast receiver have no login and
> no encryption: anyone who can reach the Pi can control it, change its settings, delete photos, or restart it.
> Never expose it to the internet (no port forwarding, no public IP, no tunnels) and do not run it on untrusted
> networks such as public, school or office Wi-Fi. It is not safe there.

| Raspberry Pi 2 Model B (the target) | Raspberry Pi 4 Model B | Raspberry Pi Zero 2 W |
| --- | --- | --- |
| ![Raspberry Pi 2 Model B](docs/images/pi2b.jpg) | ![Raspberry Pi 4 Model B](docs/images/pi4b.jpg) | ![Raspberry Pi Zero 2 W](docs/images/pizero2w.jpg) |
| Built and tuned for this board. | Also works; plenty of headroom. | Same quad-core class; untested. |

*Photos: Wikimedia Commons, CC BY-SA 4.0 (credits at the end).*

| Task board | Weather | Aircraft |
| --- | --- | --- |
| ![board](docs/images/board.png) | ![weather](docs/images/weather.png) | ![planes](docs/images/planes.png) |

| Network | Cast (message on the TV) | Photo with clock and weather |
| --- | --- | --- |
| ![network](docs/images/network.png) | ![cast](docs/images/cast.png) | ![photo](docs/images/photo.png) |

*These pictures are rendered with sample data by `python3 taskboard.py --preview`; they are not photos of a TV.*

---

## Contents

1. [Features](#features)
2. [What you need](#what-you-need)
3. [Install](#install) (quick script, or step by step)
4. [First run](#first-run)
5. [The web UI](#the-web-ui)
6. [Settings reference](#settings-reference)
7. [Google Tasks sync](#google-tasks-sync)
8. [HDMI-CEC TV control](#hdmi-cec-tv-control)
9. [Standby (low-power sleep)](#standby-low-power-sleep)
10. [HTTP API](#http-api)
11. [How the code is organised](#how-the-code-is-organised)
12. [Developing and deploying changes](#developing-and-deploying-changes)
13. [Security](#security)
14. [Performance notes](#performance-notes)
15. [Troubleshooting](#troubleshooting)
16. [Data sources and credits](#data-sources-and-credits)

---

## Features

**On the TV**

- **Photo slideshow.** Up to 60 photos. Per-photo "include in slideshow" and "seconds on screen". Fit or fill, blurred or
  black bars, brightness, optional shuffle. Transitions: fade, fade through black, slide, wipe, random or none, with a
  duration (0.1 to 3 s) and optional easing. Progress follows the clock, so a slow Pi drops frames, never time.
- **Clock and weather on photos.** Clock in any corner, size 50 to 200%, optional date, 12 or 24 hour, optional weather chip.
- **Four decks** shown between photos (each: on/off, "after every N photos" or once per round, and how long it stays):
  - **Task board:** today, tomorrow, the week ahead, overdue items in red, completed items struck through.
  - **Weather:** a 7-day view (3 days back, today, 3 ahead): temperature range, rainfall, sunshine hours, plus week
    totals, on top of a dark map of Kuwait. Data from Open-Meteo; any city via search; Celsius or Fahrenheit.
  - **Network:** internet, gateway and every device you track, with a live up/down strip per device.
  - **Aircraft:** live aircraft within 25 to 250 nautical miles of Kuwait drawn on the same dark map, with a bottom bar
    of counts. Data from adsb.lol.
- **Cast.** Show something on the TV for 3 to 600 seconds, then return to the slideshow: your own text on a coloured
  background, a random fact, or an uploaded picture.
- **Night mode.** Dim the picture between two times to a level you choose.
- **YouTube casting (optional).** The TV appears in the YouTube app's Cast menu and plays videos with the Pi's
  hardware H.264 decoder. It is a separate service; see [pycast/README.md](pycast/README.md).

**TV and power**

- **HDMI-CEC:** TV on, TV off, and "Show Pi" (make the Pi the active input). The Pi reads the TV's power state every minute.
- **TV schedule:** on and off times on chosen weekdays; TV on when the Pi boots; TV to standby when the Pi shuts down.
- **Standby:** a low-power sleep at set hours and/or while the TV is off (see [Standby](#standby-low-power-sleep)).
- **Power buttons:** restart or shut down the Pi from the web UI.

**Control**

- **Web UI** (phone or desktop, dark, iOS-style, Material icons): Home (a TV illustration showing what the TV shows
  right now), Tasks, Screen, Analytics, Photos, TV, System. A photo can be used as the web UI's background.
- **Google Tasks sync** through a small Google Apps Script you own (no Google Cloud project, no OAuth).
- **Skip, go back, pause on a screen, or jump to any deck or photo** from the web UI.

## What you need

- A Raspberry Pi 2 Model B (a 3 or 4 will also work, but this is tuned for the 2B), 5 V power supply, SD card.
- **DietPi** or **Raspberry Pi OS Lite** based on Debian 12 "Bookworm", 32-bit. (Built and tested on DietPi, with the root
  filesystem on a USB drive and the SD card used only to boot. A plain SD card install works the same way.)
- An HDMI TV. CEC control needs a TV that answers CEC (see [HDMI-CEC](#hdmi-cec-tv-control)).
- Network (Ethernet recommended) and an SSH login from your computer.
- Python 3.11 or newer with Pillow (installed by the script below). No other Python packages.

## Install

### Quick: the install script

1. Flash DietPi or Raspberry Pi OS Lite, boot the Pi on your network, and log in over SSH.
2. Copy this project folder to the Pi, for example from your computer:

   ```
   scp -r rpi2b_smartdisplay root@<pi-ip>:/root/
   ```
3. Run the installer (it reads like a checklist; every system file it edits gets a `.decks.bak` copy first):

   ```
   ssh root@<pi-ip>
   cd /root/rpi2b_smartdisplay
   sh pi/install.sh              # TZ_NAME=Europe/London sh pi/install.sh  for another time zone (default Asia/Kuwait)
   reboot
   ```
4. Open `http://<pi-ip>/` in a browser.

> The script was assembled from the steps below, which were done by hand on a working Pi. Its helper logic and the
> CEC download were tested separately, but it has not been run start to finish on a freshly flashed card. Read it first.

### Step by step (what the script does)

1. **Packages:** `apt-get install python3-pil fonts-roboto fonts-dejavu-core fonts-material-design-icons-iconfont iputils-ping curl libp8-platform2 libraspberrypi0`
2. **App files:** copy `taskboard.py`, the `decks/` folder and `ui.html` to `/opt/taskboard/`.
3. **CEC tool.** The libcec in current Raspberry Pi OS and DietPi no longer supports the Pi's own HDMI-CEC; version
   `6.0.2-2+rpt2` still does. The script downloads `cec-utils` and `libcec6` at that version from
   `archive.raspberrypi.com`, unpacks them with `dpkg-deb -x` (nothing is installed over the system libcec), and puts
   `cec-client` and its library in `/opt/libcec-old/`. The app starts it with `LD_LIBRARY_PATH=/opt/libcec-old/lib`.
4. **Service:** `pi/taskboard.service` to `/etc/systemd/system/`, `pi/tv` to `/usr/local/bin/tv`, then
   `systemctl enable taskboard`. The `tv on|off|shutdown` helper talks to the app's API; the service's `ExecStop` uses it
   to put the TV in standby when the Pi shuts down.
5. **Time zone:** `timedatectl set-timezone <Area/City>`. The clock, schedule and standby hours use it.
6. **Boot settings** (these make the picture appear sooner and keep text off it):
   - `config.txt`: `hdmi_force_hotplug=1`, `boot_delay=0`, `framebuffer_depth=32`, `framebuffer_ignore_alpha=1`,
     `dtoverlay=vc4-kms-v3d,noaudio`.
   - `cmdline.txt`: remove `console=serial0,115200`; make sure it has `console=tty1 logo.nologo quiet loglevel=3
     consoleblank=0 vt.global_cursor_default=0`.
   - DietPi only, in `dietpi.txt`: `AUTO_SETUP_BOOT_WAIT_FOR_NETWORK=0`, `AUTO_SETUP_SWAPFILE_SIZE=0`,
     `CONFIG_SERIAL_CONSOLE_ENABLE=0`, `CONFIG_CHECK_DIETPI_UPDATES=0`, `CONFIG_CHECK_APT_UPDATES=0`, `CONFIG_NTP_MODE=3`
     (keeps time sync running after boot; the TV schedule needs a correct clock).
7. **Trim services:** mask `serial-getty@ttyAMA0`; disable `dpkg-db-backup.timer` and `systemd-pstore`. Keep `cron`
   (it saves the clock hourly), `systemd-timesyncd`, `networking` and your SSH server.

Reboot, then open `http://<pi-ip>/`.

## First run

1. **Photos** tab: add some pictures (they are resized to 1920×1080 JPEG and thumbnailed; 8 MB per upload).
2. **Screen** tab: choose the slideshow mode. *Photos only* hides the decks; *Photos + decks* mixes them in; *Decks only*
   shows only the decks. Set the decks, transitions, clock and weather city.
3. **Tasks** tab: add tasks, or connect Google Tasks.
4. **TV** tab: try the TV buttons, set a schedule, enable standby if you want it.
5. **Analytics** tab: add network devices to watch (or press scan).

Settings are saved to `/opt/taskboard/config.json` and apply on the next frame; nothing needs a restart.

## The web UI

| Tab | What it does |
| --- | --- |
| **Home** | A TV illustration with the live screen, a hold/release button, quick buttons that show Tasks, Weather, Network or Aircraft on the TV, and the Cast panel (text, random fact, picture, for N seconds). A banner shows when the Pi is asleep, with a Wake button. |
| **Tasks** | Add (with Today / Tomorrow / Next week chips), tick, delete, clear completed. Google Tasks card. |
| **Screen** | Slideshow mode and timing, transitions, photo fit and background, clock, weather, accent colour, decks (when and how long), night mode, reset to defaults. |
| **Analytics** | Live previews of each deck, the device list with a scan button, the nearest aircraft, the weather week. |
| **Photos** | Grid; tap a photo for include/exclude, seconds, "Show now", "Use as background" (for the web UI), delete. |
| **TV** | Power on/off/Show Pi, schedule, on at boot, off at shutdown, the Standby card. |
| **System** | Uptime, CPU temperature, free memory, power-supply health, screen size, CEC status, power buttons (restart / shut down). |

## Settings reference

All settings live in `/opt/taskboard/config.json` (only values that differ from the defaults are written). The web UI
edits them; every value is validated by the server, and a bad value is rejected with HTTP 400. Defaults and rules are in
`decks/config.py`.

| Key | Values | Meaning |
| --- | --- | --- |
| `mode` | `board`, `alternate`, `photos` | Decks only / photos with decks mixed in / photos only |
| `photo_secs` | 3 to 600 | Default seconds per photo |
| `shuffle` | true/false | Random photo order |
| `decks.<name>.show` | true/false | `name` is `board`, `weather`, `network`, `planes` |
| `decks.<name>.every` | 0 to 20 | Show after every N photos; 0 = once per round |
| `decks.<name>.secs` | 5 to 300 | Seconds on screen |
| `planes.radius` | 25 to 250 | Aircraft range in nautical miles |
| `transition` | `none`, `fade`, `fade_black`, `slide`, `wipe`, `random` | Between screens |
| `transition_ms` | 100 to 3000 | Transition length |
| `ease` | true/false | Smooth start and stop |
| `photo_fit` / `photo_bg` | `fit`/`fill`, `blur`/`black` | How photos fill the screen |
| `photo_brightness` | 50 to 150 | Percent |
| `photo_clock`, `clock_pos`, `clock_size`, `clock_date`, `clock24` | | Clock over photos: on, corner (`bl br tl tr`), 50 to 200%, show date, 24 hour |
| `show_done` | true/false | Show completed tasks on the board |
| `accent` | `#rrggbb` | Highlight colour |
| `ui_bg` | photo file name or empty | Photo used as the web UI background |
| `night.enabled/from/to/level` | | Dim to `level` (5 to 100%) between `from` and `to` (HH:MM) |
| `weather.enabled/city/lat/lon/units/on_photos` | | Place, `c` or `f`, weather chip on photos |
| `tv.schedule/on/off/days` | | TV on/off at set times; `days` is 0 (Monday) to 6 |
| `tv.on_at_boot`, `tv.off_at_shutdown` | true/false | TV on when the Pi starts; TV standby when the Pi shuts down |
| `standby.enabled/by_time/from/to/with_tv/hdmi_off` | | See [Standby](#standby-low-power-sleep) |

Other files in `/opt/taskboard/`: `tasks.json`, `photos/` (+ `thumbs/`), `photos.json` (per-photo settings),
`devices.json` (watched devices), `weather.json` (cache), `basemap.png` (map cache), `cast.jpg`, `google.json` (secret),
`standby_saved.json` (only while asleep).

## Google Tasks sync

Google blocks the simple "sign in on a device" flows for new apps, so Decks uses a **Google Apps Script web app that you
own**. It runs as you, inside your Google account, and Decks talks to it with a secret key. No Google Cloud project is
needed. Google Tasks becomes the source of truth; Gemini, the Google Tasks app and the web UI all edit the same list.

1. Go to <https://script.google.com> and create a **New project**.
2. Click **+** next to **Services**, choose **Tasks API**, **Add**.
3. Replace the code with [`integrations/google_tasks.gs`](integrations/google_tasks.gs) and set `KEY` to a long random
   string (for example 32 hex characters). Keep it secret.
4. **Deploy → New deployment → Web app**: *Execute as* **Me**, *Who has access* **Anyone**. Authorize it (Google shows
   an "unverified app" notice for your own script; continue). Copy the web app URL (it ends in `/exec`).
5. On the Pi, create `/opt/taskboard/google.json` containing your key, readable by root only:

   ```
   echo '{"key":"THE-SAME-KEY-AS-IN-THE-SCRIPT"}' > /opt/taskboard/google.json && chmod 600 /opt/taskboard/google.json
   ```
6. In the web UI open **Tasks → Google Tasks**, paste the URL, press **Connect**. Unfinished local tasks are uploaded
   once, then the board mirrors Google.

How it behaves:

- The Pi checks Google every 60 seconds (not while it is in standby) and on **Sync now**.
- Adding, ticking and deleting in the web UI changes the board at once and is sent to Google in the background
  (a call to Apps Script takes about 4 seconds). If a change fails, the next check restores Google's version.
- Only your default list ("My Tasks") is used. A task with no due date shows under Today.
- Anyone who has both the web app URL and the key can read and edit your tasks. Do not share the URL.

## HDMI-CEC TV control

- Works through one long-lived `cec-client` process that the app owns. Opening the adapter takes seconds, so it is never
  opened per command. The TV's power state is read from the replies to a `pow 0` query every minute.
- Supported: **on**, **off (standby)**, **Show Pi** (make the Pi the active source). The Sony used while building this
  (an old model) answers every CEC remote-key command with *Feature Abort*, so on-screen remote buttons were removed.
  Other TVs may accept more; `decks/cec.py` is where to add keys.
- If the TV does not react at all, check that CEC is enabled in the TV's menu (Sony calls it *Bravia Sync* / *Control for
  HDMI*; others use names like Anynet+, Simplink, EasyLink) and that the Pi is on a CEC-capable HDMI input.
- If the adapter stops answering for 150 seconds the app replaces the `cec-client` process automatically.

## Standby (low-power sleep)

A Pi 2B has no suspend mode and no clock to wake itself, so this is a **light sleep**, not a power-off. Turn it on with
**TV → Allow standby**. When it sleeps the Pi:

- switches the HDMI signal off (optional), shows nothing,
- drops the CPU governor to `powersave` (600 MHz) and turns the two board LEDs off,
- pauses the weather, network and aircraft updates.

The web UI, the TV schedule and CEC keep working. It sleeps when:

- the current time is inside `standby.from`/`to` (default 00:00 to 06:00; `by_time`), and/or
- the TV has been off for more than 2 minutes (`with_tv`; the state comes from the CEC poll).

It wakes at the end of the sleep hours, about a minute after the TV is turned on, when you press **Wake** (30 minutes
of override), or when you press On / Show Pi in the web UI. Savings are modest (less heat; the board idled at about
40 °C either way). For real deep sleep you need external hardware, such as a smart plug on a timer.

## HTTP API

Everything the web UI does is a plain JSON call you can script. Replace `<pi>` with the Pi's address.
There is **no login** (see [Security](#security)).

| Method and path | Body / query | Purpose |
| --- | --- | --- |
| `GET /` | | The web UI |
| `GET /api/status` | | Temperature, uptime, memory, power health, current scene, standby, TV state, CEC, Google sync, screen size |
| `GET /api/config` · `POST /api/config` | partial settings object, e.g. `{"transition":"slide"}` | Read / change settings (validated, merged) |
| `POST /api/config_reset` | | Back to defaults (keeps tasks, photos, devices) |
| `GET /api/tasks` | | Task list |
| `POST /api/add` · `/api/toggle` · `/api/delete` · `/api/clear` | `{"text","date"}` · `{"id"}` · `{"id"}` · `{}` | Task changes (also pushed to Google when connected) |
| `GET /api/photos` | | Photo list with per-photo settings |
| `POST /api/photo` | raw image bytes (≤ 8 MB) | Upload a photo |
| `POST /api/photo_meta` · `/api/photo_delete` | `{"name","hide","secs"}` · `{"name"}` | Per-photo settings / delete |
| `POST /api/control` | `{"action":"next"\|"prev"\|"pause"\|"resume"\|"show","name"}` | Skip, pause, jump to a deck or photo |
| `GET /deck/<board\|weather\|network\|planes>.jpg` | | A deck as a 16:9 JPEG (cached 10 s) |
| `GET /preview.jpg` | | What the TV shows right now |
| `GET /photos/<file>` · `/thumbs/<file>` | | Photo and thumbnail |
| `POST /api/cast` | `{"kind":"text","text","bg","secs"}` or `{"kind":"random","secs"}` | Show a message or a random fact |
| `POST /api/cast_image?secs=N` | raw image bytes | Show a picture |
| `POST /api/cast_stop` | | End the cast now |
| `POST /api/remote` | `{"key":"on"\|"off"\|"pi"}` | TV on / standby / make the Pi the input |
| `POST /api/wake` | `{"mins":1..240}` | Leave standby and stay awake |
| `POST /api/power` | `{"action":"reboot"\|"poweroff"}` | Restart or shut down the Pi |
| `GET /api/weather` · `/api/geocode?q=` · `POST /api/weather_refresh` | | Weather data, city search, refresh |
| `GET /api/net` · `POST /api/net_add` · `/api/net_del` · `/api/net_discover` | `{"name","host"}` · `{"id"}` · `{}` | Network devices |
| `GET /api/planes` | | Aircraft near Kuwait |
| `POST /api/g_url` · `/api/g_off` · `/api/g_sync` | `{"url"}` · `{}` · `{}` | Google Tasks connect / disconnect / sync now |
| `POST /api/shutdown` | | Localhost only: used by the service's `ExecStop` |

Every `POST` must carry the header `X-Decks: 1`, or it is refused with 403.

Example: `curl -X POST -H 'X-Decks: 1' http://<pi>/api/cast -d '{"kind":"text","text":"Dinner is ready","bg":"#30d158","secs":30}'`

## How the code is organised

```
taskboard.py            thin launcher:  python3 taskboard.py [--preview out.png]
ui.html                 the whole web UI (one file: HTML, CSS, vanilla JS)
decks/                  the program, as a package
integrations/           google_tasks.gs  (the Apps Script you deploy)
pi/                     taskboard.service, tv helper, install.sh
docs/images/            the pictures in this README
```

Inside `decks/`, a module only imports from modules listed above it (no import cycles):

| Module | Job |
| --- | --- |
| `config` | Paths, shared runtime state (locks, `PREVIEW`, `CTRL`), default settings, validation, `config.json` read/write |
| `gfx` | Design size, colours, the global scale `S`, fonts, text fitting, weather icons |
| `tasks` | `tasks.json` and task ordering |
| `photos` | Photo library, per-photo settings, the slideshow timeline (`scene_at`) |
| `weather`, `network`, `aircraft`, `basemap` | Data fetchers with their own background loops: Open-Meteo, ping/discovery, adsb.lol, Esri map tiles |
| `board`, `screens`, `cast`, `framebuffer` | Drawing: the task board and photo scenes, weather/network/aircraft decks and the frosted-glass panel, the cast screen, writing to `/dev/fb0` and transitions |
| `frames` | `compose()`: scene name in, finished frame out (shared by the TV and the web previews) |
| `cec` | The long-lived `cec-client`, TV power state, health check |
| `standby` | Sleep/wake, plus `remote()` (TV commands, which also wake the Pi) |
| `tvschedule` | TV on/off schedule, TV on at startup, shutdown detection |
| `gsync` | Google Tasks sync through Apps Script |
| `web` | The HTTP server, the API, the status report |
| `app` | `main()`: starts threads, then the display loop |
| `selftest` | Assertions and `--preview` rendering |
| `cli` | Argument handling |

How it runs: **one process, a few threads.** The main thread is the display loop in `app.main()`: it asks
`photos.scene_at()` which scene is due now, `frames.compose()` draws it, and `framebuffer` writes it to `/dev/fb0`
(animating transitions between scenes). The HTTP server, the TV scheduler, the CEC poll, the weather, network, aircraft
and map loops, and Google sync each run in their own thread. Settings reach the display loop through `config.json` and the
small `CTRL` dictionary (skip/pause), so nothing is restarted when you change a setting.

Design notes worth knowing before you change things:

- **Pillow draws on a canvas at `S` times the design size.** `S` is a module global in `gfx`, set at the start of each
  render, so only one renderer may run at a time (`RENDER_LOCK`). Code outside `gfx` reads it as `gfx.S`.
- **The slideshow is stateless.** `scene_at(cfg, photos, timestamp)` computes what should be on screen from the clock, so
  restarts, skips and settings changes never get out of step.
- **Full-screen decks** (weather, aircraft, cast) are drawn in the TV's own aspect ratio, up to 16:9; the board keeps 3:2
  and is letterboxed.
- **The framebuffer is assumed to be 32-bit BGRA** (`framebuffer_depth=32` in `config.txt`).

## Developing and deploying changes

You can develop on any computer with Python 3.11+ and Pillow; no Pi or TV is needed for the self-checks and previews:

```
python3 taskboard.py --preview out.png      # runs the self-checks, writes out*.png for every screen
```

Deploy to the Pi and restart:

```
scp -r taskboard.py decks ui.html root@<pi-ip>:/opt/taskboard/
ssh root@<pi-ip> systemctl restart taskboard
ssh root@<pi-ip> journalctl -u taskboard -f       # logs
```

Environment variables: `TB_DIR` (data folder, default `/opt/taskboard`) and `TB_FB` (framebuffer, default `/dev/fb0`)
let you run a copy somewhere else. Adding a setting: add it to `DEFAULTS` and `CHECKS` in `decks/config.py`, and a
`data-k="your.key"` control in `ui.html` (controls with `data-k` are bound to settings automatically).

## Security

Decks is built for a trusted home network:

- **The web UI and API have no login.** Anyone on your network can use them, including `/api/power`. (A login was tried
  and removed again at the owner's request.) If your network is shared, put the Pi on its own VLAN or add a login in
  `decks/web.py` before exposing it.
- Every `POST` needs the `X-Decks: 1` header, which stops other websites from sending commands through your browser.
- Responses carry `nosniff`, `X-Frame-Options: DENY`, `no-referrer` and a restrictive Content-Security-Policy; JSON bodies
  are limited to 1 MB and uploads to 8 MB; connections that stall are dropped after 20 seconds.
- The service runs as **root** (raw ping, `/dev/fb0`, `vcgencmd` and CEC need it).
- `google.json` holds the Apps Script key (mode 600). Treat the Apps Script URL plus key like a password.
- **Change the Pi's default passwords and prefer SSH keys.** Disable password SSH once your key works (for Dropbear:
  `DROPBEAR_EXTRA_ARGS="-s"` in `/etc/default/dropbear`; for OpenSSH: `PasswordAuthentication no`).
- Plain HTTP only: do not expose port 80 to the internet.

## Performance notes

Measured on a Pi 2B (900 MHz, 1 GB, no heatsink) driving a 1360×768 TV:

- **Boot:** about 19 s to a running slideshow (6 s kernel + 13 s user space); most of it is the USB drive appearing and
  DietPi's own start-up. The app starts about 9 s in and does not wait for the network.
- **Idle:** about 0.6% CPU, 54 to 66 MB resident, 40 to 43 °C.
- **Drawing:** supersampling (drawing at 2× then shrinking) is used only for small canvases such as web previews. On the
  TV it costs 4× the time for little gain, so the weather deck went from about 2.3 s to 0.4 s to draw. Fades use
  `Image.composite` with a mask, about 40% faster than `Image.blend` on this CPU.
- **There is no GPU path.** Pillow draws on the CPU and writes the framebuffer, so there is nothing to "hardware
  accelerate" short of rewriting the display layer on DRM/OpenGL ES. Overclocking was not tried (no heatsink).
- The web page is served gzip-compressed (57 KB to 16 KB) and the server queues 64 connections.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Black screen, nothing drawn | `systemctl status taskboard`; `journalctl -u taskboard -n 50`; is `hdmi_force_hotplug=1` set? Does `cat /sys/class/graphics/fb0/virtual_size` print a size? |
| Text or random pixels over the picture | The app switches the console to graphics mode and repaints every 10 s; make sure `cmdline.txt` has `console=tty1 quiet loglevel=3` and no `console=serial0` |
| Wrong time or schedule off | `timedatectl`; set the zone; make sure `CONFIG_NTP_MODE=3` (DietPi) so `systemd-timesyncd` keeps running |
| TV buttons do nothing | Is CEC enabled in the TV menu? `LD_LIBRARY_PATH=/opt/libcec-old/lib /opt/libcec-old/cec-client -l` should say `Found devices: 1`. **System** tab shows whether the CEC process is running |
| TV shows as "off" when it is on | The state is refreshed every minute; wait one minute, or press On |
| Google sync error on the Tasks card | Open the Apps Script URL with `?key=<your key>&a=list` in a browser: it should return JSON. A new deployment gives a new URL |
| Weather says "Waiting for weather data" | The Pi needs internet; try `curl https://api.open-meteo.com` from the Pi |
| Aircraft deck empty | adsb.lol needs internet; quiet hours really do have few aircraft |
| Throttling / under-voltage warning in System | Use a better 5 V supply and cable |

## Data sources and credits

- Weather and city search: [Open-Meteo](https://open-meteo.com) (free, no key; only latitude and longitude are sent).
- Aircraft: [adsb.lol](https://adsb.lol) community ADS-B feed (free, no key).
- Map: Esri "World Dark Gray Base" tiles, © Esri, © OpenStreetMap contributors. Check Esri's terms before using this
  commercially or at scale; tiles are fetched once and cached to one image.
- Icons: Google Material Icons (Apache 2.0), served from the system font package. Fonts: Roboto and DejaVu.
- HDMI-CEC: [libcec](https://github.com/Pulse-Eight/libcec) by Pulse-Eight.
- Drawing: [Pillow](https://python-pillow.org).
- YouTube casting: [yt-cast-receiver](https://github.com/patrickkfkan/yt-cast-receiver), [yt-dlp](https://github.com/yt-dlp/yt-dlp), [GStreamer](https://gstreamer.freedesktop.org).
- Board photos (Wikimedia Commons, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), resized):
  [Raspberry Pi 2 Model B](https://commons.wikimedia.org/wiki/File:Raspberry_Pi_2_Model_B_v1.1_top_new_(bg_cut_out).jpg) by Multicherry;
  [Raspberry Pi 4 Model B](https://commons.wikimedia.org/wiki/File:Raspberry_Pi_4_Model_B_-_Top.jpg) and
  [Raspberry Pi Zero 2 W](https://commons.wikimedia.org/wiki/File:Raspberry_Pi_Zero_2_W.jpg) by Laserlicht.
  These photos keep their own licence; the MIT licence covers the code only.

## License

MIT. See [LICENSE](LICENSE).
