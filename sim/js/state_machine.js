/**
 * Exact JavaScript mirror of Xiaozhi DeviceStateMachine (SHA e954b6b3)
 * matching shared/protocol_schema.json and shared/state_machine.py.
 *
 * Works in:
 *  - Browser <script> (attaches window.KhanhChosStateMachine + DeviceStateMachine)
 *  - Node.js CommonJS (module.exports) & ESM default/named interop
 */
const _khanhchosStateMachineApi = (function () {
  'use strict';

  const SCHEMA_VERSION = '1.0.0';
  const XIAOZHI_SHA = 'e954b6b32bab1eb660df8a96919494d849d1dcba';

  const DEVICE_STATES = Object.freeze([
    'unknown',
    'starting',
    'wifi_configuring',
    'idle',
    'connecting',
    'listening',
    'speaking',
    'notifying',
    'upgrading',
    'activating',
    'audio_testing',
    'fatal_error',
  ]);

  const STATE_LABELS_VI = Object.freeze({
    unknown: 'Chưa khởi tạo',
    starting: 'Đang khởi động',
    wifi_configuring: 'Cấu hình Wi-Fi',
    idle: 'Đang chờ',
    connecting: 'Đang kết nối',
    listening: 'Đang nghe',
    speaking: 'Đang nói',
    notifying: 'Thông báo',
    upgrading: 'Cập nhật',
    activating: 'Đang kích hoạt',
    audio_testing: 'Kiểm tra âm thanh',
    fatal_error: 'Lỗi nghiêm trọng',
  });

  const TRANSITIONS = Object.freeze({
    unknown: Object.freeze(['unknown', 'starting']),
    starting: Object.freeze(['starting', 'wifi_configuring', 'activating']),
    wifi_configuring: Object.freeze(['wifi_configuring', 'activating', 'audio_testing']),
    audio_testing: Object.freeze(['audio_testing', 'wifi_configuring']),
    activating: Object.freeze(['activating', 'upgrading', 'idle', 'wifi_configuring']),
    upgrading: Object.freeze(['upgrading', 'idle', 'activating']),
    idle: Object.freeze([
      'idle',
      'connecting',
      'listening',
      'speaking',
      'notifying',
      'activating',
      'upgrading',
      'wifi_configuring',
    ]),
    connecting: Object.freeze(['connecting', 'idle', 'listening']),
    listening: Object.freeze(['listening', 'speaking', 'idle']),
    speaking: Object.freeze(['speaking', 'listening', 'idle']),
    notifying: Object.freeze(['notifying', 'idle']),
    fatal_error: Object.freeze(['fatal_error']),
  });

  const UI_SUBSTATES = Object.freeze({
    thinking: Object.freeze({
      label_vi: 'Đang xử lý',
      parent_device_state: 'listening',
    }),
    offline: Object.freeze({
      label_vi: 'Mất kết nối',
      parent_device_state: 'idle',
    }),
  });

  const EMOTIONS = Object.freeze([
    { id: 'idle', label_vi: 'Bình thường', faces_02b: 'IDLE', meme_02c: 'HELLO', xiaozhi_aliases: ['neutral', 'idle', 'relaxed'] },
    { id: 'joy', label_vi: 'Vui vẻ', faces_02b: 'HAPPY', meme_02c: 'CUTE', xiaozhi_aliases: ['happy', 'joy', 'laughing', 'funny'] },
    { id: 'curious', label_vi: 'Tò mò', faces_02b: 'CURIOUS', meme_02c: 'JUDGE', xiaozhi_aliases: ['curious', 'thinking', 'confused'] },
    { id: 'sad', label_vi: 'Buồn', faces_02b: 'SAD', meme_02c: 'SLEEP', xiaozhi_aliases: ['sad', 'crying', 'embarrassed'] },
    { id: 'sleep', label_vi: 'Buồn ngủ', faces_02b: 'SLEEP', meme_02c: 'SLEEP', xiaozhi_aliases: ['sleepy', 'sleep'] },
    { id: 'wink', label_vi: 'Nháy mắt', faces_02b: 'WINK', meme_02c: 'CHAD', xiaozhi_aliases: ['wink', 'cool', 'silly'] },
    { id: 'wow', label_vi: 'Ngạc nhiên', faces_02b: 'WOW', meme_02c: 'BEP', xiaozhi_aliases: ['surprised', 'shocked', 'wow'] },
    { id: 'love', label_vi: 'Yêu thích', faces_02b: 'LOVE', meme_02c: 'CUTE', xiaozhi_aliases: ['loving', 'love', 'kissy'] },
    { id: 'angry', label_vi: 'Nổi cáu', faces_02b: 'THINK', meme_02c: 'ANGRY', xiaozhi_aliases: ['angry'] },
  ]);

  function resolveEmotion(nameOrAlias) {
    const key = String(nameOrAlias || 'idle').trim().toLowerCase();
    for (let i = 0; i < EMOTIONS.length; i += 1) {
      const em = EMOTIONS[i];
      if (em.id === key || em.faces_02b.toLowerCase() === key || em.meme_02c.toLowerCase() === key) {
        return em;
      }
      if (em.xiaozhi_aliases.indexOf(key) !== -1) {
        return em;
      }
    }
    return EMOTIONS[0];
  }

  function getStateLabelVi(state, uiSubstate) {
    if (uiSubstate && Object.prototype.hasOwnProperty.call(UI_SUBSTATES, uiSubstate)) {
      return UI_SUBSTATES[uiSubstate].label_vi;
    }
    if (Object.prototype.hasOwnProperty.call(STATE_LABELS_VI, state)) {
      return STATE_LABELS_VI[state];
    }
    return String(state || 'Không xác định');
  }

  class DeviceStateMachine {
    constructor(initialState, schema) {
      const init = initialState === undefined ? 'unknown' : initialState;
      const srcStates = (schema && Array.isArray(schema.device_states)) ? schema.device_states : DEVICE_STATES;
      const srcTransitions = (schema && schema.transitions) ? schema.transitions : TRANSITIONS;

      this.states = srcStates.slice();
      this.transitions = {};
      for (let i = 0; i < this.states.length; i += 1) {
        const st = this.states[i];
        const allowed = Array.isArray(srcTransitions[st]) ? srcTransitions[st] : [];
        this.transitions[st] = new Set(allowed);
      }

      if (this.states.indexOf(init) === -1) {
        throw new Error('Unknown initial state: ' + init);
      }
      this._state = init;
      this._listeners = [];
      this._nextId = 1;
    }

    getState() {
      return this._state;
    }

    get_state() {
      return this.getState();
    }

    static getStateName(state, schema) {
      const list = (schema && Array.isArray(schema.device_states)) ? schema.device_states : DEVICE_STATES;
      return list.indexOf(state) !== -1 ? state : 'invalid_state';
    }

    static get_state_name(state, schema) {
      return DeviceStateMachine.getStateName(state, schema);
    }

    _isValid(src, dst) {
      if (!Object.prototype.hasOwnProperty.call(this.transitions, dst)) {
        return false;
      }
      if (src === dst) {
        return true;
      }
      const allowed = this.transitions[src];
      return Boolean(allowed && allowed.has(dst));
    }

    canTransitionTo(target) {
      return this._isValid(this._state, target);
    }

    can_transition_to(target) {
      return this.canTransitionTo(target);
    }

    transitionTo(newState) {
      const oldState = this._state;
      if (oldState === newState) {
        return this._isValid(oldState, newState);
      }
      if (!this._isValid(oldState, newState)) {
        return false;
      }
      this._state = newState;
      const snapshot = this._listeners.slice();
      for (let i = 0; i < snapshot.length; i += 1) {
        try {
          snapshot[i].cb(oldState, newState);
        } catch (_err) {
          // Listener errors must not corrupt state machine invariants
        }
      }
      return true;
    }

    transition_to(newState) {
      return this.transitionTo(newState);
    }

    addStateChangeListener(cb) {
      if (typeof cb !== 'function') {
        throw new TypeError('State listener must be a function');
      }
      const id = this._nextId;
      this._nextId += 1;
      this._listeners.push({ id: id, cb: cb });
      return id;
    }

    add_state_change_listener(cb) {
      return this.addStateChangeListener(cb);
    }

    removeStateChangeListener(listenerId) {
      this._listeners = this._listeners.filter(function (entry) {
        return entry.id !== listenerId;
      });
    }

    remove_state_change_listener(listenerId) {
      this.removeStateChangeListener(listenerId);
    }

    resetForTest(state) {
      const target = state === undefined ? 'idle' : state;
      if (this.states.indexOf(target) === -1) {
        throw new Error('Unknown state: ' + target);
      }
      this._state = target;
    }

    reset_for_test(state) {
      this.resetForTest(state);
    }
  }

  function bootToIdle(sm) {
    const machine = sm || new DeviceStateMachine('unknown');
    const path = ['starting', 'activating', 'idle'];
    for (let i = 0; i < path.length; i += 1) {
      if (!machine.transitionTo(path[i])) {
        throw new Error('Failed startup transition to ' + path[i]);
      }
    }
    return machine;
  }

  return {
    SCHEMA_VERSION: SCHEMA_VERSION,
    XIAOZHI_SHA: XIAOZHI_SHA,
    DEVICE_STATES: DEVICE_STATES,
    device_states: DEVICE_STATES,
    STATE_LABELS_VI: STATE_LABELS_VI,
    state_labels_vi: STATE_LABELS_VI,
    TRANSITIONS: TRANSITIONS,
    transitions: TRANSITIONS,
    UI_SUBSTATES: UI_SUBSTATES,
    ui_substates: UI_SUBSTATES,
    EMOTIONS: EMOTIONS,
    emotions: EMOTIONS,
    resolveEmotion: resolveEmotion,
    getStateLabelVi: getStateLabelVi,
    DeviceStateMachine: DeviceStateMachine,
    bootToIdle: bootToIdle,
    boot_to_idle: bootToIdle,
  };
})();

if (typeof module !== 'undefined' && module.exports) {
  module.exports.SCHEMA_VERSION = _khanhchosStateMachineApi.SCHEMA_VERSION;
  module.exports.XIAOZHI_SHA = _khanhchosStateMachineApi.XIAOZHI_SHA;
  module.exports.DEVICE_STATES = _khanhchosStateMachineApi.DEVICE_STATES;
  module.exports.device_states = _khanhchosStateMachineApi.device_states;
  module.exports.STATE_LABELS_VI = _khanhchosStateMachineApi.STATE_LABELS_VI;
  module.exports.state_labels_vi = _khanhchosStateMachineApi.state_labels_vi;
  module.exports.TRANSITIONS = _khanhchosStateMachineApi.TRANSITIONS;
  module.exports.transitions = _khanhchosStateMachineApi.transitions;
  module.exports.UI_SUBSTATES = _khanhchosStateMachineApi.UI_SUBSTATES;
  module.exports.ui_substates = _khanhchosStateMachineApi.ui_substates;
  module.exports.EMOTIONS = _khanhchosStateMachineApi.EMOTIONS;
  module.exports.emotions = _khanhchosStateMachineApi.emotions;
  module.exports.resolveEmotion = _khanhchosStateMachineApi.resolveEmotion;
  module.exports.getStateLabelVi = _khanhchosStateMachineApi.getStateLabelVi;
  module.exports.DeviceStateMachine = _khanhchosStateMachineApi.DeviceStateMachine;
  module.exports.bootToIdle = _khanhchosStateMachineApi.bootToIdle;
  module.exports.boot_to_idle = _khanhchosStateMachineApi.boot_to_idle;
} else if (typeof globalThis !== 'undefined') {
  globalThis.KhanhChosStateMachine = _khanhchosStateMachineApi;
  globalThis.DeviceStateMachine = _khanhchosStateMachineApi.DeviceStateMachine;
  globalThis.bootToIdle = _khanhchosStateMachineApi.bootToIdle;
}
