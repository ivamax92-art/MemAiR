// static/js/editor.js
(function () {
    'use strict';

    const root = document.getElementById('editorRoot');
    if (!root) return;

    const canvas = document.getElementById('memeCanvas');
    const ctx = canvas.getContext('2d');

    const INITIAL_MEME_ID = root.dataset.memeId || '';
    const CURRENT_USER_ID = root.dataset.userId || '';
    const IS_AUTHENTICATED = root.dataset.auth === 'true';

    const state = {
        bgImage: null,
        bgScale: 1,
        bgOffsetX: 0,
        bgOffsetY: 0,
        objects: [],
        selectedId: null,
        tool: 'select',
        nextId: 1,
        brushColor: '#000000',
        brushSize: 5,
        shapeColor: '#e462fb',
        shapeStroke: 4,
        activeBrushLayerId: null,
        isDrawing: false,
        isDrawingShape: false,
        currentPath: [],
        currentShape: null,
        history: [],
        historyIndex: -1,
        maxHistory: 100,
        isDragging: false,
        dragOffsetX: 0,
        dragOffsetY: 0,
        stickerImages: {},
        memeId: null,
        memeStatus: null,
        bgFile: null,
        bgUrl: null,
        isResizing: false,
        resizeHandle: null,
        startSize: 0,
        startAngle: 0,
        startX: 0,
        startY: 0,
        isCanvasResizing: false,
        resizeEdge: null,
        startCanvasW: 0,
        startCanvasH: 0,
        currentScale: 1
    };

    // ============================================================
    // УТИЛИТЫ
    // ============================================================
    function getMousePos(e) {
        const rect = canvas.getBoundingClientRect();
        return {
            x: (e.clientX - rect.left) * (canvas.width / rect.width),
            y: (e.clientY - rect.top) * (canvas.height / rect.height)
        };
    }

    function loadImage(src) {
        return new Promise((resolve, reject) => {
            const img = new Image();
            img.crossOrigin = 'Anonymous';
            img.onload = () => resolve(img);
            img.onerror = () => reject(new Error('Не удалось загрузить изображение'));
            img.src = src;
        });
    }

    function setSaveStatus(message, isError) {
        const el = document.getElementById('saveStatus');
        if (!el) return;
        el.textContent = message || '';
        el.classList.toggle('btn-save-status-err', !!isError);
        el.classList.toggle('btn-save-status-ok', !isError && !!message);
    }

    function updateCanvasSizeLabel() {
        const el = document.getElementById('canvasSizeLabel');
        if (el) el.textContent = `${canvas.width} × ${canvas.height}`;
    }

    async function api(method, url, body, isForm) {
        const opts = { method, headers: {} };
        if (body !== undefined && body !== null) {
            if (isForm) opts.body = body;
            else {
                opts.headers['Content-Type'] = 'application/json';
                opts.body = JSON.stringify(body);
            }
        }
        const resp = await fetch(url, opts);
        if (resp.status === 401) {
            window.location.href = '/login?next=' + encodeURIComponent(window.location.pathname + window.location.search);
            throw new Error('Требуется вход');
        }
        if (!resp.ok) {
            let message = 'Ошибка ' + resp.status;
            try {
                const data = await resp.json();
                if (data && data.error) message = data.error;
            } catch (e) {}
            throw new Error(message);
        }
        if (resp.status === 204) return null;
        const ct = resp.headers.get('content-type') || '';
        return ct.includes('application/json') ? resp.json() : null;
    }

    function getObjCenter(obj) {
        if (obj.type === 'text' || obj.type === 'sticker') return { x: obj.x, y: obj.y };
        if (obj.type === 'shape') return { x: (obj.x1 + obj.x2) / 2, y: (obj.y1 + obj.y2) / 2 };
        return { x: 0, y: 0 };
    }

    function getObjSize(obj) {
        if (obj.type === 'text') {
            ctx.font = `bold ${obj.fontSize}px ${obj.fontFamily}`;
            const metrics = ctx.measureText(obj.text);
            return { w: metrics.width, h: obj.fontSize };
        }
        if (obj.type === 'sticker') return { w: obj.size, h: obj.size };
        if (obj.type === 'shape') return { w: Math.abs(obj.x2 - obj.x1), h: Math.abs(obj.y2 - obj.y1) };
        return { w: 0, h: 0 };
    }

    // ============================================================
    // ИНИЦИАЛИЗАЦИЯ
    // ============================================================
    async function init() {
        bindToolbar();
        bindCanvasEvents();
        bindPanels();
        bindKeyboard();

        if (INITIAL_MEME_ID) {
            try {
                await loadProject(INITIAL_MEME_ID);
            } catch (e) {
                render();
                saveHistory();
                setSaveStatus('Не удалось загрузить проект: ' + (e.message || e), true);
            }
        } else {
            render();
            saveHistory();
            renderProperties();
        }

        updateCanvasSizeLabel();
        await loadStickers();
    }

    // ============================================================
    // ПРИВЯЗКА СОБЫТИЙ
    // ============================================================
    function bindToolbar() {
        document.getElementById('btnUploadBg').addEventListener('click', () => document.getElementById('bgUpload').click());
        document.getElementById('bgUpload').addEventListener('change', loadBackground);

        document.getElementById('btnAddImage').addEventListener('click', () => document.getElementById('imageUpload').click());
        document.getElementById('imageUpload').addEventListener('change', addImagesFromFiles);

        document.getElementById('btnTemplates').addEventListener('click', toggleTemplatePanel);

        document.getElementById('toolSelect').addEventListener('click', () => setTool('select'));
        document.getElementById('toolText').addEventListener('click', addText);
        document.getElementById('toolSticker').addEventListener('click', toggleStickerPanel);
        document.getElementById('toolBrush').addEventListener('click', () => setTool('brush'));
        document.getElementById('toolLine').addEventListener('click', () => setTool('line'));
        document.getElementById('toolRect').addEventListener('click', () => setTool('rect'));
        document.getElementById('toolCircle').addEventListener('click', () => setTool('circle'));

        document.getElementById('brushColorPicker').addEventListener('input', (e) => {
            state.brushColor = e.target.value;
            if (state.tool === 'brush') renderProperties();
        });
        document.getElementById('shapeColorPicker').addEventListener('input', (e) => {
            state.shapeColor = e.target.value;
            const obj = state.objects.find(o => o.id === state.selectedId);
            if (obj && obj.type === 'shape') { obj.color = state.shapeColor; render(); }
            else if (['line', 'rect', 'circle'].includes(state.tool)) renderProperties();
        });

        document.getElementById('btnZoomIn').addEventListener('click', () => zoomCanvas(1.2));
        document.getElementById('btnZoomOut').addEventListener('click', () => zoomCanvas(0.8));
        document.getElementById('btnZoomReset').addEventListener('click', () => zoomCanvas(1));

        document.getElementById('btnUndo').addEventListener('click', undo);
        document.getElementById('btnRedo').addEventListener('click', redo);

        const saveBtn = document.getElementById('saveProjectBtn');
        if (saveBtn) saveBtn.addEventListener('click', saveProject);

        document.getElementById('downloadMemeBtn').addEventListener('click', downloadMeme);
        document.getElementById('newLayerBrushBtn').addEventListener('click', startNewLayerForBrush);
    }

    function bindPanels() {
        const stickerUploadBtn = document.getElementById('stickerUploadBtn');
        const stickerFileInput = document.getElementById('stickerFileInput');
        if (stickerUploadBtn && stickerFileInput) {
            stickerUploadBtn.addEventListener('click', () => stickerFileInput.click());
            stickerFileInput.addEventListener('change', async (e) => {
                const file = e.target.files && e.target.files[0];
                if (file) await uploadStickerFile(file);
                e.target.value = '';
            });
        }

        const templateSearch = document.getElementById('templateSearch');
        if (templateSearch) {
            let timer = null;
            templateSearch.addEventListener('input', () => {
                clearTimeout(timer);
                timer = setTimeout(() => loadTemplates(templateSearch.value.trim()), 300);
            });
        }

        const templateUploadBtn = document.getElementById('templateUploadBtn');
        const templateFileInput = document.getElementById('templateFileInput');
        if (templateUploadBtn && templateFileInput) {
            templateUploadBtn.addEventListener('click', () => templateFileInput.click());
            templateFileInput.addEventListener('change', async (e) => {
                const file = e.target.files && e.target.files[0];
                if (file) await uploadTemplateFile(file);
                e.target.value = '';
            });
        }
        const templateFromCanvasBtn = document.getElementById('templateFromCanvasBtn');
        if (templateFromCanvasBtn) templateFromCanvasBtn.addEventListener('click', saveCanvasAsTemplate);

        document.querySelectorAll('.canvas-resize-handle').forEach(h => {
            h.addEventListener('mousedown', (e) => {
                e.preventDefault(); e.stopPropagation();
                state.isCanvasResizing = true;
                state.resizeEdge = h.dataset.edge;
                state.startCanvasW = canvas.width;
                state.startCanvasH = canvas.height;
                state.startX = e.clientX;
                state.startY = e.clientY;
            });
        });

        document.addEventListener('mousemove', (e) => {
            if (!state.isCanvasResizing) return;
            const scale = canvas.getBoundingClientRect().width / canvas.width;
            const dx = (e.clientX - state.startX) / scale;
            const dy = (e.clientY - state.startY) / scale;

            let newW = state.startCanvasW;
            let newH = state.startCanvasH;
            let shiftX = 0, shiftY = 0;

            if (state.resizeEdge.includes('e')) newW = Math.max(50, state.startCanvasW + dx);
            if (state.resizeEdge.includes('w')) {
                newW = Math.max(50, state.startCanvasW - dx);
                shiftX = state.startCanvasW - newW;
            }
            if (state.resizeEdge.includes('s')) newH = Math.max(50, state.startCanvasH + dy);
            if (state.resizeEdge.includes('n')) {
                newH = Math.max(50, state.startCanvasH - dy);
                shiftY = state.startCanvasH - newH;
            }

            canvas.width = Math.round(newW);
            canvas.height = Math.round(newH);

            if (shiftX || shiftY) {
                state.objects.forEach(o => {
                    if (o.type === 'text' || o.type === 'sticker') { o.x += shiftX; o.y += shiftY; }
                    else if (o.type === 'shape') { o.x1 += shiftX; o.y1 += shiftY; o.x2 += shiftX; o.y2 += shiftY; }
                    else if (o.type === 'brush' && o.segments) {
                        o.segments.forEach(seg => seg.forEach(p => { p.x += shiftX; p.y += shiftY; }));
                    }
                });
                state.bgOffsetX += shiftX;
                state.bgOffsetY += shiftY;
            }
            updateCanvasSizeLabel();
            render();
        });

        document.addEventListener('mouseup', () => {
            if (state.isCanvasResizing) {
                state.isCanvasResizing = false;
                saveHistory();
            }
        });
    }

    function bindCanvasEvents() {
        canvas.addEventListener('mousedown', onMouseDown);
        canvas.addEventListener('mousemove', onMouseMove);
        canvas.addEventListener('mouseup', onMouseUp);
        canvas.addEventListener('mouseleave', onMouseUp);
    }

    function bindKeyboard() {
        document.addEventListener('keydown', (e) => {
            const tag = (e.target && e.target.tagName) || '';
            if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

            if (e.ctrlKey && e.key.toLowerCase() === 'z') { e.preventDefault(); undo(); }
            if (e.ctrlKey && e.key.toLowerCase() === 'y') { e.preventDefault(); redo(); }
            if (e.key === 'Delete' && state.selectedId) { deleteSelected(); }

            if (state.selectedId && ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) {
                e.preventDefault();
                const obj = state.objects.find(o => o.id === state.selectedId);
                if (!obj) return;
                const step = e.shiftKey ? 10 : 1;
                if (obj.type === 'shape') {
                    if (e.key === 'ArrowUp') { obj.y1 -= step; obj.y2 -= step; }
                    if (e.key === 'ArrowDown') { obj.y1 += step; obj.y2 += step; }
                    if (e.key === 'ArrowLeft') { obj.x1 -= step; obj.x2 -= step; }
                    if (e.key === 'ArrowRight') { obj.x1 += step; obj.x2 += step; }
                } else {
                    if (e.key === 'ArrowUp') obj.y -= step;
                    if (e.key === 'ArrowDown') obj.y += step;
                    if (e.key === 'ArrowLeft') obj.x -= step;
                    if (e.key === 'ArrowRight') obj.x += step;
                }
                render(); saveHistory();
            }
        });
    }

    // ============================================================
    // ИМПОРТ НЕСКОЛЬКИХ КАРТИНОК КАК ОБЪЕКТОВ
    // ============================================================
    async function addImagesFromFiles(event) {
        const files = Array.from(event.target.files || []);
        if (!files.length) return;

        let offset = 0;
        for (const file of files) {
            try {
                const dataUrl = await new Promise((resolve, reject) => {
                    const reader = new FileReader();
                    reader.onload = (e) => resolve(e.target.result);
                    reader.onerror = reject;
                    reader.readAsDataURL(file);
                });
                const img = await loadImage(dataUrl);

                const blob = await (await fetch(dataUrl)).blob();
                const form = new FormData();
                form.append('file', blob, file.name || 'image.png');
                form.append('kind', 'meme');
                const uploadData = await api('POST', '/files', form, true);
                const src = uploadData.url;

                state.stickerImages[src] = img;
                const size = Math.min(400, Math.max(img.width, img.height));
                const obj = {
                    id: state.nextId++,
                    type: 'sticker',
                    name: file.name || null,
                    src: src,
                    x: canvas.width / 2 + offset,
                    y: canvas.height / 2 + offset,
                    size: size,
                    angle: 0,
                    opacity: 1,
                    flipX: false,
                    flipY: false,
                    hidden: false
                };
                state.objects.push(obj);
                state.selectedId = obj.id;
                offset += 30;
            } catch (err) {
                console.error('Ошибка добавления картинки:', err);
            }
        }

        event.target.value = '';
        render(); renderLayers(); renderProperties(); saveHistory();
    }

    // ============================================================
    // ИНСТРУМЕНТЫ
    // ============================================================
    function setTool(tool) {
        state.tool = tool;
        document.querySelectorAll('.toolbar-left [data-tool]').forEach(btn => {
            btn.classList.toggle('active', btn.dataset.tool === tool);
        });
        canvas.classList.toggle('drawing', tool === 'brush');
        canvas.classList.toggle('crosshair', ['line', 'rect', 'circle'].includes(tool));

        if (tool === 'brush') {
            document.getElementById('brushColorPicker').click();
        } else if (['line', 'rect', 'circle'].includes(tool)) {
            document.getElementById('shapeColorPicker').click();
        }

        if (tool === 'brush' || ['line', 'rect', 'circle'].includes(tool)) {
            state.selectedId = null;
            renderProperties();
        }
    }

    function startNewLayerForBrush() {
        state.activeBrushLayerId = null;
        setTool('brush');
        renderProperties();
    }

    // ============================================================
    // ЗУМ
    // ============================================================
    function zoomCanvas(factor) {
        if (factor === 1) state.currentScale = 1;
        else state.currentScale *= factor;
        state.currentScale = Math.max(0.2, Math.min(state.currentScale, 3));
        document.getElementById('canvasWrapper').style.transform = `scale(${state.currentScale})`;
    }

    // ============================================================
    // РИСОВАНИЕ
    // ============================================================
    function render() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);

        if (state.bgImage) {
            ctx.save();
            ctx.translate(state.bgOffsetX || 0, state.bgOffsetY || 0);
            ctx.scale(state.bgScale || 1, state.bgScale || 1);
            ctx.drawImage(state.bgImage, 0, 0);
            ctx.restore();
        } else {
            ctx.fillStyle = '#FFFFFF';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
        }

        state.objects.forEach(obj => {
            if (obj.hidden) return;
            ctx.save();
            ctx.globalAlpha = obj.opacity !== undefined ? obj.opacity : 1;

            const c = getObjCenter(obj);
            if (obj.angle) {
                ctx.translate(c.x, c.y);
                ctx.rotate(obj.angle * Math.PI / 180);
                ctx.translate(-c.x, -c.y);
            }
            if (obj.flipX || obj.flipY) {
                ctx.translate(c.x, c.y);
                ctx.scale(obj.flipX ? -1 : 1, obj.flipY ? -1 : 1);
                ctx.translate(-c.x, -c.y);
            }

            if (obj.type === 'text') drawText(obj);
            else if (obj.type === 'sticker') drawSticker(obj);
            else if (obj.type === 'brush') drawBrush(obj);
            else if (obj.type === 'shape') drawShape(obj);

            ctx.restore();

            if (obj.id === state.selectedId && obj.type !== 'brush') {
                drawSelectionBox(obj);
            }
        });

        if (state.isDrawing && state.currentPath.length > 1) {
            const size = (() => {
                const layer = state.objects.find(o => o.id === state.activeBrushLayerId && o.type === 'brush');
                return layer ? layer.size : state.brushSize;
            })();
            ctx.save();
            ctx.strokeStyle = state.brushColor;
            ctx.lineWidth = size;
            ctx.lineCap = 'round';
            ctx.lineJoin = 'round';
            ctx.beginPath();
            ctx.moveTo(state.currentPath[0].x, state.currentPath[0].y);
            for (let i = 1; i < state.currentPath.length; i++) {
                ctx.lineTo(state.currentPath[i].x, state.currentPath[i].y);
            }
            ctx.stroke();
            ctx.restore();
        }

        if (state.isDrawingShape && state.currentShape) {
            ctx.save();
            ctx.globalAlpha = 1;
            drawShape(state.currentShape);
            ctx.restore();
        }
        updateCanvasSizeLabel();
    }

    function drawText(obj) {
        ctx.font = `bold ${obj.fontSize}px ${obj.fontFamily}`;
        ctx.textAlign = 'center';
        ctx.lineJoin = 'round';
        ctx.textBaseline = 'middle';
        ctx.strokeStyle = obj.strokeColor;
        ctx.lineWidth = obj.fontSize / 8;
        ctx.strokeText(obj.text, obj.x, obj.y);
        ctx.fillStyle = obj.color;
        ctx.fillText(obj.text, obj.x, obj.y);
    }

    function drawSticker(obj) {
        const img = state.stickerImages[obj.src];
        if (img && img.complete && img.naturalWidth > 0) {
            ctx.drawImage(img, obj.x - obj.size / 2, obj.y - obj.size / 2, obj.size, obj.size);
            if (obj.filterColor) {
                ctx.globalCompositeOperation = 'source-atop';
                ctx.fillStyle = obj.filterColor;
                ctx.fillRect(obj.x - obj.size / 2, obj.y - obj.size / 2, obj.size, obj.size);
                ctx.globalCompositeOperation = 'source-over';
            }
        }
    }

    function drawBrush(obj) {
        if (!obj.segments || !obj.segments.length) return;
        ctx.strokeStyle = obj.color;
        ctx.lineWidth = obj.size;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        obj.segments.forEach(seg => {
            if (seg.length < 2) return;
            ctx.beginPath();
            ctx.moveTo(seg[0].x, seg[0].y);
            for (let i = 1; i < seg.length; i++) ctx.lineTo(seg[i].x, seg[i].y);
            ctx.stroke();
        });
    }

    function drawShape(obj) {
        ctx.beginPath();
        ctx.strokeStyle = obj.color;
        ctx.lineWidth = obj.strokeWidth || 4;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        if (obj.fillColor) ctx.fillStyle = obj.fillColor;

        if (obj.shapeType === 'line') {
            ctx.moveTo(obj.x1, obj.y1);
            ctx.lineTo(obj.x2, obj.y2);
            ctx.stroke();
        } else if (obj.shapeType === 'rect') {
            const x = Math.min(obj.x1, obj.x2), y = Math.min(obj.y1, obj.y2);
            const w = Math.abs(obj.x2 - obj.x1), h = Math.abs(obj.y2 - obj.y1);
            ctx.rect(x, y, w, h);
            if (obj.fillColor) ctx.fill();
            ctx.stroke();
        } else if (obj.shapeType === 'circle') {
            const cx = (obj.x1 + obj.x2) / 2, cy = (obj.y1 + obj.y2) / 2;
            const r = Math.min(Math.abs(obj.x2 - obj.x1), Math.abs(obj.y2 - obj.y1)) / 2;
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
            if (obj.fillColor) ctx.fill();
            ctx.stroke();
        }
    }

    function drawSelectionBox(obj) {
        ctx.save();
        const c = getObjCenter(obj);
        const { w, h } = getObjSize(obj);
        if (w === 0 && h === 0) { ctx.restore(); return; }

        ctx.translate(c.x, c.y);
        if (obj.angle) ctx.rotate(obj.angle * Math.PI / 180);

        ctx.strokeStyle = '#e462fb';
        ctx.lineWidth = 2;
        ctx.setLineDash([5, 5]);
        ctx.strokeRect(-w / 2 - 5, -h / 2 - 5, w + 10, h + 10);
        ctx.setLineDash([]);

        ctx.fillStyle = '#e462fb';
        ctx.beginPath(); ctx.arc(w / 2 + 5, h / 2 + 5, 6, 0, Math.PI * 2); ctx.fill();

        ctx.beginPath();
        ctx.moveTo(0, -h / 2 - 6);
        ctx.lineTo(0, -h / 2 - 26);
        ctx.strokeStyle = '#e462fb';
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(0, -h / 2 - 30, 7, 0, Math.PI * 2);
        ctx.fillStyle = '#fff';
        ctx.fill();
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(0, -h / 2 - 30, 3.5, -Math.PI * 0.8, Math.PI * 0.6);
        ctx.strokeStyle = '#e462fb';
        ctx.lineWidth = 1.5;
        ctx.stroke();

        ctx.restore();
    }

    // ============================================================
    // ДОБАВЛЕНИЕ ОБЪЕКТОВ
    // ============================================================
    function addText() {
        state.activeBrushLayerId = null;
        const obj = {
            id: state.nextId++, type: 'text', name: null,
            text: 'Ваш текст',
            x: canvas.width / 2, y: canvas.height / 2,
            fontSize: 48, fontFamily: 'Impact, sans-serif',
            color: '#ffffff', strokeColor: '#000000',
            hidden: false, angle: 0, opacity: 1, flipX: false, flipY: false
        };
        state.objects.push(obj);
        state.selectedId = obj.id;
        setTool('select');
        render(); renderLayers(); renderProperties(); saveHistory();
    }

    async function addSticker(url) {
        state.activeBrushLayerId = null;
        if (!state.stickerImages[url]) {
            const img = new Image();
            img.crossOrigin = 'Anonymous';
            img.src = url;
            await new Promise(resolve => { img.onload = resolve; img.onerror = resolve; });
            state.stickerImages[url] = img;
        }
        const obj = {
            id: state.nextId++, type: 'sticker', name: null,
            src: url, x: canvas.width / 2, y: canvas.height / 2,
            size: 120, hidden: false, angle: 0, opacity: 1, flipX: false, flipY: false
        };
        state.objects.push(obj);
        state.selectedId = obj.id;
        render(); renderLayers(); renderProperties(); saveHistory();
        document.getElementById('stickerPanel').classList.remove('active');
    }

    // ============================================================
    // МЫШЬ НА ХОЛСТЕ
    // ============================================================
    function onMouseDown(e) {
        const pos = getMousePos(e);

        if (state.tool === 'brush') {
            state.isDrawing = true;
            state.currentPath = [pos];
            render();
            return;
        }

        if (['line', 'rect', 'circle'].includes(state.tool)) {
            state.isDrawingShape = true;
            state.currentShape = {
                id: state.nextId++, type: 'shape', name: null,
                shapeType: state.tool,
                x1: pos.x, y1: pos.y, x2: pos.x, y2: pos.y,
                color: state.shapeColor, strokeWidth: state.shapeStroke,
                fillColor: null, hidden: false, angle: 0, opacity: 1
            };
            return;
        }

        if (state.tool === 'select') {
            const selectedObj = state.objects.find(o => o.id === state.selectedId);
            if (selectedObj && selectedObj.type !== 'brush') {
                const c = getObjCenter(selectedObj);
                const { w, h } = getObjSize(selectedObj);
                const angleRad = (selectedObj.angle || 0) * Math.PI / 180;

                const dx = pos.x - c.x;
                const dy = pos.y - c.y;
                const cos = Math.cos(-angleRad), sin = Math.sin(-angleRad);
                const lx = dx * cos - dy * sin;
                const ly = dx * sin + dy * cos;

                if (Math.hypot(lx - (w / 2 + 5), ly - (h / 2 + 5)) < 16) {
                    state.isResizing = true;
                    state.resizeHandle = 'size';
                    state.startSize = selectedObj.size || selectedObj.fontSize || Math.max(w, h);
                    state.startX = pos.x; state.startY = pos.y;
                    return;
                }
                if (Math.hypot(lx - 0, ly - (-h / 2 - 30)) < 16) {
                    state.isResizing = true;
                    state.resizeHandle = 'rotate';
                    state.startAngle = selectedObj.angle || 0;
                    state.startX = pos.x; state.startY = pos.y;
                    return;
                }
            }

            const clicked = findObjectAt(pos.x, pos.y);
            if (clicked && clicked.type !== 'brush') {
                state.selectedId = clicked.id;
                state.isDragging = true;
                const c = getObjCenter(clicked);
                state.dragOffsetX = pos.x - c.x;
                state.dragOffsetY = pos.y - c.y;
            } else {
                state.selectedId = null;
            }
            render(); renderLayers(); renderProperties();
        }
    }

    function onMouseMove(e) {
        const pos = getMousePos(e);

        if (state.isDrawing) {
            state.currentPath.push(pos);
            render();
            return;
        }

        if (state.isDrawingShape && state.currentShape) {
            state.currentShape.x2 = pos.x;
            state.currentShape.y2 = pos.y;
            render();
            return;
        }

        if (state.isResizing && state.selectedId) {
            const obj = state.objects.find(o => o.id === state.selectedId);
            if (!obj) return;

            if (state.resizeHandle === 'size') {
                const delta = pos.x - state.startX;
                const newSize = Math.max(20, state.startSize + delta);
                if (obj.type === 'sticker') obj.size = newSize;
                else if (obj.type === 'text') obj.fontSize = newSize;
                else if (obj.type === 'shape') {
                    const c = getObjCenter(obj);
                    const half = newSize / 2;
                    obj.x1 = c.x - half; obj.x2 = c.x + half;
                    obj.y1 = c.y - half; obj.y2 = c.y + half;
                }
                render();
            } else if (state.resizeHandle === 'rotate') {
                const c = getObjCenter(obj);
                const angleRad = Math.atan2(pos.y - c.y, pos.x - c.x);
                obj.angle = (angleRad * 180 / Math.PI) + 90;
                render();
            }
            return;
        }

        if (state.isDragging && state.selectedId) {
            const obj = state.objects.find(o => o.id === state.selectedId);
            if (obj) {
                const c = getObjCenter(obj);
                const dx = pos.x - state.dragOffsetX - c.x;
                const dy = pos.y - state.dragOffsetY - c.y;
                if (obj.type === 'shape') {
                    obj.x1 += dx; obj.x2 += dx;
                    obj.y1 += dy; obj.y2 += dy;
                } else {
                    obj.x += dx; obj.y += dy;
                }
                render();
            }
        } else if (state.tool === 'select') {
            const over = findObjectAt(pos.x, pos.y);
            canvas.classList.toggle('movable', !!over && over.type !== 'brush');
        }
    }

    function onMouseUp() {
        if (state.isDrawing && state.currentPath.length > 1) {
            let layer = state.objects.find(o => o.id === state.activeBrushLayerId && o.type === 'brush');
            if (!layer) {
                layer = {
                    id: state.nextId++, type: 'brush', name: null,
                    segments: [], color: state.brushColor, size: state.brushSize,
                    hidden: false, angle: 0, opacity: 1
                };
                state.objects.push(layer);
                state.activeBrushLayerId = layer.id;
            }
            layer.segments.push([...state.currentPath]);
            renderLayers(); renderProperties(); saveHistory();
        }

        if (state.isDrawingShape && state.currentShape) {
            state.objects.push(state.currentShape);
            state.selectedId = state.currentShape.id;
            state.currentShape = null;
            // Автоматически выбираем инструмент выделения после создания фигуры
            setTool('select');
            renderLayers(); renderProperties(); saveHistory();
        }

        if (state.isDragging || state.isResizing) {
            saveHistory();
            state.isDragging = false;
            state.isResizing = false;
            state.resizeHandle = null;
        }

        state.isDrawing = false;
        state.isDrawingShape = false;
        state.currentPath = [];
        render();
    }

    function findObjectAt(x, y) {
        for (let i = state.objects.length - 1; i >= 0; i--) {
            const obj = state.objects[i];
            if (obj.hidden) continue;

            if (obj.type === 'text') {
                ctx.font = `bold ${obj.fontSize}px ${obj.fontFamily}`;
                const metrics = ctx.measureText(obj.text);
                if (Math.abs(x - obj.x) < metrics.width / 2 && Math.abs(y - obj.y) < obj.fontSize / 2) return obj;
            } else if (obj.type === 'sticker') {
                if (Math.abs(x - obj.x) < obj.size / 2 && Math.abs(y - obj.y) < obj.size / 2) return obj;
            } else if (obj.type === 'brush' && obj.segments) {
                for (const seg of obj.segments) for (const p of seg) {
                    if (Math.hypot(x - p.x, y - p.y) < obj.size / 2 + 5) return obj;
                }
            } else if (obj.type === 'shape') {
                const minX = Math.min(obj.x1, obj.x2) - 10;
                const maxX = Math.max(obj.x1, obj.x2) + 10;
                const minY = Math.min(obj.y1, obj.y2) - 10;
                const maxY = Math.max(obj.y1, obj.y2) + 10;
                if (x >= minX && x <= maxX && y >= minY && y <= maxY) return obj;
            }
        }
        return null;
    }

    // ============================================================
    // СВОЙСТВА
    // ============================================================
    function renderProperties() {
        const container = document.getElementById('propertiesContent');
        const obj = state.objects.find(o => o.id === state.selectedId);

        if (!obj && state.tool === 'brush') {
            const locked = !!state.activeBrushLayerId;
            container.innerHTML = `
                <div class="prop-group">
                    <label class="prop-label">Цвет кисти</label>
                    <div class="input-color-wrapper"><input type="color" class="input-color" value="${state.brushColor}" id="toolBrushColor"></div>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Толщина: <span id="toolBrushSizeVal">${state.brushSize}</span>px</label>
                    <input type="range" min="1" max="100" step="1" value="${state.brushSize}" id="toolBrushSize" style="width:100%;" ${locked ? 'disabled' : ''}>
                    <div class="props-hint" style="margin-top:4px;">${locked ? 'Толщина зафиксирована для текущего слоя кисти.' : 'Толщина фиксируется после первого штриха.'}</div>
                </div>
            `;
            const c = document.getElementById('toolBrushColor');
            const s = document.getElementById('toolBrushSize');
            const sv = document.getElementById('toolBrushSizeVal');
            if (c) c.addEventListener('input', (e) => {
                state.brushColor = e.target.value;
                document.getElementById('brushColorPicker').value = e.target.value;
            });
            if (s && !locked) {
                s.addEventListener('input', (e) => {
                    state.brushSize = parseInt(e.target.value, 10);
                    if (sv) sv.textContent = state.brushSize;
                });
            }
            return;
        }

        if (!obj && ['line', 'rect', 'circle'].includes(state.tool)) {
            container.innerHTML = `
                <div class="prop-group">
                    <label class="prop-label">Цвет фигуры</label>
                    <div class="input-color-wrapper"><input type="color" class="input-color" value="${state.shapeColor}" id="toolShapeColor"></div>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Толщина: <span id="toolShapeStrokeVal">${state.shapeStroke}</span>px</label>
                    <input type="range" min="1" max="30" step="1" value="${state.shapeStroke}" id="toolShapeStroke" style="width:100%;">
                </div>
            `;
            const c = document.getElementById('toolShapeColor');
            const s = document.getElementById('toolShapeStroke');
            const sv = document.getElementById('toolShapeStrokeVal');
            if (c) c.addEventListener('input', (e) => {
                state.shapeColor = e.target.value;
                document.getElementById('shapeColorPicker').value = e.target.value;
            });
            if (s) s.addEventListener('input', (e) => {
                state.shapeStroke = parseInt(e.target.value, 10);
                if (sv) sv.textContent = state.shapeStroke;
            });
            return;
        }

        if (!obj) {
            container.innerHTML = `
                <div class="prop-group">
                    <label class="prop-label" id="bgScaleLabel">Масштаб фона: ${Math.round((state.bgScale || 1) * 100)}%</label>
                    <input type="range" min="0.2" max="3" step="0.01" value="${state.bgScale || 1}" id="bgScaleRange" style="width:100%;">
                </div>
                <div class="props-hint">Выберите объект на холсте или добавьте новый.</div>
            `;
            const r = document.getElementById('bgScaleRange');
            const lbl = document.getElementById('bgScaleLabel');
            if (r) r.addEventListener('input', (e) => {
                state.bgScale = parseFloat(e.target.value);
                if (lbl) lbl.textContent = `Масштаб фона: ${Math.round(state.bgScale * 100)}%`;
                render();
            });
            if (r) r.addEventListener('change', saveHistory);
            return;
        }

        const rangeRow = (prop, label, min, max, step, value, suffix = '') => `
            <div class="prop-group">
                <label class="prop-label" data-label-for="${prop}">${label}: <span data-val-for="${prop}">${Math.round(value * 100) / 100}</span>${suffix}</label>
                <input type="range" min="${min}" max="${max}" step="${step}" value="${value}" data-prop="${prop}" style="width:100%;">
            </div>
        `;

        let html = '';

        if (obj.type === 'brush') {
            html = `
                <div class="prop-group">
                    <label class="prop-label">Цвет кисти</label>
                    <div class="input-color-wrapper"><input type="color" class="input-color" value="${obj.color}" data-prop="color"></div>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Толщина: ${obj.size}px (фиксирована для слоя)</label>
                </div>
                ${rangeRow('opacity', 'Прозрачность', 0, 1, 0.01, obj.opacity !== undefined ? obj.opacity : 1)}
            `;
            container.innerHTML = html;
            bindPropInputs(container);
            return;
        }

        const opacityRow = rangeRow('opacity', 'Прозрачность', 0, 1, 0.01, obj.opacity !== undefined ? obj.opacity : 1);

        if (obj.type === 'text') {
            html = `
                <div class="prop-group">
                    <label class="prop-label">Текст</label>
                    <input type="text" class="input-text" value="${obj.text.replace(/"/g, '&quot;')}" data-prop="text">
                </div>
                <div class="prop-group">
                    <label class="prop-label">Шрифт</label>
                    <select class="input-select" data-prop="fontFamily">
                        <option value="Impact, sans-serif" ${obj.fontFamily.includes('Impact') ? 'selected' : ''}>Impact</option>
                        <option value="Arial, sans-serif" ${obj.fontFamily.includes('Arial') ? 'selected' : ''}>Arial</option>
                        <option value="Rubik, sans-serif" ${obj.fontFamily.includes('Rubik') ? 'selected' : ''}>Rubik</option>
                        <option value="Comic Sans MS, cursive" ${obj.fontFamily.includes('Comic') ? 'selected' : ''}>Comic Sans</option>
                    </select>
                </div>
                <div class="prop-row">
                    <div style="flex: 1;">
                        <label class="prop-label">Размер</label>
                        <input type="number" class="input-text" value="${obj.fontSize}" min="10" max="400" data-prop="fontSize" data-number="true">
                    </div>
                    <div style="width: 40px;">
                        <label class="prop-label">Цвет</label>
                        <div class="input-color-wrapper"><input type="color" class="input-color" value="${obj.color}" data-prop="color"></div>
                    </div>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Отражение</label>
                    <div style="display: flex; gap: 8px;">
                        <button data-flip="flipX" style="flex:1; padding: 8px; border-radius: 8px; border: 1px solid #ccc; background: ${obj.flipX ? '#e462fb' : '#fff'}; color: ${obj.flipX ? '#fff' : '#333'};">↔️ Гориз.</button>
                        <button data-flip="flipY" style="flex:1; padding: 8px; border-radius: 8px; border: 1px solid #ccc; background: ${obj.flipY ? '#e462fb' : '#fff'}; color: ${obj.flipY ? '#fff' : '#333'};">↕️ Верт.</button>
                    </div>
                </div>
                ${opacityRow}
            `;
        } else if (obj.type === 'sticker') {
            html = `
                <div class="prop-group">
                    <label class="prop-label">Картинка / стикер</label>
                    <img src="${obj.src}" style="max-width: 100%; max-height: 80px; display: block; margin: 0 auto;">
                </div>
                <div class="prop-group">
                    <label class="prop-label">Размер</label>
                    <div class="prop-row">
                        <input type="number" class="input-text" style="width: 80px;" value="${Math.round(obj.size)}" min="30" max="1500" data-prop="size" data-number="true">
                        <input type="range" min="30" max="1500" value="${Math.round(obj.size)}" style="flex: 1;" data-prop="size">
                    </div>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Отражение</label>
                    <div style="display: flex; gap: 8px;">
                        <button data-flip="flipX" style="flex:1; padding: 8px; border-radius: 8px; border: 1px solid #ccc; background: ${obj.flipX ? '#e462fb' : '#fff'}; color: ${obj.flipX ? '#fff' : '#333'};">↔️ Гориз.</button>
                        <button data-flip="flipY" style="flex:1; padding: 8px; border-radius: 8px; border: 1px solid #ccc; background: ${obj.flipY ? '#e462fb' : '#fff'}; color: ${obj.flipY ? '#fff' : '#333'};">↕️ Верт.</button>
                    </div>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Цветовой фильтр</label>
                    <div class="prop-row">
                        <input type="color" id="filterColor" value="${obj.filterColor || '#ffffff'}" style="width: 40px; height: 40px; border-radius: 8px; border: 1px solid #ccc; padding: 2px;">
                        <button id="applyFilterBtn" style="flex: 1; padding: 8px; border-radius: 8px; border: none; background: #e462fb; color: #fff; font-weight: 600; cursor: pointer;">Применить</button>
                    </div>
                </div>
                ${opacityRow}
            `;
        } else if (obj.type === 'shape') {
            html = `
                <div class="prop-group">
                    <label class="prop-label">Фигура: ${obj.shapeType}</label>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Цвет</label>
                    <div class="input-color-wrapper"><input type="color" class="input-color" value="${obj.color}" data-prop="color"></div>
                </div>
                ${rangeRow('strokeWidth', 'Толщина', 1, 30, 1, obj.strokeWidth, 'px')}
                ${opacityRow}
            `;
        }

        html += `
            <div style="margin-top: 16px;">
                <button id="deleteSelectedBtn" style="width: 100%; padding: 10px; background: #FFE0E0; color: var(--danger-color); border: none; border-radius: 8px; font-weight: 600; cursor: pointer;">🗑 Удалить объект</button>
            </div>
        `;

        container.innerHTML = html;
        bindPropInputs(container);

        container.querySelectorAll('[data-flip]').forEach(btn => {
            btn.addEventListener('click', () => toggleFlip(btn.dataset.flip));
        });

        const applyFilterBtn = document.getElementById('applyFilterBtn');
        if (applyFilterBtn) {
            applyFilterBtn.addEventListener('click', () => {
                const color = document.getElementById('filterColor').value;
                updateProp('filterColor', color, true);
            });
        }

        const delBtn = document.getElementById('deleteSelectedBtn');
        if (delBtn) delBtn.addEventListener('click', deleteSelected);
    }

    function bindPropInputs(container) {
        container.querySelectorAll('[data-prop]').forEach(el => {
            const prop = el.dataset.prop;
            const isNumber = el.dataset.number === 'true' || el.type === 'number';
            const isRange = el.type === 'range';

            if (isNumber) {
                el.addEventListener('change', (e) => {
                    let val = parseFloat(e.target.value);
                    if (isNaN(val)) return;
                    if (prop === 'fontSize' || prop === 'size') val = Math.max(1, val);
                    updateProp(prop, val, true);
                });
                el.addEventListener('keydown', (e) => {
                    if (e.key === 'Enter') e.target.blur();
                });
            } else if (isRange) {
                el.addEventListener('input', (e) => {
                    let val = parseFloat(e.target.value);
                    const obj = state.objects.find(o => o.id === state.selectedId);
                    if (!obj) return;
                    obj[prop] = val;
                    const labelVal = container.querySelector(`[data-val-for="${prop}"]`);
                    if (labelVal) labelVal.textContent = Math.round(val * 100) / 100;
                    const pairNumber = container.querySelector(`input[type="number"][data-prop="${prop}"]`);
                    if (pairNumber && document.activeElement !== pairNumber) {
                        pairNumber.value = Math.round(val);
                    }
                    render();
                });
                el.addEventListener('change', () => saveHistory());
            } else if (el.type === 'color') {
                el.addEventListener('input', (e) => {
                    const obj = state.objects.find(o => o.id === state.selectedId);
                    if (!obj) return;
                    obj[prop] = e.target.value;
                    render();
                });
                el.addEventListener('change', () => saveHistory());
            } else if (el.tagName === 'SELECT') {
                el.addEventListener('change', (e) => updateProp(prop, e.target.value, true));
            } else {
                el.addEventListener('input', (e) => {
                    const obj = state.objects.find(o => o.id === state.selectedId);
                    if (!obj) return;
                    obj[prop] = e.target.value;
                    render();
                });
                el.addEventListener('change', () => saveHistory());
            }
        });
    }

    function toggleFlip(dir) {
        const obj = state.objects.find(o => o.id === state.selectedId);
        if (!obj) return;
        obj[dir] = !obj[dir];
        render(); renderProperties(); saveHistory();
    }

    function updateProp(key, value, rerenderProps = false) {
        const obj = state.objects.find(o => o.id === state.selectedId);
        if (!obj) return;
        obj[key] = value;
        render();
        renderLayers();
        if (rerenderProps) renderProperties();
        saveHistory();
    }

    // ============================================================
    // СЛОИ
    // ============================================================
    function renderLayers() {
        const list = document.getElementById('layersList');
        const count = document.getElementById('layersCount');
        if (count) count.textContent = state.objects.length;

        if (state.objects.length === 0) {
            list.innerHTML = '<div class="layers-empty">Пока пусто</div>';
            return;
        }

        list.innerHTML = '';
        [...state.objects].reverse().forEach(obj => {
            const div = document.createElement('div');
            div.className = 'layer-item' + (obj.id === state.selectedId ? ' active' : '');

            let icon = '📝', name = obj.name || 'Объект';
            if (obj.type === 'text') { icon = 'T'; name = obj.name || (obj.text.substring(0, 20) || 'Текст'); }
            else if (obj.type === 'sticker') { icon = '🖼'; name = obj.name || 'Картинка'; }
            else if (obj.type === 'brush') { icon = '🖌'; name = obj.name || 'Слой кисти'; }
            else if (obj.type === 'shape') { icon = '▭'; name = obj.name || 'Фигура'; }

            div.innerHTML = `
                <div class="layer-name"><span>${icon}</span> ${name}</div>
                <div class="layer-controls">
                    <button class="btn-layer-ctrl" data-act="rename" title="Переименовать">✏️</button>
                    <button class="btn-layer-ctrl" data-act="merge" title="Объединить с...">🔗</button>
                    <button class="btn-layer-ctrl" data-act="toggle" title="Видимость">${obj.hidden ? '👁‍🗨' : '👁'}</button>
                    <button class="btn-layer-ctrl" data-act="up" title="Выше">↑</button>
                    <button class="btn-layer-ctrl" data-act="down" title="Ниже">↓</button>
                    <button class="btn-layer-ctrl" data-act="del" title="Удалить">✕</button>
                </div>
            `;

            div.addEventListener('click', (e) => {
                if (e.target.dataset.act) return;
                state.selectedId = obj.id;
                setTool('select');
                render(); renderLayers(); renderProperties();
            });

            div.querySelectorAll('.btn-layer-ctrl').forEach(btn => {
                btn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    const act = btn.dataset.act;
                    if (act === 'toggle') toggleHidden(obj.id);
                    else if (act === 'up') moveUp(obj.id);
                    else if (act === 'down') moveDown(obj.id);
                    else if (act === 'del') deleteObj(obj.id);
                    else if (act === 'rename') renameLayer(obj.id);
                    else if (act === 'merge') mergeLayer(obj.id);
                });
            });

            list.appendChild(div);
        });
    }

    function renameLayer(id) {
        const obj = state.objects.find(o => o.id === id);
        if (!obj) return;
        const current = obj.name || (obj.type === 'text' ? obj.text : '');
        const newName = prompt('Новое имя слоя:', current);
        if (newName === null) return;
        obj.name = newName.trim() || null;
        renderLayers();
        saveHistory();
    }

    function mergeLayer(sourceId) {
        const source = state.objects.find(o => o.id === sourceId);
        if (!source) return;

        const others = state.objects.filter(o => o.id !== sourceId && o.type === source.type);
        if (!others.length) {
            alert('Нет других слоёв того же типа для объединения');
            return;
        }

        const list = others.map((o, i) => {
            const title = o.name || (o.type === 'brush' ? 'Кисть' : o.type === 'text' ? (o.text || 'Текст').slice(0, 20) : 'Картинка');
            return `${i + 1}. ${title}`;
        }).join('\n');

        const ans = prompt('Выберите номер слоя, С КОТОРЫМ объединить (источник будет добавлен в него):\n' + list);
        if (!ans) return;
        const idx = parseInt(ans, 10) - 1;
        if (isNaN(idx) || idx < 0 || idx >= others.length) { alert('Неверный номер'); return; }

        const target = others[idx];

        if (source.type === 'brush' && target.type === 'brush') {
            target.segments = (target.segments || []).concat(source.segments || []);
        } else if (source.type === 'text' && target.type === 'text') {
            target.text = (target.text + ' ' + source.text).trim();
        } else {
            alert('Объединять можно только слои одного типа (кисть+кисть или текст+текст)');
            return;
        }

        state.objects = state.objects.filter(o => o.id !== sourceId);
        if (state.selectedId === sourceId) state.selectedId = target.id;
        if (state.activeBrushLayerId === sourceId) state.activeBrushLayerId = target.id;
        render(); renderLayers(); renderProperties(); saveHistory();
    }

    function toggleHidden(id) {
        const obj = state.objects.find(o => o.id === id);
        if (obj) { obj.hidden = !obj.hidden; render(); renderLayers(); saveHistory(); }
    }
    function moveUp(id) {
        const idx = state.objects.findIndex(o => o.id === id);
        if (idx < state.objects.length - 1) {
            [state.objects[idx], state.objects[idx + 1]] = [state.objects[idx + 1], state.objects[idx]];
            render(); renderLayers(); saveHistory();
        }
    }
    function moveDown(id) {
        const idx = state.objects.findIndex(o => o.id === id);
        if (idx > 0) {
            [state.objects[idx], state.objects[idx - 1]] = [state.objects[idx - 1], state.objects[idx]];
            render(); renderLayers(); saveHistory();
        }
    }
    function deleteObj(id) {
        state.objects = state.objects.filter(o => o.id !== id);
        if (state.selectedId === id) state.selectedId = null;
        if (state.activeBrushLayerId === id) state.activeBrushLayerId = null;
        render(); renderLayers(); renderProperties(); saveHistory();
    }
    function deleteSelected() {
        if (state.selectedId) deleteObj(state.selectedId);
    }

    // ============================================================
    // ИСТОРИЯ
    // ============================================================
    function saveHistory() {
        state.history = state.history.slice(0, state.historyIndex + 1);
        const snapshot = JSON.stringify({
            objects: state.objects,
            selectedId: state.selectedId,
            nextId: state.nextId,
            canvasW: canvas.width,
            canvasH: canvas.height,
            bgScale: state.bgScale,
            bgOffsetX: state.bgOffsetX,
            bgOffsetY: state.bgOffsetY
        });
        state.history.push(snapshot);
        if (state.history.length > state.maxHistory) state.history.shift();
        state.historyIndex = state.history.length - 1;
    }

    function undo() {
        if (state.historyIndex <= 0) return;
        state.historyIndex--;
        restoreHistory();
    }
    function redo() {
        if (state.historyIndex >= state.history.length - 1) return;
        state.historyIndex++;
        restoreHistory();
    }
    function restoreHistory() {
        const snapshot = JSON.parse(state.history[state.historyIndex]);
        state.objects = snapshot.objects;
        state.selectedId = snapshot.selectedId;
        state.nextId = snapshot.nextId;
        canvas.width = snapshot.canvasW || 600;
        canvas.height = snapshot.canvasH || 600;
        state.bgScale = snapshot.bgScale !== undefined ? snapshot.bgScale : 1;
        state.bgOffsetX = snapshot.bgOffsetX || 0;
        state.bgOffsetY = snapshot.bgOffsetY || 0;
        render(); renderLayers(); renderProperties();
    }

    // ============================================================
    // ФОН / СКАЧИВАНИЕ
    // ============================================================
    function loadBackground(event) {
        const file = event.target.files && event.target.files[0];
        if (!file) return;
        state.bgFile = file;
        state.bgUrl = null;
        const reader = new FileReader();
        reader.onload = (e) => {
            const img = new Image();
            img.onload = () => {
                state.bgImage = img;
                state.bgScale = 1;
                state.bgOffsetX = 0;
                state.bgOffsetY = 0;
                resizeCanvasToImage();
                render(); saveHistory();
            };
            img.src = e.target.result;
        };
        reader.readAsDataURL(file);
    }

    function resizeCanvasToImage() {
        if (!state.bgImage) return;
        const maxSize = 800;
        let w = state.bgImage.width, h = state.bgImage.height;
        if (w > maxSize || h > maxSize) {
            const ratio = Math.min(maxSize / w, maxSize / h);
            w *= ratio; h *= ratio;
        }
        canvas.width = Math.round(w);
        canvas.height = Math.round(h);
        updateCanvasSizeLabel();
    }

    function downloadMeme() {
        const prevSelected = state.selectedId;
        state.selectedId = null;
        render();
        const link = document.createElement('a');
        link.download = 'my_memair_meme.png';
        link.href = canvas.toDataURL('image/png');
        link.click();
        state.selectedId = prevSelected;
        render();
    }

    // ============================================================
    // СТИКЕРЫ
    // ============================================================
    function makeStickerItem(url, id) {
        const div = document.createElement('div');
        div.className = 'sticker-item';
        const img = document.createElement('img');
        img.src = url;
        div.appendChild(img);
        div.addEventListener('click', () => addSticker(url));
        if (id) {
            const del = document.createElement('button');
            del.type = 'button';
            del.className = 'sticker-del';
            del.textContent = '×';
            del.title = 'Удалить стикер';
            del.addEventListener('click', (e) => { e.stopPropagation(); deleteSticker(id); });
            div.appendChild(del);
        }
        return div;
    }

    async function loadStickers() {
        const grid = document.getElementById('stickerGrid');
        const myGrid = document.getElementById('myStickerGrid');
        try {
            const resp = await fetch('/api/stickers');
            const data = await resp.json();
            const base = (data && data.global) || [];
            const mine = (data && data.mine) || [];

            if (base.length === 0) grid.innerHTML = '<div class="empty-stickers">Базовых стикеров нет.</div>';
            else { grid.innerHTML = ''; base.forEach(url => grid.appendChild(makeStickerItem(url, null))); }

            if (myGrid) {
                if (mine.length === 0) myGrid.innerHTML = '<div class="empty-stickers empty-pad">Пока нет своих стикеров</div>';
                else { myGrid.innerHTML = ''; mine.forEach(item => myGrid.appendChild(makeStickerItem(item.url, item.id))); }
            }
        } catch (e) { grid.innerHTML = '<div class="empty-stickers">Ошибка загрузки</div>'; }
    }

    async function uploadStickerFile(file) {
        const form = new FormData();
        form.append('file', file);
        try {
            const resp = await fetch('/api/stickers', { method: 'POST', body: form });
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) { alert(data.error || 'Не удалось загрузить стикер'); return; }
            await loadStickers();
        } catch (e) { alert('Ошибка загрузки стикера'); }
    }

    async function deleteSticker(id) {
        if (!confirm('Удалить стикер из библиотеки?')) return;
        try {
            const resp = await fetch('/api/stickers/' + encodeURIComponent(id), { method: 'DELETE' });
            if (!resp.ok && resp.status !== 204) { alert('Не удалось удалить'); return; }
            await loadStickers();
        } catch (e) { alert('Ошибка удаления стикера'); }
    }

    function toggleStickerPanel() {
        document.getElementById('templatePanel').classList.remove('active');
        document.getElementById('stickerPanel').classList.toggle('active');
    }

    // ============================================================
    // ШАБЛОНЫ
    // ============================================================
    function toggleTemplatePanel() {
        document.getElementById('stickerPanel').classList.remove('active');
        const panel = document.getElementById('templatePanel');
        const active = panel.classList.toggle('active');
        if (active) loadTemplates();
    }

    function makeTemplateItem(t) {
        const div = document.createElement('div');
        div.className = 'sticker-item';
        const img = document.createElement('img');
        img.src = '/static/' + t.image_path;
        img.alt = t.name;
        img.title = t.name;
        div.appendChild(img);
        div.addEventListener('click', () => applyTemplate(t));
        if (t.owner_id && t.owner_id === CURRENT_USER_ID) {
            const del = document.createElement('button');
            del.type = 'button';
            del.className = 'sticker-del';
            del.textContent = '×';
            del.title = 'Удалить шаблон';
            del.addEventListener('click', (e) => { e.stopPropagation(); deleteTemplate(t.id); });
            div.appendChild(del);
        }
        return div;
    }

    async function loadTemplates(q) {
        const grid = document.getElementById('templateGrid');
        const myGrid = document.getElementById('myTemplateGrid');
        grid.innerHTML = '<div class="empty-stickers">Загрузка...</div>';
        try {
            const url = '/content/templates' + (q ? '?q=' + encodeURIComponent(q) : '');
            const resp = await fetch(url);
            let items = await resp.json();
            if (!Array.isArray(items)) items = [];
            const mine = items.filter(t => t.owner_id && t.owner_id === CURRENT_USER_ID);
            const common = items.filter(t => !(t.owner_id && t.owner_id === CURRENT_USER_ID));

            if (common.length === 0) grid.innerHTML = '<div class="empty-stickers">Шаблонов нет</div>';
            else { grid.innerHTML = ''; common.forEach(t => grid.appendChild(makeTemplateItem(t))); }

            if (myGrid) {
                if (mine.length === 0) myGrid.innerHTML = '<div class="empty-stickers empty-pad">Пока нет своих шаблонов</div>';
                else { myGrid.innerHTML = ''; mine.forEach(t => myGrid.appendChild(makeTemplateItem(t))); }
            }
        } catch (e) { grid.innerHTML = '<div class="empty-stickers">Ошибка загрузки</div>'; }
    }

    async function createTemplate(name, imagePath) {
        try {
            const resp = await fetch('/content/templates', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name: name, image_path: imagePath })
            });
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok) { alert(data.error || 'Не удалось создать шаблон'); return; }
            await loadTemplates();
            return data;
        } catch (e) { alert('Ошибка создания шаблона'); }
    }

    async function uploadTemplateFile(file) {
        const form = new FormData();
        form.append('file', file);
        form.append('kind', 'template');
        try {
            const up = await fetch('/files', { method: 'POST', body: form });
            const upData = await up.json().catch(() => ({}));
            if (!up.ok) { alert(upData.error || 'Не удалось загрузить картинку'); return; }
            const name = (file.name.replace(/\.[^.]+$/, '') || 'Мой шаблон').slice(0, 50);
            await createTemplate(name, upData.path);
        } catch (e) { alert('Ошибка загрузки шаблона'); }
    }

    async function saveCanvasAsTemplate() {
        const titleInput = document.getElementById('projectTitle');
        const defaultName = ((titleInput && titleInput.value) || '').trim() || 'Мой шаблон';
        const name = (prompt('Название шаблона:', defaultName) || '').trim();
        if (!name) return;

        const prevSelected = state.selectedId;
        state.selectedId = null;
        render();
        try {
            const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
            if (!blob) throw new Error('canvas');
            const form = new FormData();
            form.append('file', blob, 'template.png');
            form.append('kind', 'template');
            const up = await fetch('/files', { method: 'POST', body: form });
            const upData = await up.json().catch(() => ({}));
            if (!up.ok) { alert(upData.error || 'Не удалось сохранить картинку'); return; }
            await createTemplate(name.slice(0, 50), upData.path);
        } catch (e) { alert('Не удалось сохранить шаблон'); }
        finally { state.selectedId = prevSelected; render(); }
    }

    async function deleteTemplate(id) {
        if (!confirm('Удалить свой шаблон?')) return;
        try {
            const resp = await fetch('/content/templates/' + encodeURIComponent(id), { method: 'DELETE' });
            if (!resp.ok && resp.status !== 204) { alert('Не удалось удалить шаблон'); return; }
            await loadTemplates();
        } catch (e) { alert('Ошибка удаления шаблона'); }
    }

    async function applyTemplate(t) {
        try {
            const url = '/static/' + t.image_path;
            state.bgImage = await loadImage(url);
            state.bgUrl = url;
            state.bgFile = null;
            state.bgScale = 1;
            state.bgOffsetX = 0;
            state.bgOffsetY = 0;
            resizeCanvasToImage();
            render(); saveHistory();
            document.getElementById('templatePanel').classList.remove('active');
            const titleInput = document.getElementById('projectTitle');
            if (titleInput && !titleInput.value.trim()) titleInput.value = t.name;
        } catch (e) { alert('Не удалось загрузить шаблон'); }
    }

    // ============================================================
    // СОХРАНЕНИЕ / ЗАГРУЗКА ПРОЕКТА
    // ============================================================
    async function ensureBackgroundUploaded() {
        if (state.bgUrl) return state.bgUrl;
        if (!state.bgImage) return null;

        const off = document.createElement('canvas');
        off.width = canvas.width;
        off.height = canvas.height;
        const octx = off.getContext('2d');
        octx.save();
        octx.translate(state.bgOffsetX || 0, state.bgOffsetY || 0);
        octx.scale(state.bgScale || 1, state.bgScale || 1);
        octx.drawImage(state.bgImage, 0, 0);
        octx.restore();

        const blob = await new Promise(resolve => off.toBlob(resolve, 'image/png'));
        if (!blob) throw new Error('Не удалось подготовить фон');

        const form = new FormData();
        form.append('file', blob, 'background.png');
        form.append('kind', 'meme');
        const data = await api('POST', '/files', form, true);
        state.bgUrl = data.url;
        return state.bgUrl;
    }

    async function uploadComposite() {
        const prevSelected = state.selectedId;
        state.selectedId = null;
        render();
        const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
        state.selectedId = prevSelected;
        render();
        if (!blob) throw new Error('Не удалось подготовить изображение');

        const form = new FormData();
        form.append('file', blob, 'meme.png');
        form.append('kind', 'meme');
        const data = await api('POST', '/files', form, true);
        return data.path;
    }

    function buildLayers(bgUrl) {
        const layers = [{
            name: 'Фон',
            layer_type: 'image',
            z_index: 0,
            content: {
                is_background: true,
                src: bgUrl || null,
                width: canvas.width,
                height: canvas.height,
                bgScale: state.bgScale,
                bgOffsetX: state.bgOffsetX,
                bgOffsetY: state.bgOffsetY
            },
            opacity: 1,
            visible: true
        }];

        state.objects.forEach((obj, index) => {
            const layer = {
                name: obj.name || (
                    obj.type === 'text'
                        ? (obj.text || 'Текст').slice(0, 64)
                        : (obj.type === 'sticker'
                            ? 'Картинка'
                            : (obj.type === 'shape' ? 'Фигура' : 'Слой кисти'))
                ),
                z_index: index + 1,
                opacity: obj.opacity !== undefined ? obj.opacity : 1,
                visible: !obj.hidden
            };

            if (obj.type === 'text') {
                layer.layer_type = 'text';
                layer.content = {
                    text: obj.text, x: obj.x, y: obj.y,
                    fontSize: obj.fontSize, fontFamily: obj.fontFamily,
                    color: obj.color, strokeColor: obj.strokeColor,
                    angle: obj.angle || 0, flipX: obj.flipX || false, flipY: obj.flipY || false
                };
            } else if (obj.type === 'sticker') {
                layer.layer_type = 'sticker';
                layer.content = {
                    src: obj.src, x: obj.x, y: obj.y, size: obj.size,
                    angle: obj.angle || 0, filterColor: obj.filterColor || null,
                    flipX: obj.flipX || false, flipY: obj.flipY || false
                };
            } else if (obj.type === 'brush') {
                layer.layer_type = 'drawing';
                layer.content = {
                    isBrush: true,
                    segments: obj.segments || [],
                    color: obj.color, size: obj.size, angle: obj.angle || 0
                };
            } else if (obj.type === 'shape') {
                layer.layer_type = 'drawing';
                layer.content = {
                    isShape: true, shapeType: obj.shapeType,
                    x1: obj.x1, y1: obj.y1, x2: obj.x2, y2: obj.y2,
                    color: obj.color, strokeWidth: obj.strokeWidth,
                    fillColor: obj.fillColor || null, angle: obj.angle || 0
                };
            } else return;

            layers.push(layer);
        });

        return layers;
    }

    async function loadProject(id) {
        const meme = await api('GET', '/content/memes/' + encodeURIComponent(id));
        const layers = await api('GET', '/content/memes/' + encodeURIComponent(id) + '/layers');

        state.memeId = meme.id;
        state.memeStatus = meme.status;

        const titleInput = document.getElementById('projectTitle');
        if (titleInput) titleInput.value = meme.title || '';

        const bgLayer = layers.find(l => l.content && l.content.is_background);
        let bgSrc = null;
        if (bgLayer && bgLayer.content && bgLayer.content.src) {
            const src = bgLayer.content.src;
            bgSrc = src.startsWith('/static/') || src.startsWith('http') ? src : '/static/' + src;
        } else if (layers.length === 0 && meme.image_path) {
            bgSrc = meme.image_path.startsWith('/static/') ? meme.image_path : '/static/' + meme.image_path;
        }

        if (bgSrc) { state.bgImage = await loadImage(bgSrc); state.bgUrl = bgSrc; }
        else { state.bgImage = null; state.bgUrl = null; }
        state.bgFile = null;

        canvas.width = meme.canvas_width || (state.bgImage ? state.bgImage.width : 600);
        canvas.height = meme.canvas_height || (state.bgImage ? state.bgImage.height : 600);

        if (bgLayer && bgLayer.content) {
            const hasScale = bgLayer.content.bgScale !== undefined;
            state.bgScale = hasScale ? bgLayer.content.bgScale : null;
            state.bgOffsetX = bgLayer.content.bgOffsetX || 0;
            state.bgOffsetY = bgLayer.content.bgOffsetY || 0;
        } else {
            state.bgScale = null;
            state.bgOffsetX = 0;
            state.bgOffsetY = 0;
        }

        if (state.bgScale === null && state.bgImage) {
            const scaleX = canvas.width / state.bgImage.width;
            const scaleY = canvas.height / state.bgImage.height;
            state.bgScale = Math.min(scaleX, scaleY);
            state.bgOffsetX = (canvas.width - state.bgImage.width * state.bgScale) / 2;
            state.bgOffsetY = (canvas.height - state.bgImage.height * state.bgScale) / 2;
        }

        state.objects = [];
        const contentLayers = layers
            .filter(l => !(l.content && l.content.is_background))
            .sort((a, b) => a.z_index - b.z_index);

        let nextId = 1;
        contentLayers.forEach(layer => {
            const c = layer.content || {};
            let obj = null;

            if (layer.layer_type === 'text') {
                obj = {
                    id: nextId++, type: 'text', name: layer.name || null,
                    text: c.text || '', x: c.x || 0, y: c.y || 0,
                    fontSize: c.fontSize || c.font_size || 48,
                    fontFamily: c.fontFamily || c.font || 'Impact, sans-serif',
                    color: c.color || '#ffffff', strokeColor: c.strokeColor || '#000000',
                    hidden: !layer.visible, angle: c.angle || 0,
                    opacity: layer.opacity !== undefined ? layer.opacity : 1,
                    flipX: c.flipX || false, flipY: c.flipY || false
                };
            } else if (layer.layer_type === 'sticker' || layer.layer_type === 'image') {
                obj = {
                    id: nextId++, type: 'sticker', name: layer.name || null,
                    src: c.src, x: c.x || 0, y: c.y || 0,
                    size: c.size || c.width || 120,
                    hidden: !layer.visible, angle: c.angle || 0,
                    opacity: layer.opacity !== undefined ? layer.opacity : 1,
                    flipX: c.flipX || false, flipY: c.flipY || false,
                    filterColor: c.filterColor || null
                };
            } else if (layer.layer_type === 'drawing') {
                if (c.isShape) {
                    obj = {
                        id: nextId++, type: 'shape', name: layer.name || null,
                        shapeType: c.shapeType || 'rect',
                        x1: c.x1 || 0, y1: c.y1 || 0, x2: c.x2 || 100, y2: c.y2 || 100,
                        color: c.color || '#e462fb', strokeWidth: c.strokeWidth || 4,
                        fillColor: c.fillColor || null,
                        hidden: !layer.visible, angle: c.angle || 0,
                        opacity: layer.opacity !== undefined ? layer.opacity : 1
                    };
                } else {
                    const segs = c.segments || (c.points && c.points.length ? [c.points] : []);
                    obj = {
                        id: nextId++, type: 'brush', name: layer.name || null,
                        segments: segs, color: c.color || '#000000', size: c.size || 5,
                        hidden: !layer.visible, angle: c.angle || 0,
                        opacity: layer.opacity !== undefined ? layer.opacity : 1
                    };
                }
            }

            if (obj) state.objects.push(obj);
        });

        state.nextId = nextId;
        state.selectedId = null;
        state.activeBrushLayerId = null;

        const stickerSources = [...new Set(
            state.objects.filter(o => o.type === 'sticker' && o.src).map(o => o.src)
        )];
        await Promise.all(stickerSources.map(async src => {
            try { state.stickerImages[src] = await loadImage(src); } catch (e) {}
        }));

        updateCanvasSizeLabel();
        render(); renderLayers(); renderProperties();
        state.history = []; state.historyIndex = -1;
        saveHistory(); setSaveStatus('', false);
    }

    async function saveProject() {
        const btn = document.getElementById('saveProjectBtn');
        const titleInput = document.getElementById('projectTitle');
        const title = ((titleInput && titleInput.value) || '').trim() || 'Без названия';

        if (btn) {
            btn.disabled = true;
            btn.dataset.oldText = btn.textContent;
            btn.textContent = 'Сохранение...';
        }
        setSaveStatus('Сохранение...', false);

        try {
            const bgUrl = await ensureBackgroundUploaded();
            const imagePath = await uploadComposite();

            const payload = {
                title: title,
                image_path: imagePath,
                canvas_width: canvas.width,
                canvas_height: canvas.height
            };

            if (state.memeId && (state.memeStatus === 'published' || state.memeStatus === 'on_moderation')) {
                const submitted = await api('POST', '/content/memes/' + state.memeId + '/submit');
                state.memeStatus = submitted.status;
            }

            if (!state.memeId) {
                const created = await api('POST', '/content/memes', payload);
                state.memeId = created.id;
                state.memeStatus = created.status;
                await api('PATCH', '/content/memes/' + created.id, { status: 'saved' });
                state.memeStatus = 'saved';
            } else {
                const canSetStatus = (state.memeStatus === 'draft' || state.memeStatus === 'saved');
                const patch = Object.assign({}, payload);
                if (canSetStatus) patch.status = 'saved';
                await api('PATCH', '/content/memes/' + state.memeId, patch);
                if (canSetStatus) state.memeStatus = 'saved';
            }

            await api('PUT', '/content/memes/' + state.memeId + '/layers', buildLayers(bgUrl));

            history.replaceState(null, '', '/editor?meme_id=' + state.memeId);
            setSaveStatus('Проект сохранён', false);
        } catch (e) {
            if (!e || e.message !== 'Требуется вход') {
                setSaveStatus((e && e.message) || 'Ошибка сохранения', true);
            }
        } finally {
            if (btn) {
                btn.disabled = false;
                btn.textContent = btn.dataset.oldText || 'Сохранить проект';
            }
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();