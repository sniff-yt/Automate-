#!/usr/bin/env node
/**
 * Render clip1.mp4 and clip2.mp4 for an episode using Three.js + Playwright + ffmpeg.
 * Usage: node render_clip.mjs <episode_dir>
 */

import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.mjs': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
};

function startStaticServer(rootDir) {
  const server = http.createServer((req, res) => {
    const cleanUrl = (req.url || '/').split('?')[0];
    const rel = cleanUrl === '/' ? 'scene.html' : cleanUrl.replace(/^\/+/, '');
    const filePath = path.resolve(rootDir, rel);
    if (!filePath.startsWith(rootDir) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
      res.writeHead(404);
      res.end('Not found');
      return;
    }
    const ext = path.extname(filePath);
    res.writeHead(200, { 'Content-Type': MIME[ext] || 'application/octet-stream' });
    fs.createReadStream(filePath).pipe(res);
  });

  return new Promise((resolve) => {
    server.listen(0, '127.0.0.1', () => {
      const addr = server.address();
      resolve({ server, url: `http://127.0.0.1:${addr.port}/scene.html` });
    });
  });
}

async function renderClip(page, epDir, timeline, clipNum) {
  const clipInfo = timeline[`clip${clipNum}`];
  const audioPath = path.join(epDir, clipInfo.audio);
  const outMp4 = path.join(epDir, `clip${clipNum}.mp4`);
  const fps = 30;
  const totalFrames = Math.max(1, Math.ceil(clipInfo.duration * fps));

  await page.evaluate((cfg) => window.initScene(cfg), {
    slug: timeline.slug,
    location: timeline.location,
    props: timeline.props,
    clipNum,
    shots: clipInfo.shots,
  });

  const ff = spawn(
    'ffmpeg',
    [
      '-loglevel', 'error',
      '-y',
      '-f', 'image2pipe',
      '-vcodec', 'png',
      '-framerate', String(fps),
      '-i', 'pipe:0',
      '-i', audioPath,
      '-vf', 'scale=720:1280:flags=neighbor',
      '-c:v', 'libx264',
      '-crf', '18',
      '-pix_fmt', 'yuv420p',
      '-c:a', 'aac',
      '-b:a', '192k',
      '-shortest',
      outMp4,
    ],
    { stdio: ['pipe', 'inherit', 'inherit'] }
  );

  const canvas = page.locator('canvas');
  for (let f = 0; f < totalFrames; f++) {
    const t = f / fps;
    await page.evaluate((ts) => window.renderAt(ts), t);
    const buf = await canvas.screenshot({ type: 'png' });
    if (!ff.stdin.write(buf)) {
      await new Promise((r) => ff.stdin.once('drain', r));
    }
  }
  ff.stdin.end();

  await new Promise((resolve, reject) => {
    ff.on('exit', (code) => (code === 0 ? resolve() : reject(new Error(`ffmpeg exited ${code}`))));
  });
  console.log(`wrote ${outMp4} (${totalFrames} frames, ${clipInfo.duration}s)`);
}

async function main() {
  const epDir = path.resolve(process.argv[2] || '');
  if (!epDir || !fs.existsSync(path.join(epDir, 'timeline.json'))) {
    throw new Error('Usage: node render_clip.mjs <episode_dir_with_timeline.json>');
  }
  const timeline = JSON.parse(fs.readFileSync(path.join(epDir, 'timeline.json'), 'utf-8'));
  const { server, url } = await startStaticServer(__dirname);
  const browser = await chromium.launch({
    headless: true,
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'],
  });

  try {
    const page = await browser.newPage({ viewport: { width: 480, height: 854 } });
    await page.goto(url, { waitUntil: 'networkidle' });
    await renderClip(page, epDir, timeline, 1);
    await renderClip(page, epDir, timeline, 2);
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
