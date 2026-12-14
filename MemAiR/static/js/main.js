document.addEventListener('DOMContentLoaded', () => {
    
    // ==========================================
    // 1. ЛОГИКА ДЛЯ ЛАЙТБОКСА (ЛЕНТА + ЧАТ)
    // ==========================================
    const lightbox = document.getElementById('memeLightbox');
    const lightboxImg = document.getElementById('lightboxImg');
    const closeBtn = document.querySelector('.close-btn');

    if (lightbox && lightboxImg) {
        const openLightbox = (src) => {
            if (!src) return;
            lightboxImg.src = src;
            lightbox.classList.add('active');
            document.body.style.overflow = 'hidden'; 
        };

        const closeLightbox = () => {
            lightbox.classList.remove('active');
            document.body.style.overflow = ''; 
            setTimeout(() => { lightboxImg.src = ''; }, 300); 
        };

        document.querySelectorAll('.meme-image-wrapper').forEach(wrapper => {
            wrapper.addEventListener('click', () => {
                openLightbox(wrapper.getAttribute('data-src'));
            });
        });

        const chatMessages = document.getElementById('chatMessages');
        if (chatMessages) {
            chatMessages.addEventListener('click', (e) => {
                if (e.target.classList.contains('chat-image')) {
                    openLightbox(e.target.src);
                }
            });
        }

        lightbox.addEventListener('click', (e) => {
            if (e.target === lightbox || e.target === closeBtn) {
                closeLightbox();
            }
        });

        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && lightbox.classList.contains('active')) {
                closeLightbox();
            }
        });
    }

    // ==========================================
    // 2. ЛОГИКА ДЛЯ AI-ЧАТА
    // ==========================================
    const chatMessages = document.getElementById('chatMessages');
    const chatInput = document.getElementById('chatInput');
    const sendBtn = document.getElementById('sendBtn');
    const attachBtn = document.getElementById('attachBtn');
    const fileInput = document.getElementById('fileInput');

    if (chatMessages && chatInput && sendBtn) {
        let selectedImageBase64 = null;

        if (attachBtn && fileInput) {
            attachBtn.addEventListener('click', () => fileInput.click());
            fileInput.addEventListener('change', (e) => {
                const file = e.target.files[0];
                if (file) {
                    const reader = new FileReader();
                    reader.onload = (event) => {
                        selectedImageBase64 = event.target.result.split(',')[1];
                        chatInput.placeholder = "Картинка прикреплена. Напишите текст...";
                        chatInput.focus();
                    };
                    reader.readAsDataURL(file);
                }
            });
        }

        async function sendMessage() {
            const text = chatInput.value.trim();
            if (!text && !selectedImageBase64) return;

            if (selectedImageBase64) {
                const userBubble = addMessage(text || "Вот картинка", 'user').querySelector('.message-bubble');
                const img = document.createElement('img');
                img.src = `data:image/jpeg;base64,${selectedImageBase64}`;
                img.className = 'chat-image';
                img.style.maxWidth = '200px';
                img.onload = () => { chatMessages.scrollTop = chatMessages.scrollHeight; };
                userBubble.appendChild(img);
            } else {
                addMessage(text, 'user');
            }

            const payload = { text: text, image: selectedImageBase64 };
            
            chatInput.value = '';
            chatInput.placeholder = "Напиши запрос...";
            selectedImageBase64 = null;
            if (fileInput) fileInput.value = '';

            const loadingMsg = addMessage('Нейросеть думает...', 'ai', true);

            try {
                const resp = await fetch('/api/ai/chat', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify(payload)
                });
                const data = await resp.json();
                
                loadingMsg.remove(); 
                
                if (data.meme_url) {
                    const bubble = addMessage(`Текст мема: "${data.caption}"`, 'ai').querySelector('.message-bubble');
                    
                    const img = document.createElement('img');
                    img.src = data.meme_url;
                    img.className = 'chat-image';
                    img.onload = () => { chatMessages.scrollTop = chatMessages.scrollHeight; };
                    bubble.appendChild(img);

                    const btnContainer = document.createElement('div');
                    btnContainer.style.marginTop = '12px';
                    btnContainer.style.display = 'flex';
                    btnContainer.style.gap = '8px';
                    btnContainer.style.flexWrap = 'wrap';
                    
                    // --- ЛОГИКА ВЫВОДА ОШИБКИ ---
                    if (data.meme_id && !String(data.meme_id).startsWith("ОШИБКА")) {
                        const btnEditor = document.createElement('a');
                        btnEditor.href = `/editor?meme_id=${data.meme_id}`;
                        btnEditor.textContent = '✏️ Открыть в редакторе';
                        btnEditor.style.cssText = 'display: inline-block; padding: 10px 16px; background: var(--color-purple); color: white; border-radius: 8px; font-weight: 600; text-decoration: none; font-size: 14px;';
                        btnContainer.appendChild(btnEditor);
                    } else {
                        const errorMsg = document.createElement('div');
                        errorMsg.textContent = '⚠️ ' + (data.meme_id || 'Не удалось автосохранить проект');
                        errorMsg.style.cssText = 'font-size: 12px; color: #ff4757; width: 100%; margin-bottom: 4px; background: #ffe0e0; padding: 8px; border-radius: 6px;';
                        btnContainer.appendChild(errorMsg);
                    }

                    const btnProjects = document.createElement('a');
                    btnProjects.href = '/projects';
                    btnProjects.textContent = '📁 Мои проекты';
                    btnProjects.style.cssText = 'display: inline-block; padding: 10px 16px; background: #F4F5F7; color: var(--text-main); border-radius: 8px; font-weight: 600; text-decoration: none; font-size: 14px;';
                    btnContainer.appendChild(btnProjects);

                    bubble.appendChild(btnContainer);
                } 
                else if (data.image) {
                    const bubble = addMessage('', 'ai').querySelector('.message-bubble');
                    const img = document.createElement('img');
                    img.src = `data:image/jpeg;base64,${data.image}`;
                    img.className = 'chat-image';
                    img.onload = () => { chatMessages.scrollTop = chatMessages.scrollHeight; };
                    bubble.appendChild(img);
                }
                else if (data.answer) {
                    addMessage(data.answer, 'ai');
                } 
                else {
                    addMessage('Ошибка: ' + (data.error || 'неизвестная ошибка'), 'ai');
                }
            } catch (e) {
                loadingMsg.remove();
                addMessage('Ошибка соединения: ' + e.message, 'ai');
            }
        }

        function addMessage(text, sender, isTemp = false) {
            const div = document.createElement('div');
            div.className = 'message ' + sender;
            
            const avatar = document.createElement('div');
            avatar.className = 'message-avatar';
            
            if (sender === 'ai') {
                avatar.style.backgroundImage = "url('/static/images/ai_chat_bot.png')";
                avatar.style.backgroundSize = "cover";
                avatar.style.backgroundPosition = "center";
                avatar.style.color = "transparent";
            } else {
                // Сообщение пользователя
                if (window.CURRENT_USER_AVATAR) {
                    avatar.style.backgroundImage = `url('${window.CURRENT_USER_AVATAR}')`;
                    avatar.style.backgroundSize = 'cover';
                    avatar.style.backgroundPosition = 'center';
                    avatar.style.color = 'transparent';
                    avatar.textContent = '';
                } else {
                    avatar.textContent = 'Я';
                }
            }
            
            const bubble = document.createElement('div');
            bubble.className = 'message-bubble';
            if (text) bubble.textContent = text;
            
            div.appendChild(avatar);
            div.appendChild(bubble);
            chatMessages.appendChild(div);
            
            chatMessages.scrollTop = chatMessages.scrollHeight;
            return div;
        }

        sendBtn.addEventListener('click', sendMessage);
        chatInput.addEventListener('keydown', (e) => {
            if (e.key === 'Enter') sendMessage();
        });
    }

    // ==========================================
    // 3. ЛАЙКИ / ДИЗЛАЙКИ В ЛЕНТЕ
    // ==========================================
    const voteButtons = document.querySelectorAll('.vote-btn');
    if (voteButtons.length) {
        const setButtonState = (btn, active) => {
            const isLike = btn.dataset.value === '1';
            btn.classList.toggle('active', active);
            btn.classList.toggle('like', active && isLike);
            btn.classList.toggle('dislike', active && !isLike);
        };

        const updateCard = (card, data) => {
            const likeBtn = card.querySelector('.vote-btn[data-value="1"]');
            const dislikeBtn = card.querySelector('.vote-btn[data-value="-1"]');
            if (likeBtn) {
                likeBtn.querySelector('.likes').textContent = data.likes;
                setButtonState(likeBtn, data.my_vote === 1);
            }
            if (dislikeBtn) {
                dislikeBtn.querySelector('.dislikes').textContent = data.dislikes;
                setButtonState(dislikeBtn, data.my_vote === -1);
            }
        };

        voteButtons.forEach(btn => {
            btn.addEventListener('click', async () => {
                const memeId = btn.dataset.meme;
                const value = parseInt(btn.dataset.value, 10);
                const isActive = btn.classList.contains('active');
                const method = isActive ? 'DELETE' : 'POST';

                try {
                    const resp = await fetch(`/social/memes/${memeId}/vote`, {
                        method: method,
                        headers: {'Content-Type': 'application/json'},
                        body: method === 'POST' ? JSON.stringify({value: value}) : undefined
                    });

                    if (resp.status === 401) {
                        const next = encodeURIComponent(window.location.pathname + window.location.search);
                        window.location.href = `/login?next=${next}`;
                        return;
                    }
                    if (!resp.ok) return;

                    const data = await resp.json();
                    const card = btn.closest('.meme-card');
                    if (card) updateCard(card, data);
                } catch (e) {}
            });
        });
    }
});