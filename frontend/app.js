document.addEventListener('DOMContentLoaded', async () => {
    const languageMount = document.getElementById('language-switch-mount');
    if (languageMount) {
        try {
            const languageResponse = await fetch(new URL('../language-switch.html', window.location.href));
            if (!languageResponse.ok) {
                throw new Error(`Language switch failed to load (${languageResponse.status}).`);
            }
            languageMount.innerHTML = await languageResponse.text();
            const languageLink = languageMount.querySelector('.language-switch');
            const languageUrl = languageMount.dataset.href;
            if (languageLink && languageUrl) {
                languageLink.href = languageUrl;
            }
        } catch (error) {
            console.error('Language switch loading error:', error);
        }
    }

    const chatMount = document.getElementById('chat-widget-mount');
    if (!chatMount) {
        return;
    }

    try {
        const widgetResponse = await fetch(new URL('../chat-widget.html', window.location.href));
        if (!widgetResponse.ok) {
            throw new Error(`Chat widget failed to load (${widgetResponse.status}).`);
        }
        chatMount.innerHTML = await widgetResponse.text();
    } catch (error) {
        console.error('Chat widget loading error:', error);
        return;
    }

    const chatMessages = document.getElementById('chat-messages');
    const chatInput = document.getElementById('chat-input');
    const sendBtn = document.getElementById('send-btn');
    const chatWidget = document.getElementById('chat-widget');
    const chatLauncher = document.getElementById('chat-launcher');
    const chatClose = document.getElementById('chat-close');
    const chatExpand = document.getElementById('chat-expand');

    if (!chatMessages || !chatInput || !sendBtn) {
        return;
    }

    function openChat() {
        if (!chatWidget || !chatLauncher) {
            return;
        }
        chatWidget.hidden = false;
        chatLauncher.setAttribute('aria-expanded', 'true');
        chatInput.focus();
    }

    function closeChat() {
        if (!chatWidget || !chatLauncher) {
            return;
        }
        chatWidget.hidden = true;
        chatLauncher.setAttribute('aria-expanded', 'false');
        chatLauncher.focus();
    }

    chatLauncher?.addEventListener('click', openChat);
    chatClose?.addEventListener('click', closeChat);

    chatExpand?.addEventListener('click', () => {
        const isExpanded = chatWidget.classList.toggle('chat-container-expanded');
        chatExpand.setAttribute('aria-expanded', String(isExpanded));
        chatExpand.setAttribute(
            'aria-label',
            isExpanded ? 'Shrink chat window' : 'Extend chat window'
        );
        chatExpand.title = isExpanded ? 'Shrink chat window' : 'Extend chat window';
        chatExpand.classList.toggle('chat-expand-collapse', isExpanded);
    });

    const chatEndpoint = window.CHAT_API_URL
        || (window.location.port === '8000' ? '/chat' : 'http://127.0.0.1:8000/chat');

    async function sendMessage() {
        const text = chatInput.value.trim();
        if (!text || sendBtn.disabled) {
            return;
        }

        appendMessage(text, 'user');
        chatInput.value = '';
        resizeInput();
        const loadingNode = appendMessage('…', 'assistant');
        sendBtn.disabled = true;

        try {
            const response = await fetch(chatEndpoint, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    question: text,
                    context: { country_code: 'CN' }
                })
            });

            if (!response.ok) {
                const errorBody = await response.json().catch(() => null);
                throw new Error(errorBody?.detail || `Chat request failed (${response.status}).`);
            }

            const data = await response.json();
            if (typeof data.answer !== 'string') {
                throw new Error('The chat service returned an invalid response.');
            }

            loadingNode.remove();
            renderAssistantResponse(data);
        } catch (error) {
            loadingNode.remove();
            const message = error instanceof Error ? error.message : 'Unknown error.';
            appendMessage(`Unable to get an answer from ${chatEndpoint}: ${message}`, 'assistant');
            console.error('Chat API Error:', error);
        } finally {
            sendBtn.disabled = false;
            chatInput.focus();
        }
    }

    function appendMessage(text, sender) {
        const message = document.createElement('div');
        message.className = `message ${sender}`;
        message.textContent = text;
        chatMessages.appendChild(message);
        scrollToBottom();
        return message;
    }

    function renderAssistantResponse(data) {
        const message = document.createElement('div');
        message.className = 'message assistant';

        const answer = document.createElement('p');
        answer.textContent = data.answer;
        answer.style.margin = '0 0 10px 0';
        message.appendChild(answer);

        if (Array.isArray(data.sources) && data.sources.length > 0) {
            const details = document.createElement('details');
            const summary = document.createElement('summary');
            summary.textContent = 'Sources';
            details.appendChild(summary);

            data.sources.forEach((source) => {
                const citation = document.createElement('div');
                citation.style.marginTop = '10px';

                if (typeof source.section === 'string' && source.section) {
                    const section = document.createElement('strong');
                    section.textContent = source.section;
                    citation.appendChild(section);
                }

                if (typeof source.url === 'string') {
                    try {
                        const url = new URL(source.url);
                        if (url.protocol === 'https:' || url.protocol === 'http:') {
                            const link = document.createElement('a');
                            link.href = url.href;
                            link.target = '_blank';
                            link.rel = 'noopener noreferrer';
                            link.textContent = source.url;
                            citation.appendChild(link);
                        }
                    } catch {
                        // Invalid source URLs are omitted rather than rendered as links.
                    }
                }

                if (typeof source.last_updated === 'string' && source.last_updated) {
                    const date = document.createElement('span');
                    date.className = 'verification-date';
                    date.textContent = `Last updated: ${source.last_updated}`;
                    citation.appendChild(date);
                }

                details.appendChild(citation);
            });

            message.appendChild(details);
        }

        if (typeof data.disclaimer === 'string' && data.disclaimer) {
            const disclaimer = document.createElement('div');
            disclaimer.className = 'disclaimer';
            disclaimer.textContent = data.disclaimer;
            message.appendChild(disclaimer);
        }

        chatMessages.appendChild(message);
        scrollToBottom();
    }

    function scrollToBottom() {
        chatMessages.scrollTop = chatMessages.scrollHeight;
    }

    function resizeInput() {
        chatInput.style.height = 'auto';
        chatInput.style.height = `${Math.min(chatInput.scrollHeight, 140)}px`;
    }

    sendBtn.addEventListener('click', sendMessage);
    chatInput.addEventListener('input', resizeInput);
    chatInput.addEventListener('keydown', (event) => {
        if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
            event.preventDefault();
            sendMessage();
        }
    });
    resizeInput();
});
