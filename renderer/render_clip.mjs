#!/usr/bin/env node
/**
 * Render clip1.mp4 and clip2.mp4 for an episode, or --gallery <out.png> for CC0 prop showcase.
 * Usage:
 *   node render_clip.mjs <episode_dir>
 *   node render_clip.mjs --gallery <out_png>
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
  '.glb': 'model/gltf-binary',
  '.gltf': 'model/gltf+json',
};

function startStaticServer(rootDir, epDir, pageName = 'scene.html') {
  const server = http.createServer((req, res) => {
    const cleanUrl = (req.url || '/').split('?')[0];
    let filePath;
    if (cleanUrl.startsWith('/episode/') && epDir) {
      const relEp = cleanUrl.slice('/episode/'.length);
      filePath = path.resolve(epDir, relEp);
      if (!filePath.startsWith(epDir)) {
        res.writeHead(403); res.end('Forbidden'); return;
      }
    } else {
      const rel = cleanUrl === '/' ? pageName : cleanUrl.replace(/^\/+/, '');
      filePath = path.resolve(rootDir, rel);
      if (!filePath.startsWith(rootDir)) {
        res.writeHead(403); res.end('Forbidden'); return;
      }
    }

    if (!fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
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
      resolve({ server, url: `http://127.0.0.1:${addr.port}/${pageName}` });
    });
  });
}

async function renderClip(page, epDir, timeline, clipNum, hasCustomProp) {
  const clipInfo = timeline[`clip${clipNum}`];
  const audioPath = path.join(epDir, clipInfo.audio);
  const outMp4 = path.join(epDir, `clip${clipNum}.mp4`);
  const fps = 30;
  const totalFrames = Math.max(1, Math.ceil(clipInfo.duration * fps));

  await page.evaluate(
    async (cfg) => {
      await window.initScene(cfg);
    },
    {
      slug: timeline.slug,
      location: timeline.location,
      props: timeline.props,
      hasCustomProp,
      clipNum,
      shots: clipInfo.shots,
    }
  );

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
      '-c:v', 'libx264',
      '-crf', '16',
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
  const isGallery = process.argv[2] === '--gallery';
  const epDir = isGallery ? null : path.resolve(process.argv[2] || '');
  const outGallery = isGallery ? path.resolve(process.argv[3] || 'cc0_props_gallery.png') : null;

  if (!isGallery && (!epDir || !fs.existsSync(path.join(epDir, 'timeline.json')))) {
    throw new Error('Usage: node render_clip.mjs <episode_dir> | --gallery <out.png>');
  }

  const pageName = isGallery ? 'props_gallery.html' : 'scene.html';
  const { server, url } = await startStaticServer(__dirname, epDir, pageName);
  const browser = await chromium.launch({
    headless: true,
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'],
  });

  try {
    const viewport = isGallery ? { width: 1500, height: 1200 } : { width: 720, height: 1280 };
    const page = await browser.newPage({ viewport });
    page.on('pageerror', (err) => console.error('[pageerror]', err));
    await page.goto(url, { waitUntil: 'networkidle' });

    if (isGallery) {
      await page.waitForFunction(() => window.GALLERY_DONE === true, { timeout: 60000 });
      fs.mkdirSync(path.dirname(outGallery), { recursive: true });
      await page.screenshot({ path: outGallery, type: 'png' });
      console.log(`wrote ${outGallery}`);
    } else {
      const timeline = JSON.parse(fs.readFileSync(path.join(epDir, 'timeline.json'), 'utf-8'));
      const hasCustomProp = fs.existsSync(path.join(epDir, 'prop.glb'));
      await renderClip(page, epDir, timeline, 1, hasCustomProp);
      await renderClip(page, epDir, timeline, 2, hasCustomProp);
    }
  } finally {
    await browser.close();
    server.close();
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
