/**
 * 240x240 Meme Renderer porting tests/arduino/02c_teddyy_meme/02c_teddyy_meme.ino.
 * Loads 8 decoded 240x240 PNGs via /assets/memes_manifest.json, applies exact
 * 8 motionMode transforms, cubic ease-out 320ms horizontal wipe with glowing edge,
 * and the bottom Teddyy*<NAME> HUD pill.
 */
(function (root) {
  'use strict';

  const TFT_W = 240;
  const TFT_H = 240;
  const MEME_DURATION_MS = 3500;
  const TRANSITION_MS = 320;

  const FALLBACK_MEMES = [
    { index: 0, name: 'SLEEP', motionMode: 0, png_file: 'memes/00_SLEEP.png' },
    { index: 1, name: 'JUDGE', motionMode: 1, png_file: 'memes/01_JUDGE.png' },
    { index: 2, name: 'BEP', motionMode: 2, png_file: 'memes/02_BEP.png' },
    { index: 3, name: 'CUTE', motionMode: 3, png_file: 'memes/03_CUTE.png' },
    { index: 4, name: 'HELLO', motionMode: 4, png_file: 'memes/04_HELLO.png' },
    { index: 5, name: 'ANGRY', motionMode: 5, png_file: 'memes/05_ANGRY.png' },
    { index: 6, name: 'CHILL', motionMode: 6, png_file: 'memes/06_CHILL.png' },
    { index: 7, name: 'CHAD', motionMode: 7, png_file: 'memes/07_CHAD.png' },
  ];

  const FONT_5X7 = {
    ' ': [0, 0, 0, 0, 0],
    '*': [0, 0, 24, 24, 0],
    d: [56, 68, 68, 72, 127],
    e: [56, 84, 84, 84, 24],
    y: [14, 80, 80, 80, 62],
    A: [126, 17, 17, 17, 126],
    B: [127, 73, 73, 73, 54],
    C: [62, 65, 65, 65, 34],
    D: [127, 65, 65, 34, 28],
    E: [127, 73, 73, 73, 65],
    F: [127, 9, 9, 9, 1],
    G: [62, 65, 73, 73, 122],
    H: [127, 8, 8, 8, 127],
    I: [0, 65, 127, 65, 0],
    J: [32, 64, 65, 63, 1],
    K: [127, 8, 20, 34, 65],
    L: [127, 64, 64, 64, 64],
    M: [127, 2, 12, 2, 127],
    N: [127, 4, 8, 16, 127],
    O: [62, 65, 65, 65, 62],
    P: [127, 9, 9, 9, 6],
    Q: [62, 65, 81, 33, 94],
    R: [127, 9, 25, 41, 70],
    S: [70, 73, 73, 73, 49],
    T: [1, 1, 127, 1, 1],
    U: [63, 64, 64, 64, 63],
    V: [31, 32, 64, 32, 31],
    W: [63, 64, 56, 64, 63],
    X: [99, 20, 8, 20, 99],
    Y: [7, 8, 112, 8, 7],
    Z: [97, 81, 73, 69, 67],
  };

  function computeMemeTransform(mode, ageSec, motionOn) {
    if (!motionOn) {
      return { zoom: 1.0, sx: 0.0, sy: 0.0 };
    }
    let zoom = 1.0;
    let sx = 0.0;
    let sy = 0.0;
    switch (mode) {
      case 0: // SLEEP: gentle rocking sway
        zoom = 1.05;
        sx = Math.sin(ageSec * 1.9) * 4.5;
        sy = Math.cos(ageSec * 3.8) * 2.0;
        break;
      case 1: // JUDGE: dramatic slow zoom creep-in
        zoom = 1.0 + 0.11 * Math.min(1.0, ageSec / 2.6);
        sy = Math.sin(ageSec * 2.0) * 1.0;
        break;
      case 2: { // BEP: punchy slap impact shake at start & repeat jolt every 1.6s
        zoom = 1.07;
        const pulseT = ageSec % 1.6;
        const env = Math.exp(-pulseT * 7.5);
        sx = Math.sin(pulseT * 52.0) * 7.5 * env;
        sy = Math.cos(pulseT * 41.0) * 4.0 * env;
        break;
      }
      case 3: // CUTE: playful happy bounce
        zoom = 1.06;
        sy = -Math.abs(Math.sin(ageSec * 4.6)) * 5.8;
        break;
      case 4: // HELLO: cheerful friendly wave bob
        zoom = 1.05;
        sx = Math.sin(ageSec * 3.2) * 3.5;
        sy = Math.cos(ageSec * 6.4) * 2.8;
        break;
      case 5: // ANGRY: comic rage tremor
        zoom = 1.07;
        sx = Math.sin(ageSec * 44.0) * 3.4;
        sy = Math.cos(ageSec * 57.0) * 2.6;
        break;
      case 6: // CHILL: zero-gravity cosmic float
        zoom = 1.06;
        sx = Math.sin(ageSec * 1.8) * 5.5;
        sy = Math.cos(ageSec * 1.4) * 4.5;
        break;
      case 7: // CHAD: Sigma confident zoom pulse
        zoom = 1.0 + 0.08 * (0.5 - 0.5 * Math.cos(ageSec * 1.5));
        sy = -1.5;
        break;
      default:
        break;
    }
    return { zoom: zoom, sx: sx, sy: sy };
  }

  class TeddyyMemeRenderer {
    constructor() {
      this.canvas = document.createElement('canvas');
      this.canvas.width = TFT_W;
      this.canvas.height = TFT_H;
      this.ctx = this.canvas.getContext('2d', { alpha: false });

      this.memes = FALLBACK_MEMES.slice();
      this.images = new Array(this.memes.length).fill(null);
      this.pixelBuffers = new Array(this.memes.length).fill(null);
      this._fbImgData = this.ctx.createImageData(TFT_W, TFT_H);
      this._fbData = this._fbImgData.data;
      this.loadedCount = 0;

      this.autoCycle = false;
      this.motionOn = true;
      this.hudEnabled = true;

      this.currentMeme = 4; // HELLO default
      this.prevMeme = 4;
      this.memeStartMs = performance.now();
      this.transStartMs = 0;
      this.inTransition = false;
      this.onMemeChange = null;
    }

    async loadManifest(manifestUrl) {
      const url = manifestUrl || '/assets/memes_manifest.json';
      try {
        const resp = await fetch(url, { cache: 'no-cache' });
        if (resp.ok) {
          const data = await resp.json();
          if (data && Array.isArray(data.memes) && data.memes.length > 0) {
            this.memes = data.memes.slice();
          }
        }
      } catch (_err) {
        // Keep FALLBACK_MEMES
      }

      this.images = new Array(this.memes.length).fill(null);
      this.pixelBuffers = new Array(this.memes.length).fill(null);
      const promises = this.memes.map((m, idx) => {
        return new Promise((resolve) => {
          const img = new Image();
          img.onload = () => {
            this.images[idx] = img;
            try {
              const off = document.createElement('canvas');
              off.width = TFT_W;
              off.height = TFT_H;
              const octx = off.getContext('2d', { alpha: false });
              if (octx) {
                octx.imageSmoothingEnabled = false;
                octx.drawImage(img, 0, 0, TFT_W, TFT_H);
                this.pixelBuffers[idx] = octx.getImageData(0, 0, TFT_W, TFT_H).data;
              }
            } catch (_err) {
              this.pixelBuffers[idx] = null;
            }
            this.loadedCount += 1;
            resolve(true);
          };
          img.onerror = () => resolve(false);
          const rel = String(m.png_file || '').replace(/^\/+/, '');
          img.src = '/assets/' + rel;
        });
      });
      await Promise.all(promises);
      return this.memes;
    }

    getMemes() {
      return this.memes;
    }

    getCurrentMeme() {
      return this.memes[this.currentMeme] || this.memes[0];
    }

    setAutoCycle(flag) {
      this.autoCycle = Boolean(flag);
      this.memeStartMs = performance.now();
    }

    setMotion(flag) {
      this.motionOn = Boolean(flag);
    }

    setHud(flag) {
      this.hudEnabled = Boolean(flag);
    }

    selectMeme(indexOrName, nowMs) {
      const count = this.memes.length || 1;
      let target = this.currentMeme;
      if (typeof indexOrName === 'number' && Number.isFinite(indexOrName)) {
        target = ((Math.floor(indexOrName) % count) + count) % count;
      } else {
        const key = String(indexOrName || '').trim().toUpperCase();
        const found = this.memes.findIndex((m) => String(m.name).toUpperCase() === key);
        if (found !== -1) {
          target = found;
        }
      }
      const now = nowMs !== undefined ? nowMs : performance.now();
      if (target !== this.currentMeme) {
        this.prevMeme = this.currentMeme;
        this.currentMeme = target;
        this.transStartMs = now;
        this.inTransition = true;
        if (typeof this.onMemeChange === 'function') {
          this.onMemeChange(this.memes[this.currentMeme], this.currentMeme);
        }
      }
      this.memeStartMs = now;
      return this.memes[this.currentMeme];
    }

    _drawTransformedRegion(memeIdx, dstXStart, dstXEnd, srcPanOffsetX, tf) {
      if (dstXStart >= dstXEnd) return true;
      const src = this.pixelBuffers[memeIdx];
      const dst = this._fbData;

      if (!src) {
        const ctx = this.ctx;
        const meta = this.memes[memeIdx] || { name: 'MEME' };
        ctx.save();
        ctx.beginPath();
        ctx.rect(dstXStart, 0, dstXEnd - dstXStart, TFT_H);
        ctx.clip();
        ctx.fillStyle = '#0d131d';
        ctx.fillRect(dstXStart, 0, dstXEnd - dstXStart, TFT_H);
        ctx.fillStyle = '#50e1ff';
        ctx.font = 'bold 14px monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('Loading ' + meta.name + '...', 120, 120);
        ctx.restore();
        return false;
      }

      if (
        Math.abs(tf.zoom - 1.0) < 0.002 &&
        Math.abs(tf.sx) < 0.4 &&
        Math.abs(tf.sy) < 0.4 &&
        srcPanOffsetX === 0 &&
        dstXStart === 0 &&
        dstXEnd === TFT_W
      ) {
        dst.set(src);
        return true;
      }

      // Exact fixed-point clamped nearest-neighbor port of 02c_teddyy_meme.ino::renderTransformedRegion
      const invZ = 1.0 / tf.zoom;
      const stepFp = Math.trunc(65536.0 * invZ);
      const uOrigin = 120.0 - 120.0 * invZ - tf.sx + srcPanOffsetX * invZ;
      const vOrigin = 120.0 - 120.0 * invZ - tf.sy;
      const u0Fp = Math.trunc(uOrigin * 65536.0) + dstXStart * stepFp;
      let vFp = Math.trunc(vOrigin * 65536.0);

      for (let y = 0; y < TFT_H; y += 1) {
        let sy = vFp >> 16;
        if (sy < 0) sy = 0;
        else if (sy >= TFT_H) sy = TFT_H - 1;
        const srcRowOff = sy * TFT_W;
        const dstRowOff = y * TFT_W;

        let uFp = u0Fp;
        for (let x = dstXStart; x < dstXEnd; x += 1) {
          let sx = uFp >> 16;
          if (sx < 0) sx = 0;
          else if (sx >= TFT_W) sx = TFT_W - 1;
          const sOff = (srcRowOff + sx) << 2;
          const dOff = (dstRowOff + x) << 2;
          dst[dOff] = src[sOff];
          dst[dOff + 1] = src[sOff + 1];
          dst[dOff + 2] = src[sOff + 2];
          dst[dOff + 3] = 255;
          uFp += stepFp;
        }
        vFp += stepFp;
      }
      return true;
    }

    _drawText5x7(x, y, txt, fillStyle) {
      const ctx = this.ctx;
      ctx.fillStyle = fillStyle;
      let cx = x;
      for (let i = 0; i < txt.length; i += 1) {
        const ch = txt[i];
        const glyph = FONT_5X7[ch] || FONT_5X7[ch.toUpperCase()] || FONT_5X7[' '];
        for (let colIdx = 0; colIdx < 5; colIdx += 1) {
          const bits = glyph[colIdx];
          for (let rowIdx = 0; rowIdx < 7; rowIdx += 1) {
            if (bits & (1 << rowIdx)) {
              ctx.fillRect(cx + colIdx, y + rowIdx, 1, 1);
            }
          }
        }
        cx += 6;
      }
    }

    _drawTeddyBadge(ageMs) {
      if (!this.hudEnabled) return;
      const meta = this.memes[this.currentMeme] || { name: 'HELLO' };
      const label = 'Teddyy*' + meta.name;
      const textW = label.length * 6 - 1;
      const pillW = textW + 24;
      const pillH = 17;
      const px0 = Math.floor((TFT_W - pillW) / 2);
      const py0 = TFT_H - pillH - 6;

      const ctx = this.ctx;
      ctx.save();
      ctx.fillStyle = 'rgba(12, 16, 24, 0.78)';
      ctx.strokeStyle = 'rgba(50, 225, 255, 0.65)';
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.roundRect(px0, py0, pillW, pillH, 8);
      ctx.fill();
      ctx.stroke();

      // Status dot
      ctx.fillStyle = 'rgba(50, 225, 255, 0.94)';
      ctx.beginPath();
      ctx.arc(px0 + 9, py0 + pillH / 2, 2.3, 0, Math.PI * 2);
      ctx.fill();

      this._drawText5x7(px0 + 16, py0 + 5, label, 'rgba(245, 252, 255, 0.96)');

      if (this.autoCycle) {
        const barW = pillW - 20;
        const fillW = Math.min(barW, Math.floor((barW * ageMs) / MEME_DURATION_MS));
        ctx.fillStyle = 'rgba(50, 225, 255, 0.86)';
        ctx.fillRect(px0 + 10, py0 + pillH - 2, Math.max(1, fillW), 1);
      }
      ctx.restore();
    }

    _blendFbPixel565(x, y, fr, fg, fb, alpha255) {
      if (x < 0 || x >= TFT_W || y < 0 || y >= TFT_H || alpha255 <= 0) return;
      const off = (y * TFT_W + x) << 2;
      const dst = this._fbData;
      const fgR5 = fr >> 3;
      const fgG6 = fg >> 2;
      const fgB5 = fb >> 3;
      const a = alpha255 + 1;
      const inv = 256 - alpha255;
      const r5 = (((dst[off] >> 3) * inv + fgR5 * a) >> 8) & 0x1F;
      const g6 = (((dst[off + 1] >> 2) * inv + fgG6 * a) >> 8) & 0x3F;
      const b5 = (((dst[off + 2] >> 3) * inv + fgB5 * a) >> 8) & 0x1F;
      dst[off] = r5 << 3;
      dst[off + 1] = g6 << 2;
      dst[off + 2] = b5 << 3;
      dst[off + 3] = 255;
    }

    render(nowMs) {
      const now = nowMs !== undefined ? nowMs : performance.now();
      if (this.autoCycle && now - this.memeStartMs >= MEME_DURATION_MS) {
        this.selectMeme((this.currentMeme + 1) % this.memes.length, now);
      }

      const ageMs = Math.max(0, now - this.memeStartMs);
      const ageSec = ageMs * 0.001;
      const curMeta = this.memes[this.currentMeme] || { motionMode: 0 };
      const tfCur = computeMemeTransform(curMeta.motionMode, ageSec, this.motionOn);

      if (this.inTransition) {
        const dt = now - this.transStartMs;
        if (dt >= TRANSITION_MS) {
          this.inTransition = false;
          if (this._drawTransformedRegion(this.currentMeme, 0, TFT_W, 0, tfCur)) {
            this.ctx.putImageData(this._fbImgData, 0, 0);
          }
        } else {
          const u = dt / TRANSITION_MS;
          const inv = 1.0 - u;
          const eased = 1.0 - inv * inv * inv; // cubic ease-out
          const splitX = Math.round(TFT_W * (1.0 - eased));
          const okPrev = this._drawTransformedRegion(this.prevMeme, 0, splitX, TFT_W - splitX, { zoom: 1, sx: 0, sy: 0 });
          const okCur = this._drawTransformedRegion(this.currentMeme, splitX, TFT_W, -splitX, tfCur);
          if (okPrev && okCur) {
            // Exact RGB565 wipe columns matching 02c_teddyy_meme.ino::renderFrame (alpha 190 & 220)
            for (let y = 0; y < TFT_H; y += 1) {
              this._blendFbPixel565(splitX - 1, y, 90, 240, 255, 190);
              this._blendFbPixel565(splitX, y, 255, 255, 255, 220);
            }
            this.ctx.putImageData(this._fbImgData, 0, 0);
          }
        }
      } else {
        if (this._drawTransformedRegion(this.currentMeme, 0, TFT_W, 0, tfCur)) {
          this.ctx.putImageData(this._fbImgData, 0, 0);
        }
      }

      this._drawTeddyBadge(ageMs);
      return this.canvas;
    }
  }

  root.TeddyyMemeRenderer = TeddyyMemeRenderer;
  root.computeMemeTransform = computeMemeTransform;
})(typeof window !== 'undefined' ? window : globalThis);
