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
        objects: [],
        selectedId: null,
        tool: 'select',
        nextId: 1,
        brushColor: '#000000',
        brushSize: 5,
        shapeColor: '#e462fb',
        shapeStroke: 4,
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

    async function api(method, url, body, isForm) {
        const opts = { method, headers: {} };
        if (body !== undefined && body !== null) {
            if (isForm) {
                opts.body = body;
            } else {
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
        }

        await loadStickers();
    }

    // ============================================================
    // ПРИВЯЗКА СОБЫТИЙ
    // ============================================================
    function bindToolbar() {
        document.getElementById('btnUploadBg').addEventListener('click', () => {
            document.getElementById('bgUpload').click();
        });
        document.getElementById('bgUpload').addEventListener('change', loadBackground);

        document.getElementById('btnTemplates').addEventListener('click', toggleTemplatePanel);

        document.getElementById('toolSelect').addEventListener('click', () => setTool('select'));
        document.getElementById('toolText').addEventListener('click', addText);
        document.getElementById('toolSticker').addEventListener('click', toggleStickerPanel);
        document.getElementById('toolBrush').addEventListener('click', () => setTool('brush'));
        document.getElementById('toolLine').addEventListener('click', () => setTool('line'));
        document.getElementById('toolRect').addEventListener('click', () => setTool('rect'));
        document.getElementById('toolCircle').addEventListener('click', () => setTool('circle'));

        document.getElementById('brushColorPicker').addEventListener('change', (e) => {
            state.brushColor = e.target.value;
        });
        document.getElementById('shapeColorPicker').addEventListener('change', (e) => {
            state.shapeColor = e.target.value;
            updateSelectedShapeColor();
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
        if (templateFromCanvasBtn) {
            templateFromCanvasBtn.addEventListener('click', saveCanvasAsTemplate);
        }

        const resizer = document.getElementById('canvasResizer');
        resizer.addEventListener('mousedown', (e) => {
            e.preventDefault();
            e.stopPropagation();
            state.isCanvasResizing = true;
            state.startCanvasW = canvas.width;
            state.startCanvasH = canvas.height;
            state.startX = e.clientX;
            state.startY = e.clientY;
        });

        document.addEventListener('mousemove', (e) => {
            if (!state.isCanvasResizing) return;
            const scale = canvas.getBoundingClientRect().width / canvas.width;
            const dx = e.clientX - state.startX;
            const dy = e.clientY - state.startY;
            const newW = Math.max(50, Math.round(state.startCanvasW + dx / scale));
            const newH = Math.max(50, Math.round(state.startCanvasH + dy / scale));
            canvas.width = newW;
            canvas.height = newH;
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
            if (e.ctrlKey && e.key.toLowerCase() === 'z') {
                e.preventDefault();
                undo();
            }
            if (e.ctrlKey && e.key.toLowerCase() === 'y') {
                e.preventDefault();
                redo();
            }
            if (e.key === 'Delete' && state.selectedId) {
                deleteSelected();
            }
            if (state.selectedId && ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight'].includes(e.key)) {
                e.preventDefault();
                const obj = state.objects.find(o => o.id === state.selectedId);
                if (!obj) return;
                const step = e.shiftKey ? 10 : 1;
                if (e.key === 'ArrowUp') obj.y -= step;
                if (e.key === 'ArrowDown') obj.y += step;
                if (e.key === 'ArrowLeft') obj.x -= step;
                if (e.key === 'ArrowRight') obj.x += step;
                render();
                saveHistory();
            }
        });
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
    }

    function startNewLayerForBrush() {
        setTool('brush');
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
            // Рисуем фон по натуральному размеру, не растягивая
            ctx.drawImage(state.bgImage, 0, 0);
        } else {
            ctx.fillStyle = '#FFFFFF';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
        }

        state.objects.forEach(obj => {
            if (obj.hidden) return;
            ctx.save();
            ctx.globalAlpha = obj.opacity !== undefined ? obj.opacity : 1;

            if (obj.angle) {
                ctx.translate(obj.x, obj.y);
                ctx.rotate(obj.angle * Math.PI / 180);
                ctx.translate(-obj.x, -obj.y);
            }
            if (obj.flipX || obj.flipY) {
                ctx.translate(obj.x, obj.y);
                ctx.scale(obj.flipX ? -1 : 1, obj.flipY ? -1 : 1);
                ctx.translate(-obj.x, -obj.y);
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

        // Предпросмотр текущей фигуры при рисовании
        if (state.isDrawingShape && state.currentShape) {
            ctx.save();
            ctx.globalAlpha = 1;
            drawShape(state.currentShape, true);
            ctx.restore();
        }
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
        if (!obj.points || obj.points.length < 2) return;
        ctx.beginPath();
        ctx.strokeStyle = obj.color;
        ctx.lineWidth = obj.size;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.moveTo(obj.points[0].x, obj.points[0].y);
        for (let i = 1; i < obj.points.length; i++) {
            ctx.lineTo(obj.points[i].x, obj.points[i].y);
        }
        ctx.stroke();
    }

    function drawShape(obj, preview) {
        ctx.beginPath();
        ctx.strokeStyle = obj.color;
        ctx.lineWidth = obj.strokeWidth || 4;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        if (obj.fillColor) {
            ctx.fillStyle = obj.fillColor;
        }

        if (obj.shapeType === 'line') {
            ctx.moveTo(obj.x1, obj.y1);
            ctx.lineTo(obj.x2, obj.y2);
            ctx.stroke();
        } else if (obj.shapeType === 'rect') {
            const x = Math.min(obj.x1, obj.x2);
            const y = Math.min(obj.y1, obj.y2);
            const w = Math.abs(obj.x2 - obj.x1);
            const h = Math.abs(obj.y2 - obj.y1);
            ctx.rect(x, y, w, h);
            if (obj.fillColor) ctx.fill();
            ctx.stroke();
        } else if (obj.shapeType === 'circle') {
            const cx = (obj.x1 + obj.x2) / 2;
            const cy = (obj.y1 + obj.y2) / 2;
            const r = Math.min(Math.abs(obj.x2 - obj.x1), Math.abs(obj.y2 - obj.y1)) / 2;
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
            if (obj.fillColor) ctx.fill();
            ctx.stroke();
        }
    }

    function drawSelectionBox(obj) {
        ctx.save();
        ctx.strokeStyle = '#e462fb';
        ctx.lineWidth = 2;
        ctx.setLineDash([5, 5]);
        let w = 0, h = 0;
        if (obj.type === 'text') {
            ctx.font = `bold ${obj.fontSize}px ${obj.fontFamily}`;
            const metrics = ctx.measureText(obj.text);
            w = metrics.width;
            h = obj.fontSize;
        } else if (obj.type === 'sticker') {
            w = obj.size;
            h = obj.size;
        } else if (obj.type === 'shape') {
            const x1 = obj.x1 !== undefined ? obj.x1 : obj.x;
            const y1 = obj.y1 !== undefined ? obj.y1 : obj.y;
            const x2 = obj.x2 !== undefined ? obj.x2 : obj.x;
            const y2 = obj.y2 !== undefined ? obj.y2 : obj.y;
            w = Math.abs(x2 - x1);
            h = Math.abs(y2 - y1);
            const cx = (x1 + x2) / 2;
            const cy = (y1 + y2) / 2;
            ctx.strokeRect(cx - w / 2 - 5, cy - h / 2 - 5, w + 10, h + 10);
            ctx.setLineDash([]);
            ctx.fillStyle = '#e462fb';
            ctx.beginPath(); ctx.arc(cx + w / 2 + 5, cy + h / 2 + 5, 6, 0, Math.PI * 2); ctx.fill();
            ctx.restore();
            return;
        }

        if (w === 0) { ctx.restore(); return; }

        ctx.strokeRect(obj.x - w / 2 - 5, obj.y - h / 2 - 5, w + 10, h + 10);
        ctx.setLineDash([]);
        ctx.fillStyle = '#e462fb';
        ctx.beginPath(); ctx.arc(obj.x + w / 2 + 5, obj.y + h / 2 + 5, 6, 0, Math.PI * 2); ctx.fill();
        ctx.beginPath(); ctx.arc(obj.x, obj.y - h / 2 - 20, 6, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
    }

    // ============================================================
    // ДОБАВЛЕНИЕ ОБЪЕКТОВ
    // ============================================================
    function addText() {
        const obj = {
            id: state.nextId++,
            type: 'text',
            text: 'Ваш текст',
            x: canvas.width / 2,
            y: canvas.height / 2,
            fontSize: 48,
            fontFamily: 'Impact, sans-serif',
            color: '#ffffff',
            strokeColor: '#000000',
            hidden: false,
            angle: 0,
            opacity: 1,
            flipX: false,
            flipY: false
        };
        state.objects.push(obj);
        state.selectedId = obj.id;
        setTool('select');
        render(); renderLayers(); renderProperties(); saveHistory();
    }

    async function addSticker(url) {
        if (!state.stickerImages[url]) {
            const img = new Image();
            img.crossOrigin = 'Anonymous';
            img.src = url;
            await new Promise(resolve => { img.onload = resolve; img.onerror = resolve; });
            state.stickerImages[url] = img;
        }
        const obj = {
            id: state.nextId++,
            type: 'sticker',
            src: url,
            x: canvas.width / 2,
            y: canvas.height / 2,
            size: 120,
            hidden: false,
            angle: 0,
            opacity: 1,
            flipX: false,
            flipY: false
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
            return;
        }

        if (['line', 'rect', 'circle'].includes(state.tool)) {
            state.isDrawingShape = true;
            state.currentShape = {
                id: state.nextId++,
                type: 'shape',
                shapeType: state.tool,
                x1: pos.x,
                y1: pos.y,
                x2: pos.x,
                y2: pos.y,
                color: state.shapeColor,
                strokeWidth: state.shapeStroke,
                fillColor: null,
                hidden: false,
                angle: 0,
                opacity: 1
            };
            return;
        }

        if (state.tool === 'select') {
            const selectedObj = state.objects.find(o => o.id === state.selectedId);
            if (selectedObj && selectedObj.type !== 'brush') {
                let w = 0, h = 0;
                if (selectedObj.type === 'sticker') { w = selectedObj.size; h = selectedObj.size; }
                else if (selectedObj.type === 'text') {
                    ctx.font = `bold ${selectedObj.fontSize}px ${selectedObj.fontFamily}`;
                    const metrics = ctx.measureText(selectedObj.text);
                    w = metrics.width; h = selectedObj.fontSize;
                } else if (selectedObj.type === 'shape') {
                    w = Math.abs((selectedObj.x2 || 0) - (selectedObj.x1 || 0));
                    h = Math.abs((selectedObj.y2 || 0) - (selectedObj.y1 || 0));
                }

                const cx = selectedObj.x !== undefined ? selectedObj.x : ((selectedObj.x1 + selectedObj.x2) / 2);
                const cy = selectedObj.y !== undefined ? selectedObj.y : ((selectedObj.y1 + selectedObj.y2) / 2);

                if (Math.hypot(pos.x - (cx + w / 2 + 5), pos.y - (cy + h / 2 + 5)) < 15) {
                    state.isResizing = true;
                    state.resizeHandle = 'size';
                    state.startSize = selectedObj.size || selectedObj.fontSize || w;
                    state.startX = pos.x;
                    state.startY = pos.y;
                    return;
                }
                if (Math.hypot(pos.x - cx, pos.y - (cy - h / 2 - 20)) < 15) {
                    state.isResizing = true;
                    state.resizeHandle = 'rotate';
                    state.startAngle = selectedObj.angle || 0;
                    state.startX = pos.x;
                    state.startY = pos.y;
                    return;
                }
            }

            const clicked = findObjectAt(pos.x, pos.y);
            if (clicked && clicked.type !== 'brush') {
                state.selectedId = clicked.id;
                state.isDragging = true;
                state.dragOffsetX = pos.x - clicked.x;
                state.dragOffsetY = pos.y - clicked.y;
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
            // Рисуем текущий штрих
            ctx.beginPath();
            ctx.strokeStyle = state.brushColor;
            ctx.lineWidth = state.brushSize;
            ctx.lineCap = 'round';
            ctx.lineJoin = 'round';
            ctx.moveTo(state.currentPath[0].x, state.currentPath[0].y);
            for (let i = 1; i < state.currentPath.length; i++) {
                ctx.lineTo(state.currentPath[i].x, state.currentPath[i].y);
            }
            ctx.stroke();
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
                let newSize = Math.max(20, state.startSize + delta);
                if (obj.type === 'sticker') obj.size = newSize;
                else if (obj.type === 'text') obj.fontSize = newSize;
                else if (obj.type === 'shape') {
                    obj.x2 = obj.x1 + (obj.x2 > obj.x1 ? newSize : -newSize);
                    obj.y2 = obj.y1 + (obj.y2 > obj.y1 ? newSize : -newSize);
                }
                render();
            } else if (state.resizeHandle === 'rotate') {
                const cx = obj.x !== undefined ? obj.x : ((obj.x1 + obj.x2) / 2);
                const cy = obj.y !== undefined ? obj.y : ((obj.y1 + obj.y2) / 2);
                const angleRad = Math.atan2(pos.y - cy, pos.x - cx);
                obj.angle = (angleRad * 180 / Math.PI) + 90;
                render();
            }
            return;
        }

        if (state.isDragging && state.selectedId) {
            const obj = state.objects.find(o => o.id === state.selectedId);
            if (obj) {
                if (obj.type === 'shape') {
                    obj.x1 += pos.x - state.dragOffsetX - obj.x1;
                    obj.y1 += pos.y - state.dragOffsetY - obj.y1;
                    obj.x2 += pos.x - state.dragOffsetX - obj.x1;
                    obj.y2 += pos.y - state.dragOffsetY - obj.y1;
                } else {
                    obj.x = pos.x - state.dragOffsetX;
                    obj.y = pos.y - state.dragOffsetY;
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
            const obj = {
                id: state.nextId++,
                type: 'brush',
                points: [...state.currentPath],
                color: state.brushColor,
                size: state.brushSize,
                hidden: false,
                angle: 0,
                opacity: 1
            };
            state.objects.push(obj);
            renderLayers(); renderProperties(); saveHistory();
        }

        if (state.isDrawingShape && state.currentShape) {
            state.objects.push(state.currentShape);
            state.selectedId = state.currentShape.id;
            state.currentShape = null;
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
            } else if (obj.type === 'brush' && obj.points) {
                for (let p of obj.points) {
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

        if (!obj || obj.type === 'brush') {
            container.innerHTML = 'Выберите объект на холсте или добавьте новый.';
            return;
        }

        let html = '';
        const opacityHtml = `
            <div class="prop-group" style="margin-top: 16px; padding-top: 16px; border-top: 1px dashed #eee;">
                <label class="prop-label">Прозрачность: ${Math.round((obj.opacity !== undefined ? obj.opacity : 1) * 100)}%</label>
                <input type="range" min="0" max="1" step="0.01" value="${obj.opacity !== undefined ? obj.opacity : 1}" style="width: 100%;" data-prop="opacity">
            </div>
        `;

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
                        <input type="number" class="input-text" value="${obj.fontSize}" min="10" max="200" data-prop="fontSize">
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
            ` + opacityHtml;
        } else if (obj.type === 'sticker') {
            html = `
                <div class="prop-group">
                    <label class="prop-label">Стикер</label>
                    <img src="${obj.src}" style="max-width: 100%; max-height: 80px; display: block; margin: 0 auto;">
                </div>
                <div class="prop-group">
                    <label class="prop-label">Размер: ${Math.round(obj.size)}px</label>
                    <div class="prop-row">
                        <input type="number" class="input-text" style="width: 80px;" value="${Math.round(obj.size)}" min="30" max="800" data-prop="size">
                        <input type="range" min="30" max="800" value="${Math.round(obj.size)}" style="flex: 1;" data-prop="size">
                    </div>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Поворот: ${Math.round(obj.angle || 0)}°</label>
                    <input type="range" min="0" max="360" value="${Math.round(obj.angle || 0)}" style="width: 100%;" data-prop="angle">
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
            ` + opacityHtml;
        } else if (obj.type === 'shape') {
            html = `
                <div class="prop-group">
                    <label class="prop-label">Фигура: ${obj.shapeType}</label>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Цвет</label>
                    <div class="input-color-wrapper"><input type="color" class="input-color" value="${obj.color}" data-prop="color"></div>
                </div>
                <div class="prop-group">
                    <label class="prop-label">Толщина: ${obj.strokeWidth}px</label>
                    <input type="range" min="1" max="30" value="${obj.strokeWidth}" style="width: 100%;" data-prop="strokeWidth">
                </div>
                <div class="prop-group">
                    <label class="prop-label">Поворот: ${Math.round(obj.angle || 0)}°</label>
                    <input type="range" min="0" max="360" value="${Math.round(obj.angle || 0)}" style="width: 100%;" data-prop="angle">
                </div>
            ` + opacityHtml;
        }

        html += `
            <div style="margin-top: 16px;">
                <button id="deleteSelectedBtn" style="width: 100%; padding: 10px; background: #FFE0E0; color: var(--danger-color); border: none; border-radius: 8px; font-weight: 600; cursor: pointer;">🗑 Удалить объект</button>
            </div>
        `;

        container.innerHTML = html;

        // Навешиваем обработчики на инпуты
        container.querySelectorAll('[data-prop]').forEach(el => {
            const prop = el.dataset.prop;
            el.addEventListener('input', (e) => {
                let val = e.target.value;
                if (['fontSize', 'size', 'angle', 'strokeWidth', 'opacity'].includes(prop)) {
                    val = parseFloat(val);
                }
                updateProp(prop, val);
            });
        });

        container.querySelectorAll('[data-flip]').forEach(btn => {
            btn.addEventListener('click', () => toggleFlip(btn.dataset.flip));
        });

        const applyFilterBtn = document.getElementById('applyFilterBtn');
        if (applyFilterBtn) {
            applyFilterBtn.addEventListener('click', () => {
                const color = document.getElementById('filterColor').value;
                updateProp('filterColor', color);
            });
        }

        const delBtn = document.getElementById('deleteSelectedBtn');
        if (delBtn) delBtn.addEventListener('click', deleteSelected);
    }

    function toggleFlip(dir) {
        const obj = state.objects.find(o => o.id === state.selectedId);
        if (!obj) return;
        obj[dir] = !obj[dir];
        render();
        renderProperties();
        saveHistory();
    }

    function updateSelectedShapeColor() {
        const obj = state.objects.find(o => o.id === state.selectedId);
        if (obj && obj.type === 'shape') {
            obj.color = state.shapeColor;
            render();
            saveHistory();
        }
    }

    function updateProp(key, value) {
        const obj = state.objects.find(o => o.id === state.selectedId);
        if (!obj) return;
        obj[key] = value;
        render();
        renderLayers();
        if (['size', 'angle', 'fontSize', 'opacity', 'strokeWidth'].includes(key)) {
            renderProperties();
        }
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

            let icon = '📝', name = 'Объект';
            if (obj.type === 'text') { icon = 'T'; name = obj.text.substring(0, 20) || 'Текст'; }
            else if (obj.type === 'sticker') { icon = '🖼'; name = 'Стикер'; }
            else if (obj.type === 'brush') { icon = '🖌'; name = 'Слой кисти'; }
            else if (obj.type === 'shape') { icon = '▭'; name = 'Фигура'; }

            div.innerHTML = `
                <div class="layer-name"><span>${icon}</span> ${name}</div>
                <div class="layer-controls">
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
                });
            });

            list.appendChild(div);
        });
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
            canvasH: canvas.height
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
                resizeCanvasToImage();
                render();
                saveHistory();
            };
            img.src = e.target.result;
        };
        reader.readAsDataURL(file);
    }

    function resizeCanvasToImage() {
        if (!state.bgImage) return;
        const maxSize = 800;
        let w = state.bgImage.width;
        let h = state.bgImage.height;
        if (w > maxSize || h > maxSize) {
            const ratio = Math.min(maxSize / w, maxSize / h);
            w *= ratio;
            h *= ratio;
        }
        canvas.width = Math.round(w);
        canvas.height = Math.round(h);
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
        } catch (e) {
            grid.innerHTML = '<div class="empty-stickers">Ошибка загрузки</div>';
        }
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
        finally {
            state.selectedId = prevSelected;
            render();
        }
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
            resizeCanvasToImage();
            render();
            saveHistory();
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
        off.getContext('2d').drawImage(state.bgImage, 0, 0);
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
            content: { is_background: true, src: bgUrl || null, width: canvas.width, height: canvas.height },
            opacity: 1,
            visible: true
        }];

        state.objects.forEach((obj, index) => {
            const layer = {
                name: obj.type === 'text'
                    ? (obj.text || 'Текст').slice(0, 64)
                    : (obj.type === 'sticker'
                        ? 'Стикер'
                        : (obj.type === 'shape' ? 'Фигура' : 'Слой кисти')),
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
                    isBrush: true, points: obj.points,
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

        if (bgSrc) {
            state.bgImage = await loadImage(bgSrc);
            state.bgUrl = bgSrc;
        } else {
            state.bgImage = null;
            state.bgUrl = null;
        }
        state.bgFile = null;

        canvas.width = meme.canvas_width || (state.bgImage ? state.bgImage.width : 600);
        canvas.height = meme.canvas_height || (state.bgImage ? state.bgImage.height : 600);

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
                    id: nextId++, type: 'text', text: c.text || '',
                    x: c.x || 0, y: c.y || 0,
                    fontSize: c.fontSize || c.font_size || 48,
                    fontFamily: c.fontFamily || c.font || 'Impact, sans-serif',
                    color: c.color || '#ffffff',
                    strokeColor: c.strokeColor || '#000000',
                    hidden: !layer.visible,
                    angle: c.angle || 0,
                    opacity: layer.opacity !== undefined ? layer.opacity : 1,
                    flipX: c.flipX || false,
                    flipY: c.flipY || false
                };
            } else if (layer.layer_type === 'sticker' || layer.layer_type === 'image') {
                obj = {
                    id: nextId++, type: 'sticker', src: c.src,
                    x: c.x || 0, y: c.y || 0,
                    size: c.size || c.width || 120,
                    hidden: !layer.visible,
                    angle: c.angle || 0,
                    opacity: layer.opacity !== undefined ? layer.opacity : 1,
                    flipX: c.flipX || false,
                    flipY: c.flipY || false,
                    filterColor: c.filterColor || null
                };
            } else if (layer.layer_type === 'drawing') {
                if (c.isShape) {
                    obj = {
                        id: nextId++, type: 'shape', shapeType: c.shapeType || 'rect',
                        x1: c.x1 || 0, y1: c.y1 || 0, x2: c.x2 || 100, y2: c.y2 || 100,
                        color: c.color || '#e462fb',
                        strokeWidth: c.strokeWidth || 4,
                        fillColor: c.fillColor || null,
                        hidden: !layer.visible,
                        angle: c.angle || 0,
                        opacity: layer.opacity !== undefined ? layer.opacity : 1
                    };
                } else {
                    obj = {
                        id: nextId++, type: 'brush', points: c.points || [],
                        color: c.color || '#000000', size: c.size || 5,
                        hidden: !layer.visible,
                        angle: c.angle || 0,
                        opacity: layer.opacity !== undefined ? layer.opacity : 1
                    };
                }
            }

            if (obj) state.objects.push(obj);
        });

        state.nextId = nextId;
        state.selectedId = null;

        const stickerSources = [...new Set(
            state.objects.filter(o => o.type === 'sticker' && o.src).map(o => o.src)
        )];
        await Promise.all(stickerSources.map(async src => {
            try { state.stickerImages[src] = await loadImage(src); } catch (e) {}
        }));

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

    // Запуск
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();