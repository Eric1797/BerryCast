# PyCast: a YouTube cast receiver for the Raspberry Pi 2B

PyCast turns a Raspberry Pi 2B into a YouTube cast target, like a Chromecast for YouTube. The TV appears in
the YouTube app's **Cast** menu on your phone or tablet. When you pick it, the video plays full screen on the
Pi's HDMI output, decoded by the Pi's hardware H.264 decoder.

It installs and runs under the name `castpi`: the folder is `/opt/castpi` and the service is `castpi.service`.

> [!WARNING]
> **Local networks only.** Anyone on the network can discover the receiver and cast to it, with no pairing or
> password. Never expose it to the internet and do not run it on untrusted Wi-Fi.

## Features

- **Shows in the YouTube cast menu.** It uses DIAL discovery on the local network, as a Chromecast does for YouTube.
- **Hardware decoding only.** Only H.264 video is played, and the VideoCore GPU (`v4l2h264dec`) decodes it. VP9
  and AV1 are never requested, so the CPU never decodes video in software. A video with no H.264 version is
  rejected, and the screen returns to the slideshow.
- **720p, 30 fps maximum.** This is what the Pi 2B can decode and scale smoothly.
- **Fast start.** A YouTube splash with a spinner appears as soon as you press Cast. The video usually plays about
  6 s later.
- **Fast seeking.** Dragging the timeline or tapping ±10 s plays the new position in about 1.5–2.5 s.
- **Remote control from the phone:**
  - play and pause
  - seek
  - volume, which changes the HDMI audio level
  - mute
  - stop
- **On-screen volume bar.** A small bar shows in the top-right corner for 2 s when the volume changes.
- **Self-healing playback.** If YouTube's servers redirect, time out or cut the stream mid-video, PyCast
  reconnects and carries on from the same spot. It does not drop back to the slideshow.
- **Task board aware.** It freezes the task board slideshow while a video is on screen and resumes it afterwards.
  While PyCast is ready, the slideshow shows a cast icon in its top-right corner.
- **Light on the chip.** Playback spreads over all 4 cores at about 15–30 % each, and the Pi stays around 43 °C.
  Idle use is a few percent of one core.

## Requirements

- Raspberry Pi 2B running DietPi or Raspberry Pi OS, Debian 12 "bookworm", 32-bit (armv7l).
- A legacy framebuffer at `/dev/fb0`, which means no KMS desktop running on the HDMI output.
- The `bcm2835-codec` V4L2 driver, for the hardware H.264 decoder and ISP scaler. It is in the stock kernel.
- Internet access, and the phone on the same LAN as the Pi.
- About 300 MB of disk space, for Node.js, yt-dlp and the GStreamer plugins.

## Install

Copy this folder to the Pi, then run as root:

```sh
cd pycast
sh install.sh
```

`install.sh` does the following:

1. Installs GStreamer (base, good, bad, libav, alsa and x plugin sets), PyGObject, Pillow, ffmpeg and
   python3-venv.
2. Downloads the official Node.js 22 build for armv7l into `/opt/castpi/node`. Debian's Node 18 is too old for
   YouTube's signature solver.
3. Creates a Python venv at `/opt/castpi/venv` with `yt-dlp[default]`, which includes the `yt-dlp-ejs` JS
   solver.
4. Installs the `yt-cast-receiver` npm package.
5. Copies the program to `/opt/castpi`, installs `castpi.service`, and enables and starts it.

### HDMI audio (one-time boot setup)

The Pi's HDMI audio driver must be loaded. **On the Pi 2B the firmware reads `config.txt` from the SD card's
first partition (`/dev/mmcblk0p1`).** If the root filesystem is on USB, `/boot/firmware` may be a different
partition that the firmware ignores. Mount the SD boot partition and edit its files:

```sh
mkdir -p /mnt/sdboot && mount /dev/mmcblk0p1 /mnt/sdboot
```

Add these lines to `/mnt/sdboot/config.txt`:

```
dtparam=audio=on
hdmi_drive=2
```

Append the following to the single line in `/mnt/sdboot/cmdline.txt`:

```
snd_bcm2835.enable_hdmi=1 snd_bcm2835.enable_headphones=0
```

DietPi also blacklists the audio driver. Remove that blacklist and load the module at boot:

```sh
mv /etc/modprobe.d/dietpi-disable_rpi_audio.conf /root/   # keeps a copy
echo snd_bcm2835 > /etc/modules-load.d/castpi-audio.conf
reboot
```

After the reboot, `cat /proc/asound/cards` should list an HDMI card. Without one, PyCast still plays video, but
without sound.

### Customize

- **Device name in the cast menu:** `device.name` in `receiver.mjs`, which is `Pi TV (castpi)` by default.
- **Quality limit:** `FMT` in `engine.py`, which is `height<=720` and `fps<=30` by default.

After editing, copy the file to `/opt/castpi/` and run `systemctl restart castpi`.

## Use

1. Open the YouTube app on a phone or tablet on the same Wi-Fi.
2. Tap the Cast icon and pick **Pi TV (castpi)**.
3. Play any video. The TV shows the YouTube splash, then the video.
4. Control playback from the phone as you would with a Chromecast. Disconnect to return the TV to the slideshow.

PyCast needs about 10 s after boot or a restart to warm up. During warm-up it downloads YouTube's player script
and compiles the signature solver once. It is ready when `/run/castpi.ready` exists, which is also when the task
board shows the cast icon.

## Service commands

```sh
systemctl status castpi             # running?
journalctl -u castpi -f             # live log (lookups, timings, errors)
systemctl restart castpi            # after changing files in /opt/castpi
systemctl disable --now castpi      # turn it off
/opt/castpi/venv/bin/pip install -U "yt-dlp[default]" && systemctl restart castpi   # update yt-dlp when YouTube breaks it
```

Each cast logs its timings, for example:

```
[engine] play NrF4mkTmuTU
[engine] NrF4mkTmuTU: avc1.4D401F 640p, audio mp4a.40.2, lookup 2.8s
[engine] prerolled in 1.8s
[engine] playing at 0s, 2.1s after launch
[engine] seek 300s
[engine] frames shown 158, dropped 0
[engine] playing at 299s, 1.6s after launch
```

## How it works

```
 phone (YouTube app)
      | DIAL discovery + YouTube "Lounge" remote protocol
      v
 receiver.mjs (Node 22, yt-cast-receiver)        speaks the cast protocol
      | JSON lines on stdin/stdout
      v
 engine.py (system python3 + GStreamer)          lookup, proxy, playback, splash, volume
      |-- yt-dlp (kept warm) + jsc-server.cjs    finds the H.264 + AAC stream URLs
      |-- local HTTP proxy 127.0.0.1:8098        fetches from googlevideo.com
      `-- GStreamer pipeline -> /dev/fb0 + HDMI ALSA
```

### Files

| File | What it does |
| --- | --- |
| `receiver.mjs` | DIAL and cast-protocol side (npm `yt-cast-receiver`). Forwards play, pause, seek, volume and stop to the engine as JSON, and reports the engine's position and state back to the phone. |
| `engine.py` | The engine. Handles video lookup, the local proxy, the GStreamer pipeline, the splash and spinner, the volume OSD, and freezing the task board. |
| `jsc-server.cjs` | A long-running Node process that solves YouTube's signature and "n" challenges for yt-dlp. |
| `castpi.service` | systemd unit. Removes `/run/castpi.ready` when the service stops. |
| `install.sh` | Installer (see above). |
| `package.json` | npm dependency list. |

### Lookup: finding the stream (~3 s)

`yt-dlp` asks YouTube for the video's formats and picks the best H.264 (`avc1`) video at or below 720p/30 fps,
plus AAC (`mp4a`) audio. If no H.264 version exists, the cast is rejected. Lookup is fast because of three
tricks:

- **Warm process.** yt-dlp runs inside the engine process the whole time, so Python and yt-dlp load only once.
- **Persistent JS solver.** yt-dlp normally starts a new Node process per video and recompiles YouTube's 2 MB
  player script each time, which takes about 25 s on a Pi 2B. `jsc-server.cjs` keeps the compiled player in
  memory, so each challenge takes milliseconds. The preprocessed player is also cached on disk, which cuts the
  warm-up after a restart from about 30 s to under 10 s. The solver runs under Node's permission model, with
  read-only access to the solver files and no network.
- **No captions.** PyCast never shows subtitles, so it removes caption tracks before yt-dlp builds its subtitle
  list. Building that list took about 4 s of every lookup.

### The proxy: fetching from YouTube

All video traffic goes through a small HTTP proxy inside the engine, at `127.0.0.1:8098/v` and `/a`. It exists
for these reasons:

- **Bounded ranges.** googlevideo.com stalls open-ended `Range: bytes=N-` requests, which media players
  normally send. The proxy turns every request into 2 MB bounded range requests, which come at full speed.
- **Kept-alive connections.** It reuses HTTPS connections, because a TLS handshake costs about 1 s on a Pi 2B.
- **Redirects and retries.** It follows googlevideo's mid-video 302 redirects to another server. It also retries
  timeouts and dropped connections from the same byte. A redirect it did not handle is what used to end videos
  halfway through.
- **Header in memory.** It reads each file's first 64 KB once and keeps three things from it:
  - the total size
  - the `ftyp` and `moov` header boxes
  - the `sidx` fragment index, which gives the time and byte offset of every fragment, about every 5 s, each
    starting on a keyframe

### Playback: hardware decoding

```
souphttpsrc -> qtdemux -> h264parse -> queue -> v4l2h264dec (GPU) -> v4l2convert (GPU ISP, scale) -> textoverlay -> fbdevsink
souphttpsrc -> qtdemux -> aacparse  -> queue -> avdec_aac -> volume -> alsasink (HDMI)
```

- **No software video decoder in the pipeline.** H.264 is decoded and scaled to the screen size by the VideoCore.
  The only software decoding is AAC audio, which is cheap.
- **Each `queue` is its own thread.** Download and demux, hardware decode, scaling, and the framebuffer copy run
  side by side on different cores. That spreads the load, so no single core runs hot. The Pi 2B's Cortex-A7
  has no hyper-threading: 4 cores means 4 hardware threads.
- **Smooth start.**
  - The pipeline first fills (prerolls) while paused.
  - It waits another 0.3 s for the queues to build up before the clock starts.
  - The sinks play 0.8 s behind, for slack.
  - The ALSA buffer is 500 ms, which stops HDMI audio crackle.
- **Volume** is the GStreamer `volume` element, with a squared curve so steps sound even. It changes the HDMI
  audio level. The on-screen bar is a `textoverlay` that stays silent (pass-through) until the volume changes.

### Seeking (~2 s)

YouTube's MP4 files are fragmented, and `qtdemux` cannot seek in them over HTTP. Instead, a seek builds a new
pipeline:

1. The engine finds the fragment that starts nearest the requested time, using the `sidx` index.
2. The proxy serves a *virtual file*: the header from memory, followed by the real file from that fragment's
   byte offset (`/v?from=<offset>`).
3. `qtdemux` plays it from the start. It reads the real timestamps from the fragment headers, so the position
   shown on the phone stays correct.
4. Audio fragments are longer than video fragments, about 10 s against 5 s. The audio starts from the fragment
   before the video's start, and the audio sink's `ts-offset` lines it up so the two stay in sync.

Seeks land on the nearest keyframe. Fragments are about 5 s apart, so a seek can be off by up to about 2.5 s. In
exchange there is no decode-and-skip delay. Files without a fragment index fall back to `ffmpeg -ss … -c copy`
(a remux, not a decode), which takes about 5 s.

### Reliability

- **Mid-video breaks.** If a stream ends or errors before the end of the video, the engine restarts at the
  current position, up to 3 times a minute. Only after that does it give up and return to the slideshow.
- **Stalled starts.** A pipeline that has not shown its first frame within 12 s is restarted the same way.
- **Overlapping casts.** Each cast gets a sequence number, so a slow lookup for an old cast can't replace a newer
  one.

### Screen hand-off with the task board

The task board and PyCast both draw to `/dev/fb0`.

- **When a cast starts:**
  - The engine freezes the board with `systemctl kill -s SIGSTOP taskboard`.
  - It writes the splash straight to the framebuffer.
  - A thread animates the spinner.
- **When the video ends, is stopped or is rejected:** `SIGCONT` resumes the board. The engine does not use
  `systemctl stop`, because the board's stop action turns the TV off.
- **Cast icon:** while `/run/castpi.ready` exists, the board's `decks/app.py` draws a cast icon with `cast_badge()`
  from `decks/cast.py`.

## Performance (Pi 2B, measured)

| | Time |
| --- | --- |
| Warm-up after boot or restart | 5–10 s |
| Tap Cast → splash | instant |
| Lookup | 2.8–3.2 s |
| Tap Cast → video playing | ~6 s |
| Seek / ±10 s skip → playing | 1.4–2.4 s |
| Dropped frames (start and seeks) | 0 |
| CPU while playing | 15–30 % per core, all 4 cores |
| CPU while idle | ~4 % of one core |
| SoC temperature while playing | ~43 °C, no throttling |

## Troubleshooting

| Problem | Check |
| --- | --- |
| Not in the cast menu | Phone and Pi on the same network and subnet; `systemctl status castpi`; port 8099 not firewalled. |
| Splash, then back to the slideshow | `journalctl -u castpi`: `REJECTED … Requested format is not available` means the video has no H.264 version. Other lookup errors usually mean yt-dlp needs updating (see Service commands). |
| No sound | `cat /proc/asound/cards` must list HDMI (see the HDMI audio steps). The engine logs `audio sink: …` at start. |
| Video stops mid-way | Look for `proxy … retry` and `resuming there` lines in the log. Repeated failures mean the network is too slow or YouTube is refusing the requests. |
| Slow first cast after boot | Normal: wait for the cast icon on the slideshow, which appears once warm-up is done. |

## Limitations

- YouTube only (the YouTube app's cast). Netflix, the Chrome tab cast and other apps use Google's own Cast
  protocol, which needs Google certification.
- H.264 only, up to 720p30. Videos that YouTube offers only in VP9 or AV1 are rejected by design.
- Seeks snap to the nearest keyframe fragment, up to about 2.5 s from the requested time.
- No subtitles.
