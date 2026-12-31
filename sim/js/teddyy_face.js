/**
 * 240x240 Offscreen Display Renderer for KhanhChos Xiaozhi Simulator.
 * Modes:
 *  - "teddyy_v3": Faithful SDF port of 02b_st7789_faces.ino (TEDDYY V3 ULTRA EDITION)
 *                 driven by /assets/teddyy_v3_presets.json + live audioRms mouth sync.
 *  - "studio_classic": Clean KhanhChos_Studio vector face (dark glass + mint/teal pills).
 *  - "test_02": Exact 02_st7789_test.ino geometry & color-bar diagnostic pattern.
 */
(function (root) {
  'use strict';

  const TFT_W = 240;
  const TFT_H = 240;
  const EXPR_DURATION_MS = 4000;
  const SPARKLE_COUNT = 16;

  // Fallback copy of 02b presets + CURIOUS/SAD + 5x7 font before async fetch resolves
  const DEFAULT_PRESETS = {
    IDLE:   { eyeW:46, eyeH:56, eyeR:16, leftScaleY:1.00, rightScaleY:1.00, gazeX:0, gazeY:0,  topLidL:0.00, topLidR:0.00, topTiltL:0.00,  topTiltR:0.00,  botArchL:0,  botArchR:0,  browLiftL:0,  browLiftR:0,  browTiltL:0.00,  browTiltR:0.00,  earLift:0.0,  smileArch:9,  blushAlpha:0.15, noseAlpha:0.85, pupilAlpha:1.0, themeR:20,  themeG:235, themeB:255 },
    HAPPY:  { eyeW:52, eyeH:50, eyeR:18, leftScaleY:1.00, rightScaleY:1.00, gazeX:0, gazeY:-2, topLidL:0.00, topLidR:0.00, topTiltL:0.00,  topTiltR:0.00,  botArchL:25, botArchR:25, browLiftL:-4, browLiftR:-4, browTiltL:-0.10, browTiltR:0.10,  earLift:-3.5, smileArch:13, blushAlpha:0.80, noseAlpha:1.00, pupilAlpha:0.0, themeR:50,  themeG:255, themeB:180 },
    LISTEN: { eyeW:48, eyeH:62, eyeR:17, leftScaleY:1.00, rightScaleY:1.00, gazeX:0, gazeY:-3, topLidL:0.00, topLidR:0.00, topTiltL:0.00,  topTiltR:0.00,  botArchL:0,  botArchR:0,  browLiftL:-3, browLiftR:-3, browTiltL:0.00,  browTiltR:0.00,  earLift:-3.0, smileArch:0,  blushAlpha:0.10, noseAlpha:0.50, pupilAlpha:1.0, themeR:60,  themeG:195, themeB:255 },
    THINK:  { eyeW:46, eyeH:56, eyeR:16, leftScaleY:0.68, rightScaleY:1.04, gazeX:8, gazeY:-8, topLidL:0.12, topLidR:0.00, topTiltL:0.22,  topTiltR:-0.10, botArchL:2,  botArchR:0,  browLiftL:3,  browLiftR:-5, browTiltL:0.25,  browTiltR:-0.18, earLift:0.5,  smileArch:2,  blushAlpha:0.00, noseAlpha:0.60, pupilAlpha:1.0, themeR:175, themeG:125, themeB:255 },
    SPEAK:  { eyeW:46, eyeH:54, eyeR:16, leftScaleY:1.00, rightScaleY:1.00, gazeX:0, gazeY:-1, topLidL:0.00, topLidR:0.00, topTiltL:0.00,  topTiltR:0.00,  botArchL:4,  botArchR:4,  browLiftL:-2, browLiftR:-2, browTiltL:0.00,  browTiltR:0.00,  earLift:-2.0, smileArch:0,  blushAlpha:0.20, noseAlpha:0.65, pupilAlpha:1.0, themeR:25,  themeG:250, themeB:245 },
    WINK:   { eyeW:50, eyeH:54, eyeR:17, leftScaleY:0.85, rightScaleY:1.02, gazeX:2, gazeY:0,  topLidL:0.24, topLidR:0.00, topTiltL:0.00,  topTiltR:0.00,  botArchL:27, botArchR:5,  browLiftL:3,  browLiftR:-4, browTiltL:-0.12, browTiltR:0.08,  earLift:-2.5, smileArch:12, blushAlpha:0.65, noseAlpha:1.00, pupilAlpha:0.9, themeR:255, themeG:195, themeB:50 },
    WOW:    { eyeW:54, eyeH:56, eyeR:27, leftScaleY:1.00, rightScaleY:1.00, gazeX:0, gazeY:-2, topLidL:0.00, topLidR:0.00, topTiltL:0.00,  topTiltR:0.00,  botArchL:0,  botArchR:0,  browLiftL:-7, browLiftR:-7, browTiltL:-0.12, browTiltR:0.12,  earLift:-4.0, smileArch:14, blushAlpha:0.45, noseAlpha:0.80, pupilAlpha:0.0, themeR:255, themeG:220, themeB:70 },
    LOVE:   { eyeW:48, eyeH:52, eyeR:16, leftScaleY:1.00, rightScaleY:1.00, gazeX:0, gazeY:0,  topLidL:0.00, topLidR:0.00, topTiltL:0.00,  topTiltR:0.00,  botArchL:0,  botArchR:0,  browLiftL:-3, browLiftR:-3, browTiltL:-0.12, browTiltR:0.12,  earLift:-3.5, smileArch:12, blushAlpha:0.85, noseAlpha:1.00, pupilAlpha:0.0, themeR:255, themeG:75,  themeB:150 },
    SLEEP:  { eyeW:48, eyeH:48, eyeR:14, leftScaleY:0.86, rightScaleY:0.86, gazeX:0, gazeY:5,  topLidL:0.56, topLidR:0.56, topTiltL:-0.08, topTiltR:0.08,  botArchL:0,  botArchR:0,  browLiftL:5,  browLiftR:5,  browTiltL:-0.10, browTiltR:0.10,  earLift:4.0,  smileArch:0,  blushAlpha:0.00, noseAlpha:0.45, pupilAlpha:0.0, themeR:95,  themeG:160, themeB:255 },
    CURIOUS:{ eyeW:46, eyeH:58, eyeR:16, leftScaleY:0.72, rightScaleY:1.06, gazeX:9, gazeY:-6, topLidL:0.08, topLidR:0.00, topTiltL:0.20,  topTiltR:-0.10, botArchL:2,  botArchR:0,  browLiftL:3,  browLiftR:-6, browTiltL:0.22,  browTiltR:-0.18, earLift:-1.0, smileArch:3,  blushAlpha:0.10, noseAlpha:0.70, pupilAlpha:1.0, themeR:175, themeG:125, themeB:255 },
    SAD:    { eyeW:46, eyeH:50, eyeR:15, leftScaleY:0.88, rightScaleY:0.88, gazeX:0, gazeY:6,  topLidL:0.34, topLidR:0.34, topTiltL:-0.26, topTiltR:0.26,  botArchL:3,  botArchR:3,  browLiftL:4,  browLiftR:4,  browTiltL:-0.28, browTiltR:0.28,  earLift:5.5,  smileArch:-5, blushAlpha:0.05, noseAlpha:0.65, pupilAlpha:0.9, themeR:80,  themeG:130, themeB:235 },
  };

  const DEFAULT_FONT_5X7 = {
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

  const EMOTION_TO_02B = {
    idle: 'IDLE',
    neutral: 'IDLE',
    joy: 'HAPPY',
    happy: 'HAPPY',
    curious: 'CURIOUS',
    thinking: 'THINK',
    think: 'THINK',
    listen: 'LISTEN',
    listening: 'LISTEN',
    speak: 'SPEAK',
    speaking: 'SPEAK',
    sad: 'SAD',
    sleep: 'SLEEP',
    sleepy: 'SLEEP',
    wink: 'WINK',
    wow: 'WOW',
    surprised: 'WOW',
    love: 'LOVE',
    angry: 'THINK',
  };

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  class TeddyyFaceRenderer {
    constructor() {
      this.canvas = document.createElement('canvas');
      this.canvas.width = TFT_W;
      this.canvas.height = TFT_H;
      this.ctx = this.canvas.getContext('2d', { alpha: false });
      this.imgData = this.ctx.createImageData(TFT_W, TFT_H);
      this.buf = this.imgData.data;

      this.presets = JSON.parse(JSON.stringify(DEFAULT_PRESETS));
      this.font5x7 = Object.assign({}, DEFAULT_FONT_5X7);
      this.presetsLoaded = false;

      this.displayMode = 'teddyy_v3'; // teddyy_v3 | studio_classic | test_02
      this.currentExpr = 'IDLE';
      this.systemState = 'idle';
      this.uiSubstate = null;

      this.earsEnabled = true;
      this.hudEnabled = true;
      this.scanlinesOn = true;
      this.autoCycle = false;

      this.audioRms = 0;
      this.micRms = 0;
      this.pointerGazeX = 0; // -1..1
      this.pointerGazeY = 0; // -1..1
      this.smoothPointerX = 0;
      this.smoothPointerY = 0;

      this.exprStartMs = 0;
      this.lastBlinkMs = 0;
      this.lastTickMs = 0;

      this.curFace = Object.assign({}, this.presets.IDLE);

      // Lookup tables for radial nebula background (exact port of 02b)
      this.dx2 = new Uint32Array(TFT_W);
      this.dy2 = new Uint32Array(TFT_H);
      this.bgLutR = new Uint8Array(256);
      this.bgLutG = new Uint8Array(256);
      this.bgLutB = new Uint8Array(256);
      for (let x = 0; x < TFT_W; x += 1) {
        const d = x - 120;
        this.dx2[x] = d * d;
      }
      for (let y = 0; y < TFT_H; y += 1) {
        const d = y - 116;
        this.dy2[y] = d * d;
      }

      this.sparkles = [];
      for (let i = 0; i < SPARKLE_COUNT; i += 1) {
        this.sparkles.push({
          x: ((i * 43 + 18) % (TFT_W - 24)) + 12,
          y: (i * 59 + 14) % TFT_H,
          vy: 11.0 + (i % 5) * 4.5,
          phase: i * 0.78,
          size: i % 3 === 0 ? 2 : 1,
        });
      }

      this._testPatternRendered = false;
      this._testCanvas = document.createElement('canvas');
      this._testCanvas.width = TFT_W;
      this._testCanvas.height = TFT_H;
      this._drawTestPattern02(this._testCanvas.getContext('2d'));
    }

    async loadPresets(url) {
      const targetUrl = url || '/assets/teddyy_v3_presets.json';
      try {
        const resp = await fetch(targetUrl, { cache: 'no-cache' });
        if (!resp.ok) return false;
        const data = await resp.json();
        if (data && data.presets) {
          for (const key of Object.keys(data.presets)) {
            const p = data.presets[key];
            if (p && p.params) {
              this.presets[key] = Object.assign({}, p.params);
            }
          }
        }
        if (data && data.font_5x7 && data.font_5x7.glyphs) {
          this.font5x7 = Object.assign({}, DEFAULT_FONT_5X7, data.font_5x7.glyphs);
        }
        this.presetsLoaded = true;
        return true;
      } catch (_err) {
        return false;
      }
    }

    setDisplayMode(mode) {
      if (mode === 'teddyy_v3' || mode === 'studio_classic' || mode === 'test_02') {
        this.displayMode = mode;
      }
    }

    setExpression(nameOrEmotion, nowMs) {
      const raw = String(nameOrEmotion || 'IDLE').trim();
      const upper = raw.toUpperCase();
      let expr = upper;
      if (!this.presets[expr]) {
        expr = EMOTION_TO_02B[raw.toLowerCase()] || 'IDLE';
      }
      if (!this.presets[expr]) {
        expr = 'IDLE';
      }
      if (this.currentExpr !== expr) {
        this.currentExpr = expr;
        this.exprStartMs = nowMs !== undefined ? nowMs : performance.now();
      }
      return expr;
    }

    setSystemState(state, uiSubstate) {
      this.systemState = state || 'idle';
      this.uiSubstate = uiSubstate || null;
    }

    setAudioRms(rms) {
      this.audioRms = clamp(Number(rms) || 0, 0, 1);
    }

    setMicRms(rms) {
      this.micRms = clamp(Number(rms) || 0, 0, 1);
    }

    setPointerGaze(nx, ny) {
      this.pointerGazeX = clamp(Number(nx) || 0, -1, 1);
      this.pointerGazeY = clamp(Number(ny) || 0, -1, 1);
    }

    setOptions(opts) {
      if (!opts) return;
      if (typeof opts.earsEnabled === 'boolean') this.earsEnabled = opts.earsEnabled;
      if (typeof opts.hudEnabled === 'boolean') this.hudEnabled = opts.hudEnabled;
      if (typeof opts.scanlinesOn === 'boolean') this.scanlinesOn = opts.scanlinesOn;
      if (typeof opts.autoCycle === 'boolean') this.autoCycle = opts.autoCycle;
    }

    _blendPixel(x, y, fr, fg, fb, alpha255) {
      if (x < 0 || x >= TFT_W || y < 0 || y >= TFT_H || alpha255 <= 0) return;
      const idx = (y * TFT_W + x) * 4;
      const buf = this.buf;
      const fgR5 = fr >> 3;
      const fgG6 = fg >> 2;
      const fgB5 = fb >> 3;
      if (alpha255 >= 255) {
        buf[idx] = fgR5 << 3;
        buf[idx + 1] = fgG6 << 2;
        buf[idx + 2] = fgB5 << 3;
        buf[idx + 3] = 255;
        return;
      }
      const a = alpha255 + 1;
      const inv = 256 - alpha255;
      const r5 = (((buf[idx] >> 3) * inv + fgR5 * a) >> 8) & 0x1F;
      const g6 = (((buf[idx + 1] >> 2) * inv + fgG6 * a) >> 8) & 0x3F;
      const b5 = (((buf[idx + 2] >> 3) * inv + fgB5 * a) >> 8) & 0x1F;
      buf[idx] = r5 << 3;
      buf[idx + 1] = g6 << 2;
      buf[idx + 2] = b5 << 3;
      buf[idx + 3] = 255;
    }

    _renderNebulaBackground(tSec, dtSec, tr, tg, tb) {
      const auraPulse = 1.0 + 0.16 * Math.sin(tSec * 1.9);
      for (let i = 0; i < 256; i += 1) {
        const u = 1.0 - i / 255.0;
        const k = 0.012 + 0.115 * u * u * auraPulse;
        this.bgLutR[i] = clamp(Math.round(tr * k), 0, 255) & 0xF8;
        this.bgLutG[i] = clamp(Math.round(tg * k), 0, 255) & 0xFC;
        this.bgLutB[i] = clamp(Math.round(tb * k), 0, 255) & 0xF8;
      }

      const buf = this.buf;
      const dx2 = this.dx2;
      const dy2 = this.dy2;
      const lutR = this.bgLutR;
      const lutG = this.bgLutG;
      const lutB = this.bgLutB;

      let ptr = 0;
      for (let y = 0; y < TFT_H; y += 1) {
        const dy = dy2[y];
        for (let x = 0; x < TFT_W; x += 1) {
          let idx = (dy + dx2[x]) >> 7;
          if (idx > 255) idx = 255;
          buf[ptr] = lutR[idx];
          buf[ptr + 1] = lutG[idx];
          buf[ptr + 2] = lutB[idx];
          buf[ptr + 3] = 255;
          ptr += 4;
        }
      }

      const rU = clamp(Math.round(tr), 0, 255);
      const gU = clamp(Math.round(tg), 0, 255);
      const bU = clamp(Math.round(tb), 0, 255);

      for (let i = 0; i < SPARKLE_COUNT; i += 1) {
        const sp = this.sparkles[i];
        sp.y -= sp.vy * dtSec;
        if (sp.y < -8.0) sp.y = TFT_H + 8.0;
        const tw = 0.25 + 0.75 * (0.5 + 0.5 * Math.sin(tSec * 3.1 + sp.phase));
        const a = Math.round(tw * 85.0);
        const px = Math.round(sp.x + Math.sin(tSec * 1.2 + sp.phase) * 5.0);
        const py = Math.round(sp.y);

        if (this.currentExpr === 'LOVE' && i % 3 === 0) {
          this._blendPixel(px - 1, py - 1, rU, gU, bU, a);
          this._blendPixel(px + 1, py - 1, rU, gU, bU, a);
          this._blendPixel(px - 1, py, rU, gU, bU, a);
          this._blendPixel(px, py, 245, 252, 255, a);
          this._blendPixel(px + 1, py, rU, gU, bU, a);
          this._blendPixel(px, py + 1, rU, gU, bU, a);
        } else if ((this.currentExpr === 'HAPPY' || this.currentExpr === 'WOW') && i % 2 === 0) {
          this._blendPixel(px, py, 245, 252, 255, Math.round(tw * 125.0));
          this._blendPixel(px - 1, py, rU, gU, bU, a);
          this._blendPixel(px + 1, py, rU, gU, bU, a);
          this._blendPixel(px, py - 1, rU, gU, bU, a);
          this._blendPixel(px, py + 1, rU, gU, bU, a);
          if (sp.size > 1) {
            const a2 = a >> 1;
            this._blendPixel(px - 2, py, rU, gU, bU, a2);
            this._blendPixel(px + 2, py, rU, gU, bU, a2);
            this._blendPixel(px, py - 2, rU, gU, bU, a2);
            this._blendPixel(px, py + 2, rU, gU, bU, a2);
          }
        } else {
          const rad = sp.size;
          for (let dy = -rad; dy <= rad; dy += 1) {
            for (let dx = -rad; dx <= rad; dx += 1) {
              if (dx * dx + dy * dy <= rad * rad) {
                this._blendPixel(px + dx, py + dy, rU, gU, bU, a);
              }
            }
          }
        }
      }

      // Visor corner framing brackets
      const brA = 125;
      for (let i = 0; i < 10; i += 1) {
        this._blendPixel(7 + i, 7, rU, gU, bU, brA);
        this._blendPixel(7, 7 + i, rU, gU, bU, brA);
        this._blendPixel(TFT_W - 8 - i, 7, rU, gU, bU, brA);
        this._blendPixel(TFT_W - 8, 7 + i, rU, gU, bU, brA);
        this._blendPixel(7 + i, TFT_H - 8, rU, gU, bU, brA);
        this._blendPixel(7, TFT_H - 8 - i, rU, gU, bU, brA);
        this._blendPixel(TFT_W - 8 - i, TFT_H - 8, rU, gU, bU, brA);
        this._blendPixel(TFT_W - 8, TFT_H - 8 - i, rU, gU, bU, brA);
      }
    }

    _drawSingleTeddyEar(cx, cy, rOuter, innerBiasX, tr, tg, tb) {
      const bloomR = 6.0;
      const x0 = Math.max(0, Math.floor(cx - rOuter - bloomR));
      const x1 = Math.min(TFT_W - 1, Math.ceil(cx + rOuter + bloomR));
      const y0 = Math.max(0, Math.floor(cy - rOuter - bloomR));
      const y1 = Math.min(TFT_H - 1, Math.ceil(cy + rOuter + bloomR));

      const or = clamp(Math.round(tr), 0, 255);
      const og = clamp(Math.round(tg), 0, 255);
      const ob = clamp(Math.round(tb), 0, 255);
      const ir = clamp(Math.round(lerp(tr, 255, 0.42)), 0, 255);
      const ig = clamp(Math.round(lerp(tg, 255, 0.35)), 0, 255);
      const ib = clamp(Math.round(lerp(tb, 255, 0.42)), 0, 255);

      const rInner = rOuter * 0.5;
      const icx = cx + innerBiasX;
      const icy = cy + 2.0;

      for (let py = y0; py <= y1; py += 1) {
        const dy = py - cy;
        const idy = py - icy;
        for (let px = x0; px <= x1; px += 1) {
          const dx = px - cx;
          const dist = Math.sqrt(dx * dx + dy * dy) - rOuter;
          if (dist >= bloomR) continue;
          if (dist > 0.5) {
            const g = 1.0 - (dist - 0.5) / (bloomR - 0.5);
            this._blendPixel(px, py, or, og, ob, Math.round(g * g * 55));
          } else {
            const aa = dist <= -0.5 ? 1.0 : 0.5 - dist;
            const ringDist = Math.abs(dist + 1.4);
            if (ringDist < 1.8) {
              const ra = (1.0 - ringDist / 1.8) * aa;
              this._blendPixel(px, py, or, og, ob, Math.round(ra * 185));
            } else {
              this._blendPixel(px, py, or, og, ob, Math.round(aa * 32));
            }
            const idx = px - icx;
            const iDist = Math.sqrt(idx * idx + idy * idy) - rInner;
            if (iDist < 0.5) {
              const ia = iDist <= -0.5 ? 1.0 : 0.5 - iDist;
              this._blendPixel(px, py, ir, ig, ib, Math.round(ia * 75));
            }
          }
        }
      }
    }

    _drawTeddyEars(earLift, tr, tg, tb) {
      if (!this.earsEnabled) return;
      this._drawSingleTeddyEar(34.0, 33.0 + earLift, 19.0, 2.5, tr, tg, tb);
      this._drawSingleTeddyEar(206.0, 33.0 + earLift, 19.0, -2.5, tr, tg, tb);
    }

    _drawSoftBlush(cx, cy, rx, ry, maxAlpha) {
      if (maxAlpha < 4) return;
      const x0 = Math.max(0, Math.floor(cx - rx));
      const x1 = Math.min(TFT_W - 1, Math.ceil(cx + rx));
      const y0 = Math.max(0, Math.floor(cy - ry));
      const y1 = Math.min(TFT_H - 1, Math.ceil(cy + ry));
      const invRx = 1.0 / rx;
      const invRy = 1.0 / ry;
      for (let py = y0; py <= y1; py += 1) {
        const ny = (py - cy) * invRy;
        const ny2 = ny * ny;
        for (let px = x0; px <= x1; px += 1) {
          const nx = (px - cx) * invRx;
          const r2 = nx * nx + ny2;
          if (r2 < 1.0) {
            const w = 1.0 - r2;
            this._blendPixel(px, py, 255, 92, 150, Math.round(w * w * maxAlpha));
          }
        }
      }
    }

    _drawLivingGlassEye(cx, cy, ew, eh, er, gazeX, gazeY, topLid, topTilt, botArch, pupilAlpha, tr, tg, tb) {
      const hw = ew * 0.5;
      const hh = eh * 0.5;
      const r = clamp(er, 2.0, Math.min(hw, hh));
      const bloomR = 14.5;

      const ex = cx + gazeX;
      const ey = cy + gazeY;

      const x0 = Math.max(0, Math.floor(ex - hw - bloomR));
      const x1 = Math.min(TFT_W - 1, Math.ceil(ex + hw + bloomR));
      const y0 = Math.max(0, Math.floor(ey - hh - bloomR));
      const y1 = Math.min(TFT_H - 1, Math.ceil(ey + hh + bloomR));

      const pxCenter = ex + gazeX * 0.42;
      const pyCenter = ey + gazeY * 0.42 + 1.5;
      const invPRx = 1.0 / (hw * 0.48);
      const invPRy = 1.0 / Math.max(6.0, hh * 0.48);
      const showPupil = pupilAlpha > 0.08 && eh > 26.0 && botArch < 14.0;

      const gx1 = ex - hw * 0.3 + gazeX * 0.3;
      const gy1 = ey - hh * 0.33 + gazeY * 0.3;
      const gx2 = ex + hw * 0.27 + gazeX * 0.22;
      const gy2 = ey + hh * 0.28 + gazeY * 0.22;
      const gx3 = ex + hw * 0.22 + gazeX * 0.15;
      const gy3 = ey - hh * 0.26 + gazeY * 0.15;

      const rimR = clamp(Math.round(tr), 0, 255);
      const rimG = clamp(Math.round(tg), 0, 255);
      const rimB = clamp(Math.round(tb), 0, 255);
      const invHw = 1.0 / hw;
      const invHh = 1.0 / (2.0 * hh);

      for (let py = y0; py <= y1; py += 1) {
        const dyAbs = Math.abs(py - ey);
        const qy = dyAbs - (hh - r);
        const vNorm = clamp((py - (ey - hh)) * invHh, 0.0, 1.0);
        const scanMul = this.scanlinesOn && (py & 1) ? 0.91 : 1.0;
        const pdy = (py - pyCenter) * invPRy;
        const pdy2 = pdy * pdy;

        for (let px = x0; px <= x1; px += 1) {
          const dxAbs = Math.abs(px - ex);
          const qx = dxAbs - (hw - r);

          const ax = qx > 0.0 ? qx : 0.0;
          const ay = qy > 0.0 ? qy : 0.0;
          const sdBox = Math.sqrt(ax * ax + ay * ay) + Math.min(Math.max(qx, qy), 0.0) - r;

          const nx = clamp((px - ex) * invHw, -1.15, 1.15);
          const archFactor = clamp(1.0 - nx * nx * 0.85, 0.0, 1.0);

          const lidTopY = ey - hh + topLid * (2.0 * hh) + topTilt * nx * 24.0;
          const lidBotY = ey + hh - archFactor * botArch;
          const sdTop = lidTopY - py;
          const sdBot = py - lidBotY;
          const dist = Math.max(sdBox, Math.max(sdTop, sdBot));

          if (dist >= bloomR) continue;

          if (dist > 0.5) {
            const t = 1.0 - (dist - 0.5) / (bloomR - 0.5);
            this._blendPixel(px, py, rimR, rimG, rimB, Math.round(t * t * 115.0));
          } else {
            const aa = dist <= -0.5 ? 1.0 : 0.5 - dist;
            const shadeTop = 0.64 + 0.44 * vNorm;
            const caustic =
              clamp((vNorm - 0.62) * 2.6, 0.0, 1.0) *
              clamp(1.0 - -dist / 10.0, 0.0, 1.0) *
              0.42;
            const rimGlow = clamp(1.0 - -dist / 5.0, 0.0, 1.0) * 0.16;

            let cr = tr * shadeTop * scanMul;
            let cg = tg * shadeTop * scanMul;
            let cb = tb * shadeTop * scanMul;

            if (showPupil) {
              const pdx = (px - pxCenter) * invPRx;
              const pr = Math.sqrt(pdx * pdx + pdy2);
              if (pr < 1.15) {
                if (pr < 0.82) {
                  const k = 1.0 - 0.46 * pupilAlpha * clamp((0.82 - pr) * 3.5, 0.0, 1.0);
                  cr *= k;
                  cg *= k;
                  cb *= k;
                } else {
                  const ring = (1.0 - Math.abs(pr - 0.96) / 0.19) * 0.24 * pupilAlpha;
                  cr = lerp(cr, 255.0, ring);
                  cg = lerp(cg, 255.0, ring);
                  cb = lerp(cb, 255.0, ring);
                }
              }
            }

            const bounce = clamp(caustic + rimGlow, 0.0, 0.65);
            cr = lerp(cr, 255.0, bounce);
            cg = lerp(cg, 255.0, bounce);
            cb = lerp(cb, 255.0, bounce);

            if (eh > 22.0) {
              const d1 = Math.sqrt((px - gx1) * (px - gx1) + (py - gy1) * (py - gy1));
              if (d1 < 6.4) {
                const gA = clamp((6.4 - d1) * 0.42, 0.0, 0.92);
                cr = lerp(cr, 255.0, gA);
                cg = lerp(cg, 255.0, gA);
                cb = lerp(cb, 255.0, gA);
              }
              const d2 = Math.sqrt((px - gx2) * (px - gx2) + (py - gy2) * (py - gy2));
              if (d2 < 2.8) {
                const gA = clamp((2.8 - d2) * 0.5, 0.0, 0.78);
                cr = lerp(cr, 255.0, gA);
                cg = lerp(cg, 255.0, gA);
                cb = lerp(cb, 255.0, gA);
              }
              const d3 = Math.sqrt((px - gx3) * (px - gx3) + (py - gy3) * (py - gy3));
              if (d3 < 1.8) {
                const gA = clamp((1.8 - d3) * 0.55, 0.0, 0.62);
                cr = lerp(cr, 255.0, gA);
                cg = lerp(cg, 255.0, gA);
                cb = lerp(cb, 255.0, gA);
              }
            }

            this._blendPixel(
              px,
              py,
              clamp(Math.round(cr), 0, 255),
              clamp(Math.round(cg), 0, 255),
              clamp(Math.round(cb), 0, 255),
              Math.round(aa * 255.0)
            );
          }
        }
      }
    }

    _drawStarryWowEye(cx, cy, rOuter, angleRad, tr, tg, tb) {
      this._drawLivingGlassEye(
        cx,
        cy,
        rOuter * 1.95,
        rOuter * 2.0,
        rOuter,
        0,
        0,
        0,
        0,
        0,
        0,
        tr * 0.45,
        tg * 0.65,
        tb * 0.9
      );

      const cs = Math.cos(angleRad);
      const sn = Math.sin(angleRad);
      const s = rOuter * 0.85;
      const bloomR = 8.0;
      const x0 = Math.max(0, Math.floor(cx - s - bloomR));
      const x1 = Math.min(TFT_W - 1, Math.ceil(cx + s + bloomR));
      const y0 = Math.max(0, Math.floor(cy - s - bloomR));
      const y1 = Math.min(TFT_H - 1, Math.ceil(cy + s + bloomR));

      for (let py = y0; py <= y1; py += 1) {
        const dy = py - cy;
        for (let px = x0; px <= x1; px += 1) {
          const dx = px - cx;
          const u = Math.abs(dx * cs - dy * sn);
          const v = Math.abs(dx * sn + dy * cs);
          const d1 = (u * 3.1 + v) * 0.307 - s * 0.3;
          const d2 = (v * 3.1 + u) * 0.307 - s * 0.3;
          const dC = Math.sqrt(u * u + v * v) - s * 0.25;
          const dist = Math.min(dC, Math.min(d1, d2));
          if (dist >= bloomR) continue;
          if (dist > 0.5) {
            const g = 1.0 - (dist - 0.5) / (bloomR - 0.5);
            this._blendPixel(px, py, 255, 240, 120, Math.round(g * g * 125.0));
          } else {
            const aa = dist <= -0.5 ? 1.0 : 0.5 - dist;
            this._blendPixel(px, py, 255, 255, 235, Math.round(aa * 245.0));
          }
        }
      }
    }

    _drawGlowHeart(cx, cy, s, tr, tg, tb) {
      const bloomR = 14.0;
      const x0 = Math.max(0, Math.floor(cx - s * 0.78 - bloomR));
      const x1 = Math.min(TFT_W - 1, Math.ceil(cx + s * 0.78 + bloomR));
      const y0 = Math.max(0, Math.floor(cy - s * 0.74 - bloomR));
      const y1 = Math.min(TFT_H - 1, Math.ceil(cy + s * 0.68 + bloomR));
      const rimR = clamp(Math.round(tr), 0, 255);
      const rimG = clamp(Math.round(tg), 0, 255);
      const rimB = clamp(Math.round(tb), 0, 255);
      const invS = 1.0 / s;
      const gx1 = cx - s * 0.24;
      const gy1 = cy - s * 0.16;
      const gx2 = cx + s * 0.22;
      const gy2 = cy + s * 0.12;

      for (let py = y0; py <= y1; py += 1) {
        const y = (cy + s * 0.52 - py) * invS;
        const scanMul = this.scanlinesOn && (py & 1) ? 0.91 : 1.0;
        const vGrad = 0.75 + 0.35 * clamp(1.0 - y, 0.0, 1.0);
        for (let px = x0; px <= x1; px += 1) {
          const x = Math.abs(px - cx) * invS;
          let sd;
          if (y + x > 1.0) {
            const dx = x - 0.25;
            const dy = y - 0.75;
            sd = Math.sqrt(dx * dx + dy * dy) - 0.35355339;
          } else {
            const m = 0.5 * Math.max(x + y, 0.0);
            const dA = x * x + (y - 1.0) * (y - 1.0);
            const dB = (x - m) * (x - m) + (y - m) * (y - m);
            sd = Math.sqrt(Math.min(dA, dB)) * (x - y > 0.0 ? 1.0 : -1.0);
          }
          const dist = sd * s;
          if (dist >= bloomR) continue;
          if (dist > 0.5) {
            const t = 1.0 - (dist - 0.5) / (bloomR - 0.5);
            this._blendPixel(px, py, rimR, rimG, rimB, Math.round(t * t * 125.0));
          } else {
            const aa = dist <= -0.5 ? 1.0 : 0.5 - dist;
            const core = clamp(-dist / 11.0, 0.0, 1.0);
            const bounce = 0.26 * core + clamp(1.0 - -dist / 4.5, 0.0, 1.0) * 0.18;
            let cr = tr * vGrad * scanMul;
            let cg = tg * vGrad * scanMul;
            let cb = tb * vGrad * scanMul;
            cr = lerp(cr, 255.0, bounce);
            cg = lerp(cg, 255.0, bounce);
            cb = lerp(cb, 255.0, bounce);

            const d1 = Math.sqrt((px - gx1) * (px - gx1) + (py - gy1) * (py - gy1));
            if (d1 < 5.6) {
              const gA = clamp((5.6 - d1) * 0.45, 0.0, 0.9);
              cr = lerp(cr, 255.0, gA);
              cg = lerp(cg, 255.0, gA);
              cb = lerp(cb, 255.0, gA);
            }
            const d2 = Math.sqrt((px - gx2) * (px - gx2) + (py - gy2) * (py - gy2));
            if (d2 < 2.2) {
              const gA = clamp((2.2 - d2) * 0.55, 0.0, 0.65);
              cr = lerp(cr, 255.0, gA);
              cg = lerp(cg, 255.0, gA);
              cb = lerp(cb, 255.0, gA);
            }
            this._blendPixel(
              px,
              py,
              clamp(Math.round(cr), 0, 255),
              clamp(Math.round(cg), 0, 255),
              clamp(Math.round(cb), 0, 255),
              Math.round(aa * 255.0)
            );
          }
        }
      }
    }

    _drawGlowCapsule(x0, y0, x1, y1, thick, tr, tg, tb, alphaScale) {
      const aScale = alphaScale === undefined ? 1.0 : alphaScale;
      const r = thick * 0.5;
      const bloomR = 6.0;
      const bx0 = Math.max(0, Math.floor(Math.min(x0, x1) - r - bloomR));
      const bx1 = Math.min(TFT_W - 1, Math.ceil(Math.max(x0, x1) + r + bloomR));
      const by0 = Math.max(0, Math.floor(Math.min(y0, y1) - r - bloomR));
      const by1 = Math.min(TFT_H - 1, Math.ceil(Math.max(y0, y1) + r + bloomR));

      const vx = x1 - x0;
      const vy = y1 - y0;
      const len2 = vx * vx + vy * vy;

      const gr = clamp(Math.round(tr), 0, 255);
      const gg = clamp(Math.round(tg), 0, 255);
      const gb = clamp(Math.round(tb), 0, 255);
      const cr = clamp(Math.round(lerp(tr, 255, 0.4)), 0, 255);
      const cg = clamp(Math.round(lerp(tg, 255, 0.4)), 0, 255);
      const cb = clamp(Math.round(lerp(tb, 255, 0.4)), 0, 255);

      for (let py = by0; py <= by1; py += 1) {
        const wy = py - y0;
        for (let px = bx0; px <= bx1; px += 1) {
          const wx = px - x0;
          const t = len2 > 1e-4 ? clamp((wx * vx + wy * vy) / len2, 0.0, 1.0) : 0.0;
          const dx = wx - vx * t;
          const dy = wy - vy * t;
          const dist = Math.sqrt(dx * dx + dy * dy) - r;
          if (dist >= bloomR) continue;
          if (dist > 0.5) {
            const g = 1.0 - (dist - 0.5) / (bloomR - 0.5);
            this._blendPixel(px, py, gr, gg, gb, Math.round(g * g * 90.0 * aScale));
          } else {
            const aa = dist <= -0.5 ? 1.0 : 0.5 - dist;
            this._blendPixel(px, py, cr, cg, cb, Math.round(aa * 255.0 * aScale));
          }
        }
      }
    }

    _drawEyebrow(cx, cy, halfW, tilt, tr, tg, tb) {
      const dy = tilt * 9.0;
      const xL = cx - halfW;
      const xR = cx + halfW;
      const yL = cy - dy;
      const yM = cy - 3.0;
      const yR = cy + dy;
      this._drawGlowCapsule(xL, yL, cx, yM, 4.2, tr, tg, tb, 0.82);
      this._drawGlowCapsule(cx, yM, xR, yR, 4.2, tr, tg, tb, 0.82);
    }

    _drawTeddySmile(cx, cy, archH, noseA, tr, tg, tb) {
      if (noseA > 0.05) {
        this._drawGlowCapsule(
          cx - 2.5,
          cy - 15.0,
          cx + 2.5,
          cy - 15.0,
          6.2,
          lerp(tr, 255, 0.35),
          lerp(tg, 210, 0.25),
          lerp(tb, 235, 0.35),
          noseA * 0.9
        );
      }
      if (archH < -1.0) {
        // SAD downturned arc
        const w = 16.0;
        const depth = Math.abs(archH);
        let px = cx - w;
        let py = cy + 4.0;
        for (let i = 1; i <= 10; i += 1) {
          const u = -1.0 + 2.0 * (i / 10.0);
          const nx = cx + u * w;
          const ny = cy + 4.0 - (1.0 - u * u) * depth;
          this._drawGlowCapsule(px, py, nx, ny, 4.6, tr, tg, tb, 0.92);
          px = nx;
          py = ny;
        }
        return;
      }
      if (archH < 1.5) {
        this._drawGlowCapsule(cx - 12.0, cy, cx + 12.0, cy, 4.5, tr, tg, tb, 0.85);
        return;
      }
      // Signature ':3' double-arc teddy smile
      const w = 13.5;
      for (let side = -1; side <= 1; side += 2) {
        const lobeCx = cx + side * w;
        let px = lobeCx - w;
        let py = cy - 2.0;
        for (let i = 1; i <= 7; i += 1) {
          const u = -1.0 + 2.0 * (i / 7.0);
          const nx = lobeCx + u * w;
          const ny = cy - 2.0 + (1.0 - u * u) * archH;
          this._drawGlowCapsule(px, py, nx, ny, 4.8, tr, tg, tb, 0.95);
          px = nx;
          py = ny;
        }
      }
    }

    _drawEqualizerWave(cx, cy, tSec, tr, tg, tb) {
      const barCount = 9;
      const spacing = 13.5;
      const startX = cx - 0.5 * (barCount - 1) * spacing;
      const micBoost = clamp(this.micRms * 4.5, 0, 1);
      for (let i = 0; i < barCount; i += 1) {
        const env = 1.0 - 0.11 * Math.abs(i - 4.0);
        const wave = 0.5 + 0.5 * Math.sin(tSec * 9.5 + i * 0.82);
        const amp = micBoost > 0.04 ? (0.35 * wave + 0.65 * micBoost * (0.65 + 0.35 * Math.sin(tSec * 16 + i))) : wave;
        const h = (6.0 + amp * 26.0) * env;
        const bx = startX + i * spacing;
        this._drawGlowCapsule(bx, cy - h * 0.5, bx, cy + h * 0.5, 6.2, tr, tg, tb, 0.95);
      }
    }

    _drawDualSpeakingWave(cx, cy, tSec, tr, tg, tb, liveRms) {
      const w = 50.0;
      const segs = 18;
      // Scale ribbon amplitude smoothly from live Web Audio / envelope RMS when available
      const rmsBoost = liveRms > 0.005 ? clamp(liveRms * 4.2, 0.08, 1.15) : 0.0;
      const amp1 = liveRms > 0.005
        ? (3.0 + rmsBoost * 16.5 * (0.72 + 0.28 * Math.sin(tSec * 15.0)))
        : (4.0 + 13.5 * (0.5 + 0.5 * Math.sin(tSec * 12.5) * Math.cos(tSec * 4.2)));
      const amp2 = liveRms > 0.005
        ? (2.2 + rmsBoost * 11.0 * (0.7 + 0.3 * Math.cos(tSec * 11.0)))
        : (3.0 + 9.0 * (0.5 + 0.5 * Math.cos(tSec * 10.0)));

      let p2x = cx - w;
      let p2y = cy;
      for (let i = 1; i <= segs; i += 1) {
        const frac = i / segs;
        const u = -1.0 + 2.0 * frac;
        const env = 1.0 - u * u;
        const nx = cx + u * w;
        const ny = cy + Math.sin(frac * 6.28318 * 2.0 - tSec * 11.0) * amp2 * env;
        this._drawGlowCapsule(p2x, p2y, nx, ny, 4.0, tr, tg, tb, 0.42);
        p2x = nx;
        p2y = ny;
      }

      let p1x = cx - w;
      let p1y = cy;
      for (let i = 1; i <= segs; i += 1) {
        const frac = i / segs;
        const u = -1.0 + 2.0 * frac;
        const env = 1.0 - u * u;
        const nx = cx + u * w;
        const ny = cy + Math.sin(frac * 6.28318 * 1.5 + tSec * 14.5) * amp1 * env;
        this._drawGlowCapsule(p1x, p1y, nx, ny, 5.2, tr, tg, tb, 1.0);
        p1x = nx;
        p1y = ny;
      }
    }

    _drawGlowZ(x, y, s, thick, tr, tg, tb) {
      this._drawGlowCapsule(x, y, x + s, y, thick, tr, tg, tb, 1.0);
      this._drawGlowCapsule(x + s, y, x, y + s, thick, tr, tg, tb, 1.0);
      this._drawGlowCapsule(x, y + s, x + s, y + s, thick, tr, tg, tb, 1.0);
    }

    _drawText5x7(x, y, txt, r, g, b, alpha) {
      let cx = x;
      for (let idx = 0; idx < txt.length; idx += 1) {
        const ch = txt[idx];
        const glyph = this.font5x7[ch] || this.font5x7[ch.toUpperCase()] || DEFAULT_FONT_5X7[' '];
        for (let colIdx = 0; colIdx < 5; colIdx += 1) {
          const bits = glyph[colIdx];
          for (let rowIdx = 0; rowIdx < 7; rowIdx += 1) {
            if (bits & (1 << rowIdx)) {
              this._blendPixel(cx + colIdx, y + rowIdx, r, g, b, alpha);
            }
          }
        }
        cx += 6;
      }
    }

    _drawHudAndProgress(tSec, exprAge, label, tr, tg, tb) {
      if (!this.hudEnabled) return;
      const textW = label.length * 6 - 1;
      const pillW = textW + 26;
      const pillH = 19;
      const px0 = Math.floor((TFT_W - pillW) / 2);
      const py0 = 8;
      const r = 9;

      const rimR = clamp(Math.round(tr), 0, 255);
      const rimG = clamp(Math.round(tg), 0, 255);
      const rimB = clamp(Math.round(tb), 0, 255);

      for (let py = py0; py < py0 + pillH; py += 1) {
        const dy = py < py0 + r ? py0 + r - py : py >= py0 + pillH - r ? py - (py0 + pillH - r - 1) : 0;
        for (let px = px0; px < px0 + pillW; px += 1) {
          const dx = px < px0 + r ? px0 + r - px : px >= px0 + pillW - r ? px - (px0 + pillW - r - 1) : 0;
          const d = Math.sqrt(dx * dx + dy * dy);
          if (d <= r + 0.5) {
            const isRim = d >= r - 0.8;
            this._blendPixel(px, py, isRim ? rimR : 10, isRim ? rimG : 16, isRim ? rimB : 26, isRim ? 165 : 200);
          }
        }
      }

      const pulse = 0.55 + 0.45 * Math.sin(tSec * 5.2);
      const dotCx = px0 + 10;
      const dotCy = py0 + Math.floor(pillH / 2);
      const dotA = Math.round(pulse * 255.0);
      for (let dy = -3; dy <= 3; dy += 1) {
        for (let dx = -3; dx <= 3; dx += 1) {
          if (dx * dx + dy * dy <= 7) {
            this._blendPixel(dotCx + dx, dotCy + dy, rimR, rimG, rimB, dotA);
          }
        }
      }

      this._drawText5x7(px0 + 18, py0 + 6, label, 240, 250, 255, 240);

      if (this.autoCycle) {
        const barW = 68;
        const bx0 = Math.floor((TFT_W - barW) / 2);
        const by = TFT_H - 12;
        const fillW = clamp(Math.floor((exprAge / EXPR_DURATION_MS) * barW), 0, barW);
        for (let x = 0; x < barW; x += 1) {
          this._blendPixel(bx0 + x, by, rimR, rimG, rimB, x <= fillW ? 200 : 38);
          this._blendPixel(bx0 + x, by + 1, rimR, rimG, rimB, x <= fillW ? 120 : 20);
        }
      }
    }

    _updateFaceMorph(dtSec, effectiveExpr) {
      const tgt = this.presets[effectiveExpr] || this.presets.IDLE;
      const k = 1.0 - Math.exp(-dtSec * 8.5);
      const keys = Object.keys(tgt);
      for (let i = 0; i < keys.length; i += 1) {
        const field = keys[i];
        this.curFace[field] = lerp(this.curFace[field], tgt[field], k);
      }
      this.smoothPointerX = lerp(this.smoothPointerX, this.pointerGazeX * 7.5, k);
      this.smoothPointerY = lerp(this.smoothPointerY, this.pointerGazeY * 5.0, k);
    }

    _renderTeddyyV3(nowMs, dtSec) {
      const tSec = nowMs * 0.001;
      const exprAge = nowMs - this.exprStartMs;
      const effectiveExpr = this.currentExpr;

      this._updateFaceMorph(dtSec, effectiveExpr);
      const cf = this.curFace;
      this._renderNebulaBackground(tSec, dtSec, cf.themeR, cf.themeG, cf.themeB);

      if (nowMs - this.lastBlinkMs > 3200) {
        this.lastBlinkMs = nowMs;
      }
      let blink = 0.0;
      if (effectiveExpr !== 'SLEEP' && effectiveExpr !== 'LOVE' && effectiveExpr !== 'WOW') {
        const bDt = nowMs - this.lastBlinkMs;
        if (bDt < 150) {
          blink = bDt < 75 ? bDt / 75.0 : (150 - bDt) / 75.0;
        }
      }

      let bobY = Math.sin(tSec * 2.1) * 2.4;
      if (effectiveExpr === 'HAPPY' || effectiveExpr === 'WOW') {
        bobY = -Math.abs(Math.sin(tSec * 4.8)) * 4.5;
      } else if (effectiveExpr === 'SLEEP') {
        bobY = Math.sin(tSec * 1.4) * 3.2;
      }

      let microGazeX = 0.0;
      if (effectiveExpr === 'IDLE' && Math.abs(this.pointerGazeX) < 0.08) {
        if (exprAge > 900 && exprAge < 2100) microGazeX = 5.5;
        else if (exprAge >= 2100 && exprAge < 3100) microGazeX = -5.5;
      }

      const gx = cf.gazeX + microGazeX + this.smoothPointerX;
      const gy = cf.gazeY + this.smoothPointerY;

      this._drawTeddyEars(cf.earLift + bobY * 0.45, cf.themeR, cf.themeG, cf.themeB);

      const lx = 74.0;
      const rx = 166.0;
      const eyeY = 108.0 + bobY;

      const bAlpha = Math.round(cf.blushAlpha * 140.0);
      this._drawSoftBlush(42.0, 146.0 + bobY, 19.0, 10.5, bAlpha);
      this._drawSoftBlush(198.0, 146.0 + bobY, 19.0, 10.5, bAlpha);

      if (effectiveExpr === 'LOVE') {
        const beat = 41.0 + Math.abs(Math.sin(tSec * 5.0)) * 6.5;
        this._drawGlowHeart(lx, eyeY, beat, cf.themeR, cf.themeG, cf.themeB);
        this._drawGlowHeart(rx, eyeY, beat, cf.themeR, cf.themeG, cf.themeB);
      } else if (effectiveExpr === 'WOW') {
        const starR = 27.0 + Math.sin(tSec * 6.0) * 1.8;
        this._drawStarryWowEye(lx, eyeY, starR, tSec * 1.1, cf.themeR, cf.themeG, cf.themeB);
        this._drawStarryWowEye(rx, eyeY, starR, -tSec * 1.1, cf.themeR, cf.themeG, cf.themeB);
      } else {
        const blinkScale = 1.0 - blink * 0.9;
        const hL = Math.max(5.5, cf.eyeH * cf.leftScaleY * blinkScale);
        const hR = Math.max(5.5, cf.eyeH * cf.rightScaleY * blinkScale);
        this._drawLivingGlassEye(
          lx, eyeY, cf.eyeW, hL, cf.eyeR,
          gx, gy, cf.topLidL, cf.topTiltL, cf.botArchL * blinkScale,
          cf.pupilAlpha, cf.themeR, cf.themeG, cf.themeB
        );
        this._drawLivingGlassEye(
          rx, eyeY, cf.eyeW, hR, cf.eyeR,
          gx, gy, cf.topLidR, cf.topTiltR, cf.botArchR * blinkScale,
          cf.pupilAlpha, cf.themeR, cf.themeG, cf.themeB
        );
      }

      const browBaseY = eyeY - cf.eyeH * 0.5 - 12.0;
      this._drawEyebrow(lx + gx * 0.35, browBaseY + cf.browLiftL, 15.0, cf.browTiltL, cf.themeR, cf.themeG, cf.themeB);
      this._drawEyebrow(rx + gx * 0.35, browBaseY + cf.browLiftR, 15.0, cf.browTiltR, cf.themeR, cf.themeG, cf.themeB);

      const mouthY = 176.0 + bobY * 0.65;
      const isLiveSpeaking = this.systemState === 'speaking' || effectiveExpr === 'SPEAK';
      const isLiveListening = (this.systemState === 'listening' && this.uiSubstate !== 'thinking') || effectiveExpr === 'LISTEN';

      if (isLiveSpeaking) {
        this._drawDualSpeakingWave(120.0, 180.0, tSec, cf.themeR, cf.themeG, cf.themeB, this.audioRms);
      } else if (isLiveListening) {
        this._drawEqualizerWave(120.0, 184.0, tSec, cf.themeR, cf.themeG, cf.themeB);
      } else if (effectiveExpr === 'SLEEP') {
        const br = 0.5 + 0.5 * Math.sin(tSec * 1.8);
        this._drawGlowCapsule(116.0, mouthY, 124.0, mouthY, 6.0 + br * 4.0, cf.themeR, cf.themeG, cf.themeB, 1.0);
        const drift = br * 10.0;
        this._drawGlowZ(180.0, 54.0 - drift, 15.0, 3.0, cf.themeR, cf.themeG, cf.themeB);
        this._drawGlowZ(201.0, 38.0 - drift * 0.6, 10.0, 2.4, cf.themeR, cf.themeG, cf.themeB);
      } else if (effectiveExpr === 'WOW') {
        const mr = 10.0 + (0.5 + 0.5 * Math.sin(tSec * 7.5)) * 4.5;
        this._drawGlowCapsule(120.0, mouthY - 2.0, 120.0, mouthY + 2.0, mr * 2.0, cf.themeR, cf.themeG, cf.themeB, 1.0);
      } else {
        this._drawTeddySmile(120.0, mouthY, cf.smileArch, cf.noseAlpha, cf.themeR, cf.themeG, cf.themeB);
        if (effectiveExpr === 'THINK' || this.uiSubstate === 'thinking') {
          for (let i = 0; i < 3; i += 1) {
            const p = Math.sin(tSec * 5.8 - i * 0.9);
            const dy = p > 0 ? -p * 6.0 : 0;
            this._drawGlowCapsule(98.0 + i * 22.0, 200.0 + dy, 98.0 + i * 22.0, 200.0 + dy, 6.8, cf.themeR, cf.themeG, cf.themeB, 1.0);
          }
        }
      }

      const hudLabel = 'Teddyy*' + effectiveExpr;
      this._drawHudAndProgress(tSec, exprAge, hudLabel, cf.themeR, cf.themeG, cf.themeB);
      this.ctx.putImageData(this.imgData, 0, 0);
    }

    _renderStudioClassic(nowMs, dtSec) {
      const ctx = this.ctx;
      const tSec = nowMs * 0.001;
      this._updateFaceMorph(dtSec, this.currentExpr);
      const cf = this.curFace;
      const expr = this.currentExpr;

      // Dark glass screen gradient
      const bg = ctx.createRadialGradient(120, 114, 18, 120, 120, 150);
      bg.addColorStop(0, '#13242b');
      bg.addColorStop(1, '#090e13');
      ctx.fillStyle = bg;
      ctx.fillRect(0, 0, TFT_W, TFT_H);

      const accent = `rgb(${Math.round(cf.themeR)}, ${Math.round(cf.themeG)}, ${Math.round(cf.themeB)})`;
      const mint = expr === 'IDLE' ? '#2ee6c5' : accent;

      // Blink
      if (nowMs - this.lastBlinkMs > 3400) this.lastBlinkMs = nowMs;
      let blink = 0;
      if (expr !== 'SLEEP' && expr !== 'LOVE') {
        const bDt = nowMs - this.lastBlinkMs;
        if (bDt < 140) blink = bDt < 70 ? bDt / 70 : (140 - bDt) / 70;
      }

      const bobY = Math.sin(tSec * 2.0) * 2.0;
      const gx = clamp(cf.gazeX * 0.7 + this.smoothPointerX * 0.8, -10, 10);
      const gy = clamp(cf.gazeY * 0.7 + this.smoothPointerY * 0.8, -8, 8);

      // Soft cheeks
      if (cf.blushAlpha > 0.1) {
        ctx.fillStyle = `rgba(255, 110, 155, ${cf.blushAlpha * 0.35})`;
        ctx.beginPath();
        ctx.ellipse(48, 144 + bobY, 15, 9, 0, 0, Math.PI * 2);
        ctx.ellipse(192, 144 + bobY, 15, 9, 0, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.save();
      ctx.shadowColor = mint;
      ctx.shadowBlur = 14;
      ctx.fillStyle = mint;
      ctx.strokeStyle = mint;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      const drawPillEye = (cx, cy, w, h, closed) => {
        if (closed) {
          ctx.lineWidth = 6;
          ctx.beginPath();
          ctx.arc(cx, cy + 4, w * 0.45, Math.PI * 0.15, Math.PI * 0.85, false);
          ctx.stroke();
          return;
        }
        const ew = w;
        const eh = Math.max(6, h * (1 - blink * 0.88));
        const r = Math.min(ew / 2, eh / 2);
        const x = cx - ew / 2;
        const y = cy - eh / 2;
        ctx.beginPath();
        ctx.roundRect(x, y, ew, eh, r);
        ctx.fill();

        // Catchlight dot
        if (eh > 16) {
          ctx.save();
          ctx.shadowBlur = 0;
          ctx.fillStyle = 'rgba(255,255,255,0.75)';
          ctx.beginPath();
          ctx.arc(cx - ew * 0.2, cy - eh * 0.22, 4, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      };

      const eyeY = 104 + bobY;
      if (expr === 'SLEEP') {
        drawPillEye(78, eyeY + 6, 36, 12, true);
        drawPillEye(162, eyeY + 6, 36, 12, true);
        ctx.font = 'bold 16px monospace';
        ctx.fillText('Z', 178, 62 - (tSec % 2) * 8);
        ctx.font = 'bold 12px monospace';
        ctx.fillText('z', 194, 48 - (tSec % 2) * 6);
      } else if (expr === 'HAPPY') {
        ctx.lineWidth = 7;
        for (const cx of [78, 162]) {
          ctx.beginPath();
          ctx.arc(cx + gx * 0.5, eyeY + 8, 18, Math.PI * 1.15, Math.PI * 1.85, false);
          ctx.stroke();
        }
      } else if (expr === 'LOVE') {
        ctx.font = '40px sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('♥', 78 + gx * 0.4, eyeY);
        ctx.fillText('♥', 162 + gx * 0.4, eyeY);
      } else if (expr === 'WINK') {
        drawPillEye(78 + gx, eyeY + gy, 32, 46 * cf.leftScaleY, false);
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.arc(162 + gx, eyeY + 6, 16, Math.PI * 1.15, Math.PI * 1.85, false);
        ctx.stroke();
      } else {
        drawPillEye(78 + gx, eyeY + gy, 30, 48 * cf.leftScaleY, false);
        drawPillEye(162 + gx, eyeY + gy, 30, 48 * cf.rightScaleY, false);
      }

      // Mouth
      const mouthY = 168 + bobY * 0.7;
      ctx.lineWidth = 6;
      if (this.systemState === 'speaking' || expr === 'SPEAK') {
        const amp = this.audioRms > 0.01 ? 4 + this.audioRms * 26 : 5 + Math.abs(Math.sin(tSec * 12)) * 12;
        ctx.beginPath();
        ctx.ellipse(120, mouthY, 20, amp, 0, 0, Math.PI * 2);
        ctx.stroke();
      } else if (this.systemState === 'listening' || expr === 'LISTEN') {
        for (let i = -3; i <= 3; i += 1) {
          const h = 4 + (0.5 + 0.5 * Math.sin(tSec * 9 + i)) * 14 + this.micRms * 20;
          ctx.beginPath();
          ctx.moveTo(120 + i * 11, mouthY - h / 2);
          ctx.lineTo(120 + i * 11, mouthY + h / 2);
          ctx.stroke();
        }
      } else if (expr === 'WOW') {
        ctx.beginPath();
        ctx.arc(120, mouthY, 12, 0, Math.PI * 2);
        ctx.stroke();
      } else if (expr === 'SAD') {
        ctx.beginPath();
        ctx.arc(120, mouthY + 14, 18, Math.PI * 1.2, Math.PI * 1.8, false);
        ctx.stroke();
      } else {
        ctx.beginPath();
        ctx.arc(120, mouthY - 6, 20, Math.PI * 0.2, Math.PI * 0.8, false);
        ctx.stroke();
      }
      ctx.restore();

      if (this.scanlinesOn) {
        ctx.fillStyle = 'rgba(0, 0, 0, 0.14)';
        for (let y = 1; y < TFT_H; y += 2) {
          ctx.fillRect(0, y, TFT_W, 1);
        }
      }

      if (this.hudEnabled) {
        ctx.fillStyle = 'rgba(10, 16, 24, 0.72)';
        ctx.beginPath();
        ctx.roundRect(62, 10, 116, 18, 9);
        ctx.fill();
        ctx.fillStyle = '#d7f7f0';
        ctx.font = 'bold 10px monospace';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('Studio*' + expr, 120, 19);
      }
    }

    _drawTestPattern02(ctx) {
      // Exact port of tests/arduino/02_st7789_test/02_st7789_test.ino drawGeometryPattern()
      ctx.fillStyle = '#000000';
      ctx.fillRect(0, 0, TFT_W, TFT_H);

      // 2-px WHITE outer border on all 4 edges (0..239)
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(0, 0, TFT_W, 2);
      ctx.fillRect(0, TFT_H - 2, TFT_W, 2);
      ctx.fillRect(0, 0, 2, TFT_H);
      ctx.fillRect(TFT_W - 2, 0, 2, TFT_H);

      // 4 distinct 24x24 corner squares
      ctx.fillStyle = '#FF0000'; ctx.fillRect(2, 2, 24, 24);
      ctx.fillStyle = '#00FF00'; ctx.fillRect(TFT_W - 26, 2, 24, 24);
      ctx.fillStyle = '#0000FF'; ctx.fillRect(2, TFT_H - 26, 24, 24);
      ctx.fillStyle = '#FFFF00'; ctx.fillRect(TFT_W - 26, TFT_H - 26, 24, 24);

      // Reference markers & frame around color bars
      ctx.fillStyle = '#FFFFFF';
      ctx.fillRect(119, 44, 2, 20);
      ctx.fillRect(119, 176, 2, 20);
      ctx.fillRect(28, 73, 184, 2);
      ctx.fillRect(28, 165, 184, 2);
      ctx.fillRect(28, 73, 2, 94);
      ctx.fillRect(210, 73, 2, 94);

      const bars = ['#FF0000', '#00FF00', '#0000FF', '#FFFF00', '#00FFFF', '#FF00FF'];
      for (let i = 0; i < 6; i += 1) {
        ctx.fillStyle = bars[i];
        ctx.fillRect(30 + i * 30, 75, 30, 90);
      }
      this._testPatternRendered = true;
    }

    render(nowMs) {
      const now = nowMs !== undefined ? nowMs : performance.now();
      let dtSec = this.lastTickMs ? (now - this.lastTickMs) * 0.001 : 0.016;
      if (dtSec > 0.1 || dtSec < 0) dtSec = 0.016;
      this.lastTickMs = now;

      if (this.displayMode === 'test_02') {
        this.ctx.drawImage(this._testCanvas, 0, 0);
        return this.canvas;
      }
      if (this.displayMode === 'studio_classic') {
        this._renderStudioClassic(now, dtSec);
        return this.canvas;
      }
      this._renderTeddyyV3(now, dtSec);
      return this.canvas;
    }
  }

  root.TeddyyFaceRenderer = TeddyyFaceRenderer;
})(typeof window !== 'undefined' ? window : globalThis);
