/**
 * Privacy-first Audio I/O & Optional Device Manager for KhanhChos Xiaozhi Simulator.
 *
 * - Plays server /samples/*.wav via Web Audio API + AnalyserNode for live RMS mouth sync.
 * - Falls back smoothly to server RMS envelope if AudioContext is blocked/headless.
 * - Respects MAX98357A missing simulation (noAmp=true mutes audio output immediately).
 * - PC Mic and PC Webcam are STRICTLY OFF by default (opt-in only), handle permission
 *   rejections gracefully without uncaught errors, and expose explicit track.stop() cleanup.
 */
(function (root) {
  'use strict';

  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  class AudioIOManager {
    constructor() {
      this.audioCtx = null;
      this.analyser = null;
      this.gainNode = null;
      this.bufferCache = new Map();

      this.activeSource = null;
      this.activeTurnId = null;
      this.activeUrl = null;
      this.isPlaying = false;
      this.noAmp = false;

      // Envelope fallback when Web Audio playback is unavailable/suspended
      this.envFrames = [];
      this.envFrameMs = 60;
      this.envStartMs = 0;
      this.envActive = false;
      this._timeDomainBuf = null;

      // Opt-in PC Mic
      this.micStatus = 'off'; // 'off' | 'requesting' | 'active' | 'denied' | 'unavailable'
      this.micError = '';
      this.micStream = null;
      this.micSource = null;
      this.micAnalyser = null;
      this._micTimeBuf = null;

      // Opt-in PC Webcam
      this.camStatus = 'off'; // 'off' | 'requesting' | 'active' | 'denied' | 'unavailable'
      this.camError = '';
      this.camStream = null;
      this.camVideoEl = null;

      this._micReqSeq = 0;
      this._camReqSeq = 0;

      this.onDeviceStateChange = null;
      this._playNonce = 0;

      if (typeof window !== 'undefined') {
        window.addEventListener('pagehide', () => this.releaseAllDevices());
        window.addEventListener('beforeunload', () => this.releaseAllDevices());
      }
    }

    _notifyDeviceChange() {
      if (typeof this.onDeviceStateChange === 'function') {
        this.onDeviceStateChange({
          micStatus: this.micStatus,
          micError: this.micError,
          camStatus: this.camStatus,
          camError: this.camError,
        });
      }
    }

    _ensureAudioContext() {
      const AC = typeof window !== 'undefined' ? (window.AudioContext || window.webkitAudioContext) : null;
      if (!AC) return null;
      if (!this.audioCtx) {
        try {
          this.audioCtx = new AC();
          this.analyser = this.audioCtx.createAnalyser();
          this.analyser.fftSize = 256;
          this.analyser.smoothingTimeConstant = 0.65;
          this.gainNode = this.audioCtx.createGain();
          this.gainNode.gain.value = this.noAmp ? 0 : 0.9;
          this.analyser.connect(this.gainNode);
          this.gainNode.connect(this.audioCtx.destination);
          this._timeDomainBuf = new Float32Array(this.analyser.fftSize);
        } catch (_err) {
          this.audioCtx = null;
          return null;
        }
      }
      if (this.audioCtx && this.audioCtx.state === 'suspended') {
        this.audioCtx.resume().catch(() => {});
      }
      return this.audioCtx;
    }

    setNoAmp(flag) {
      this.noAmp = Boolean(flag);
      if (this.gainNode && this.audioCtx) {
        try {
          this.gainNode.gain.setValueAtTime(this.noAmp ? 0 : 0.9, this.audioCtx.currentTime);
        } catch (_err) {}
      }
      if (this.noAmp) {
        this.stopPlayback();
      }
    }

    stopPlayback() {
      this._playNonce += 1;
      if (this.activeSource) {
        try {
          this.activeSource.onended = null;
          this.activeSource.stop();
          this.activeSource.disconnect();
        } catch (_err) {}
        this.activeSource = null;
      }
      this.isPlaying = false;
      this.envActive = false;
      this.envFrames = [];
      this.activeTurnId = null;
      this.activeUrl = null;
    }

    async _fetchDecodedAudio(url) {
      const ctx = this._ensureAudioContext();
      if (!ctx) return null;
      if (this.bufferCache.has(url)) {
        return this.bufferCache.get(url);
      }
      try {
        const resp = await fetch(url);
        if (!resp.ok) return null;
        const ab = await resp.arrayBuffer();
        const decoded = await ctx.decodeAudioData(ab.slice(0));
        this.bufferCache.set(url, decoded);
        return decoded;
      } catch (_err) {
        return null;
      }
    }

    async playSampleWav(url, options) {
      const opts = options || {};
      const turnId = opts.turnId !== undefined ? opts.turnId : null;
      const sentenceIndex = opts.sentenceIndex || 0;
      const rmsEnv = Array.isArray(opts.rmsEnvelope) ? opts.rmsEnvelope : [];
      const frameMs = Number(opts.frameDurationMs) || 60;
      const noAmp = opts.noAmp !== undefined ? Boolean(opts.noAmp) : this.noAmp;

      if (noAmp) {
        this.stopPlayback();
        return { played: false, reason: 'no_amp' };
      }

      // If same turn & same WAV already playing (multi-sentence response), don't restart audio
      if (turnId !== null && turnId === this.activeTurnId && url === this.activeUrl && (this.isPlaying || this.envActive)) {
        if (sentenceIndex > 0 && rmsEnv.length > 0 && this.envActive) {
          this.envFrames = this.envFrames.concat(rmsEnv);
        }
        return { played: true, reused: true };
      }

      this.stopPlayback();
      const myNonce = this._playNonce;
      this.activeTurnId = turnId;
      this.activeUrl = url;

      // Always arm fallback RMS envelope so mouth animation stays alive even in headless/autoplay-blocked contexts
      if (rmsEnv.length > 0) {
        this.envFrames = rmsEnv.slice();
        this.envFrameMs = frameMs;
        this.envStartMs = performance.now();
        this.envActive = true;
      }

      if (!url) {
        return { played: false, reason: 'no_url' };
      }

      const ctx = this._ensureAudioContext();
      if (!ctx) {
        return { played: false, fallbackEnvelope: true };
      }

      const buffer = await this._fetchDecodedAudio(url);
      if (myNonce !== this._playNonce || this.noAmp) {
        return { played: false, reason: 'aborted' };
      }
      if (!buffer) {
        return { played: false, fallbackEnvelope: true };
      }

      try {
        if (ctx.state === 'suspended') {
          await ctx.resume().catch(() => {});
        }
        if (myNonce !== this._playNonce || this.noAmp) {
          return { played: false, reason: 'aborted' };
        }
        const src = ctx.createBufferSource();
        src.buffer = buffer;
        src.connect(this.analyser);
        src.onended = () => {
          if (this.activeSource === src) {
            this.activeSource = null;
            this.isPlaying = false;
            this.envActive = false;
          }
          if (typeof opts.onEnd === 'function') {
            opts.onEnd();
          }
        };
        this.activeSource = src;
        this.isPlaying = true;
        src.start(0);
        return { played: true, method: 'webaudio' };
      } catch (_err) {
        this.isPlaying = false;
        return { played: false, fallbackEnvelope: true };
      }
    }

    getRms() {
      if (this.noAmp) return 0;

      if (this.isPlaying && this.analyser && this.audioCtx && this.audioCtx.state === 'running' && this._timeDomainBuf) {
        try {
          this.analyser.getFloatTimeDomainData(this._timeDomainBuf);
          let sumSq = 0;
          const n = this._timeDomainBuf.length;
          for (let i = 0; i < n; i += 1) {
            const v = this._timeDomainBuf[i];
            sumSq += v * v;
          }
          const rms = Math.sqrt(sumSq / n);
          if (rms > 0.002) {
            return clamp(rms * 2.2, 0, 1);
          }
        } catch (_err) {}
      }

      if (this.envActive && this.envFrames.length > 0) {
        const elapsed = performance.now() - this.envStartMs;
        const idx = Math.floor(elapsed / this.envFrameMs);
        if (idx >= 0 && idx < this.envFrames.length) {
          return clamp(Number(this.envFrames[idx]) || 0, 0, 1);
        }
        if (idx >= this.envFrames.length && !this.isPlaying) {
          this.envActive = false;
        }
      }

      return 0;
    }

    getMicRms() {
      if (this.micStatus !== 'active' || !this.micAnalyser || !this._micTimeBuf) {
        return 0;
      }
      try {
        this.micAnalyser.getFloatTimeDomainData(this._micTimeBuf);
        let sumSq = 0;
        const n = this._micTimeBuf.length;
        for (let i = 0; i < n; i += 1) {
          const v = this._micTimeBuf[i];
          sumSq += v * v;
        }
        return clamp(Math.sqrt(sumSq / n) * 3.0, 0, 1);
      } catch (_err) {
        return 0;
      }
    }

    _stopMediaStream(stream) {
      if (!stream) return;
      try {
        const tracks = stream.getTracks();
        for (let i = 0; i < tracks.length; i += 1) {
          tracks[i].stop();
        }
      } catch (_err) {}
    }

    async enableMic() {
      if (this.micStatus === 'active' && this.micStream) {
        return { ok: true, status: this.micStatus };
      }
      if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== 'function') {
        this.micStatus = 'unavailable';
        this.micError = 'Trình duyệt không hỗ trợ getUserMedia (hoặc cần HTTPS/localhost).';
        this._notifyDeviceChange();
        return { ok: false, status: this.micStatus, message: this.micError };
      }

      const reqSeq = ++this._micReqSeq;
      this.micStatus = 'requesting';
      this.micError = '';
      this._notifyDeviceChange();

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
          video: false,
        });
        if (reqSeq !== this._micReqSeq) {
          this._stopMediaStream(stream);
          return { ok: false, cancelled: true, status: this.micStatus, message: 'Yêu cầu Mic đã bị hủy.' };
        }
        this._stopMediaStream(this.micStream);
        this.micStream = stream;
        const ctx = this._ensureAudioContext();
        if (ctx) {
          this.micSource = ctx.createMediaStreamSource(stream);
          this.micAnalyser = ctx.createAnalyser();
          this.micAnalyser.fftSize = 256;
          this.micSource.connect(this.micAnalyser);
          this._micTimeBuf = new Float32Array(this.micAnalyser.fftSize);
        }
        this.micStatus = 'active';
        this._notifyDeviceChange();
        return { ok: true, status: 'active' };
      } catch (err) {
        if (reqSeq !== this._micReqSeq) {
          return { ok: false, cancelled: true, status: this.micStatus, message: 'Yêu cầu Mic đã bị hủy.' };
        }
        const name = (err && err.name) || '';
        if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
          this.micStatus = 'denied';
          this.micError = 'Từ chối quyền Mic (người dùng hoặc chính sách trình duyệt).';
        } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
          this.micStatus = 'unavailable';
          this.micError = 'Không tìm thấy thiết bị microphone trên PC.';
        } else {
          this.micStatus = 'denied';
          this.micError = 'Không thể mở Mic PC: ' + ((err && err.message) || name || 'Lỗi thiết bị');
        }
        this._notifyDeviceChange();
        return { ok: false, status: this.micStatus, message: this.micError };
      }
    }

    disableMic() {
      this._micReqSeq += 1;
      if (this.micSource) {
        try { this.micSource.disconnect(); } catch (_err) {}
        this.micSource = null;
      }
      if (this.micAnalyser) {
        try { this.micAnalyser.disconnect(); } catch (_err) {}
        this.micAnalyser = null;
      }
      this._stopMediaStream(this.micStream);
      this.micStream = null;
      this._micTimeBuf = null;
      this.micStatus = 'off';
      this.micError = '';
      this._notifyDeviceChange();
    }

    async enableCamera(videoEl) {
      if (this.camStatus === 'active' && this.camStream) {
        return { ok: true, status: 'active' };
      }
      if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== 'function') {
        this.camStatus = 'unavailable';
        this.camError = 'Trình duyệt không hỗ trợ getUserMedia cho Camera.';
        this._notifyDeviceChange();
        return { ok: false, status: this.camStatus, message: this.camError };
      }

      const reqSeq = ++this._camReqSeq;
      this.camStatus = 'requesting';
      this.camError = '';
      this._notifyDeviceChange();

      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { width: { ideal: 320 }, height: { ideal: 240 }, facingMode: 'user' },
          audio: false,
        });
        if (reqSeq !== this._camReqSeq) {
          this._stopMediaStream(stream);
          return { ok: false, cancelled: true, status: this.camStatus, message: 'Yêu cầu Camera đã bị hủy.' };
        }
        this._stopMediaStream(this.camStream);
        this.camStream = stream;
        this.camVideoEl = videoEl || null;
        if (this.camVideoEl) {
          this.camVideoEl.srcObject = stream;
          await this.camVideoEl.play().catch(() => {});
          if (reqSeq !== this._camReqSeq) {
            this._stopMediaStream(stream);
            if (this.camStream === stream) this.camStream = null;
            try {
              if (this.camVideoEl.srcObject === stream) {
                this.camVideoEl.srcObject = null;
              }
            } catch (_err) {}
            return { ok: false, cancelled: true, status: this.camStatus, message: 'Yêu cầu Camera đã bị hủy.' };
          }
        }
        this.camStatus = 'active';
        this._notifyDeviceChange();
        return { ok: true, status: 'active' };
      } catch (err) {
        if (reqSeq !== this._camReqSeq) {
          return { ok: false, cancelled: true, status: this.camStatus, message: 'Yêu cầu Camera đã bị hủy.' };
        }
        const name = (err && err.name) || '';
        if (name === 'NotAllowedError' || name === 'PermissionDeniedError') {
          this.camStatus = 'denied';
          this.camError = 'Từ chối quyền Camera PC.';
        } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
          this.camStatus = 'unavailable';
          this.camError = 'Không tìm thấy Webcam trên PC.';
        } else {
          this.camStatus = 'denied';
          this.camError = 'Không thể mở Camera PC: ' + ((err && err.message) || name || 'Lỗi thiết bị');
        }
        this._notifyDeviceChange();
        return { ok: false, status: this.camStatus, message: this.camError };
      }
    }

    disableCamera() {
      this._camReqSeq += 1;
      this._stopMediaStream(this.camStream);
      this.camStream = null;
      if (this.camVideoEl) {
        try { this.camVideoEl.srcObject = null; } catch (_err) {}
      }
      this.camStatus = 'off';
      this.camError = '';
      this._notifyDeviceChange();
    }

    captureWebcamSnapshot() {
      if (this.camStatus !== 'active' || !this.camVideoEl || this.camVideoEl.readyState < 2) {
        return null;
      }
      const c = document.createElement('canvas');
      c.width = 320;
      c.height = 240;
      const ctx = c.getContext('2d');
      ctx.drawImage(this.camVideoEl, 0, 0, 320, 240);
      return c.toDataURL('image/png');
    }

    releaseAllDevices() {
      this.disableMic();
      this.disableCamera();
    }
  }

  root.AudioIOManager = AudioIOManager;
})(typeof window !== 'undefined' ? window : globalThis);
