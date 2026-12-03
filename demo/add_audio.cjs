/* Add a restrained brag soundtrack to the existing Zhigeng walkthrough.
 * Run: node demo/add_audio.cjs
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');
const ffmpeg = require('ffmpeg-static');

const input = path.join(__dirname, 'out', 'zhigeng-demo.mp4');
const output = path.join(__dirname, 'out', 'zhigeng-demo-bgm.mp4');
const assets = path.join(os.homedir(), '.codex', 'skills', 'brag', 'assets');
const music = path.join(assets, 'music', 'happy-beats-business-moves-vol-1-by-ende-dot-app.mp3');
const duration = 130.2;
const cues = [
  { time: 0.15, file: 'impact/impactSoft_medium_001.ogg', gain: 0.40, event: '第一幕开场' },
  { time: 29.4, file: 'impact/impactSoft_medium_001.ogg', gain: 0.40, event: '第二幕转场' },
  { time: 43.05, file: 'interface/bong_001.ogg', gain: 0.50, event: '封网红色警报' },
  { time: 56.8, file: 'impact/impactSoft_medium_001.ogg', gain: 0.40, event: '第三幕转场' },
  { time: 66.10, file: 'impact/impactWood_light_000.ogg', gain: 0.35, event: '敲门归并' },
  { time: 66.34, file: 'impact/impactWood_light_000.ogg', gain: 0.28, event: '敲门第二响' },
  { time: 72.15, file: 'ui/click2.ogg', gain: 0.40, event: '临时回执' },
  { time: 78.22, file: 'interface/bong_001.ogg', gain: 0.45, event: '正式文件纠偏' },
  { time: 90.6, file: 'impact/impactSoft_medium_001.ogg', gain: 0.40, event: '第四幕转场' },
  { time: 105.55, file: 'ui/click2.ogg', gain: 0.35, event: '在途任务' },
  { time: 112.02, file: 'impact/impactSoft_medium_001.ogg', gain: 0.40, event: '结果总览' },
];
const args = ['-y', '-i', input, '-i', music];
for (const cue of cues) args.push('-i', path.join(assets, 'sfx', cue.file));

const filters = [
  `[1:a]atrim=duration=${duration},asetpts=PTS-STARTPTS,loudnorm=I=-24:TP=-4:LRA=8,afade=t=in:d=1.5,afade=t=out:st=125.2:d=5[bed]`,
];
cues.forEach((cue, index) => {
  const delay = Math.round(cue.time * 1000);
  filters.push(`[${index + 2}:a]volume=${cue.gain},adelay=${delay}|${delay}[s${index}]`);
});
const labels = cues.map((_, index) => `[s${index}]`).join('');
filters.push(`[bed]${labels}amix=inputs=${cues.length + 1}:normalize=0,alimiter=limit=0.89:level=false,atrim=duration=${duration}[mix]`);
args.push('-filter_complex', filters.join(';'), '-map', '0:v:0', '-map', '[mix]',
  '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-t', String(duration),
  '-metadata', 'comment=Music: Sascha Ende, ende.app (CC BY 4.0). SFX: Kenney (CC0).',
  '-movflags', '+faststart', output);
execFileSync(ffmpeg, args, { stdio: 'inherit' });
fs.writeFileSync(path.join(__dirname, 'out', 'zhigeng-demo-audio-cues.json'),
  JSON.stringify({ input: path.basename(input), output: path.basename(output), duration, music: path.basename(music), musicLufs: -24, cues }, null, 2));
console.log(output);
