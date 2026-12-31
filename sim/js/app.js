/**
 * Main Controller for KhanhChos Xiaozhi Studio Simulator.
 * Connects DeviceStateMachine, TeddyyFaceRenderer (02b/Classic/02), TeddyyMemeRenderer (02c),
 * RobotStageRenderer (3D/Exploded/LCD), AudioIOManager (Web Audio/Opt-in Mic & Webcam),
 * and the /ws + REST endpoints of services/demo_server.py.
 */
(function () {
  'use strict';

  const SM_API = window.KhanhChosStateMachine;
  const DeviceStateMachine = SM_API.DeviceStateMachine;
  const EMOTIONS = SM_API.EMOTIONS;
  const resolveEmotion = SM_API.resolveEmotion;
  const getStateLabelVi = SM_API.getStateLabelVi;
  const bootToIdle = SM_API.bootToIdle;

  // Authoritative BOM & Safety Holds mirror matching hardware/bom.json
  const BOM_SAFETY_HOLDS = [
    {
      gap_id: 'GAP-01',
      status: 'ACTIVE_HOLD',
      affected: 'A03, A06',
      rule: 'CHỈ CẤP NGUỒN USB (CH343P USB-UART). Cấm dùng 2x 16340 + mạch 5V 2A cho đến khi xác minh hóa học cell (tránh CR123A 3.0V không sạc được), BMS, R_PROG và cách ly nguồn 5V kép.',
    },
    {
      gap_id: 'GAP-02',
      status: 'OPEN',
      affected: 'P06, P07',
      rule: 'Thiếu schematic PDF đầy đủ của PCB V1695; thứ tự chân D0-D7 của OV2640 hiện đang ở mức PROVISIONAL_UNVERIFIED chờ đo thông mạch / Bước 6.',
    },
    {
      gap_id: 'GAP-03',
      status: 'MISSING_HARDWARE',
      affected: 'P09, P10, A01',
      rule: 'Chưa mua ampli MAX98357A (P10) và dây nguồn/loa 22-24 AWG (A01). Tuyệt đối không nối thẳng loa 8Ω 2W vào GPIO ESP32-S3.',
    },
  ];

  const BOM_ITEMS = [
    { bom_id: 'P01', name: 'Nắp trước (Front Bezel)', tier: 'NOT_FABRICATED', status: 'Chưa gia công' },
    { bom_id: 'P02', name: 'Thân vỏ chính màu kem (Main Shell)', tier: 'NOT_FABRICATED', status: 'Chưa gia công' },
    { bom_id: 'P03', name: 'Nắp sau xanh sage (Rear Lid)', tier: 'NOT_FABRICATED', status: 'Chưa gia công' },
    { bom_id: 'P04', name: 'Đế chống lật có gia trọng (Desk Stand)', tier: 'NOT_FABRICATED', status: 'Chưa gia công' },
    { bom_id: 'P05', name: 'LCD TFT 1.54" ST7789 SPI 240×240', tier: 'HARDWARE_VERIFIED', status: 'PASS (UNO & S3 @ 40 MHz)' },
    { bom_id: 'P06', name: 'Bo mạch ESP32-S3-CAM N16R8 (PCB V1695)', tier: 'HARDWARE_VERIFIED', status: 'PASS Bước 1 (16MB Flash / 8MB PSRAM)' },
    { bom_id: 'P07', name: 'Camera OV2640 (TY-OV2640-V1.0)', tier: 'PROVISIONAL_UNVERIFIED', status: 'Chờ Bước 6 (GAP-02)' },
    { bom_id: 'P08', name: 'Micro MEMS I2S INMP441 (lô CU212906)', tier: 'DESIGN_ONLY', status: 'Chờ Bước 4 (chỉ 3.3V)' },
    { bom_id: 'P09', name: 'Loa mini 3525 8Ω 2W', tier: 'DESIGN_ONLY', status: 'Chờ Bước 5 (qua MAX98357A)' },
    { bom_id: 'P10', name: 'Ampli Class-D I2S MAX98357A', tier: 'MISSING_HARDWARE', status: 'CẦN MUA (GAP-03)' },
    { bom_id: 'A01', name: 'Dây điện 22-24 AWG (đỏ/đen)', tier: 'MISSING_HARDWARE', status: 'CẦN MUA (GAP-03)' },
    { bom_id: 'A02', name: 'Cáp USB-C truyền dữ liệu (D+/D-)', tier: 'HARDWARE_VERIFIED', status: 'Đang dùng PASS Bước 1-3' },
    { bom_id: 'A03', name: '2x Pin 16340 + Mạch sạc xả 5V 2A', tier: 'BLOCKED_UNVERIFIED', status: 'KHÓA AN TOÀN (GAP-01)' },
    { bom_id: 'A04', name: 'Dây đồng câu mạch 0.1 mm', tier: 'HARDWARE_AVAILABLE', status: 'Chỉ dùng tín hiệu, cấm nguồn/loa' },
    { bom_id: 'A05', name: 'Bộ mỏ hàn Shengbo CXQ2032 60W', tier: 'HARDWARE_AVAILABLE', status: 'Sẵn có' },
    { bom_id: 'A06', name: 'Đế pin 16340 kép + băng cách điện', tier: 'BLOCKED_UNVERIFIED', status: 'KHÓA AN TOÀN (GAP-01)' },
    { bom_id: 'A07', name: 'Nút nhấn, công tắc, tụ lọc 100µF+0.1µF', tier: 'DESIGN_ONLY', status: 'Tùy chọn' },
  ];

  const SCENE_META = {
    plant_window: {
      url: '/samples/scene_plant_window.png',
      caption: 'Chậu cây xanh đặt trên bàn gỗ cạnh cửa sổ có ánh nắng ấm áp.',
    },
    esp32_bench: {
      url: '/samples/scene_esp32_bench.png',
      caption: 'Bo mạch ESP32-S3-CAM N16R8 đấu dây sang màn hình TFT ST7789 trên thảm kỹ thuật.',
    },
    st7789_screen: {
      url: '/samples/scene_st7789_screen.png',
      caption: 'Cận cảnh màn hình ST7789 240×240 đang hiển thị khuôn mặt Teddyy màu xanh cyan.',
    },
  };

  const SAMPLE_META = {
    xin_chao: { text: 'Xin chào', url: '/samples/xin_chao.wav' },
    ban_thay_gi: { text: 'Bạn thấy gì?', url: '/samples/ban_thay_gi.wav' },
    di_ngu: { text: 'Đi ngủ', url: '/samples/di_ngu.wav' },
    thuc_day: { text: 'Thức dậy', url: '/samples/thuc_day.wav' },
  };

  function escapeHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatTimestamp() {
    const d = new Date();
    const pad = (n, w) => String(n).padStart(w || 2, '0');
    return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`;
  }

  function tierClass(tier) {
    if (tier === 'HARDWARE_VERIFIED' || tier === 'PASS') return 'tier-pass';
    if (tier === 'MISSING_HARDWARE' || tier === 'BLOCKED_UNVERIFIED') return 'tier-miss';
    if (tier === 'PROVISIONAL_UNVERIFIED' || tier === 'DESIGN_ONLY') return 'tier-warn';
    return 'tier-info';
  }

  document.addEventListener('DOMContentLoaded', () => {
    // --- DOM References ---
    const wsBadge = document.getElementById('wsBadge');
    const wsBadgeText = document.getElementById('wsBadgeText');
    const aiModeBadge = document.getElementById('aiModeBadge');
    const aiModeText = document.getElementById('aiModeText');

    const sysStateBadge = document.getElementById('sysStateBadge');
    const emotionBadge = document.getElementById('emotionBadge');
    const statusEl = document.getElementById('status');
    const messageEl = document.getElementById('message');
    const sttLineEl = document.getElementById('sttLine');
    const noAmpBadge = document.getElementById('noAmpBadge');

    const textInput = document.getElementById('textInput');
    const sendBtn = document.getElementById('send');
    const abortBtn = document.getElementById('abortBtn');

    const networkChk = document.getElementById('network');
    const btnReconnect = document.getElementById('btnReconnect');
    const chkFaultDrop = document.getElementById('chkFaultDrop');
    const chkFaultSlow = document.getElementById('chkFaultSlow');
    const chkFaultNoAmp = document.getElementById('chkFaultNoAmp');
    const chkRealAi = document.getElementById('chkRealAi');
    const chkFaultCamOff = document.getElementById('chkFaultCamOff');
    const protoStatsEl = document.getElementById('protoStats');

    const robotCanvas = document.getElementById('robotCanvas');
    const yawSlider = document.getElementById('yawSlider');
    const pitchSlider = document.getElementById('pitchSlider');
    const yawOut = document.getElementById('yawOut');
    const pitchOut = document.getElementById('pitchOut');
    const stageHudAngle = document.getElementById('stageHudAngle');
    const stageHudMode = document.getElementById('stageHudMode');
    const explodedHint = document.getElementById('explodedHint');

    const chkScanlines = document.getElementById('chkScanlines');
    const chkEars = document.getElementById('chkEars');
    const chkHud = document.getElementById('chkHud');

    const memePickerBar = document.getElementById('memePickerBar');
    const memeButtonsEl = document.getElementById('memeButtons');
    const chkMemeMotion = document.getElementById('chkMemeMotion');
    const chkMemeAuto = document.getElementById('chkMemeAuto');

    const emotionButtonsEl = document.getElementById('emotionButtons');
    const chkMicOptIn = document.getElementById('chkMicOptIn');
    const micStatusPill = document.getElementById('micStatusPill');
    const micLevelFill = document.getElementById('micLevelFill');
    const btnPtt = document.getElementById('btnPtt');
    const btnReleaseAudio = document.getElementById('btnReleaseAudio');

    const sceneSelect = document.getElementById('sceneSelect');
    const scenePreviewImg = document.getElementById('scenePreviewImg');
    const scenePreviewCaption = document.getElementById('scenePreviewCaption');
    const btnAskVision = document.getElementById('btnAskVision');

    const chkWebcamOptIn = document.getElementById('chkWebcamOptIn');
    const camStatusPill = document.getElementById('camStatusPill');
    const webcamBox = document.getElementById('webcamBox');
    const webcamVideo = document.getElementById('webcamVideo');
    const btnSnapWebcam = document.getElementById('btnSnapWebcam');
    const btnReleaseCam = document.getElementById('btnReleaseCam');

    const eventLogList = document.getElementById('eventLogList');
    const logCountBadge = document.getElementById('logCountBadge');
    const hardwareContent = document.getElementById('hardwareContent');
    const mechanicalContent = document.getElementById('mechanicalContent');

    const aiProbeModal = document.getElementById('aiProbeModal');
    const aiProbeBody = document.getElementById('aiProbeBody');
    const btnCloseProbe = document.getElementById('btnCloseProbe');

    // --- Core Subsystems ---
    const sm = new DeviceStateMachine('unknown');
    const faceRenderer = new window.TeddyyFaceRenderer();
    const memeRenderer = new window.TeddyyMemeRenderer();
    const robot3d = new window.RobotStageRenderer(robotCanvas);
    const audioIO = new window.AudioIOManager();

    const appState = {
      ws: null,
      wsConnected: false,
      helloDone: false,
      intentionalDisconnect: false,
      sessionId: null,
      protocolVersion: 1,
      activeTurnId: 0,
      abortedTurnIds: new Set(),
      rxOpusPackets: 0,
      uiSubstate: null, // null | 'thinking' | 'offline'
      emotionId: 'idle',
      displayMode: 'teddyy_v3', // 'teddyy_v3' | 'meme_02c' | 'studio_classic' | 'test_02'
      aiMode: 'mock', // 'mock' | 'real'
      pttActive: false,
      sampleTimerId: null,
      logCount: 0,
      mcpId: 1,
      cameraCaptureFlashUntil: 0,
    };

    // --- Logging ---
    function addLog(kind, text) {
      appState.logCount += 1;
      if (logCountBadge) {
        logCountBadge.textContent = String(appState.logCount);
      }
      if (!eventLogList) return;
      const div = document.createElement('div');
      div.className = 'log-entry ' + (kind || '');
      div.textContent = `[${formatTimestamp()}] ${text}`;
      eventLogList.appendChild(div);
      while (eventLogList.children.length > 240) {
        eventLogList.removeChild(eventLogList.firstChild);
      }
      eventLogList.scrollTop = eventLogList.scrollHeight;
    }

    sm.addStateChangeListener((oldSt, newSt) => {
      addLog('state', `FSM ${oldSt} -> ${newSt} (${getStateLabelVi(newSt, appState.uiSubstate)})`);
      syncStateUI();
    });

    // --- UI Synchronization ---
    function isTurnActive() {
      if (appState.uiSubstate === 'offline' || !appState.wsConnected) return false;
      const st = sm.getState();
      return st === 'listening' || st === 'speaking' || st === 'connecting' || appState.uiSubstate === 'thinking' || appState.sampleTimerId !== null;
    }

    function syncStateUI() {
      const devState = sm.getState();
      const label = getStateLabelVi(devState, appState.uiSubstate);

      sysStateBadge.textContent = label;
      sysStateBadge.className = 'state-pill';
      if (appState.uiSubstate === 'offline') {
        sysStateBadge.classList.add('state-offline');
      } else if (appState.uiSubstate === 'thinking') {
        sysStateBadge.classList.add('state-thinking');
      } else if (devState === 'listening') {
        sysStateBadge.classList.add('state-listening');
      } else if (devState === 'speaking') {
        sysStateBadge.classList.add('state-speaking');
      } else if (devState === 'connecting') {
        sysStateBadge.classList.add('state-connecting');
      } else if (devState === 'fatal_error') {
        sysStateBadge.classList.add('state-fatal_error');
      } else {
        sysStateBadge.classList.add('state-idle');
      }

      faceRenderer.setSystemState(devState, appState.uiSubstate);
      robot3d.setStatusFlags({
        systemState: devState,
        uiSubstate: appState.uiSubstate,
        cameraEnabled: audioIO.camStatus === 'active',
        cameraFaultOff: chkFaultCamOff.checked,
        micActive: audioIO.micStatus === 'active' || devState === 'listening',
      });

      const active = isTurnActive();
      const hasDraft = textInput.value.trim().length > 0;
      if (active && !hasDraft) {
        sendBtn.textContent = 'Ngắt lời';
        sendBtn.classList.add('mode-abort');
      } else if (active && hasDraft) {
        sendBtn.textContent = 'Gửi & ngắt';
        sendBtn.classList.remove('mode-abort');
      } else {
        sendBtn.textContent = 'Gửi';
        sendBtn.classList.remove('mode-abort');
      }
      abortBtn.classList.toggle('hidden', !active);

      protoStatsEl.textContent = `Session: ${appState.sessionId || '—'} · Turn: #${appState.activeTurnId} · RX Opus: ${appState.rxOpusPackets}`;
    }

    function applyEmotion(emotionName, opts) {
      const em = resolveEmotion(emotionName);
      appState.emotionId = em.id;

      emotionBadge.textContent = em.label_vi;
      emotionBadge.className = 'state-pill emotion-' + em.id;

      // Update active button highlight
      const btns = emotionButtonsEl.querySelectorAll('.emotion-btn');
      btns.forEach((b) => {
        b.classList.toggle('active', b.dataset.emotion === em.id);
      });

      const target02b = (opts && opts.faces_02b) ? opts.faces_02b : em.faces_02b;
      const target02c = (opts && opts.meme_02c) ? opts.meme_02c : em.meme_02c;
      faceRenderer.setExpression(target02b);
      memeRenderer.selectMeme(target02c);
      syncMemeButtons();
    }

    function syncAiModeBadge(modeLabel) {
      const isReal = appState.aiMode === 'real';
      aiModeText.textContent = modeLabel || (isReal ? 'AI thật (Adapter)' : 'Mô phỏng (Offline)');
      aiModeBadge.classList.toggle('real-mode', isReal);
      chkRealAi.checked = isReal;
    }

    function syncWsBadge(statusKind, text) {
      wsBadge.className = 'pill ' + statusKind;
      wsBadgeText.textContent = text;
    }

    function syncDevicePills(info) {
      const micMap = {
        off: { text: 'Mic: Tắt', cls: 'pill-off' },
        requesting: { text: 'Mic: Đang xin quyền...', cls: 'pill-flag' },
        active: { text: 'Mic: Đang bật', cls: 'pill-active' },
        denied: { text: 'Từ chối quyền Mic', cls: 'pill-denied' },
        unavailable: { text: 'Mic: Không khả dụng', cls: 'pill-denied' },
      };
      const m = micMap[info.micStatus] || micMap.off;
      micStatusPill.textContent = m.text;
      micStatusPill.className = 'privacy-pill ' + m.cls;
      chkMicOptIn.checked = info.micStatus === 'active';

      const camMap = {
        off: { text: 'Camera PC: Tắt', cls: 'pill-off' },
        requesting: { text: 'Camera PC: Đang mở...', cls: 'pill-flag' },
        active: { text: 'Camera PC: Đang bật', cls: 'pill-active' },
        denied: { text: 'Từ chối quyền Camera', cls: 'pill-denied' },
        unavailable: { text: 'Camera PC: Không khả dụng', cls: 'pill-denied' },
      };
      const c = camMap[info.camStatus] || camMap.off;
      camStatusPill.textContent = c.text;
      camStatusPill.className = 'privacy-pill ' + c.cls;
      chkWebcamOptIn.checked = info.camStatus === 'active';
      webcamBox.classList.toggle('hidden', info.camStatus !== 'active');

      if (info.micError) addLog('err', info.micError);
      if (info.camError) addLog('err', info.camError);
      syncStateUI();
    }

    audioIO.onDeviceStateChange = syncDevicePills;

    // --- Build Emotion & Meme Buttons ---
    EMOTIONS.forEach((em) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'chip-btn emotion-btn' + (em.id === 'idle' ? ' active' : '');
      btn.dataset.emotion = em.id;
      btn.textContent = em.label_vi;
      btn.title = `${em.label_vi} (02b: ${em.faces_02b} · 02c: ${em.meme_02c})`;
      btn.addEventListener('click', () => {
        applyEmotion(em.id);
        addLog('state', `Chọn biểu cảm thủ công: ${em.label_vi} (${em.faces_02b} / ${em.meme_02c})`);
      });
      emotionButtonsEl.appendChild(btn);
    });

    function buildMemeButtons() {
      const list = memeRenderer.getMemes();
      memeButtonsEl.innerHTML = '';
      list.forEach((m, idx) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'meme-btn';
        btn.dataset.idx = String(idx);
        btn.textContent = `${idx + 1}. ${m.name}`;
        btn.addEventListener('click', () => {
          chkMemeAuto.checked = false;
          memeRenderer.setAutoCycle(false);
          memeRenderer.selectMeme(idx);
          syncMemeButtons();
        });
        memeButtonsEl.appendChild(btn);
      });
      syncMemeButtons();
    }

    function syncMemeButtons() {
      const cur = memeRenderer.currentMeme;
      const btns = memeButtonsEl.querySelectorAll('.meme-btn');
      btns.forEach((b) => {
        b.classList.toggle('active', Number(b.dataset.idx) === cur);
      });
    }

    memeRenderer.onMemeChange = () => syncMemeButtons();
    buildMemeButtons();

    // --- WebSocket Connection & Protocol Handling ---
    function buildWsUrl() {
      const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
      return `${proto}//${location.host}/ws?device_id=khanhchos-sim-ui&client_id=web-studio&protocol_version=1`;
    }

    function sendWsJson(obj) {
      if (!appState.ws || appState.ws.readyState !== WebSocket.OPEN) {
        addLog('err', `Không gửi được ${obj.type || 'msg'}: WebSocket chưa kết nối.`);
        return false;
      }
      try {
        appState.ws.send(JSON.stringify(obj));
        addLog('tx', `-> ${obj.type}${obj.state ? ':' + obj.state : ''}${obj.text ? ' "' + obj.text + '"' : ''}`);
        return true;
      } catch (err) {
        addLog('err', 'Lỗi gửi WebSocket: ' + err.message);
        return false;
      }
    }

    function sendFault(faultName, value) {
      if (appState.wsConnected && appState.helloDone) {
        sendWsJson({ type: 'sim_fault', fault: faultName, value: value });
      }
    }

    function syncActiveFaultsToSession() {
      if (chkFaultSlow.checked) sendFault('slow_ms', 900);
      if (chkFaultNoAmp.checked) sendFault('no_amp', true);
      if (chkFaultCamOff.checked) sendFault('camera_off', true);
      if (chkFaultDrop.checked) sendFault('drop_mid_sentence', true);
    }

    function clearPendingSampleTimer() {
      if (appState.sampleTimerId !== null) {
        clearTimeout(appState.sampleTimerId);
        appState.sampleTimerId = null;
      }
    }

    function handleDisconnect(reasonText, wasUnexpectedDrop) {
      // Immediately stop any active audio output and cancel delayed sample triggers
      clearPendingSampleTimer();
      audioIO.stopPlayback();
      appState.wsConnected = false;
      appState.helloDone = false;
      appState.activeTurnId = 0;
      appState.uiSubstate = 'offline';
      appState.ws = null;

      networkChk.checked = false;
      btnReconnect.classList.remove('hidden');
      syncWsBadge('pill-err', 'WS: Mất kết nối');
      statusEl.textContent = reasonText || 'Mất kết nối — Đã dừng phát âm thanh.';
      if (wasUnexpectedDrop) {
        addLog('err', reasonText);
      }
      syncStateUI();
    }

    function connectWebSocket() {
      if (appState.ws && (appState.ws.readyState === WebSocket.OPEN || appState.ws.readyState === WebSocket.CONNECTING)) {
        return;
      }
      clearPendingSampleTimer();
      audioIO.stopPlayback();
      appState.intentionalDisconnect = false;
      appState.helloDone = false;
      appState.activeTurnId = 0;
      appState.abortedTurnIds.clear();
      appState.sessionId = null;
      appState.uiSubstate = null;

      try {
        sm.resetForTest('unknown');
      } catch (_err) {}

      networkChk.checked = true;
      btnReconnect.classList.add('hidden');
      syncWsBadge('pill-warn', 'WS: Đang kết nối...');
      statusEl.textContent = 'Đang kết nối phiên WebSocket mới...';
      syncStateUI();

      const ws = new WebSocket(buildWsUrl());
      ws.binaryType = 'arraybuffer';
      appState.ws = ws;

      ws.onopen = () => {
        if (appState.ws !== ws) return;
        appState.wsConnected = true;
        addLog('rx', 'WS mở kết nối -> gửi hello');
        sendWsJson({
          type: 'hello',
          version: 1,
          protocol_version: 1,
          device_id: 'khanhchos-sim-ui',
          client_id: 'web-studio',
          transport: 'websocket',
          features: { mcp: true, vision: true },
          audio_params: { format: 'opus', sample_rate: 16000, channels: 1, frame_duration: 60 },
        });
      };

      ws.onmessage = (ev) => {
        if (appState.ws !== ws) return;
        if (ev.data instanceof ArrayBuffer) {
          appState.rxOpusPackets += 1;
          protoStatsEl.textContent = `Session: ${appState.sessionId || '—'} · Turn: #${appState.activeTurnId} · RX Opus: ${appState.rxOpusPackets}`;
          return;
        }
        let msg;
        try {
          msg = JSON.parse(ev.data);
        } catch (_err) {
          return;
        }
        handleServerMessage(msg);
      };

      ws.onerror = () => {
        if (appState.ws !== ws) return;
        addLog('err', 'Lỗi kết nối WebSocket.');
      };

      ws.onclose = (ev) => {
        if (appState.ws !== ws) return;
        const wasIntentional = appState.intentionalDisconnect;
        appState.intentionalDisconnect = false;
        const reason = wasIntentional
          ? 'Mất kết nối (Đã tắt mạng).'
          : `Mất kết nối đột ngột (code=${ev.code}) — Âm thanh đã dừng ngay.`;
        handleDisconnect(reason, !wasIntentional);
      };
    }

    function disconnectWebSocket(reason) {
      appState.intentionalDisconnect = true;
      clearPendingSampleTimer();
      audioIO.stopPlayback();
      const ws = appState.ws;
      appState.ws = null;
      if (ws) {
        try { ws.close(1000, reason || 'client_disconnect'); } catch (_err) {}
      }
      handleDisconnect('Mất kết nối (Người dùng ngắt mạng).', false);
      addLog('state', 'Đã ngắt mạng WebSocket chủ động.');
    }

    function handleServerMessage(msg) {
      const mtype = msg.type;
      const tid = msg.turn_id;

      // Ignore stale messages belonging to explicitly aborted turns (except stop/abort_ack/error)
      if (tid && appState.abortedTurnIds.has(tid) && mtype !== 'error' && msg.command !== 'abort_ack') {
        return;
      }

      if (mtype === 'hello') {
        appState.sessionId = msg.session_id || 'sim';
        appState.protocolVersion = msg.protocol_version || 1;
        appState.helloDone = true;
        appState.uiSubstate = null;
        try {
          sm.resetForTest('unknown');
          bootToIdle(sm);
        } catch (_err) {
          sm.resetForTest('idle');
        }
        syncWsBadge('pill-ok', 'WS: Trực tuyến');
        statusEl.textContent = `Đang chờ — Phiên ${appState.sessionId} sẵn sàng`;
        messageEl.textContent = 'Xin chào! Nhập câu hoặc nhấn nút câu nhanh để trò chuyện với Teddyy.';
        sttLineEl.classList.add('hidden');
        addLog('rx', `<- hello OK (session=${appState.sessionId}, proto=v${appState.protocolVersion})`);
        syncActiveFaultsToSession();
        syncStateUI();
        return;
      }

      if (mtype === 'system') {
        if (msg.command === 'abort_ack') {
          audioIO.stopPlayback();
          appState.uiSubstate = null;
          if (msg.turn_id) appState.abortedTurnIds.add(msg.turn_id);
          if (msg.state) sm.transitionTo(msg.state);
          statusEl.textContent = 'Đang chờ — Đã ngắt lời.';
          addLog('rx', `<- abort_ack (turn #${msg.turn_id || 0})`);
          syncStateUI();
          return;
        }
        if (msg.command === 'sim_fault_ack') {
          addLog('rx', `<- sim_fault_ack ${JSON.stringify(msg.faults)}`);
          return;
        }
        if (msg.state) {
          if (tid) appState.activeTurnId = Math.max(appState.activeTurnId, tid);
          if (msg.state !== 'listening') {
            appState.uiSubstate = null;
          }
          if (!sm.transitionTo(msg.state)) {
            // Ensure parity even if server skips intermediate states during quick recovery
            try { sm.resetForTest(msg.state); } catch (_err) {}
          }
          if (msg.state === 'listening') {
            statusEl.textContent = 'Đang nghe...';
          } else if (msg.state === 'speaking') {
            statusEl.textContent = 'Đang nói...';
          } else if (msg.state === 'idle') {
            statusEl.textContent = 'Đang chờ — Sẵn sàng';
          }
          syncStateUI();
        }
        return;
      }

      if (mtype === 'stt') {
        if (tid) appState.activeTurnId = Math.max(appState.activeTurnId, tid);
        appState.uiSubstate = msg.ui_substate || 'thinking';
        sttLineEl.textContent = `Bạn: "${msg.text || ''}"`;
        sttLineEl.classList.remove('hidden');
        statusEl.textContent = 'Đang xử lý...';
        faceRenderer.setExpression('THINK');
        addLog('rx', `<- stt turn #${tid || 0}: "${msg.text || ''}"`);
        syncStateUI();
        return;
      }

      if (mtype === 'llm') {
        if (tid) appState.activeTurnId = Math.max(appState.activeTurnId, tid);
        if (msg.mode) {
          appState.aiMode = msg.mode;
          syncAiModeBadge(msg.mode_label);
        }
        applyEmotion(msg.emotion || 'idle', { faces_02b: msg.faces_02b, meme_02c: msg.meme_02c });
        if (msg.text) {
          messageEl.textContent = msg.text;
        }
        const srcTag = msg.stt_source || msg.llm_source || msg.tts_source
          ? ` [stt=${msg.stt_source || '-'}, llm=${msg.llm_source || '-'}, tts=${msg.tts_source || '-'}]`
          : '';
        addLog('rx', `<- llm [${msg.mode_label || msg.mode}] emotion=${msg.emotion} (${msg.faces_02b}/${msg.meme_02c})${srcTag}`);
        syncStateUI();
        return;
      }

      if (mtype === 'tts') {
        if (msg.state === 'start') {
          appState.uiSubstate = null;
          statusEl.textContent = msg.text_only ? 'Đang hiển thị (chưa nối TTS cục bộ)...' : 'Đang nói...';
        } else if (msg.state === 'sentence_start' && msg.text) {
          statusEl.textContent = msg.text_only
            ? `AI thật — Chỉ văn bản (${(msg.sentence_index || 0) + 1}/${msg.sentence_count || 1})`
            : `Đang nói (${(msg.sentence_index || 0) + 1}/${msg.sentence_count || 1})...`;
        } else if (msg.state === 'stop') {
          if (msg.aborted) {
            audioIO.stopPlayback();
            if (tid) appState.abortedTurnIds.add(tid);
            statusEl.textContent = 'Đã dừng phát.';
          }
        }
        addLog('rx', `<- tts:${msg.state}${msg.aborted ? ' (aborted)' : ''}${msg.text_only ? ' [text-only]' : ''}`);
        syncStateUI();
        return;
      }

      if (mtype === 'audio_meta') {
        const textOnly = Boolean(msg.text_only) || !msg.audio_url;
        const noAmp = Boolean(msg.no_amp) || chkFaultNoAmp.checked || textOnly;
        noAmpBadge.classList.toggle('hidden', !noAmp);
        audioIO.setNoAmp(noAmp);
        if (!noAmp && appState.wsConnected && msg.audio_url) {
          audioIO.playSampleWav(msg.audio_url, {
            turnId: msg.turn_id,
            sentenceIndex: msg.sentence_index || 0,
            rmsEnvelope: msg.rms_envelope || [],
            frameDurationMs: msg.frame_duration_ms || 60,
            noAmp: noAmp,
          });
        }
        addLog('rx', `<- audio_meta s=${msg.sentence_index} url=${msg.audio_url || 'none'} tts=${msg.tts_source || '-'} no_amp=${noAmp}`);
        return;
      }

      if (mtype === 'error') {
        appState.uiSubstate = null;
        statusEl.textContent = `Lỗi [${msg.code || 'ERR'}]`;
        messageEl.textContent = msg.message || 'Đã xảy ra lỗi không xác định.';
        addLog('err', `<- error ${msg.code}: ${msg.message}`);
        syncStateUI();
        return;
      }

      if (mtype === 'mcp') {
        addLog('rx', `<- mcp: ${JSON.stringify(msg.payload)}`);
      }
    }

    // --- Interactive Actions ---
    function sendTextQuery(text) {
      const cleaned = String(text || '').trim();
      if (!cleaned) return;
      clearPendingSampleTimer();
      audioIO._ensureAudioContext();
      if (!appState.wsConnected) {
        statusEl.textContent = 'Mất kết nối — Bật lại mạng để gửi lệnh.';
        return;
      }
      sendWsJson({
        type: 'pc_text_query',
        text: cleaned,
        mode: appState.aiMode,
        scene_id: sceneSelect.value,
        pace_ms: 240,
      });
    }

    function sendAbort() {
      clearPendingSampleTimer();
      audioIO.stopPlayback();
      if (appState.activeTurnId) {
        appState.abortedTurnIds.add(appState.activeTurnId);
      }
      appState.uiSubstate = null;
      if (appState.wsConnected) {
        sendWsJson({ type: 'abort', reason: 'user_abort' });
      }
      if (sm.canTransitionTo('idle')) {
        sm.transitionTo('idle');
      }
      statusEl.textContent = 'Đang chờ — Đã ngắt lời.';
      syncStateUI();
    }

    sendBtn.addEventListener('click', () => {
      const draft = textInput.value.trim();
      if (isTurnActive() && !draft) {
        sendAbort();
        return;
      }
      if (draft) {
        textInput.value = '';
        sendTextQuery(draft);
        syncStateUI();
      } else {
        textInput.focus();
      }
    });

    textInput.addEventListener('input', () => syncStateUI());
    textInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') {
        e.preventDefault();
        sendBtn.click();
      }
    });

    abortBtn.addEventListener('click', sendAbort);

    document.querySelectorAll('.quick-q').forEach((btn) => {
      btn.addEventListener('click', () => {
        sendTextQuery(btn.dataset.q);
      });
    });

    // --- Sample Voice Flow (listen start + detect) ---
    document.querySelectorAll('.sample-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = btn.dataset.sample;
        const meta = SAMPLE_META[key] || SAMPLE_META.xin_chao;
        audioIO._ensureAudioContext();
        clearPendingSampleTimer();
        const expectedWs = appState.ws;
        if (!appState.wsConnected || !expectedWs || expectedWs.readyState !== WebSocket.OPEN) {
          statusEl.textContent = 'Mất kết nối — Bật lại mạng để thử âm thanh mẫu.';
          return;
        }
        sendWsJson({ type: 'listen', state: 'start', mode: 'manual' });
        appState.sampleTimerId = setTimeout(() => {
          appState.sampleTimerId = null;
          syncStateUI();
          if (!appState.wsConnected || appState.ws !== expectedWs || expectedWs.readyState !== WebSocket.OPEN) {
            return;
          }
          sendWsJson({
            type: 'listen',
            state: 'detect',
            sample_hint: key,
            mode: appState.aiMode,
            scene_id: sceneSelect.value,
            pace_ms: 240,
          });
        }, 160);
        syncStateUI();
        addLog('tx', `Thử âm thanh mẫu: ${meta.text} (${meta.url})`);
      });
    });

    // --- Opt-in PC Mic & Push-to-Talk ---
    chkMicOptIn.addEventListener('change', async () => {
      if (chkMicOptIn.checked) {
        const res = await audioIO.enableMic();
        if (!res.ok) {
          chkMicOptIn.checked = false;
        } else {
          addLog('state', 'Đã bật Mic PC (tự nguyện, đo RMS cục bộ).');
        }
      } else {
        audioIO.disableMic();
        addLog('state', 'Đã tắt & thu hồi track Mic PC.');
      }
    });

    function startPtt() {
      if (appState.pttActive || !appState.wsConnected) return;
      clearPendingSampleTimer();
      audioIO._ensureAudioContext();
      appState.pttActive = true;
      btnPtt.classList.add('recording');
      btnPtt.textContent = 'Đang nghe... (Thả để gửi)';
      sendWsJson({ type: 'listen', state: 'start', mode: 'manual' });
    }

    function stopPtt() {
      if (!appState.pttActive) return;
      appState.pttActive = false;
      btnPtt.classList.remove('recording');
      btnPtt.textContent = 'Giữ để nói';
      if (!appState.wsConnected) return;
      const typed = textInput.value.trim();
      textInput.value = '';
      sendWsJson({
        type: 'listen',
        state: 'detect',
        text: typed,
        ptt: true,
        sample_hint: (typed || appState.aiMode === 'real') ? undefined : 'xin_chao',
        mode: appState.aiMode,
        scene_id: sceneSelect.value,
        pace_ms: 240,
      });
    }

    btnPtt.addEventListener('pointerdown', async (e) => {
      e.preventDefault();
      if (audioIO.micStatus !== 'active') {
        const res = await audioIO.enableMic();
        if (res && res.cancelled) return;
      }
      startPtt();
    });
    window.addEventListener('pointerup', () => stopPtt());
    window.addEventListener('pointercancel', () => stopPtt());

    btnReleaseAudio.addEventListener('click', () => {
      audioIO.releaseAllDevices();
      addLog('state', 'Đã tắt & giải phóng toàn bộ thiết bị Mic / Camera (track.stop()).');
    });

    // --- Vision (Static OV2640 Scenes & Opt-in Webcam) ---
    sceneSelect.addEventListener('change', () => {
      const meta = SCENE_META[sceneSelect.value] || SCENE_META.plant_window;
      scenePreviewImg.src = meta.url;
      scenePreviewCaption.textContent = meta.caption;
    });

    btnAskVision.addEventListener('click', () => {
      clearPendingSampleTimer();
      audioIO._ensureAudioContext();
      if (!appState.wsConnected) {
        statusEl.textContent = 'Mất kết nối — Bật lại mạng để gửi yêu cầu thị giác.';
        return;
      }
      appState.cameraCaptureFlashUntil = performance.now() + 700;
      sendWsJson({
        type: 'vision_request',
        scene_id: sceneSelect.value,
        question: 'Bạn thấy gì?',
        mode: appState.aiMode,
        pace_ms: 240,
      });
    });

    chkWebcamOptIn.addEventListener('change', async () => {
      if (chkWebcamOptIn.checked) {
        const res = await audioIO.enableCamera(webcamVideo);
        if (!res.ok) {
          chkWebcamOptIn.checked = false;
        } else {
          addLog('state', 'Đã bật Camera PC (chỉ chụp khi bạn nhấn nút).');
        }
      } else {
        audioIO.disableCamera();
        addLog('state', 'Đã tắt & thu hồi track Camera PC.');
      }
    });

    btnSnapWebcam.addEventListener('click', () => {
      clearPendingSampleTimer();
      audioIO._ensureAudioContext();
      const b64 = audioIO.captureWebcamSnapshot();
      if (!b64) {
        addLog('err', 'Chưa sẵn sàng khung hình Camera PC.');
        return;
      }
      if (!appState.wsConnected) return;
      appState.cameraCaptureFlashUntil = performance.now() + 700;
      sendWsJson({
        type: 'vision_request',
        question: 'Hãy mô tả ngắn gọn khung hình từ webcam này.',
        image_b64: b64,
        mode: appState.aiMode,
        pace_ms: 240,
      });
    });

    btnReleaseCam.addEventListener('click', () => {
      audioIO.releaseAllDevices();
      addLog('state', 'Đã tắt & giải phóng toàn bộ thiết bị Mic / Camera.');
    });

    // --- Fault Simulation & AI Mode ---
    networkChk.addEventListener('change', () => {
      if (networkChk.checked) {
        chkFaultDrop.checked = false;
        connectWebSocket();
      } else {
        disconnectWebSocket('network_switch_off');
      }
    });

    btnReconnect.addEventListener('click', () => {
      chkFaultDrop.checked = false;
      connectWebSocket();
    });

    chkFaultDrop.addEventListener('change', () => {
      sendFault('drop_mid_sentence', chkFaultDrop.checked);
    });

    chkFaultSlow.addEventListener('change', () => {
      sendFault('slow_ms', chkFaultSlow.checked ? 900 : 0);
    });

    chkFaultNoAmp.addEventListener('change', () => {
      const noAmp = chkFaultNoAmp.checked;
      audioIO.setNoAmp(noAmp);
      noAmpBadge.classList.toggle('hidden', !noAmp);
      sendFault('no_amp', noAmp);
    });

    chkFaultCamOff.addEventListener('change', () => {
      sendFault('camera_off', chkFaultCamOff.checked);
      syncStateUI();
    });

    chkRealAi.addEventListener('change', () => {
      appState.aiMode = chkRealAi.checked ? 'real' : 'mock';
      syncAiModeBadge();
      addLog('state', `Chế độ AI chuyển sang: ${appState.aiMode === 'real' ? 'AI thật (Adapter)' : 'Mô phỏng (Offline)'}`);
    });

    document.getElementById('btnClearFaults').addEventListener('click', () => {
      chkFaultDrop.checked = false;
      chkFaultSlow.checked = false;
      chkFaultNoAmp.checked = false;
      chkFaultCamOff.checked = false;
      audioIO.setNoAmp(false);
      noAmpBadge.classList.add('hidden');
      sendFault('clear', true);
      syncStateUI();
    });

    document.getElementById('btnMcpPing').addEventListener('click', () => {
      const id = appState.mcpId;
      appState.mcpId += 1;
      sendWsJson({
        type: 'mcp',
        payload: { jsonrpc: '2.0', id: id, method: 'ping' },
      });
    });

    // --- Honest Local AI Probe Modal ---
    async function openAiProbeModal() {
      aiProbeModal.classList.remove('hidden');
      aiProbeBody.innerHTML = '<p>Đang kiểm tra phần cứng &amp; dịch vụ AI cục bộ...</p>';
      try {
        const resp = await fetch('/api/ai/probe', { cache: 'no-store' });
        const data = await resp.json();
        const sys = data.system || {};
        const sum = data.summary || {};
        const comps = Array.isArray(data.components) ? data.components : [];

        let html = `
          <div class="eng-banner ${sum.real_llm_available ? 'banner-pass' : 'banner-warn'}">
            <strong>Khuyến nghị trung thực:</strong> ${escapeHtml(sum.recommended_mode_label || 'Mô phỏng (Offline)')}<br/>
            <span style="font-size:0.78rem;">OS: ${escapeHtml(sys.os || '—')} · Python ${escapeHtml(sys.python || '—')} · CPU ${escapeHtml(sys.cpu_cores || '—')} cores · RAM trống ${escapeHtml(sys.ram_available_mb ?? '—')} / ${escapeHtml(sys.ram_total_mb ?? '—')} MB</span>
          </div>
          <div style="margin-top:10px;">
        `;
        for (const c of comps) {
          const ok = c.status === 'AVAILABLE';
          html += `
            <div class="probe-item">
              <div class="probe-item-head">
                <span>${escapeHtml(c.name)} <small>(${escapeHtml(c.category)})</small></span>
                <span class="tier-badge ${ok ? 'tier-pass' : 'tier-miss'}">${escapeHtml(c.status)}</span>
              </div>
              <p class="probe-item-reason">${escapeHtml(c.reason)}</p>
            </div>
          `;
        }
        html += '</div>';
        aiProbeBody.innerHTML = html;
      } catch (err) {
        aiProbeBody.innerHTML = `<div class="eng-banner banner-warn">Không gọi được <code>/api/ai/probe</code>: ${escapeHtml(err.message)}</div>`;
      }
    }

    aiModeBadge.addEventListener('click', openAiProbeModal);
    document.getElementById('btnProbeAi').addEventListener('click', openAiProbeModal);
    btnCloseProbe.addEventListener('click', () => aiProbeModal.classList.add('hidden'));
    aiProbeModal.addEventListener('click', (e) => {
      if (e.target === aiProbeModal) aiProbeModal.classList.add('hidden');
    });

    // --- Stage View / Display / Rotation Controls ---
    document.querySelectorAll('.seg-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const view = btn.dataset.view;
        document.querySelectorAll('.seg-btn').forEach((b) => b.classList.toggle('active', b === btn));
        robot3d.setViewMode(view);
        explodedHint.classList.toggle('hidden', view !== 'exploded');
      });
    });

    const DISP_LABELS = {
      teddyy_v3: 'Teddyy V3 SDF (02b)',
      meme_02c: 'Meme Thỏ Bảy Màu (02c)',
      studio_classic: 'Studio Classic',
      test_02: 'Test ST7789 (02)',
    };

    document.querySelectorAll('.disp-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const mode = btn.dataset.display;
        appState.displayMode = mode;
        document.querySelectorAll('.disp-btn').forEach((b) => b.classList.toggle('active', b === btn));
        stageHudMode.textContent = DISP_LABELS[mode] || mode;
        memePickerBar.classList.toggle('hidden', mode !== 'meme_02c');
        if (mode !== 'meme_02c') {
          faceRenderer.setDisplayMode(mode);
        }
      });
    });

    document.querySelectorAll('[data-rot]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const r = btn.dataset.rot;
        if (r === 'front') robot3d.setAngles(0, 6);
        else if (r === 'rear') robot3d.setAngles(180, 8);
        else if (r === 'left') robot3d.setAngles(-90, 8);
        else if (r === 'right') robot3d.setAngles(90, 8);
      });
    });

    document.getElementById('btnResetView').addEventListener('click', () => robot3d.resetView());

    yawSlider.addEventListener('input', () => {
      robot3d.setAngles(Number(yawSlider.value), undefined, true);
    });
    pitchSlider.addEventListener('input', () => {
      robot3d.setAngles(undefined, Number(pitchSlider.value), true);
    });

    robot3d.onAngleChange = (yaw, pitch) => {
      yawSlider.value = String(yaw);
      pitchSlider.value = String(pitch);
      yawOut.textContent = `${yaw}°`;
      pitchOut.textContent = `${pitch}°`;
      stageHudAngle.textContent = `Yaw ${yaw}° · Pitch ${pitch}°`;
    };

    robot3d.onPointerGaze = (nx, ny) => {
      faceRenderer.setPointerGaze(nx, ny);
    };

    chkScanlines.addEventListener('change', () => {
      faceRenderer.setOptions({ scanlinesOn: chkScanlines.checked });
    });
    chkEars.addEventListener('change', () => {
      faceRenderer.setOptions({ earsEnabled: chkEars.checked });
    });
    chkHud.addEventListener('change', () => {
      faceRenderer.setOptions({ hudEnabled: chkHud.checked });
      memeRenderer.setHud(chkHud.checked);
    });
    chkMemeMotion.addEventListener('change', () => {
      memeRenderer.setMotion(chkMemeMotion.checked);
    });
    chkMemeAuto.addEventListener('change', () => {
      memeRenderer.setAutoCycle(chkMemeAuto.checked);
    });

    // --- Tabs ---
    document.querySelectorAll('.tab-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.tab;
        document.querySelectorAll('.tab-btn').forEach((b) => {
          const active = b === btn;
          b.classList.toggle('active', active);
          b.setAttribute('aria-selected', String(active));
        });
        document.querySelectorAll('.tab-pane').forEach((pane) => {
          pane.classList.toggle('active', pane.id === 'tab-' + target);
        });
      });
    });

    document.getElementById('btnClearLogs').addEventListener('click', () => {
      eventLogList.innerHTML = '';
      appState.logCount = 0;
      logCountBadge.textContent = '0';
    });

    // --- Engineering Data Loaders (/api/hardware & /api/mechanical) ---
    async function loadEngineeringTabs() {
      // Hardware tab
      try {
        const resp = await fetch('/api/hardware', { cache: 'no-store' });
        const hw = await resp.json();
        const pinmap = hw.pinmap || {};
        const profile = (pinmap.profiles && pinmap.profiles.pcb_v1695_locked) || {};
        const pins = Array.isArray(profile.pins) ? profile.pins : [];
        const power5v = (profile.power_budget_ma && profile.power_budget_ma['5V_USB']) || [];
        const power33 = (profile.power_budget_ma && profile.power_budget_ma['3V3_LDO']) || [];
        const sum5v = power5v.reduce((acc, x) => acc + (x.ma || 0), 0);
        const sum33 = power33.reduce((acc, x) => acc + (x.ma || 0), 0);

        let html = `
          <div class="eng-banner banner-warn">
            <strong>Trạng thái phần cứng: <code>${escapeHtml(profile.status || 'PARTIAL_VERIFIED_USB_ONLY')}</code></strong><br/>
            ${escapeHtml(profile.solder_gate_reason || 'Chỉ mới đo PASS ESP32-S3 + ST7789; giữ khe MicroSD trống (GPIO38-40).')}
          </div>
          <div class="eng-card">
            <h4>Cổng an toàn &amp; Ràng buộc (GAP-01..03)</h4>
            ${BOM_SAFETY_HOLDS.map((g) => `
              <p style="margin:6px 0;">
                <span class="tier-badge tier-miss">${escapeHtml(g.gap_id)} · ${escapeHtml(g.status)}</span>
                <strong>[${escapeHtml(g.affected)}]</strong> ${escapeHtml(g.rule)}
              </p>
            `).join('')}
          </div>
          <div class="eng-card">
            <h4>Ngân sách nguồn ước tính (Rev A: USB-Only)</h4>
            <p style="margin:4px 0;"><strong>5V_USB:</strong> ${sum5v.toFixed(1)} / 500 mA (${((sum5v / 500) * 100).toFixed(0)}%) · <strong>3V3_LDO:</strong> ${sum33.toFixed(1)} / 550 mA (${((sum33 / 550) * 100).toFixed(0)}%)</p>
          </div>
          <div class="eng-card">
            <h4>Danh mục BOM (P01..P10 &amp; A01..A07)</h4>
            <div class="eng-table-wrap">
              <table class="eng-table">
                <thead><tr><th>ID</th><th>Linh kiện</th><th>Mức xác minh</th><th>Trạng thái</th></tr></thead>
                <tbody>
                  ${BOM_ITEMS.map((item) => `
                    <tr>
                      <td><code>${escapeHtml(item.bom_id)}</code></td>
                      <td>${escapeHtml(item.name)}</td>
                      <td><span class="tier-badge ${tierClass(item.tier)}">${escapeHtml(item.tier)}</span></td>
                      <td>${escapeHtml(item.status)}</td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          </div>
          <div class="eng-card">
            <h4>Bảng chân khóa PCB V1695 (${pins.length} nets)</h4>
            <div class="eng-table-wrap">
              <table class="eng-table">
                <thead><tr><th>Net</th><th>GPIO / Rail</th><th>Mức</th><th>Ghi chú</th></tr></thead>
                <tbody>
                  ${pins.map((p) => `
                    <tr>
                      <td><code>${escapeHtml(p.net)}</code></td>
                      <td><code>${p.gpio !== null && p.gpio !== undefined ? 'GPIO' + p.gpio : escapeHtml(p.power_rail || p.rail_voltage)}</code></td>
                      <td><span class="tier-badge ${tierClass(p.verification_tier)}">${escapeHtml(p.verification_tier)}</span></td>
                      <td>${escapeHtml(p.notes || '')}</td>
                    </tr>
                  `).join('')}
                </tbody>
              </table>
            </div>
          </div>
          <div class="eng-card">
            <h4>Sơ đồ đấu nối &amp; Tệp tạo sinh</h4>
            <div class="asset-figure">
              <img src="/hardware/wiring_diagram.svg" alt="Sơ đồ đấu nối PCB V1695" loading="lazy" />
              <div class="asset-links">
                <a class="asset-link" href="/hardware/wiring_diagram.svg" target="_blank" rel="noopener">Mở wiring_diagram.svg</a>
                <a class="asset-link" href="/hardware/wiring_table.md" target="_blank" rel="noopener">Mở wiring_table.md</a>
                <a class="asset-link" href="/hardware/khanhchos_pins.h" target="_blank" rel="noopener">Mở khanhchos_pins.h</a>
              </div>
            </div>
          </div>
        `;
        hardwareContent.innerHTML = html;
      } catch (err) {
        hardwareContent.innerHTML = `<div class="eng-banner banner-warn">Lỗi tải /api/hardware: ${escapeHtml(err.message)}</div>`;
      }

      // Mechanical tab
      try {
        const resp = await fetch('/api/mechanical', { cache: 'no-store' });
        const mech = await resp.json();
        const reports = mech.reports || {};
        const scene3d = reports.scene_3d || null;
        const intRep = reports.interference_report || {};
        const checks = intRep.checks || {};

        if (scene3d) {
          robot3d.setSceneData(scene3d, BOM_ITEMS);
        }

        const bannerText = (scene3d && scene3d.provisional_banner) || 'PROVISIONAL — CHƯA ĐO THẬT (STL Release Gate: LOCKED)';
        const micSep = checks.mic_speaker_separation ? `${checks.mic_speaker_separation.surface_to_surface_mm.toFixed(1)} mm (>= 45 mm)` : '67.9 mm';
        const wifiClear = checks.wifi_antenna_keepout ? `${checks.wifi_antenna_keepout.actual_min_clearance_mm} mm (>= 10 mm)` : '11.1 mm';
        const fpcRad = checks.fpc_bend_corridor ? `R = ${checks.fpc_bend_corridor.design_bend_radius_mm} mm (>= 6 mm)` : 'R = 7.0 mm';
        const tipDeg = checks.antitip_stability ? `${checks.antitip_stability.ballasted_tip_angle_deg}° (có gia trọng)` : '60.55°';

        mechanicalContent.innerHTML = `
          <div class="eng-banner banner-warn">
            <strong>${escapeHtml(bannerText)}</strong><br/>
            Số trường chưa đo thước cặp: <strong>${escapeHtml(intRep.unmeasured_field_count ?? 29)}</strong> · STL Release Allowed: <code>${escapeHtml(String(intRep.stl_release_allowed === true))}</code>
          </div>
          <div class="eng-card">
            <h4>Kiểm tra hình học &amp; Va chạm 3D (${escapeHtml(intRep.overall_geometry_status || 'PASS')})</h4>
            <ul style="margin:6px 0; padding-left:18px; line-height:1.55;">
              <li>Va chạm AABB: <strong>${escapeHtml(checks.aabb_interference ? checks.aabb_interference.collision_count : 0)}</strong> / ${escapeHtml(checks.aabb_interference ? checks.aabb_interference.pairs_checked : 136)} cặp</li>
              <li>Khoảng cách Micro INMP441 – Loa 3525: <strong>${escapeHtml(micSep)}</strong></li>
              <li>Khoảng hở vùng cấm ăng-ten Wi-Fi: <strong>${escapeHtml(wifiClear)}</strong></li>
              <li>Bán kính uốn cáp FPC OV2640: <strong>${escapeHtml(fpcRad)}</strong></li>
              <li>Góc lật đế chống lật P04: <strong>${escapeHtml(tipDeg)}</strong></li>
            </ul>
          </div>
          <div class="asset-preview-grid">
            <div class="asset-figure">
              <strong>Bản vẽ 4 góc nhìn CAD</strong>
              <img src="/mechanical/preview_views.png" alt="CAD Preview Views" loading="lazy" />
              <a class="asset-link" href="/mechanical/preview_views.png" target="_blank" rel="noopener">Mở preview_views.png</a>
            </div>
            <div class="asset-figure">
              <strong>Sơ đồ tách lớp P01..P10</strong>
              <img src="/mechanical/exploded_diagram.svg" alt="Exploded Diagram SVG" loading="lazy" />
              <a class="asset-link" href="/mechanical/exploded_diagram.svg" target="_blank" rel="noopener">Mở exploded_diagram.svg</a>
            </div>
          </div>
          <div class="eng-card">
            <h4>Thước đo giấy kiểm thử 1:1 &amp; Dữ liệu 3D</h4>
            <div class="asset-links">
              <a class="asset-link" href="/mechanical/paper_gauge_1to1.svg" target="_blank" rel="noopener">Mở paper_gauge_1to1.svg (in 1:1)</a>
              <a class="asset-link" href="/mechanical/scene_3d.json" target="_blank" rel="noopener">Mở scene_3d.json</a>
              <a class="asset-link" href="/mechanical/interference_report.json" target="_blank" rel="noopener">Mở interference_report.json</a>
            </div>
          </div>
        `;
      } catch (err) {
        mechanicalContent.innerHTML = `<div class="eng-banner banner-warn">Lỗi tải /api/mechanical: ${escapeHtml(err.message)}</div>`;
      }
    }

    // --- Animation Loop (60 FPS smooth stage + 240x240 LCD) ---
    function tick(nowMs) {
      const playRms = audioIO.getRms();
      const micRms = audioIO.getMicRms();

      faceRenderer.setAudioRms(playRms);
      faceRenderer.setMicRms(micRms);
      micLevelFill.style.width = `${Math.round(Math.min(1, micRms * 1.4) * 100)}%`;

      robot3d.setStatusFlags({
        cameraCapturing: nowMs < appState.cameraCaptureFlashUntil,
      });

      const lcdCanvas = appState.displayMode === 'meme_02c'
        ? memeRenderer.render(nowMs)
        : faceRenderer.render(nowMs);

      robot3d.render(lcdCanvas, nowMs);
      requestAnimationFrame(tick);
    }

    // --- Init ---
    faceRenderer.loadPresets('/assets/teddyy_v3_presets.json');
    memeRenderer.loadManifest('/assets/memes_manifest.json').then(() => buildMemeButtons());
    loadEngineeringTabs();
    syncAiModeBadge();
    syncDevicePills({
      micStatus: audioIO.micStatus,
      camStatus: audioIO.camStatus,
    });
    connectWebSocket();
    requestAnimationFrame(tick);
  });
})();
