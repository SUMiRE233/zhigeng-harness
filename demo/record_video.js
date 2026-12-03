/* Record a 2:20-ish 1080p walkthrough of zhigeng-demo.html with captions.
 * Uses local Chrome (channel: chrome) + Playwright video, then ffmpeg-static to mp4.
 * Run from anywhere: node demo/record_video.js
 */
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');
const { pathToFileURL } = require('url');
const ffmpeg = require('ffmpeg-static');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '..');
const OUT = path.join(__dirname, 'out');
fs.mkdirSync(OUT, { recursive: true });
const URL = pathToFileURL(path.join(ROOT, 'zhigeng-demo.html')).href + '?video=1&focus=1';

const CURATED = [
  { card: 0, ms: 4200, caption: 'ACT 01 · 误归档渗透' },
  { act: 0, step: 0, ms: 7000, caption: '四幕业务剧：同一个大模型，为什么业务团队还是天天踩雷？' },
  { act: 0, step: 1, ms: 8000, caption: '项目 A 目录里，混进了项目 B 的「12 天核销」说明。' },
  { act: 0, step: 2, ms: 11000, caption: '知更：识破误归档，守住 7 天周期 + 商品购买事件。' },
  { act: 0, step: 4, ms: 10000, caption: '对照组：把 A 的封网令扣到 B 的餐饮店，错误拒掉合规客户。' },
  { card: 1, ms: 4200, caption: 'ACT 02 · 封网熔断' },
  { act: 1, step: 0, ms: 6500, caption: '下午 2 点：上海女装客户还能报零售灰度吗？当前答案：可以。' },
  { act: 1, step: 3, ms: 8500, caption: '高频同词碎片：0 未读警报，0 无谓重答。' },
  { act: 1, step: 5, ms: 10000, caption: '零字面重合的封网通知：红色熔断，主动叫醒。' },
  { act: 1, step: 6, ms: 9000, caption: '按需重算：新增申请暂停，存量已过审照常投放。' },
  { card: 2, ms: 4200, caption: 'ACT 03 · 敲门闭环' },
  { act: 2, step: 1, ms: 9000, caption: '查无此证：citations 为空，不拿无关手册充数。' },
  { act: 2, step: 4, ms: 8500, caption: '两个人异词同问：0 额外调用，归并成一张敲门卡。' },
  { act: 2, step: 5, ms: 8500, caption: '维护者一句话，0 模型调用，先给下游解渴。' },
  { act: 2, step: 7, ms: 9000, caption: '正式文件入库：自动纠偏，新旧邮箱与期限逐项列出。' },
  { act: 2, step: 8, ms: 8000, caption: '正式口径生效；冲突候选保留，建议财务确认。' },
  { card: 3, ms: 4200, caption: 'ACT 04 · 零交接排雷' },
  { act: 3, step: 1, ms: 10000, caption: '交接：红线置顶，在途次之，现行规则折叠。' },
  { act: 3, step: 2, ms: 7000, caption: '在途事务按角色分派：我的待办 / 我可盯防；盯防后变更自动通知。' },
  { act: 3, step: 4, ms: 9000, caption: '对照组漏掉误归档暗雷；知更 零遗漏接棒。' },
  { overview: true, ms: 8000, caption: '49.8 → 75.0 → 99.0；致命误导 2 次 → 0 次。作者自评，不是独立盲评。' },
  { overview: true, ms: 9000, caption: '不假装能解决：盲误传、中间态泛化、规模边界。' },
];

const FULL = [
  { card: 0, ms: 4000, caption: 'ACT 01 · 误归档渗透' },
  { act: 0, step: 0, ms: 6000, caption: '一线提问：项目 A 库里新冒出一篇「杭州门店 12 天核销」，能直接照搬进方案吗？' },
  { act: 0, step: 1, ms: 5000, caption: '资料来自项目 B 的餐饮门店；却被手滑归档进了项目 A。' },
  { act: 0, step: 2, ms: 9000, caption: '知更：识破误归档，守住 7 天周期 + 商品购买事件。' },
  { act: 0, step: 3, ms: 8000, caption: '对照组：同一底座模型直接照抄，把餐饮口径套给女装客户。' },
  { act: 0, step: 4, ms: 8000, caption: '同一份误归档，还会把 A 的规则扣到 B 的餐饮店头上。' },
  { act: 0, step: 5, ms: 6000, caption: '本幕结论：跨项目隔离靠作用域与行业锚点，不靠模型自觉。' },
  { card: 1, ms: 4000, caption: 'ACT 02 · 封网熔断' },
  { act: 1, step: 0, ms: 6000, caption: '下午 2 点：上海女装客户还能报零售灰度吗？' },
  { act: 1, step: 1, ms: 8000, caption: '当前答案：可以。她拿到答复就去跟客户推进了。' },
  { act: 1, step: 2, ms: 4000, caption: '同词碎片：另一篇「上海女装灰度」资料发布，零字面冲突。' },
  { act: 1, step: 3, ms: 7000, caption: '高频同词碎片：0 未读警报，0 无谓重答。' },
  { act: 1, step: 4, ms: 5000, caption: '下午全行业封网通知：全文没有「上海 / 女装 / 灰度」。' },
  { act: 1, step: 5, ms: 9000, caption: '红色熔断：命中历史问答的结论，主动叫醒提问者。' },
  { act: 1, step: 6, ms: 9000, caption: '按需重算：新增申请暂停，存量已过审照常投放。' },
  { act: 1, step: 7, ms: 7000, caption: '对照组：关键词监控零命中，封网通知被静默吞掉。' },
  { act: 1, step: 8, ms: 6000, caption: '本幕结论：关键词不行，语义召回也要回答重算范围与 severity。' },
  { card: 2, ms: 4000, caption: 'ACT 03 · 敲门闭环' },
  { act: 2, step: 0, ms: 6000, caption: '月底财务催问：结算对账单发哪个邮箱？最晚几号交？' },
  { act: 2, step: 1, ms: 8000, caption: '查无此证：citations 为空，不拿无关手册充数。' },
  { act: 2, step: 2, ms: 6000, caption: '一键敲门：把缺口交给维护者，而不是继续追问模型。' },
  { act: 2, step: 3, ms: 6000, caption: '第二个人用完全不同的说法问同一件事。' },
  { act: 2, step: 4, ms: 7000, caption: '两个人异词同问：0 额外调用，归并成一张敲门卡。' },
  { act: 2, step: 5, ms: 8000, caption: '维护者一句话，0 模型调用，先给下游解渴。' },
  { act: 2, step: 6, ms: 5000, caption: '几天后：维护者例行粘贴正式《结算管理办法》。' },
  { act: 2, step: 7, ms: 9000, caption: '正式文件入库：自动纠偏，新旧邮箱与期限逐项列出。' },
  { act: 2, step: 8, ms: 9000, caption: '重算后的回答：新口径生效；冲突候选保留，建议财务确认。' },
  { act: 2, step: 9, ms: 6000, caption: '本幕结论：临时回执不销毁钩子，正式文件自动收口。' },
  { card: 3, ms: 4000, caption: 'ACT 04 · 零交接排雷' },
  { act: 3, step: 0, ms: 6000, caption: '接手第一天：前任突然调岗，零交接文档。' },
  { act: 3, step: 1, ms: 9000, caption: '第一层：保命红线置顶，按接手人利害排序。' },
  { act: 3, step: 2, ms: 7000, caption: '第二层：我的待办 / 我可盯防；盯防后变更自动通知。' },
  { act: 3, step: 3, ms: 7000, caption: '第三层：现行安全铁律默认折叠，需要时才展开。' },
  { act: 3, step: 4, ms: 8000, caption: '对照组漏掉误归档暗雷；知更零遗漏接棒。' },
  { act: 3, step: 5, ms: 6000, caption: '本幕结论：交接不靠前任自觉，靠底层确定性状态。' },
  { overview: true, ms: 7000, caption: '49.8 → 75.0 → 99.0；致命误导 2 次 → 0 次。作者自评，不是独立盲评。' },
  { overview: true, ms: 8000, caption: '不假装能解决：盲误传、中间态泛化、规模边界。' },
];

const CURATED_MODE = process.env.DEMO_CURATED === '1';
const scenes = CURATED_MODE ? CURATED : FULL;

(async () => {
  const browser = await chromium.launch({ channel: 'chrome' });
  const context = await browser.newContext({
    viewport: { width: 1920, height: 1080 },
    recordVideo: { dir: OUT, size: { width: 1920, height: 1080 } },
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  await page.goto(URL, { waitUntil: 'load' });
  await page.waitForTimeout(900);

  for (const [i, s] of scenes.entries()) {
    if (s.card !== undefined) {
      await page.evaluate(([idx]) => {
        window.__demo.showActCard(idx);
        window.scrollTo(0, 0);
      }, [s.card]);
    } else if (s.overview) {
      await page.evaluate((cap) => {
        window.__demo.showOverview();
        window.__demo.setCaption(cap);
        window.scrollTo(0, 0);
      }, s.caption);
    } else {
      await page.evaluate(([act, step, cap]) => {
        window.__demo.gotoStep(act, step);
        window.__demo.setCaption(cap);
        window.scrollTo(0, 0);
      }, [s.act, s.step, s.caption]);
    }
    console.log(`scene ${String(i + 1).padStart(2, '0')} · ${(s.ms / 1000).toFixed(1)}s · ${s.caption}`);
    await page.waitForTimeout(s.ms);
  }

  const video = page.video();
  await context.close();
  await browser.close();
  const webm = await video.path();
  const raw = path.join(OUT, 'zhigeng-demo-raw.mp4');
  const mp4 = path.join(OUT, process.env.DEMO_OUT || (CURATED_MODE ? 'zhigeng-demo-curated.mp4' : 'zhigeng-demo-full.mp4'));
  console.log('webm:', webm);
  execFileSync(ffmpeg, [
    '-y', '-i', webm,
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
    '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
    raw,
  ], { stdio: 'inherit' });
  // Full cut (default): derive speed from the recording length to fit ~2:50.
  // Curated cut (DEMO_CURATED=1): fixed 1.4x.
  let speed = 1.4;
  if (!CURATED_MODE) {
    const target = 170;
    const info = require('child_process').spawnSync(ffmpeg, ['-i', webm], { encoding: 'utf8' }).stderr || '';
    const m = /Duration: (\d+):(\d+):(\d+(?:\.\d+)?)/.exec(info);
    const dur = m ? (+m[1] * 3600 + +m[2] * 60 + +m[3]) : target;
    speed = Math.min(1.65, Math.max(1.3, dur / target));
    console.log(`raw ${dur.toFixed(1)}s -> speed ${speed.toFixed(2)}x -> target ${(dur / speed).toFixed(1)}s`);
  }
  execFileSync(ffmpeg, [
    '-y', '-i', raw,
    '-filter:v', `setpts=${(1 / speed).toFixed(6)}*PTS`, '-an', '-r', '30',
    '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
    '-pix_fmt', 'yuv420p', '-movflags', '+faststart',
    mp4,
  ], { stdio: 'inherit' });
  fs.unlinkSync(raw);
  console.log('mp4:', mp4, `(${(fs.statSync(mp4).size / 1024 / 1024).toFixed(1)} MB)`);
})().catch((e) => { console.error(e); process.exit(1); });
