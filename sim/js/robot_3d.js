/**
 * Interactive 3D Robot, Exploded BOM (P01..P10), and Direct 240x240 LCD Renderer.
 * Visual language matches KhanhChos_Studio Cream (#F3EAD8) & Sage (#7FA68A) +
 * Dark Anti-Tip Pedestal (#3A3F47), geometrically synced with mechanical/exports/scene_3d.json.
 */
(function (root) {
  'use strict';

  const FALLBACK_SCENE_3D = {
    overall_envelope_mm: { width_x: 88, depth_y: 80, total_height_z: 104, pedestal_diameter: 98 },
    parts: [
      { bom_id: 'P01', name_vi: 'Nắp trước (Vỏ kem + LCD + Camera + Mic)', category: 'enclosure', shape: 'rounded_box', verification_status: 'DATASHEET_NOMINAL', center_mm: [0, -37.5, 58], size_mm: [88, 5, 92], bounds_mm: { min: [-44, -40, 12], max: [44, -35, 104] }, exploded_offset_mm: [0, -36, 0], color_hex: '#F3EAD8', opacity: 1.0 },
      { bom_id: 'P02', name_vi: 'Thân vỏ chính (Vỏ bo tròn kem)', category: 'enclosure', shape: 'rounded_box', verification_status: 'DATASHEET_NOMINAL', center_mm: [0, 0, 58], size_mm: [88, 70, 92], bounds_mm: { min: [-44, -35, 12], max: [44, 35, 104] }, exploded_offset_mm: [0, 0, 0], color_hex: '#F3EAD8', opacity: 0.92 },
      { bom_id: 'P03', name_vi: 'Nắp sau (Xanh sage + lưới loa + 2x USB-C)', category: 'enclosure', shape: 'rounded_box', verification_status: 'DATASHEET_NOMINAL', center_mm: [0, 37.5, 58], size_mm: [88, 5, 92], bounds_mm: { min: [-44, 35, 12], max: [44, 40, 104] }, exploded_offset_mm: [0, 36, 0], color_hex: '#7FA68A', opacity: 1.0 },
      { bom_id: 'P04', name_vi: 'Đế chống lật có gia trọng (Ø98 mm)', category: 'enclosure', shape: 'cylinder', verification_status: 'DATASHEET_NOMINAL', center_mm: [0, 0, 6], size_mm: [98, 98, 12], bounds_mm: { min: [-49, -49, 0], max: [49, 49, 12] }, exploded_offset_mm: [0, 0, -22], color_hex: '#3A3F47', opacity: 1.0 },
      { bom_id: 'P05', name_vi: 'Màn TFT ST7789 1.54" 240x240 (PASS)', category: 'electronics', shape: 'box', verification_status: 'HARDWARE_VERIFIED', center_mm: [0, -34.95, 45.6], size_mm: [32, 4.5, 43], bounds_mm: { min: [-16, -37.2, 24.1], max: [16, -32.7, 67.1] }, exploded_offset_mm: [0, -18, 0], color_hex: '#1B6CA8', opacity: 1.0 },
      { bom_id: 'P06', name_vi: 'ESP32-S3-CAM N16R8 (PCB V1695 PASS)', category: 'electronics', shape: 'box', verification_status: 'HARDWARE_VERIFIED', center_mm: [0, 9.1, 76.25], size_mm: [25.5, 57, 11.5], bounds_mm: { min: [-12.75, -19.4, 70.5], max: [12.75, 37.6, 82] }, exploded_offset_mm: [0, 0, 0], color_hex: '#1F242B', opacity: 1.0 },
      { bom_id: 'P07', name_vi: 'Camera OV2640 + cáp FPC (GAP-02)', category: 'electronics', shape: 'box', verification_status: 'PROVISIONAL_UNVERIFIED', center_mm: [0, -33.5, 79], size_mm: [8.5, 6, 8.5], bounds_mm: { min: [-4.25, -36.5, 74.75], max: [4.25, -30.5, 83.25] }, exploded_offset_mm: [0, -18, 0], color_hex: '#2E3440', opacity: 1.0 },
      { bom_id: 'P08', name_vi: 'Micro INMP441 I2S (chờ Bước 4)', category: 'acoustic', shape: 'box', verification_status: 'DESIGN_ONLY', center_mm: [0, -27, 95.1], size_mm: [14, 14, 3.2], bounds_mm: { min: [-7, -34, 93.5], max: [7, -20, 96.7] }, exploded_offset_mm: [0, -18, 0], color_hex: '#5E35B1', opacity: 1.0 },
      { bom_id: 'P09', name_vi: 'Loa 3525 8Ω 2W (chờ Bước 5)', category: 'acoustic', shape: 'box', verification_status: 'DESIGN_ONLY', center_mm: [0, 32.25, 34.5], size_mm: [35, 5.5, 25], bounds_mm: { min: [-17.5, 29.5, 22], max: [17.5, 35, 47] }, exploded_offset_mm: [0, 18, 0], color_hex: '#454D59', opacity: 1.0 },
      { bom_id: 'P10', name_vi: 'Khoang ampli MAX98357A (CẦN MUA GAP-03)', category: 'electronics', shape: 'box', verification_status: 'MISSING_HARDWARE', center_mm: [-20, 1, 33], size_mm: [22, 18, 22], bounds_mm: { min: [-31, -8, 22], max: [-9, 10, 44] }, exploded_offset_mm: [0, 0, 0], color_hex: '#7E57C2', opacity: 0.72 },
    ],
    keepout_zones: [
      { bom_id: 'P06_WIFI', name_vi: 'Vùng cấm ăng-ten Wi-Fi (>=10 mm)', bounds_mm: { min: [-9, -19.4, 74], max: [9, -13.4, 77.5] }, exploded_offset_mm: [0, 0, 0], color_hex: '#E53935', opacity: 0.22 },
      { bom_id: 'P07_FPC', name_vi: 'Hành lang uốn cáp FPC (R >= 6 mm)', bounds_mm: { min: [-5, -30.3, 70.5], max: [5, -19.6, 81] }, exploded_offset_mm: [0, 0, 0], color_hex: '#FB8C00', opacity: 0.24 },
    ],
  };

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function hexToRgb(hex) {
    const clean = String(hex || '#888888').replace('#', '');
    const num = parseInt(clean.length === 3
      ? clean.split('').map((c) => c + c).join('')
      : clean, 16);
    return {
      r: (num >> 16) & 255,
      g: (num >> 8) & 255,
      b: num & 255,
    };
  }

  function shadeColor(hex, factor, alpha) {
    const rgb = hexToRgb(hex);
    const r = clamp(Math.round(rgb.r * factor), 0, 255);
    const g = clamp(Math.round(rgb.g * factor), 0, 255);
    const b = clamp(Math.round(rgb.b * factor), 0, 255);
    if (alpha !== undefined && alpha < 1) {
      return `rgba(${r}, ${g}, ${b}, ${alpha.toFixed(3)})`;
    }
    return `rgb(${r}, ${g}, ${b})`;
  }

  function wrapDeg(deg) {
    let d = ((deg + 180) % 360 + 360) % 360 - 180;
    return d;
  }

  class RobotStageRenderer {
    constructor(canvas) {
      this.canvas = canvas;
      this.ctx = canvas.getContext('2d');
      this.viewMode = 'robot'; // 'robot' | 'exploded' | 'lcd'

      this.yawDeg = 14;
      this.pitchDeg = 9;
      this.targetYawDeg = 14;
      this.targetPitchDeg = 9;
      this.explodeProgress = 0;

      this.scene3d = FALLBACK_SCENE_3D;
      this.bomOverlay = {}; // bom_id -> { status, verification_tier }
      this.selectedPartId = null;
      this.hoveredPartId = null;
      this.partHitboxes = []; // { bom_id, x, y, r }

      this.systemState = 'idle';
      this.uiSubstate = null;
      this.cameraEnabled = false;
      this.cameraCapturing = false;
      this.cameraFaultOff = false;
      this.micActive = false;

      this.dragging = false;
      this.lastPtrX = 0;
      this.lastPtrY = 0;
      this.onAngleChange = null;
      this.onPartSelect = null;
      this.onPointerGaze = null;

      this._setupPointerEvents();
    }

    _setupPointerEvents() {
      const c = this.canvas;
      c.addEventListener('pointerdown', (e) => {
        if (this.viewMode === 'lcd') return;
        this.dragging = true;
        this.lastPtrX = e.clientX;
        this.lastPtrY = e.clientY;
        if (c.setPointerCapture) {
          try { c.setPointerCapture(e.pointerId); } catch (_err) {}
        }

        // Hit-test BOM callouts in exploded view
        if (this.viewMode === 'exploded' && this.partHitboxes.length > 0) {
          const rect = c.getBoundingClientRect();
          const px = (e.clientX - rect.left) * (c.width / rect.width);
          const py = (e.clientY - rect.top) * (c.height / rect.height);
          for (let i = this.partHitboxes.length - 1; i >= 0; i -= 1) {
            const hb = this.partHitboxes[i];
            if (Math.hypot(px - hb.x, py - hb.y) <= hb.r) {
              this.selectedPartId = this.selectedPartId === hb.bom_id ? null : hb.bom_id;
              if (typeof this.onPartSelect === 'function') {
                this.onPartSelect(this.selectedPartId);
              }
              break;
            }
          }
        }
      });

      window.addEventListener('pointermove', (e) => {
        const rect = c.getBoundingClientRect();
        if (rect.width > 0 && rect.height > 0) {
          const nx = clamp(((e.clientX - rect.left) / rect.width) * 2 - 1, -1, 1);
          const ny = clamp(((e.clientY - rect.top) / rect.height) * 2 - 1, -1, 1);
          if (typeof this.onPointerGaze === 'function') {
            this.onPointerGaze(nx, ny);
          }
        }
        if (!this.dragging) return;
        const dx = e.clientX - this.lastPtrX;
        const dy = e.clientY - this.lastPtrY;
        this.lastPtrX = e.clientX;
        this.lastPtrY = e.clientY;
        this.targetYawDeg = wrapDeg(this.targetYawDeg + dx * 0.55);
        this.targetPitchDeg = clamp(this.targetPitchDeg + dy * 0.35, -35, 48);
        this.yawDeg = this.targetYawDeg;
        this.pitchDeg = this.targetPitchDeg;
        if (typeof this.onAngleChange === 'function') {
          this.onAngleChange(Math.round(this.yawDeg), Math.round(this.pitchDeg));
        }
      });

      window.addEventListener('pointerup', () => {
        this.dragging = false;
      });
    }

    setSceneData(scene3d, bomItems) {
      if (scene3d && Array.isArray(scene3d.parts)) {
        this.scene3d = scene3d;
      }
      if (Array.isArray(bomItems)) {
        const map = {};
        for (const item of bomItems) {
          if (item && item.bom_id) {
            map[item.bom_id] = item;
          }
        }
        this.bomOverlay = map;
      }
    }

    setViewMode(mode) {
      if (mode === 'robot' || mode === 'exploded' || mode === 'lcd') {
        this.viewMode = mode;
        if (mode === 'exploded' && Math.abs(this.targetYawDeg) < 18) {
          this.targetYawDeg = 32;
          this.targetPitchDeg = 18;
        }
      }
    }

    setAngles(yawDeg, pitchDeg, immediate) {
      if (yawDeg !== undefined && yawDeg !== null) {
        this.targetYawDeg = wrapDeg(Number(yawDeg) || 0);
        if (immediate) this.yawDeg = this.targetYawDeg;
      }
      if (pitchDeg !== undefined && pitchDeg !== null) {
        this.targetPitchDeg = clamp(Number(pitchDeg) || 0, -35, 48);
        if (immediate) this.pitchDeg = this.targetPitchDeg;
      }
      if (typeof this.onAngleChange === 'function') {
        this.onAngleChange(Math.round(this.targetYawDeg), Math.round(this.targetPitchDeg));
      }
    }

    resetView() {
      if (this.viewMode === 'exploded') {
        this.setAngles(32, 18, false);
      } else {
        this.setAngles(14, 9, false);
      }
      this.selectedPartId = null;
    }

    setStatusFlags(flags) {
      if (!flags) return;
      if (flags.systemState !== undefined) this.systemState = flags.systemState;
      if (flags.uiSubstate !== undefined) this.uiSubstate = flags.uiSubstate;
      if (typeof flags.cameraEnabled === 'boolean') this.cameraEnabled = flags.cameraEnabled;
      if (typeof flags.cameraCapturing === 'boolean') this.cameraCapturing = flags.cameraCapturing;
      if (typeof flags.cameraFaultOff === 'boolean') this.cameraFaultOff = flags.cameraFaultOff;
      if (typeof flags.micActive === 'boolean') this.micActive = flags.micActive;
    }

    _resizeCanvasIfNeeded() {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const rect = this.canvas.getBoundingClientRect();
      if (rect.width > 40 && rect.height > 40) {
        const w = Math.round(rect.width * dpr);
        const h = Math.round(rect.height * dpr);
        if (Math.abs(this.canvas.width - w) > 2 || Math.abs(this.canvas.height - h) > 2) {
          this.canvas.width = w;
          this.canvas.height = h;
        }
      }
    }

    _makeProjector(w, h, centerZ, zoomMul) {
      const yaw = (this.yawDeg * Math.PI) / 180;
      const pitch = (this.pitchDeg * Math.PI) / 180;
      const cy = Math.cos(yaw);
      const sy = Math.sin(yaw);
      const cp = Math.cos(pitch);
      const sp = Math.sin(pitch);

      const camDist = 390;
      const baseScale = (Math.min(w, h) / 138) * (zoomMul || 1.0);
      const cxScreen = w * 0.5;
      const cyScreen = h * 0.53;

      return (x, y, z) => {
        const rx = x * cy - y * sy;
        const ry = x * sy + y * cy;
        const rz = z - centerZ;

        const ry2 = ry * cp - rz * sp;
        const rz2 = ry * sp + rz * cp;

        const perspective = camDist / Math.max(120, camDist + ry2);
        const sc = baseScale * perspective;
        return {
          x: cxScreen + rx * sc,
          y: cyScreen - rz2 * sc,
          depth: ry2,
          scale: sc,
        };
      };
    }

    _drawTexturedQuad(imgCanvas, pTL, pTR, pBR, pBL) {
      const ctx = this.ctx;
      const slices = 14;
      const srcW = imgCanvas.width || 240;
      const srcH = imgCanvas.height || 240;

      ctx.save();
      // Clip to outer screen quad so vertical slices never spill outside bezel
      ctx.beginPath();
      ctx.moveTo(pTL.x, pTL.y);
      ctx.lineTo(pTR.x, pTR.y);
      ctx.lineTo(pBR.x, pBR.y);
      ctx.lineTo(pBL.x, pBL.y);
      ctx.closePath();
      ctx.clip();

      for (let i = 0; i < slices; i += 1) {
        const u0 = i / slices;
        const u1 = (i + 1) / slices;

        const tlx = lerp(pTL.x, pTR.x, u0);
        const tly = lerp(pTL.y, pTR.y, u0);
        const trx = lerp(pTL.x, pTR.x, u1);
        const tryy = lerp(pTL.y, pTR.y, u1);
        const blx = lerp(pBL.x, pBR.x, u0);
        const bly = lerp(pBL.y, pBR.y, u0);

        const ux = trx - tlx;
        const uy = tryy - tly;
        const vx = blx - tlx;
        const vy = bly - tly;

        const sx = u0 * srcW;
        const sw = Math.max(1, (u1 - u0) * srcW);

        ctx.save();
        // Slight horizontal overlap factor (1.06) avoids subpixel hairlines between strips
        ctx.setTransform(ux * 1.06, uy * 1.06, vx, vy, tlx, tly);
        ctx.drawImage(imgCanvas, sx, 0, sw, srcH, 0, 0, 1, 1);
        ctx.restore();
      }
      ctx.restore();
    }

    _getBoxFaces(min, max, colorHex, opacity, projector, opts) {
      const x0 = min[0], y0 = min[1], z0 = min[2];
      const x1 = max[0], y1 = max[1], z1 = max[2];
      const pts = [
        projector(x0, y0, z0), // 0: L-F-B
        projector(x1, y0, z0), // 1: R-F-B
        projector(x1, y1, z0), // 2: R-R-B
        projector(x0, y1, z0), // 3: L-R-B
        projector(x0, y0, z1), // 4: L-F-T
        projector(x1, y0, z1), // 5: R-F-T
        projector(x1, y1, z1), // 6: R-R-T
        projector(x0, y1, z1), // 7: L-R-T
      ];

      const rawFaces = [
        { name: 'front',  idx: [4, 5, 1, 0], shade: 1.00 }, // -Y
        { name: 'rear',   idx: [6, 7, 3, 2], shade: 0.90 }, // +Y
        { name: 'left',   idx: [7, 4, 0, 3], shade: 0.84 }, // -X
        { name: 'right',  idx: [5, 6, 2, 1], shade: 0.88 }, // +X
        { name: 'top',    idx: [7, 6, 5, 4], shade: 1.04 }, // +Z
        { name: 'bottom', idx: [0, 1, 2, 3], shade: 0.72 }, // -Z
      ];

      const out = [];
      for (const f of rawFaces) {
        const a = pts[f.idx[0]];
        const b = pts[f.idx[1]];
        const c = pts[f.idx[2]];
        const d = pts[f.idx[3]];
        // Screen-space winding (positive cross = front-facing in Y-down canvas)
        const cross = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
        if (cross <= 0 && !(opts && opts.doubleSided)) continue;
        const depth = (a.depth + b.depth + c.depth + d.depth) * 0.25;
        out.push({
          type: 'poly',
          faceName: f.name,
          pts: [a, b, c, d],
          depth: depth,
          fill: shadeColor(colorHex, f.shade, opacity),
          stroke: (opts && opts.stroke) || shadeColor(colorHex, 0.62, Math.min(1, opacity + 0.15)),
          dashed: Boolean(opts && opts.dashed),
          lineWidth: (opts && opts.lineWidth) || 1.1,
          bom_id: opts && opts.bom_id,
          part: opts && opts.part,
        });
      }
      return out;
    }

    _getCylinderFaces(center, radius, zMin, zMax, colorHex, opacity, projector, segs) {
      const n = segs || 20;
      const topPts = [];
      const botPts = [];
      for (let i = 0; i < n; i += 1) {
        const a = (i / n) * Math.PI * 2;
        const px = center[0] + Math.cos(a) * radius;
        const py = center[1] + Math.sin(a) * radius;
        topPts.push(projector(px, py, zMax));
        botPts.push(projector(px, py, zMin));
      }

      const faces = [];
      for (let i = 0; i < n; i += 1) {
        const j = (i + 1) % n;
        const t0 = topPts[i], t1 = topPts[j];
        const b1 = botPts[j], b0 = botPts[i];
        const cross = (t1.x - t0.x) * (b1.y - t0.y) - (t1.y - t0.y) * (b1.x - t0.x);
        if (cross > 0) {
          const ang = ((i + 0.5) / n) * Math.PI * 2;
          const shade = 0.78 + 0.24 * Math.max(0, -Math.sin(ang - (this.yawDeg * Math.PI) / 180));
          faces.push({
            type: 'poly',
            pts: [t0, t1, b1, b0],
            depth: (t0.depth + t1.depth + b1.depth + b0.depth) * 0.25,
            fill: shadeColor(colorHex, shade, opacity),
            stroke: 'rgba(20, 24, 30, 0.22)',
            lineWidth: 0.7,
          });
        }
      }

      // Top cap
      if (topPts.length >= 3) {
        const cross = (topPts[1].x - topPts[0].x) * (topPts[2].y - topPts[0].y) -
          (topPts[1].y - topPts[0].y) * (topPts[2].x - topPts[0].x);
        if (cross > 0 || this.pitchDeg > 0) {
          let sumD = 0;
          for (const p of topPts) sumD += p.depth;
          faces.push({
            type: 'poly',
            pts: topPts,
            depth: sumD / topPts.length,
            fill: shadeColor(colorHex, 1.12, opacity),
            stroke: 'rgba(255,255,255,0.16)',
            lineWidth: 1.0,
          });
        }
      }
      return faces;
    }

    _getLedColor() {
      if (this.uiSubstate === 'offline' || this.systemState === 'fatal_error') return '#ff5268';
      if (this.uiSubstate === 'thinking' || this.systemState === 'connecting') return '#ffb74d';
      if (this.systemState === 'listening') return '#2ae6ff';
      if (this.systemState === 'speaking') return '#34f5b4';
      return '#4ae09c';
    }

    _renderRobotMode(w, h, lcdCanvas, nowMs) {
      const ctx = this.ctx;
      const p = this._makeProjector(w, h, 53, 1.0);

      // Soft studio pedestal shadow on desk Z=0
      const shC = p(0, 2, 0);
      ctx.save();
      const grad = ctx.createRadialGradient(shC.x, shC.y, 12 * shC.scale, shC.x, shC.y, 64 * shC.scale);
      grad.addColorStop(0, 'rgba(18, 36, 40, 0.24)');
      grad.addColorStop(0.65, 'rgba(18, 36, 40, 0.08)');
      grad.addColorStop(1, 'rgba(18, 36, 40, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.ellipse(shC.x, shC.y, 62 * shC.scale, 22 * shC.scale, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();

      // Collect pedestal P04 + Cream Shell (P01+P02) + Sage Rear Lid (P03)
      const faces = [];
      const pedestalFaces = this._getCylinderFaces([0, 0], 49, 0, 12, '#3A3F47', 1.0, p, 24);
      faces.push(...pedestalFaces);

      // Slight chamfered neck collar connecting stand to shell
      const neckFaces = this._getCylinderFaces([0, 0], 28, 10, 14, '#2A2E35', 1.0, p, 18);
      faces.push(...neckFaces);

      // Main Cream Body (P01 + P02 combined outer shell -44..44, -40..35, 12..104)
      faces.push(...this._getBoxFaces([-44, -40, 12], [44, 35, 104], '#F3EAD8', 1.0, p, { stroke: 'rgba(145, 128, 104, 0.35)', lineWidth: 1.2 }));

      // Rear Sage Green Lid (P03: -44..44, 35..40, 12..104)
      faces.push(...this._getBoxFaces([-44, 35, 12], [44, 40, 104], '#7FA68A', 1.0, p, { stroke: 'rgba(65, 96, 74, 0.45)', lineWidth: 1.2 }));

      faces.sort((a, b) => b.depth - a.depth);
      for (const f of faces) {
        ctx.beginPath();
        ctx.moveTo(f.pts[0].x, f.pts[0].y);
        for (let i = 1; i < f.pts.length; i += 1) {
          ctx.lineTo(f.pts[i].x, f.pts[i].y);
        }
        ctx.closePath();
        ctx.fillStyle = f.fill;
        ctx.fill();
        if (f.stroke) {
          ctx.strokeStyle = f.stroke;
          ctx.lineWidth = f.lineWidth || 1;
          ctx.stroke();
        }
      }

      // Top BOOT / RST pinholes when top face is visible
      if (this.pitchDeg > 4) {
        for (const bx of [-8.5, 8.5]) {
          const hp = p(bx, 30, 104.2);
          ctx.fillStyle = '#2d333b';
          ctx.beginPath();
          ctx.ellipse(hp.x, hp.y, 1.5 * hp.scale, 1.1 * hp.scale, 0, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // Determine front-facing vs rear-facing visibility
      const yawRad = (this.yawDeg * Math.PI) / 180;
      const frontFacing = Math.cos(yawRad) > 0.08;
      const rearFacing = Math.cos(yawRad) < -0.08;

      if (frontFacing) {
        // Dark glass visor bezel on front face (Y = -40.2)
        const bzTL = p(-28, -40.2, 69);
        const bzTR = p(28, -40.2, 69);
        const bzBR = p(28, -40.2, 23);
        const bzBL = p(-28, -40.2, 23);

        ctx.save();
        ctx.beginPath();
        ctx.moveTo(bzTL.x, bzTL.y);
        ctx.lineTo(bzTR.x, bzTR.y);
        ctx.lineTo(bzBR.x, bzBR.y);
        ctx.lineTo(bzBL.x, bzBL.y);
        ctx.closePath();
        ctx.fillStyle = '#141920';
        ctx.fill();
        ctx.strokeStyle = '#2a313b';
        ctx.lineWidth = 2.2;
        ctx.stroke();
        ctx.restore();

        // Crisp 240x240 LCD active screen mapped inside visor
        const lcdTL = p(-23.5, -40.35, 64.5);
        const lcdTR = p(23.5, -40.35, 64.5);
        const lcdBR = p(23.5, -40.35, 27.5);
        const lcdBL = p(-23.5, -40.35, 27.5);
        this._drawTexturedQuad(lcdCanvas, lcdTL, lcdTR, lcdBR, lcdBL);

        // Subtle glass specular diagonal sheen on visor
        ctx.save();
        ctx.beginPath();
        ctx.moveTo(bzTL.x, bzTL.y);
        ctx.lineTo(lerp(bzTL.x, bzTR.x, 0.42), lerp(bzTL.y, bzTR.y, 0.42));
        ctx.lineTo(lerp(bzTL.x, bzBL.x, 0.38), lerp(bzTL.y, bzBL.y, 0.38));
        ctx.closePath();
        ctx.fillStyle = 'rgba(255, 255, 255, 0.06)';
        ctx.fill();
        ctx.restore();

        // Forehead OV2640 Camera Lens (Z = 82 mm)
        const camP = p(0, -40.3, 82);
        const camR = 6.5 * camP.scale;
        ctx.save();
        // Outer metallic ring
        ctx.fillStyle = '#252a32';
        ctx.beginPath();
        ctx.ellipse(camP.x, camP.y, camR * Math.cos(yawRad), camR, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = '#586270';
        ctx.lineWidth = 1.4;
        ctx.stroke();

        // Inner glass lens
        ctx.fillStyle = this.cameraFaultOff ? '#2b161b' : '#0f1722';
        ctx.beginPath();
        ctx.ellipse(camP.x, camP.y, camR * 0.64 * Math.cos(yawRad), camR * 0.64, 0, 0, Math.PI * 2);
        ctx.fill();

        // Lens highlight / capture-on-demand glint
        if (this.cameraCapturing) {
          ctx.strokeStyle = '#3ef0ff';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.ellipse(camP.x, camP.y, camR * 1.15 * Math.cos(yawRad), camR * 1.15, 0, 0, Math.PI * 2);
          ctx.stroke();
        }
        ctx.fillStyle = this.cameraEnabled ? 'rgba(65, 230, 255, 0.55)' : 'rgba(180, 210, 240, 0.28)';
        ctx.beginPath();
        ctx.ellipse(camP.x - camR * 0.22 * Math.cos(yawRad), camP.y - camR * 0.22, camR * 0.22 * Math.cos(yawRad), camR * 0.22, 0, 0, Math.PI * 2);
        ctx.fill();

        // INMP441 Mic acoustic port at Z = 95.5 mm
        const micP = p(0, -40.3, 95.5);
        const micR = 1.7 * micP.scale;
        ctx.fillStyle = this.micActive ? '#22e6ff' : '#2f353d';
        ctx.beginPath();
        ctx.ellipse(micP.x, micP.y, micR * Math.cos(yawRad), micR, 0, 0, Math.PI * 2);
        ctx.fill();

        // Front Status LED indicator (Z = 17.5 mm)
        const ledP = p(0, -40.3, 17.5);
        const ledCol = this._getLedColor();
        const pulse = 0.72 + 0.28 * Math.sin(nowMs * 0.006);
        ctx.shadowColor = ledCol;
        ctx.shadowBlur = 10 * pulse;
        ctx.fillStyle = ledCol;
        ctx.beginPath();
        ctx.ellipse(ledP.x, ledP.y, 2.2 * ledP.scale * Math.cos(yawRad), 2.2 * ledP.scale, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      if (rearFacing) {
        const cosAbs = Math.abs(Math.cos(yawRad));
        // Dual USB-C recess (Z = 73.5)
        const usbTL = p(-13, 40.25, 78.7);
        const usbTR = p(13, 40.25, 78.7);
        const usbBR = p(13, 40.25, 68.2);
        const usbBL = p(-13, 40.25, 68.2);
        ctx.save();
        ctx.beginPath();
        ctx.moveTo(usbTL.x, usbTL.y);
        ctx.lineTo(usbTR.x, usbTR.y);
        ctx.lineTo(usbBR.x, usbBR.y);
        ctx.lineTo(usbBL.x, usbBL.y);
        ctx.closePath();
        ctx.fillStyle = '#252b31';
        ctx.fill();

        for (const ux of [-6, 6]) {
          const up = p(ux, 40.35, 73.5);
          ctx.fillStyle = '#111519';
          ctx.strokeStyle = '#9aa4b0';
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.roundRect(up.x - 4.4 * up.scale * cosAbs, up.y - 1.8 * up.scale, 8.8 * up.scale * cosAbs, 3.6 * up.scale, 2);
          ctx.fill();
          ctx.stroke();
        }

        // Speaker 3525 grille dots (Z = 22..47)
        ctx.fillStyle = '#2b3830';
        for (let gz = 25; gz <= 44; gz += 4.5) {
          for (let gx = -13; gx <= 13; gx += 4.5) {
            const gp = p(gx, 40.25, gz);
            ctx.beginPath();
            ctx.ellipse(gp.x, gp.y, 1.35 * gp.scale * cosAbs, 1.35 * gp.scale, 0, 0, Math.PI * 2);
            ctx.fill();
          }
        }

        // Corner M3 screws on sage lid
        ctx.fillStyle = '#b4bec4';
        for (const [sx, sz] of [[-35, 96], [35, 96], [-35, 20], [35, 20]]) {
          const sp = p(sx, 40.25, sz);
          ctx.beginPath();
          ctx.ellipse(sp.x, sp.y, 2.2 * sp.scale * cosAbs, 2.2 * sp.scale, 0, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      }
    }

    _renderExplodedMode(w, h, lcdCanvas) {
      const ctx = this.ctx;
      const t = this.explodeProgress;
      const p = this._makeProjector(w, h, 50, 0.72);
      const parts = this.scene3d.parts || FALLBACK_SCENE_3D.parts;
      const keepouts = this.scene3d.keepout_zones || [];

      const faces = [];
      const callouts = [];

      // Render translucent keep-out zones gently
      for (const kz of keepouts) {
        const off = kz.exploded_offset_mm || [0, 0, 0];
        const min = [
          kz.bounds_mm.min[0] + off[0] * t,
          kz.bounds_mm.min[1] + off[1] * t,
          kz.bounds_mm.min[2] + off[2] * t,
        ];
        const max = [
          kz.bounds_mm.max[0] + off[0] * t,
          kz.bounds_mm.max[1] + off[1] * t,
          kz.bounds_mm.max[2] + off[2] * t,
        ];
        faces.push(...this._getBoxFaces(min, max, kz.color_hex || '#E53935', 0.14, p, { dashed: true, doubleSided: false }));
      }

      let lcdRectPts = null;

      for (const part of parts) {
        const off = part.exploded_offset_mm || [0, 0, 0];
        const dx = off[0] * t;
        const dy = off[1] * t;
        const dz = off[2] * t;
        const isSelected = this.selectedPartId === part.bom_id;
        const bomMeta = this.bomOverlay[part.bom_id];
        const isMissing = (bomMeta && bomMeta.verification_tier === 'MISSING_HARDWARE') || part.bom_id === 'P10';

        const opacity = part.bom_id === 'P02' ? 0.42 : (part.opacity || 0.92);
        const strokeCol = isSelected ? '#00b894' : isMissing ? '#ff7043' : undefined;

        if (part.shape === 'cylinder') {
          const r = (part.size_mm[0] || 98) * 0.5;
          const zMin = part.bounds_mm.min[2] + dz;
          const zMax = part.bounds_mm.max[2] + dz;
          faces.push(...this._getCylinderFaces([part.center_mm[0] + dx, part.center_mm[1] + dy], r, zMin, zMax, part.color_hex, opacity, p, 20));
        } else {
          const min = [
            part.bounds_mm.min[0] + dx,
            part.bounds_mm.min[1] + dy,
            part.bounds_mm.min[2] + dz,
          ];
          const max = [
            part.bounds_mm.max[0] + dx,
            part.bounds_mm.max[1] + dy,
            part.bounds_mm.max[2] + dz,
          ];
          faces.push(...this._getBoxFaces(min, max, part.color_hex, opacity, p, {
            dashed: isMissing,
            stroke: strokeCol,
            lineWidth: isSelected ? 2.2 : isMissing ? 1.5 : 1.0,
            bom_id: part.bom_id,
            part: part,
          }));

          if (part.bom_id === 'P05') {
            const fy = min[1] - 0.3;
            lcdRectPts = {
              tl: p(-13.8, fy, 61.8),
              tr: p(13.8, fy, 61.8),
              br: p(13.8, fy, 34.2),
              bl: p(-13.8, fy, 34.2),
              depth: p(0, fy, 48).depth,
            };
          }
        }

        const cPos = p(part.center_mm[0] + dx, part.center_mm[1] + dy, part.center_mm[2] + dz);
        callouts.push({
          bom_id: part.bom_id,
          name_vi: part.name_vi,
          isMissing: isMissing,
          isSelected: isSelected,
          anchorX: cPos.x,
          anchorY: cPos.y,
          depth: cPos.depth,
          part: part,
        });
      }

      faces.sort((a, b) => b.depth - a.depth);

      let lcdDrawn = false;
      for (const f of faces) {
        if (!lcdDrawn && lcdRectPts && f.depth < lcdRectPts.depth && Math.cos((this.yawDeg * Math.PI) / 180) > 0.05) {
          this._drawTexturedQuad(lcdCanvas, lcdRectPts.tl, lcdRectPts.tr, lcdRectPts.br, lcdRectPts.bl);
          lcdDrawn = true;
        }
        ctx.save();
        ctx.beginPath();
        ctx.moveTo(f.pts[0].x, f.pts[0].y);
        for (let i = 1; i < f.pts.length; i += 1) ctx.lineTo(f.pts[i].x, f.pts[i].y);
        ctx.closePath();
        ctx.fillStyle = f.fill;
        ctx.fill();
        if (f.dashed) ctx.setLineDash([4, 3]);
        ctx.strokeStyle = f.stroke;
        ctx.lineWidth = f.lineWidth || 1;
        ctx.stroke();
        ctx.restore();
      }
      if (!lcdDrawn && lcdRectPts && Math.cos((this.yawDeg * Math.PI) / 180) > 0.05) {
        this._drawTexturedQuad(lcdCanvas, lcdRectPts.tl, lcdRectPts.tr, lcdRectPts.br, lcdRectPts.bl);
      }

      // Clean BOM P01..P10 callout badges arranged neatly without overlapping center
      this.partHitboxes = [];
      const pad = 12;
      const rightSlots = [];
      const leftSlots = [];
      for (const co of callouts) {
        if (co.anchorX >= w * 0.5) rightSlots.push(co);
        else leftSlots.push(co);
      }
      leftSlots.sort((a, b) => a.anchorY - b.anchorY);
      rightSlots.sort((a, b) => a.anchorY - b.anchorY);

      const drawCalloutGroup = (group, isRight) => {
        const count = group.length;
        if (count === 0) return;
        const startY = Math.max(24, h * 0.12);
        const endY = Math.min(h - 24, h * 0.88);
        const step = count > 1 ? (endY - startY) / (count - 1) : 0;

        group.forEach((co, idx) => {
          const ly = count === 1 ? h * 0.5 : startY + idx * step;
          const lx = isRight ? w - pad - 42 : pad + 42;
          ctx.save();
          ctx.strokeStyle = co.isSelected ? '#00b894' : co.isMissing ? '#ff7043' : 'rgba(42, 68, 72, 0.45)';
          ctx.lineWidth = co.isSelected ? 1.8 : 1.0;
          ctx.beginPath();
          ctx.moveTo(co.anchorX, co.anchorY);
          ctx.lineTo(lx + (isRight ? -24 : 24), ly);
          ctx.lineTo(lx, ly);
          ctx.stroke();

          ctx.fillStyle = co.isSelected ? '#00b894' : co.isMissing ? '#fff0ec' : 'rgba(255, 255, 255, 0.92)';
          ctx.strokeStyle = co.isSelected ? '#008c6f' : co.isMissing ? '#e65100' : '#9bb3b0';
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.roundRect(lx - 22, ly - 10, 44, 20, 10);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = co.isSelected ? '#ffffff' : co.isMissing ? '#c62828' : '#1b3a3e';
          ctx.font = 'bold 10px ui-monospace, monospace';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(co.bom_id, lx, ly + 0.5);
          ctx.restore();

          this.partHitboxes.push({ bom_id: co.bom_id, x: lx, y: ly, r: 24 });
        });
      };

      drawCalloutGroup(leftSlots, false);
      drawCalloutGroup(rightSlots, true);

      // Selected part info toast at bottom
      if (this.selectedPartId) {
        const part = parts.find((x) => x.bom_id === this.selectedPartId);
        if (part) {
          const sz = part.size_mm || [0, 0, 0];
          const msg = `${part.bom_id}: ${part.name_vi} (${sz[0]}×${sz[1]}×${sz[2]} mm)`;
          ctx.save();
          ctx.fillStyle = 'rgba(18, 28, 34, 0.88)';
          ctx.beginPath();
          ctx.roundRect(14, h - 34, w - 28, 24, 12);
          ctx.fill();
          ctx.fillStyle = '#e5fbf5';
          ctx.font = '11px system-ui, sans-serif';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText(msg.slice(0, 74), w * 0.5, h - 22);
          ctx.restore();
        }
      }
    }

    _renderLcdMode(w, h, lcdCanvas) {
      const ctx = this.ctx;
      const size = Math.min(w, h) * 0.82;
      const x0 = (w - size) * 0.5;
      const y0 = (h - size) * 0.5;
      const pad = 12;

      // Clean hardware TFT carrier bezel
      ctx.save();
      ctx.fillStyle = '#181e26';
      ctx.shadowColor = 'rgba(18, 35, 42, 0.22)';
      ctx.shadowBlur = 24;
      ctx.beginPath();
      ctx.roundRect(x0 - pad, y0 - pad, size + pad * 2, size + pad * 2, 18);
      ctx.fill();
      ctx.restore();

      ctx.save();
      ctx.beginPath();
      ctx.roundRect(x0, y0, size, size, 10);
      ctx.clip();
      ctx.imageSmoothingEnabled = size > 320 ? false : true;
      ctx.drawImage(lcdCanvas, x0, y0, size, size);
      ctx.restore();

      ctx.save();
      ctx.strokeStyle = 'rgba(255,255,255,0.14)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.roundRect(x0, y0, size, size, 10);
      ctx.stroke();

      ctx.fillStyle = 'rgba(25, 48, 54, 0.72)';
      ctx.font = '600 11px ui-monospace, monospace';
      ctx.textAlign = 'center';
      ctx.fillText('ST7789 1.54" · 240×240 RGB565 · SPI 40 MHz', w * 0.5, y0 + size + pad + 18);
      ctx.restore();
    }

    render(lcdCanvas, nowMs) {
      this._resizeCanvasIfNeeded();
      const now = nowMs !== undefined ? nowMs : performance.now();

      if (!this.dragging) {
        const diffYaw = wrapDeg(this.targetYawDeg - this.yawDeg);
        this.yawDeg = wrapDeg(this.yawDeg + diffYaw * 0.16);
        this.pitchDeg = lerp(this.pitchDeg, this.targetPitchDeg, 0.16);
      }
      const targetExplode = this.viewMode === 'exploded' ? 1.0 : 0.0;
      this.explodeProgress = lerp(this.explodeProgress, targetExplode, 0.14);

      const w = this.canvas.width;
      const h = this.canvas.height;
      const ctx = this.ctx;
      ctx.clearRect(0, 0, w, h);

      if (this.viewMode === 'lcd') {
        this._renderLcdMode(w, h, lcdCanvas);
      } else if (this.viewMode === 'exploded' || this.explodeProgress > 0.04) {
        this._renderExplodedMode(w, h, lcdCanvas);
      } else {
        this._renderRobotMode(w, h, lcdCanvas, now);
      }
    }
  }

  root.RobotStageRenderer = RobotStageRenderer;
})(typeof window !== 'undefined' ? window : globalThis);
