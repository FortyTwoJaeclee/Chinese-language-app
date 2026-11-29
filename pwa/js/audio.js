// B7: one shared <audio> element; fetch (no Range) → Blob → object URL; AbortController + play
// token cancel stale plays; zh-CN speechSynthesis fallback (never ko-KR).
import { loadAudioIndex } from './data.js';

let el = null;
let objectUrl = null;
let controller = null;
let token = 0;
let zhVoice = null;
let onMessage = () => {};

function pickChineseVoice() {
  if (!('speechSynthesis' in globalThis)) return null;
  const voices = globalThis.speechSynthesis.getVoices() || [];
  if (!voices.length) return zhVoice;
  const norm = (v) => (v.lang || '').toLowerCase().replace('_', '-');
  const match =
    voices.find((v) => norm(v) === 'zh-cn') ||
    voices.find((v) => norm(v).startsWith('zh-hans')) ||
    voices.find((v) => norm(v) === 'zh-sg') ||
    voices.find((v) => norm(v).startsWith('zh-tw')) ||
    voices.find((v) => norm(v).startsWith('zh'));
  if (match) zhVoice = match;
  return zhVoice;
}

function revoke() {
  if (objectUrl) {
    URL.revokeObjectURL(objectUrl);
    objectUrl = null;
  }
}

export function initAudio({ message } = {}) {
  if (typeof message === 'function') onMessage = message;
  if (el) return;
  el = document.createElement('audio');
  el.preload = 'none';
  el.hidden = true;
  el.addEventListener('ended', () => {
    el.removeAttribute('src');
    revoke();
  });
  document.body.appendChild(el);
  if ('speechSynthesis' in globalThis) {
    pickChineseVoice();
    globalThis.speechSynthesis.addEventListener('voiceschanged', pickChineseVoice);
  }
}

export function stopAudio() {
  token += 1;
  if (controller) {
    controller.abort();
    controller = null;
  }
  if (el) {
    el.pause();
    el.removeAttribute('src');
  }
  revoke();
  if ('speechSynthesis' in globalThis) globalThis.speechSynthesis.cancel();
}

function speakTts(text) {
  if (!('speechSynthesis' in globalThis)) {
    onMessage('이 브라우저에서는 음성 합성을 지원하지 않습니다.', 'err');
    return;
  }
  const voice = pickChineseVoice();
  if (!voice) {
    onMessage('원어민 음원이 없는 글자이며 기기에 중국어(zh-CN) TTS 음성이 없습니다. 설정 > 텍스트 읽어주기(TTS)에서 중국어(중국) 음성을 설치해 주세요.', 'err');
    return;
  }
  const u = new SpeechSynthesisUtterance(text);
  u.voice = voice;
  u.lang = voice.lang || 'zh-CN';
  u.rate = 0.85;
  globalThis.speechSynthesis.speak(u);
}

/** Play audio for an audio key (hanzi char or word audio_key); fall back to zh-CN TTS of `text`. */
export async function play(key, text) {
  initAudio();
  stopAudio();
  const my = token;
  const spoken = text || (key ? key.split('__')[0] : '');
  const available = await loadAudioIndex();
  if (my !== token) return;
  if (!key || !available.has(key)) {
    speakTts(spoken);
    return;
  }
  controller = new AbortController();
  try {
    const res = await fetch(`./audio/cmn-${encodeURIComponent(key)}.mp3`, { signal: controller.signal });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    if (my !== token) return;
    revoke();
    objectUrl = URL.createObjectURL(blob);
    el.src = objectUrl;
    await el.play();
  } catch (e) {
    if (my !== token || (e && e.name === 'AbortError')) return;
    speakTts(spoken);
  } finally {
    if (my === token) controller = null;
  }
}
