// castpi: test YouTube cast receiver (DIAL) for the Pi 2B.
// This file speaks the cast protocol; engine.py does the lookup and H.264-only hardware playback to /dev/fb0.
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import YouTubeCastReceiver, { Player, PLAYER_STATUSES } from 'yt-cast-receiver';

class EnginePlayer extends Player {
  pos = 0; dur = 0; volume = { level: 50, muted: false };

  constructor() {
    super();
    // -u: unbuffered, so events reach us at once
    this.engine = spawn('/usr/bin/python3', ['-u', '/opt/castpi/engine.py'], { stdio: ['pipe', 'pipe', 'inherit'] });
    this.engine.on('exit', code => { console.error(`[castpi] engine exited ${code}`); process.exit(1); });
    createInterface({ input: this.engine.stdout }).on('line', line => this.onEvent(JSON.parse(line)));
  }

  send(cmd) { this.engine.stdin.write(JSON.stringify(cmd) + '\n'); }

  onEvent(e) {
    if (e.ev === 'pos') { this.pos = e.pos; this.dur = e.dur || this.dur; return; }
    console.log(`[castpi] ${JSON.stringify(e)}`);
    if (e.ev === 'playing') { this.dur = e.dur || this.dur; this.notifyExternalStateChange().catch(() => {}); }
    if (['ended', 'rejected', 'error'].includes(e.ev)) this.notifyExternalStateChange(PLAYER_STATUSES.STOPPED).catch(() => {});
  }

  async doPlay(video, position) {
    this.pos = position || 0; this.dur = 0;
    this.send({ cmd: 'play', id: video.id, pos: position || 0 });
    return true;
  }
  async doPause() { this.send({ cmd: 'pause' }); return true; }
  async doResume() { this.send({ cmd: 'resume' }); return true; }
  async doStop() { this.send({ cmd: 'stop' }); return true; }
  async doSeek(position) { this.pos = position; this.send({ cmd: 'seek', pos: position }); return true; }
  async doSetVolume(v) { this.volume = v; this.send({ cmd: 'volume', level: v.level, muted: v.muted }); return true; }
  async doGetVolume() { return this.volume; }
  async doGetPosition() { return this.pos; }
  async doGetDuration() { return this.dur; }
}

const player = new EnginePlayer();
const receiver = new YouTubeCastReceiver(player, {
  device: { name: 'Pi TV (castpi)', brand: 'Raspberry Pi', model: 'Pi 2B' },
  dial: { port: 8099 },
});
receiver.on('senderConnect', s => console.log(`[castpi] sender connected: ${s.name}`));
receiver.on('error', e => console.error('[castpi]', e));
await receiver.start();
console.log('[castpi] DIAL receiver up on :8099');
const bye = () => { player.engine.stdin.end(); setTimeout(() => process.exit(0), 1500); };
process.on('SIGTERM', bye); process.on('SIGINT', bye);
