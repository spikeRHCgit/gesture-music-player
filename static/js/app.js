/**
 * 手势音乐播放器 - 前端逻辑
 * SocketIO 客户端 + UI 交互
 */

// ====== 手势中文映射 ======
const GESTURE_DISPLAY = {
    'Open':        { icon: '✋', text: '播放' },
    'Fist':        { icon: '✊', text: '暂停' },
    'Thumb Up':    { icon: '👍', text: '下一曲' },
    'Index Up':    { icon: '☝️', text: '上一曲' },
    'Pinch':       { icon: '🤏', text: '静音' },
    'Index Bend':  { icon: '☝️', text: '音量 +5%' },
    'Middle Bend': { icon: '🖕', text: '音量 -5%' },
    'Unknown':     { icon: '❓', text: '未识别' },
};

// ====== DOM 元素缓存 ======
const dom = {
    albumIcon:    document.getElementById('albumIcon'),
    albumArt:     document.querySelector('.album-art'),
    trackName:    document.getElementById('trackName'),
    trackArtist:  document.getElementById('trackArtist'),
    currentTime:  document.getElementById('currentTime'),
    totalTime:    document.getElementById('totalTime'),
    progressBar:  document.getElementById('progressBar'),
    progressFill: document.getElementById('progressFill'),
    progressKnob: document.getElementById('progressKnob'),
    btnPrev:      document.getElementById('btnPrev'),
    btnToggle:    document.getElementById('btnToggle'),
    btnNext:      document.getElementById('btnNext'),
    playIcon:     document.getElementById('playIcon'),
    volumeBar:    document.getElementById('volumeBar'),
    volumeFill:   document.getElementById('volumeFill'),
    volumeKnob:   document.getElementById('volumeKnob'),
    volumeIcon:   document.getElementById('volumeIcon'),
    volumeLabel:  document.getElementById('volumeLabel'),
    gestureDot:   document.getElementById('gestureDot'),
    gestureText:  document.getElementById('gestureText'),
};

// ====== 状态 ======
let state = {
    playing: false,
    currentTrack: '',
    volume: 0.5,
    position: 0,
    duration: 0,
};

let progressTimer = null;  // 本地进度更新定时器

// ====== SocketIO 连接 ======
const socket = io();

socket.on('connect', () => {
    console.log('[SocketIO] 已连接');
    // 初次加载拉取完整状态
    fetchInitialState();
});

socket.on('disconnect', () => {
    console.log('[SocketIO] 连接断开');
});

// 监听播放状态更新
socket.on('state_update', (data) => {
    updateState(data);
});

// 监听手势更新
socket.on('gesture_update', (data) => {
    updateGesture(data);
});

// ====== 初始化 ======

async function fetchInitialState() {
    try {
        const resp = await fetch('/api/state');
        const data = await resp.json();
        updateState(data);
    } catch (e) {
        console.error('[Init] 获取初始状态失败:', e);
    }
}

// ====== 状态更新 ======

function updateState(data) {
    state.playing = data.playing;
    state.volume = data.volume;
    state.position = data.position;
    state.duration = data.duration;
    state.currentTrack = data.current_track;

    // 曲目名（去掉扩展名）
    const name = data.current_track || '未加载曲目';
    const displayName = name.replace(/\.[^.]+$/, '');
    dom.trackName.textContent = displayName;

    // 播放/暂停按钮
    dom.playIcon.textContent = state.playing ? '⏸' : '▶';
    dom.btnToggle.classList.toggle('playing', state.playing);

    // 封面旋转
    dom.albumArt.classList.toggle('spinning', state.playing);

    // 进度条
    updateProgress(state.position, state.duration);

    // 音量
    updateVolumeUI(state.volume);

    // 时长
    dom.totalTime.textContent = formatTime(state.duration);

    // 本地进度定时器
    manageProgressTimer();
}

function updateProgress(position, duration) {
    const pct = duration > 0 ? (position / duration) * 100 : 0;
    const clampedPct = Math.min(100, Math.max(0, pct));
    dom.progressFill.style.width = clampedPct + '%';
    dom.progressKnob.style.left = clampedPct + '%';
    dom.currentTime.textContent = formatTime(position);
}

function updateVolumeUI(volume) {
    const pct = volume * 100;
    dom.volumeFill.style.width = pct + '%';
    dom.volumeKnob.style.left = pct + '%';
    dom.volumeLabel.textContent = Math.round(pct) + '%';

    // 音量图标
    if (volume === 0) {
        dom.volumeIcon.textContent = '🔇';
    } else if (volume < 0.5) {
        dom.volumeIcon.textContent = '🔉';
    } else {
        dom.volumeIcon.textContent = '🔊';
    }
}

// ====== 手势显示 ======

function updateGesture(data) {
    const gesture = data.gesture;
    const handDetected = data.hand_detected;

    // 状态点
    dom.gestureDot.classList.toggle('active', handDetected);

    if (gesture && GESTURE_DISPLAY[gesture]) {
        const info = GESTURE_DISPLAY[gesture];
        dom.gestureText.textContent = `${info.icon} ${info.text}`;

        // 闪烁动画
        dom.gestureText.classList.remove('gesture-flash');
        void dom.gestureText.offsetWidth;  // 触发 reflow 重启动画
        dom.gestureText.classList.add('gesture-flash');
    } else if (!handDetected) {
        dom.gestureText.textContent = '等待手势...';
    }
}

// ====== 本地进度定时器 ======

function manageProgressTimer() {
    if (state.playing) {
        if (!progressTimer) {
            const startTime = Date.now();
            const startPos = state.position;
            progressTimer = setInterval(() => {
                const elapsed = (Date.now() - startTime) / 1000;
                const pos = startPos + elapsed;
                if (pos <= state.duration) {
                    updateProgress(pos, state.duration);
                }
            }, 250);
        }
    } else {
        if (progressTimer) {
            clearInterval(progressTimer);
            progressTimer = null;
        }
    }
}

// ====== 按钮事件 ======

dom.btnToggle.addEventListener('click', () => {
    socket.emit('control', { action: 'toggle' });
});

dom.btnPrev.addEventListener('click', () => {
    socket.emit('control', { action: 'prev' });
});

dom.btnNext.addEventListener('click', () => {
    socket.emit('control', { action: 'next' });
});

// ====== 进度条点击跳转 ======

dom.progressBar.addEventListener('click', (e) => {
    if (state.duration <= 0) return;
    const rect = dom.progressBar.getBoundingClientRect();
    const ratio = (e.clientX - rect.left) / rect.width;
    const seekTo = ratio * state.duration;
    socket.emit('control', { action: 'seek', value: seekTo });
});

// ====== 音量条交互 ======

let volumeDragging = false;

function setVolumeFromEvent(e) {
    const rect = dom.volumeBar.getBoundingClientRect();
    let ratio = (e.clientX - rect.left) / rect.width;
    ratio = Math.min(1, Math.max(0, ratio));
    updateVolumeUI(ratio);
    socket.emit('control', { action: 'volume', value: ratio });
}

dom.volumeBar.addEventListener('mousedown', (e) => {
    volumeDragging = true;
    setVolumeFromEvent(e);
});

document.addEventListener('mousemove', (e) => {
    if (volumeDragging) {
        setVolumeFromEvent(e);
    }
});

document.addEventListener('mouseup', () => {
    volumeDragging = false;
});

// ====== 工具函数 ======

function formatTime(seconds) {
    if (!seconds || seconds < 0) return '0:00';
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return m + ':' + s.toString().padStart(2, '0');
}
