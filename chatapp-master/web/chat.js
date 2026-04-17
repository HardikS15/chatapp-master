document.addEventListener('DOMContentLoaded', () => {
    // ====================================================
    // 1. AUTH CHECK
    // ====================================================
    const token     = localStorage.getItem('chatToken');
    const myUserId  = parseInt(localStorage.getItem('chatUserId'), 10);
    const myMobile  = localStorage.getItem('chatMobile');
    const mySecret  = localStorage.getItem('chatSecret'); 
    const API       = 'https://chatapp.webspidy.in';

    if (!token || !myUserId) {
        window.location.href = 'index.html';
        return;
    }

    // ====================================================
    // 2. DOM REFERENCES
    // ====================================================
    const chatList          = document.getElementById('chatList');
    const contactList       = document.getElementById('contactList');
    const callListEl        = document.getElementById('callList');
    const emptyState        = document.getElementById('emptyState');
    const activeChat        = document.getElementById('activeChat');
    const messagesContainer = document.getElementById('messagesContainer');
    const messageInput      = document.getElementById('messageInput');
    const sendMsgBtn        = document.getElementById('sendMsgBtn');
    const myNameDisplay     = document.getElementById('myName');
    const searchInput       = document.getElementById('searchInput');
    const wsStatusBadge     = document.getElementById('wsStatusBadge');
    const typingIndicator   = document.getElementById('typingIndicator');
    const fileInput         = document.getElementById('fileInput');
    const chatDropdown      = document.getElementById('chatDropdown');
    const sidebarMoreBtn    = document.getElementById('sidebarMoreBtn');
    const sidebarDropdown   = document.getElementById('sidebarDropdown');
    // Profile drawer
    const profileDrawer       = document.getElementById('profileDrawer');
    
    // Group / Starred / App Lock Modals
    const newGroupModal       = document.getElementById('newGroupModal');
    const groupMemberList     = document.getElementById('groupMemberList');
    const starredMessagesModal = document.getElementById('starredMessagesModal');
    const starredMessagesList = document.getElementById('starredMessagesList');
    const appLockModal        = document.getElementById('appLockModal');
    const appLockToggle       = document.getElementById('appLockToggle');
    const lockOverlay         = document.getElementById('lockOverlay');
    const disappearingModal   = document.getElementById('disappearingModal');
    const addMemberModal      = document.getElementById('addMemberModal');
    const forwardModal        = document.getElementById('forwardModal');
    const imageLightbox       = document.getElementById('imageLightbox');

    const incomingCallOverlay = document.getElementById('incomingCallOverlay');
    const activeCallScreen    = document.getElementById('activeCallScreen');
    const ringAudio           = document.getElementById('incomingRing');
    const callTimerEl         = document.getElementById('callTimer');
    const audioCallTimerEl    = document.getElementById('audioCallTimer');
    const audioCallUI         = document.getElementById('audioCallUI');
    const audioCallBg         = document.getElementById('audioCallBg');
    const audioCallAvatarMain = document.getElementById('audioCallAvatarMain');
    const activeCallAvatarMini = document.getElementById('activeCallAvatarMini');

    // Message Search References
    const msgSearchBtn      = document.getElementById('msgSearchBtn');
    const msgSearchBar      = document.getElementById('msgSearchBar');
    const msgSearchInput    = document.getElementById('msgSearchInput');
    const msgSearchDate     = document.getElementById('msgSearchDate');
    const clearMsgSearchBtn = document.getElementById('clearMsgSearchBtn');
    const closeMsgSearchBtn = document.getElementById('closeMsgSearchBtn');

    // ====================================================
    // 3. STATE
    // ====================================================
    let ws                 = null;
    let wsPingInterval     = null;
    let currentChatUserId  = null;
    let currentChatMobile  = null;
    let currentChatName    = null;
    let blockedUserIds     = new Set();
    let chats              = [];
    let contacts           = [];
    let typingTimeout      = null;
    let callTimerInterval  = null;
    let callSeconds        = 0;
    let activeCallId       = null;
    let activeCallPeerId   = null;
    let pendingIceCandidatesQueue = [];
    let remoteIceCandidatesQueue  = [];
    let peerConnection     = null;
    let localStream        = null;
    let isAudioMuted       = false;
    let isVideoMuted       = false;
    let currentCallType    = 'audio';
    // Track rendering context — is the profile drawer showing our own profile?
    let drawerIsOwnProfile = false;
    let currentChatDisappearingDuration = 0; // Current chat setting
    let currentChatId      = null; // For settings updates
    
    // Pagination state
    let currentChatPage    = 1;
    let hasMoreMessages    = true;
    let isLoadingMessages  = false;

    // FIX: Track pending text messages to prevent WS duplicate when WS arrives before API
    let pendingTextMessages = []; // Array of { tempId, content }
    // FIX2: Track real message IDs we just sent and processed, to skip WS echo
    let recentlySentIds     = new Set();
    let isAppLockEnabled    = localStorage.getItem('appLockEnabled') === 'true';
    let isSelectMode        = false;
    let selectedChatIds     = new Set();
    let isFetchingContacts  = false;
    let chatListDebounce    = null;
    
    // CRITICAL: Prevent duplicate tab WebRTC interference
    let isCallActiveInThisTab = false;

    // Global Error Handler for debugging
    window.onerror = function(msg, url, line, col, error) {
        console.error("GLOBAL ERROR:", msg, "at", url, ":", line);
        // showToast("Application error detected", "error");
        return false;
    };

    // ====================================================
    // 4. UTILITIES
    // ====================================================
    function escapeHtml(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function showToast(message, type = 'info') {
        const tc   = document.getElementById('toastContainer');
        if (!tc) return;
        const toast = document.createElement('div');
        toast.className = `toast toast-${type}`;
        toast.textContent = message;
        tc.appendChild(toast);
        requestAnimationFrame(() => toast.classList.add('show'));
        setTimeout(() => {
            toast.classList.remove('show');
            setTimeout(() => toast.remove(), 300);
        }, 3500);
    }
    
    // CRITICAL FIX: Ensure clean disconnects on tab close/unload
    window.addEventListener('beforeunload', () => {
        if (isCallActiveInThisTab && activeCallId && ws?.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ 
                type: 'call_end', 
                call_id: activeCallId,
                peer_id: activeCallPeerId
            }));
        }
    });

       // -------------------------------------------------------------------------
    // SIDEBAR MENU INITIALIZER (ULTRA-ROBUST)
    // -------------------------------------------------------------------------
    function initSidebarMenu() {
        console.log('Initializing sidebar menu listeners...');
        
        if (localStorage.getItem('appLockEnabled') === 'true') {
            if (lockOverlay) {
                console.log('App lock enabled detected, showing overlay');
                lockOverlay.style.display = 'flex';
            }
        }

        const menuActions = {
            'newGroupMenuBtn': () => {
                const start = performance.now();
                console.log('Menu: New Group clicked');
                newGroupModal.style.display = 'flex';
                if ((!contacts || contacts.length === 0) && !isFetchingContacts) {
                    isFetchingContacts = true;
                    console.log('Contacts empty, fetching...');
                    fetchContacts().then(() => {
                        isFetchingContacts = false;
                        renderGroupUserList();
                        console.log(`New Group setup (fetch+render) took ${performance.now() - start}ms`);
                    }).catch(() => { isFetchingContacts = false; });
                } else {
                    renderGroupUserList();
                    console.log(`New Group setup (render only) took ${performance.now() - start}ms`);
                }
            },
            'starredMessagesMenuBtn': async () => {
                console.log('Menu: Starred Messages clicked');
                starredMessagesModal.style.display = 'flex';
                starredMessagesList.innerHTML = '<div class="drawer-loading"><div class="list-loader"></div><p>Searching starred...</p></div>';
                try {
                    const res = await fetch(`${API}/getStarredMessages`, { headers: authHeaders() });
                    const json = await res.json();
                    console.log('Starred messages fetched:', json);
                    starredMessagesList.innerHTML = '';
                    if (json.messages && json.messages.length > 0) {
                        json.messages.forEach(msgItem => {
                            const m = msgItem.message; 
                            const sender = m.sender_name || m.sender_mobile || 'Unknown';
                            const item = document.createElement('div');
                            item.className = 'starred-item';
                            
                            let contentHtml = `<div class="starred-item-content">${escapeHtml(m.content || '')}</div>`;
                            
                            if (m.message_type === 'image' || m.message_type === 'media') {
                                const path = m.file_url || (m.file ? m.file.file_path : '');
                                const src = path.startsWith('http') ? path : (path ? `${API}/${path}` : '');
                                if (src) {
                                    contentHtml = `
                                        <div class="starred-item-content">${escapeHtml(m.content || '')}</div>
                                        <img src="${src}" class="starred-media" onclick="openLightbox('${src}')">
                                    `;
                                }
                            } else if (m.message_type === 'video') {
                                const path = m.file_url || (m.file ? m.file.file_path : '');
                                const src = path.startsWith('http') ? path : (path ? `${API}/${path}` : '');
                                if (src) {
                                    contentHtml = `
                                        <div class="starred-item-content">${escapeHtml(m.content || '')}</div>
                                        <video src="${src}" class="starred-media" controls></video>
                                    `;
                                }
                            }

                            item.innerHTML = `
                                <div class="starred-item-sender">${escapeHtml(sender)}</div>
                                ${contentHtml}
                                <div class="starred-item-time">${formatTime(m.created_at)}</div>
                            `;
                            item.onclick = (e) => {
                                if (e.target.tagName !== 'IMG' && e.target.tagName !== 'VIDEO') {
                                    showToast(`From ${sender}`, 'info');
                                }
                            };
                            starredMessagesList.appendChild(item);
                        });
                    } else {
                        starredMessagesList.innerHTML = '<div class="list-empty">No starred messages found</div>';
                    }
                } catch (e) {
                    console.error('Starred loading error:', e);
                    starredMessagesList.innerHTML = '<div class="list-empty">Error loading starred messages</div>';
                }
            },
            'selectChatsMenuBtn': () => {
                console.log('Menu: Select Chats clicked');
                toggleSelectMode(true);
            },
            'markAllReadMenuBtn': async () => {
                console.log('Menu: Mark All Read clicked');
                try {
                    const res = await fetch(`${API}/markAllAsRead`, {
                        method: 'POST',
                        headers: authHeaders({ 'Content-Type': 'application/json' }),
                        body: JSON.stringify({ global: true })
                    });
                    if (res.ok) {
                        showToast('All messages marked as read', 'success');
                        fetchChatList();
                    }
                } catch (e) { 
                    console.error('Mark read error:', e);
                    showToast('Error marking read', 'error'); 
                }
            },
            'appLockMenuBtn': () => {
                 console.log('Menu: App Lock clicked');
                 appLockModal.style.display = 'flex';
                 updateAppLockModalUI();
            }
        };

        // Message Reply Preview close
        document.getElementById('cancelReplyBtn')?.addEventListener('click', () => {
            document.getElementById('replyPreview').style.display = 'none';
            msgIdToReply = null;
        });

        // Attach with both addEventListener and onclick for redundancy
        Object.keys(menuActions).forEach(id => {
            const btn = document.getElementById(id);
            if (btn) {
                // Remove any previous ones by replacing the element (extreme measure if needed, but let's try standard first)
                btn.onclick = (e) => {
                    console.log(`Action triggered for: ${id}`);
                    e.preventDefault();
                    e.stopPropagation();
                    sidebarDropdown.style.display = 'none';
                    menuActions[id]();
                };
            } else {
                console.warn(`Could not find menu button: ${id}`);
            }
        });

        // Toggle dropdown logic
        if (sidebarMoreBtn) {
            sidebarMoreBtn.onclick = (e) => {
                e.preventDefault();
                e.stopPropagation();
                const isHidden = sidebarDropdown.style.display === 'none' || sidebarDropdown.style.display === '';
                sidebarDropdown.style.display = isHidden ? 'block' : 'none';
                console.log('Sidebar dropdown toggled:', isHidden ? 'shown' : 'hidden');
            };
        }

        // Global click to close UI elements (dropdowns, context menus)
        document.addEventListener('click', (e) => {
            // Close sidebar dropdown if clicking outside
            if (sidebarDropdown && sidebarDropdown.style.display === 'block') {
                if (!e.target.closest('.sidebar-more-container')) {
                    sidebarDropdown.style.display = 'none';
                    console.log('Sidebar dropdown closed via outside click');
                }
            }
            // Close message context menu if clicking outside
            if (window.msgContextMenu && window.msgContextMenu.style.display === 'block') {
                window.msgContextMenu.style.display = 'none';
            }
        });
    }

    // Initialize Menu
    initSidebarMenu();
    checkAppLockInitial();
    // -------------------------------------------------------------------------

    function authHeaders(extra = {}) {
        return { 'Authorization': `Bearer ${token}`, ...extra };
    }

    function formatTime(dateStr) {
        try { return new Date(dateStr).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); }
        catch { return ''; }
    }

    function formatCallDuration(seconds) {
        const m = String(Math.floor(seconds / 60)).padStart(2, '0');
        const s = String(seconds % 60).padStart(2, '0');
        return `${m}:${s}`;
    }

    function avatarInitials(name) {
        if (!name) return '?';
        let strName = String(name);
        let cleanName = strName.startsWith('+') ? strName.slice(1) : strName;
        const parts = cleanName.split(' ').filter(p => p.length > 0);
        if (parts.length >= 2) {
            return (parts[0][0] + parts[1][0]).toUpperCase();
        }
        return cleanName[0] ? cleanName[0].toUpperCase() : '?';
    }

    function makeAvatarEl(name, imgUrl) {
        const wrapper = document.createElement('div');
        wrapper.className = 'avatar';
        if (imgUrl) {
            // imgUrl may be a full https:// URL or a relative path
            const src = imgUrl.startsWith('http') ? imgUrl : `${API}/${imgUrl}`;
            const img = document.createElement('img');
            img.src = src;
            img.alt = name || '';
            img.style.cssText = 'width:100%;height:100%;object-fit:cover;';
            img.addEventListener('error', () => {
                wrapper.innerHTML = '';
                wrapper.className = 'avatar avatar-text';
                wrapper.textContent = avatarInitials(name) || '?';
            });
            wrapper.appendChild(img);
        } else if (name) {
            wrapper.className = 'avatar avatar-text';
            wrapper.textContent = avatarInitials(name);
        } else {
            wrapper.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" class="feather"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`;
        }
        return wrapper;
    }

    // ====================================================
    // 5. WEBSOCKET
    // ====================================================
    function connectWebSocket() {
        const qrSid = localStorage.getItem('qrSessionId');
        const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        let url = `${proto}//${window.location.host}/ws?token=${token}`;
        if (qrSid) url += `&qr_session_id=${qrSid}`;
        
        ws = new WebSocket(url);

        ws.onopen = () => {
            if (wsStatusBadge) {
                wsStatusBadge.textContent = '● Connected';
                wsStatusBadge.className = 'ws-status-badge connected';
                setTimeout(() => wsStatusBadge.style.opacity = '0', 2000);
            }
            // Keep-alive ping every 30s
            if (wsPingInterval) clearInterval(wsPingInterval);
            wsPingInterval = setInterval(() => {
                if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'ping' }));
            }, 30000);
        };

        ws.onmessage = (e) => {
            try { handleWsMessage(JSON.parse(e.data)); }
            catch (err) { console.error('WS parse error:', err); }
        };

        ws.onclose = () => {
            wsStatusBadge.textContent = '● Reconnecting…';
            wsStatusBadge.className   = 'ws-status-badge disconnected';
            wsStatusBadge.style.opacity = '1';
            if (wsPingInterval) clearInterval(wsPingInterval);
            setTimeout(connectWebSocket, 5000);
        };
    }

    function handleWsMessage(data) {
        switch (data.type) {
            case 'new_message':    onNewMessage(data);   break;
            case 'message':        onNewMessage(data);   break; // in case older backend uses 'message'
            case 'read_receipt':   onReadReceipt(data);  break;
            case 'typing':         onTyping(data);       break;
            case 'call_incoming':  
                console.log('Incoming call received:', data);
                onIncomingCall(data); 
                break;
            case 'call_initiated':
                if (!isCallActiveInThisTab) return;
                activeCallId = data.call_id;
                console.log('Call initiated and ID assigned:', activeCallId);
                // Flush stashed local candidates now that we have call_id
                if (pendingIceCandidatesQueue.length > 0) {
                    console.log(`Flushing ${pendingIceCandidatesQueue.length} stashed local candidates`);
                    pendingIceCandidatesQueue.forEach(cand => {
                        sendSignal({
                            type: 'ice_candidate',
                            candidate: cand.candidate,
                            sdpMid: cand.sdpMid,
                            sdpMLineIndex: cand.sdpMLineIndex
                        });
                    });
                    pendingIceCandidatesQueue = [];
                }
                break;
            case 'call_answer':    
            case 'answer': 
            case 'accepted': // Flutter/Native often use 'accepted'
            case 'call_accepted':
                if (!isCallActiveInThisTab) return;
                console.log('Peer answered, establishing WebRTC...');
                onCallAnswered(data); 
                break;
            case 'call_offer':     
            case 'offer':
                if (!isCallActiveInThisTab) return;
                onCallOffer(data);    
                break;
            case 'ice_candidate':  
            case 'candidate': 
                if (!isCallActiveInThisTab) return;
                onIceCandidate(data); 
                break;
            case 'call_ringing':
            case 'ringing':
                if (!isCallActiveInThisTab) return;
                console.log('Peer is ringing');
                setCallingStatus('Ringing…', 'ringing');
                break;
            case 'call_rejected':
            case 'call_ended':
            case 'call_end':
            case 'call_reject':
            case 'call_missed':    
                if (!isCallActiveInThisTab) return;
                console.log('Call ended or rejected remotely:', data.type);
                endCallUI(true);      
                break;
            case 'call_mute':      onPeerMute(data);     break;
            case 'disappearing_messages_update': onDisappearingUpdate(data); break;
            case 'new_group':      fetchChatList();      break;
            case 'message_deleted_for_everyone': onMessageDeletedForEveryone(data); break;
            case 'unread_count_update': fetchChatList(); break;
            case 'force_logout':   onForceLogout(data);  break;
            case 'user_left':
                if (isCallActiveInThisTab && activeCallId && (data.group_id === `call_${activeCallId}` || data.group_id === activeCallId)) {
                    console.log('Peer disconnected abruptly, ending call');
                    endCallUI(true);
                }
                break;
        }
    }

    function onForceLogout(data) {
        console.log("Remote logout received:", data.reason);
        localStorage.removeItem('chatToken');
        localStorage.removeItem('chatUserId');
        localStorage.removeItem('chatMobile');
        window.location.href = 'index.html';
    }

    function onMessageDeletedForEveryone(data) {
        const msgId = data.message_id;
        const el = document.getElementById(`msg-${msgId}`);
        if (el) {
            const byMe = data.deleted_by == myUserId;
            const text = byMe ? "🚫 You deleted this message" : "🚫 This message was deleted";
            el.innerHTML = `
                <div class="message-bubble">
                    <div class="message-text" style="color:var(--color-text-secondary);font-style:italic">${escapeHtml(text)}</div>
                    <div class="message-meta">
                        <span class="message-time">${formatTime(new Date().toISOString())}</span>
                    </div>
                </div>`;
        }
        // Update chat list preview if it's the last message
        fetchChatList();
    }

    // Lightbox logic
    window.openLightbox = (src) => {
        const lightbox = document.getElementById('imageLightbox');
        const img = document.getElementById('lightboxImg');
        img.src = src;
        lightbox.style.display = 'flex';
    };

    document.getElementById('closeLightboxBtn').addEventListener('click', () => {
        document.getElementById('imageLightbox').style.display = 'none';
        document.getElementById('lightboxImg').src = '';
    });

    document.getElementById('imageLightbox').addEventListener('click', (e) => {
        if (e.target.id === 'imageLightbox') {
            document.getElementById('imageLightbox').style.display = 'none';
            document.getElementById('lightboxImg').src = '';
        }
    });

    // ====================================================
    // 6. CHAT LIST
    // ====================================================
    async function fetchChatList() {
        if (chatListDebounce) clearTimeout(chatListDebounce);
        chatListDebounce = setTimeout(async () => {
            try {
                const start = performance.now();
            const [chatRes, groupRes] = await Promise.all([
                fetch(`${API}/chatList`, { headers: authHeaders() }),
                fetch(`${API}/groupList`, { headers: authHeaders() })
            ]);
            const chatJson = await chatRes.json();
            const groupJson = await groupRes.json();
            
            let p2pChats = Array.isArray(chatJson) ? chatJson : (chatJson.data || []);
            let groupChats = (Array.isArray(groupJson) ? groupJson : (groupJson.data || [])).map(g => ({ ...g, isGroup: true }));
            
            chats = [...p2pChats, ...groupChats];
            console.log(`[ChatApp] Fetched ${chats.length} total chats. Current active: ${currentChatUserId}`);
            
            if (currentChatUserId && !chats.some(c => !c.isGroup && c.user_id == currentChatUserId)) {
                 console.log(`[ChatApp] Active P2P user ${currentChatUserId} is NOT in the fetched sidebar list.`);
            }
            
            // Sort by last message time, fallback to creation time
            chats.sort((a, b) => {
                const timeA = new Date(a.last_message_time || a.last_message_at || a.created_at || a.joined_at || 0);
                const timeB = new Date(b.last_message_time || b.last_message_at || b.created_at || b.joined_at || 0);
                
                // If both are missing dates (unlikely), keep original order
                if (isNaN(timeA) && isNaN(timeB)) return 0;
                if (isNaN(timeA)) return 1;
                if (isNaN(timeB)) return -1;
                
                return timeB - timeA;
            });

            renderChatList(chats);
                console.log(`fetchChatList took ${performance.now() - start}ms`);

                // Check for direct login receiver parameters
                const activeDirectPhone = localStorage.getItem('chatDirectReceiverPhone');
                if (activeDirectPhone) {
                    localStorage.removeItem('chatDirectReceiverPhone');
                    
                    // Try to find receiver in already-loaded chat list first
                    const existingChat = chats.find(c => !c.isGroup && String(c.mobile || '').includes(String(activeDirectPhone)));
                    
                    if (existingChat) {
                        // Already have user_id — open directly
                        openChat(existingChat.user_id, existingChat.mobile, existingChat.name, existingChat.profile_picture || existingChat.profile_pic);
                    } else {
                        // Not in chat list yet — lookup user from backend by mobile
                        try {
                            const lookupRes = await fetch(`${API}/customers?search=${encodeURIComponent(activeDirectPhone)}`, { headers: authHeaders() });
                            if (lookupRes.ok) {
                                const lookupJson = await lookupRes.json();
                                const users = lookupJson.users || [];
                                const ru = users.find(u => String(u.mobile || '').includes(String(activeDirectPhone)));
                                if (ru && ru.id) {
                                    openChat(ru.id, ru.mobile || activeDirectPhone, ru.name || null, ru.profile_picture || null);
                                } else {
                                    openChat(null, activeDirectPhone, null, null);
                                }
                            } else {
                                openChat(null, activeDirectPhone, null, null);
                            }
                        } catch {
                            openChat(null, activeDirectPhone, null, null);
                        }
                    }
                    
                    const activeDirectMessage = localStorage.getItem('chatDirectReceiverMessage');
                    if (activeDirectMessage) {
                        localStorage.removeItem('chatDirectReceiverMessage');
                        setTimeout(() => {
                            if (messageInput) {
                                messageInput.value = activeDirectMessage;
                                messageInput.focus();
                                messageInput.dispatchEvent(new Event('input', { bubbles: true }));
                            }
                        }, 700);
                    }
                }

            } catch (e) {
                console.error('fetchChatList error:', e);
                chatList.innerHTML = `<div class="list-empty" style="color:var(--color-error)">Error loading chats</div>`;
            }
        }, 100); // 100ms debounce
    }

    function renderChatList(list) {
        try {
            console.log(`[ChatApp] renderChatList called with ${list?.length || 0} items. currentChatUserId: ${currentChatUserId}`);
            if (!Array.isArray(list)) {
                console.warn('[ChatApp] renderChatList expected array, got:', list);
                return;
            }
            chatList.innerHTML = '';
            const rawVal = searchInput.value || '';
            const query = rawVal.trim().replace(/\D/g, ''); // only digits
            const filtered = query
                ? list.filter(c => String(c.mobile || '').includes(query))
                : list;
            
            console.log(`[ChatApp] Filtered list size: ${filtered.length} (query: "${query}")`);

            if (!filtered.length) {
                chatList.innerHTML = `<div class="list-empty">No chats found ${query ? `matching "${rawVal}"` : ''}</div>`;
                return;
            }
            filtered.forEach(chat => {
                try {
                    chatList.appendChild(buildChatItem(chat));
                } catch (e) {
                    console.error('Error building chat item:', e, chat);
                }
            });
        } catch (error) {
            console.error('CRITICAL: renderChatList failed:', error);
            chatList.innerHTML = `<div class="list-empty" style="color:var(--color-error)">Failed to display chats</div>`;
        }
    }

    function buildChatItem(chat) {
        const isGroup = !!chat.isGroup;
        const chatIdKey = isGroup ? `group-${chat.id}` : chat.user_id;
        const displayName  = chat.name || (isGroup ? 'Unnamed Group' : `+91 ${chat.mobile}`);
        const lastTime = chat.last_message_time || chat.last_message_at;
        const timeStr = lastTime ? formatTime(lastTime) : '';
        const unreadCount = parseInt(chat.unread_count, 10) || 0;
        const unreadBadge = unreadCount > 0 ? `<div class="unread-badge">${unreadCount}</div>` : '';
        const isActive = isGroup ? (currentChatId == chat.id && !currentChatUserId) : (chat.user_id == currentChatUserId);
        const picField = chat.profile_picture || chat.profile_pic || null;

        const div = document.createElement('div');
        div.className = `chat-item${isActive ? ' active' : ''}${selectedChatIds.has(chatIdKey.toString()) ? ' selected' : ''}`;
        div.dataset.chatIdKey = chatIdKey;

        const checkboxHtml = `
            <div class="item-checkbox">
                <div class="custom-checkbox"></div>
            </div>
        `;

        let previewText = chat.last_message_content || chat.last_message || 'Tap to chat';
        if (previewText.startsWith('http') && previewText.includes('/uploads/')) {
            if (previewText.match(/\.(jpeg|jpg|gif|png|webp|bmp)$/i)) previewText = '📷 Image';
            else if (previewText.match(/\.(mp4|avi|mov)$/i)) previewText = '📹 Video';
            else previewText = '📎 File';
        }

        div.innerHTML = `
            ${checkboxHtml}
            ${makeAvatarEl(displayName, picField).outerHTML}
            <div class="chat-info">
                <div class="chat-row-1">
                    <span class="chat-name">${escapeHtml(displayName)}</span>
                    <span class="chat-time">${timeStr}</span>
                </div>
                <div class="chat-row-2">
                    <span class="chat-preview">${escapeHtml(previewText)}</span>
                    ${unreadBadge}
                </div>
            </div>
        `;

        div.onclick = (e) => {
            if (isSelectMode) {
                const key = chatIdKey.toString();
                const nowSelected = !selectedChatIds.has(key);
                if (nowSelected) selectedChatIds.add(key);
                else selectedChatIds.delete(key);
                div.classList.toggle('selected', nowSelected);
                return;
            }
            if (isGroup) openGroupChat(chat.id, displayName, picField);
            else openChat(chat.user_id, chat.mobile, displayName, picField);
        };

        return div;
    }

    function openChat(userId, mobile, name, pic) {
        // Support both (id, mobile, name, pic) and ({user_id, mobile, name, profile_pic})
        if (typeof userId === 'object' && userId !== null) {
            const obj = userId;
            userId = obj.user_id || obj.id;
            mobile = obj.mobile;
            name   = obj.name;
            pic    = obj.profile_picture || obj.profile_pic;
        }

        currentChatUserId = userId;
        const existing = chats.find(c => !c.isGroup && (c.user_id == userId || c.mobile == mobile));
        currentChatId     = existing ? existing.id : null;
        currentChatMobile = mobile ? String(mobile) : null;
        
        if (name) {
            currentChatName = name;
        } else if (mobile) {
            const mobileStr = String(mobile);
            currentChatName = /^\d+$/.test(mobileStr) ? `+91 ${mobileStr}` : mobileStr;
        } else {
            currentChatName = 'User';
        }
        
        currentChatDisappearingDuration = 0; // Fetched later or known from list

        // Update header
        document.getElementById('activeChatName').textContent = currentChatName;
        document.getElementById('activeChatStatus').textContent = 'tap for info';

        // Update avatar
        const avEl = document.getElementById('activeChatAvatar');
        avEl.innerHTML = '';
        avEl.appendChild(makeAvatarEl(currentChatName, pic));

        // Show chat
        emptyState.style.display    = 'none';
        activeChat.style.display    = 'flex';

        // Show/hide call buttons
        document.getElementById('voiceCallBtn').style.display = 'flex';
        document.getElementById('videoCallBtn').style.display = 'flex';

        messagesContainer.innerHTML = '';
        renderDisappearingBanner();

        // Mobile layout
        if (window.innerWidth <= 768) {
            document.getElementById('sidebar').style.display = 'none';
            document.querySelector('.chat-area').style.removeProperty('display');
            document.querySelector('.chat-area').style.display = 'flex';
            document.getElementById('mobileBackBtn').style.display = 'flex';
        } else {
            document.getElementById('sidebar').style.display = '';
            document.querySelector('.chat-area').style.display = '';
            document.getElementById('mobileBackBtn').style.display = 'none';
        }

        // Highlight active
        document.querySelectorAll('.chat-item').forEach(el => el.classList.remove('active'));
        const matched = chatList.querySelector(`[data-chat-id-key="${userId}"]`);
        if (matched) matched.classList.add('active');

        currentChatPage = 1;
        hasMoreMessages = true;
        isLoadingMessages = false;
        
        fetchMessages(mobile, userId, 1);
        updateBlockUI();
        chatDropdown.style.display = 'none';
        markAsRead(); // Mark as read when opening
    }

    async function openGroupChat(groupId, name, pic) {
        currentChatUserId = null;
        currentChatId     = groupId;
        currentChatMobile = null; // Clear so we don't send to previous user
        currentChatName   = name;
        currentChatDisappearingDuration = 0;

        document.getElementById('activeChatName').textContent = currentChatName;
        document.getElementById('activeChatStatus').textContent = 'Group info';

        const avEl = document.getElementById('activeChatAvatar');
        avEl.innerHTML = '';
        avEl.appendChild(makeAvatarEl(currentChatName, pic));

        emptyState.style.display    = 'none';
        activeChat.style.display    = 'flex';

        document.getElementById('voiceCallBtn').style.display = 'none';
        document.getElementById('videoCallBtn').style.display = 'none';

        messagesContainer.innerHTML = '';
        renderDisappearingBanner();

        if (window.innerWidth <= 768) {
            document.getElementById('sidebar').style.display = 'none';
            document.querySelector('.chat-area').style.removeProperty('display');
            document.querySelector('.chat-area').style.display = 'flex';
            document.getElementById('mobileBackBtn').style.display = 'flex';
        } else {
            document.getElementById('sidebar').style.display = '';
            document.querySelector('.chat-area').style.display = '';
            document.getElementById('mobileBackBtn').style.display = 'none';
        }

        document.querySelectorAll('.chat-item').forEach(el => el.classList.remove('active'));
        const matched = chatList.querySelector(`[data-chat-id-key="group-${groupId}"]`);
        if (matched) matched.classList.add('active');

        currentChatPage = 1;
        hasMoreMessages = true;
        isLoadingMessages = false;
        
        fetchGroupMessages(groupId, 1);
        chatDropdown.style.display = 'none';
        markAsRead(); // Mark as read when opening
    }

    function updateBlockUI() {
        if (!currentChatUserId) return;
        const isBlocked = blockedUserIds.has(currentChatUserId);
        document.getElementById('blockUserBtn').textContent = isBlocked ? 'Unblock User' : 'Block User';
        if (document.getElementById('drawerBlockBtn')) {
            document.getElementById('drawerBlockBtn').textContent = isBlocked ? 'Unblock User' : 'Block User';
        }
        
        messageInput.disabled = isBlocked;
        sendMsgBtn.disabled = isBlocked;
        document.getElementById('attachBtn').disabled = isBlocked;
        messageInput.placeholder = isBlocked ? 'You blocked this user' : 'Type a message...';
    }

    // ====================================================
    // 7. MESSAGES
    // ====================================================
    messagesContainer.addEventListener('scroll', () => {
        if (messagesContainer.scrollTop <= 50 && hasMoreMessages && !isLoadingMessages && currentChatId) {
            currentChatPage++;
            if (currentChatUserId) {
                fetchMessages(currentChatMobile, currentChatUserId, currentChatPage);
            } else {
                fetchGroupMessages(currentChatId, currentChatPage);
            }
        }
    });

    async function fetchMessages(friendMobile, friendId, page = 1) {
        if (page === 1) {
            messagesContainer.innerHTML = `<div class="msg-loader-wrap"><div class="list-loader"></div></div>`;
        } else {
            const loader = document.createElement('div');
            loader.id = 'msgTopLoader';
            loader.className = 'msg-loader-wrap';
            loader.innerHTML = `<div class="list-loader" style="width:20px;height:20px;"></div>`;
            messagesContainer.prepend(loader);
        }
        
        isLoadingMessages = true;
        try {
            const res  = await fetch(`${API}/getChatsByMobile`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ mobile: friendMobile, page: page })
            });
            const json = await res.json();
            
            if (page === 1) messagesContainer.innerHTML = '';
            const topLoader = document.getElementById('msgTopLoader');
            if (topLoader) topLoader.remove();

            if (json.messages && json.messages.length > 0) {
                const msgs = json.messages; // Backend already returns chronological order
                const unreadIds = [];
                
                const prevHeight = messagesContainer.scrollHeight;
                const fragment = document.createDocumentFragment();

                msgs.forEach(msg => {
                    fragment.appendChild(createMessageElement(msg));
                    if (!msg.is_read && msg.sender_id != myUserId) unreadIds.push(msg.id);
                });
                
                if (page === 1) {
                    messagesContainer.appendChild(fragment);
                    scrollToBottom();
                } else {
                    messagesContainer.prepend(fragment);
                    messagesContainer.scrollTop = messagesContainer.scrollHeight - prevHeight;
                }

                if (unreadIds.length && page === 1) sendReadReceipt(unreadIds, friendId);
                
                if (msgs.length < 50) hasMoreMessages = false;
            } else {
                hasMoreMessages = false;
                if (page === 1) messagesContainer.innerHTML = `<div class="list-empty" style="margin-top:auto;">Say hi to start the conversation! 👋</div>`;
            }
        } catch (e) {
            console.error('fetchMessages error:', e);
            if (page === 1) messagesContainer.innerHTML = `<div class="list-empty" style="color:var(--color-error);">Could not load messages.</div>`;
        }
        isLoadingMessages = false;
    }

    async function fetchGroupMessages(groupId, page = 1) {
        if (page === 1) {
            messagesContainer.innerHTML = `<div class="msg-loader-wrap"><div class="list-loader"></div></div>`;
        } else {
            const loader = document.createElement('div');
            loader.id = 'msgTopLoader';
            loader.className = 'msg-loader-wrap';
            loader.innerHTML = `<div class="list-loader" style="width:20px;height:20px;"></div>`;
            messagesContainer.prepend(loader);
        }
        
        isLoadingMessages = true;
        try {
            const res  = await fetch(`${API}/getChatsByGroupId`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ groupId: groupId, page: page })
            });
            const json = await res.json();
            
            if (page === 1) messagesContainer.innerHTML = '';
            const topLoader = document.getElementById('msgTopLoader');
            if (topLoader) topLoader.remove();

            if (json.messages && json.messages.length > 0) {
                const msgs = json.messages;
                const unreadIds = [];
                const prevHeight = messagesContainer.scrollHeight;
                const fragment = document.createDocumentFragment();

                msgs.forEach(msg => {
                    fragment.appendChild(createMessageElement(msg));
                    // For groups, if there's no read record for current user, mark it unread (via API/Sync)
                    // We check if it's sent by someone else and not marked read
                    // Wait, group messages from API might not have 'is_read' field mapped correctly for personal use
                    // But we can gather all IDs that are NOT by us and send a sync receipt
                    if (msg.sender_id != myUserId) unreadIds.push(msg.id);
                });
                
                if (page === 1) {
                    messagesContainer.appendChild(fragment);
                    scrollToBottom();
                } else {
                    messagesContainer.prepend(fragment);
                    messagesContainer.scrollTop = messagesContainer.scrollHeight - prevHeight;
                }
                
                // For groups, we mark all visible ones as read to sync with sidebar
                if (unreadIds.length && page === 1) markAsRead(); 
                
                if (msgs.length < 50) hasMoreMessages = false;
            } else {
                hasMoreMessages = false;
                if (page === 1) messagesContainer.innerHTML = `<div class="list-empty" style="margin-top:auto;">Send a message to start the group chat! 👋</div>`;
            }
        } catch (e) {
            console.error('fetchGroupMessages error:', e);
            if (page === 1) messagesContainer.innerHTML = `<div class="list-empty" style="color:var(--color-error);">Could not load group messages.</div>`;
        }
        isLoadingMessages = false;
    }

    function createMessageElement(msg) {
        if (msg.message_type === 'system') {
            const div = document.createElement('div');
            div.className = 'message-sys';
            div.innerHTML = `<span>${escapeHtml(msg.content)}</span>`;
            if (msg.created_at) div.dataset.timestamp = msg.created_at;
            return div;
        }

        if (msg.message_type === 'loader') {
            const byMe    = msg.sender_id == myUserId;
            const div     = document.createElement('div');
            div.className = `message ${byMe ? 'sent' : 'received'}`;
            if (msg.id) div.id = msg.id.toString().startsWith('temp-') ? msg.id : `msg-${msg.id}`;
            const quoteHtml = msg.reply_to_id ? getQuoteHtml(msg.reply_to_id) : '';
            div.innerHTML = `
                <div class="message-bubble">
                    ${quoteHtml}
                    <div class="message-text">
                        <div class="media-wrap">
                            <div class="list-loader" style="width:20px;height:20px;margin-right:10px;display:inline-block;vertical-align:middle;"></div>
                            <span style="font-style:italic;color:var(--color-text-secondary)">Sending ${escapeHtml(msg.content)}...</span>
                        </div>
                    </div>
                </div>
            `;
            return div;
        }

        const byMe    = msg.sender_id == myUserId;
        const div     = document.createElement('div');
        div.className = `message ${byMe ? 'sent' : 'received'}`;
        if (msg.id) div.id = `msg-${msg.id}`;
        if (msg.created_at) div.dataset.timestamp = msg.created_at; // For search filtering

        const time = formatTime(msg.created_at);

        let content = escapeHtml(msg.content || '');
        if (msg.message_type === 'image' || msg.message_type === 'media') {
            const fileObj = msg.file || {};
            const path = msg.file_url || fileObj.file_path || '';
            const src = path.startsWith('http') ? path : (path ? `${API}/${path}` : '');
            
            if (content.startsWith('http') && content.includes('/uploads/')) content = '';
            
            content = src
                ? `<div class="media-wrap"><img src="${src}" class="chat-img" alt="image" onclick="openLightbox('${src}')">${content ? '<div class="media-caption">'+content+'</div>' : ''}</div>`
                : `<i>[image]</i>`;
        } else if (msg.message_type === 'video') {
            const fileObj = msg.file || {};
            const path = msg.file_url || fileObj.file_path || '';
            const src = path.startsWith('http') ? path : (path ? `${API}/${path}` : '');
            
            if (content.startsWith('http') && content.includes('/uploads/')) content = '';
            
            content = src 
                ? `<div class="media-wrap"><video src="${src}" controls class="chat-video"></video>${content ? '<div class="media-caption">'+content+'</div>' : ''}</div>` 
                : `<i>[video]</i>`;
        } else if (msg.message_type === 'document' || msg.message_type === 'audio' || msg.message_type === 'file') {
            const fileObj = msg.file || {};
            const path = msg.file_url || fileObj.file_path || '';
            const src = path.startsWith('http') ? path : (path ? `${API}/${path}` : '');
            
            if (content.startsWith('http') && content.includes('/uploads/')) content = '';
            
            content = src
                ? `<div class="media-wrap"><a href="${src}" target="_blank" class="chat-doc-link">📎 ${msg.file_name || fileObj.file_name || 'View File'}</a>${content ? '<div class="media-caption">'+content+'</div>' : ''}</div>`
                : `<i>[file]</i>`;
        }

        let tickHtml = '';
        if (byMe && msg.id) {
            tickHtml = msg.is_read
                ? `<span class="tick read" id="tick-${msg.id}">✓✓</span>`
                : `<span class="tick grey" id="tick-${msg.id}">✓✓</span>`;
        }

        const optionsBtnHtml = msg.id && !msg.id.toString().startsWith('temp-')
            ? `<button class="message-options-btn" onclick="showMessageOptions(event, ${msg.id})">
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" class="feather"><polyline points="6 9 12 15 18 9"/></svg>
               </button>`
            : '';

        const quoteHtml = msg.reply_to_id ? getQuoteHtml(msg.reply_to_id) : '';

        const isGroup = !!currentChatId && !currentChatUserId;
        const senderNameHtml = (isGroup && !byMe) 
            ? `<div class="message-sender-name" style="font-size:0.85rem; font-weight:bold; color:var(--color-primary); margin-bottom:4px;">${escapeHtml(msg.sender_name || msg.sender_mobile || 'User')}</div>` 
            : '';

        div.innerHTML = `
            <div class="message-bubble">
                ${optionsBtnHtml}
                ${senderNameHtml}
                ${quoteHtml}
                <div class="message-text">${content}</div>
                <div class="message-meta">
                    <span class="message-time">${time}</span>
                    ${tickHtml}
                    ${msg.is_starred ? '<svg class="star-icon-tiny" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>' : ''}
                </div>
            </div>
        `;
        return div;
    }

    function getQuoteHtml(replyToId) {
        if (!replyToId) return '';
        
        let repliedName = "Previous message";
        let repliedText = "View original...";
        
        // Try to pull from loaded UI if available:
        const repliedEl = document.getElementById(`msg-${replyToId}`);
        if (repliedEl) {
            const isSentByMe = repliedEl.classList.contains('sent');
            const senderNameEl = repliedEl.querySelector('.message-sender-name');
            repliedName = isSentByMe ? 'You' : (senderNameEl ? senderNameEl.textContent : (currentChatName || 'User'));
            const textEl = repliedEl.querySelector('.message-text');
            if (textEl) repliedText = textEl.textContent.substring(0, 60);
        }

        return `
        <div class="quoted-message" onclick="document.getElementById('msg-${replyToId}')?.scrollIntoView({behavior:'smooth'})">
            <span class="quoted-name">${repliedName}</span>
            ${repliedText}
        </div>`;
    }

    let currentContextMsgId = null;
    const msgContextMenu = document.getElementById('msgContextMenu');

    window.showMessageOptions = (e, msgId) => {
        e.stopPropagation();
        currentContextMsgId = msgId;
        
        // Find message data if needed
        // For now, just show the menu at cursor
        const x = e.clientX;
        const y = e.clientY;
        
        msgContextMenu.style.left = `${x}px`;
        msgContextMenu.style.top = `${y}px`;
        msgContextMenu.style.display = 'block';

        // Update star button text in menu
        const starBtn = msgContextMenu.querySelector('[data-action="star"]');
        const msgEl = document.getElementById(`msg-${msgId}`);
        const isStarred = msgEl && msgEl.querySelector('.star-icon-tiny');
        starBtn.innerHTML = isStarred 
            ? `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" class="feather"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg> Unstar`
            : `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" class="feather"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg> Star`;
    };

    msgContextMenu.querySelectorAll('button').forEach(btn => {
        btn.addEventListener('click', () => {
            const action = btn.dataset.action;
            handleMessageAction(action, currentContextMsgId);
            msgContextMenu.style.display = 'none';
        });
    });

    // Close menus on click - Logic moved to global listener above

    async function handleMessageAction(action, msgId) {
        if (!msgId) return;

        switch (action) {
            case 'info': {
                const infoModal = document.getElementById('messageInfoModal');
                infoModal.style.display = 'flex';
                const infoCard = document.getElementById('messageInfoDetails');
                infoCard.innerHTML = '<div class="list-loader"></div><p style="text-align:center;margin-top:10px;">Loading info...</p>';
                
                try {
                    const res = await fetch(`${API}/messageInfo?id=${msgId}`, { headers: authHeaders() });
                    if (res.ok) {
                        const info = await res.json();
                        const time = formatTime(info.created_at);
                        const readStatus = info.is_read ? 'Read' : 'Delivered';
                        const readByHtml = (info.read_by && info.read_by.length > 0)
                            ? info.read_by.map(uid => `<span style="font-size:12px;background:var(--color-surface-hover);padding:2px 8px;border-radius:10px;margin:2px;display:inline-block;">User ${uid}</span>`).join('')
                            : '<span style="color:var(--color-text-secondary);font-size:12px;">Not yet read</span>';
                        
                        infoCard.innerHTML = `
                            <div class="info-stat-row">
                                <div class="stat-icon"><svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg></div>
                                <div class="stat-details">
                                    <strong>${readStatus}</strong>
                                    <span>${readStatus === 'Read' ? '<span style="color:var(--color-primary)">✓✓ Read</span>' : '✓✓ Delivered'}</span>
                                </div>
                            </div>
                            <div class="info-stat-row">
                                <div class="stat-icon"><svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg></div>
                                <div class="stat-details">
                                    <strong>Sent</strong>
                                    <span>${time}</span>
                                </div>
                            </div>
                            <div class="info-stat-row">
                                <div class="stat-icon"><svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg></div>
                                <div class="stat-details">
                                    <strong>Read by</strong>
                                    <div style="margin-top:4px">${readByHtml}</div>
                                </div>
                            </div>
                        `;
                    } else {
                        infoCard.innerHTML = '<div class="list-empty">Info not available</div>';
                    }
                } catch (e) {
                    infoCard.innerHTML = '<div class="list-empty">Error fetching info</div>';
                }
                break;
            }
            case 'copy': {
                const text = document.querySelector(`#msg-${msgId} .message-text`).textContent.trim();
                navigator.clipboard.writeText(text);
                showToast('Copied to clipboard', 'success');
                break;
            }
            case 'star': {
                const msgEl = document.getElementById(`msg-${msgId}`);
                const isStarred = msgEl && msgEl.querySelector('.star-icon-tiny');
                const endpoint = isStarred ? `${API}/unstarMessage` : `${API}/starMessage`;
                try {
                    const res = await fetch(endpoint, {
                        method: 'POST',
                        headers: authHeaders({ 'Content-Type': 'application/json' }),
                        body: JSON.stringify({ messageId: msgId })
                    });
                    if (res.ok) {
                        showToast(isStarred ? 'Unstarred' : 'Starred', 'success');
                        if (msgEl) {
                            const meta = msgEl.querySelector('.message-meta');
                            if (isStarred) {
                                const star = meta.querySelector('.star-icon-tiny');
                                if (star) star.remove();
                            } else {
                                if (meta && !meta.querySelector('.star-icon-tiny')) {
                                    meta.insertAdjacentHTML('beforeend', '<svg class="star-icon-tiny" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>');
                                }
                            }
                        }
                    }
                } catch { showToast('Error', 'error'); }
                break;
            }
            case 'delete': {
                const delModal = document.getElementById('deleteConfirmModal');
                const msgElCheck = document.getElementById(`msg-${msgId}`);
                // Ensure we check for the 'sent' class correctly
                const isSentByMe = msgElCheck && msgElCheck.classList.contains('sent');
                
                const delEveryoneBtn = document.getElementById('deleteForEveryoneBtn');
                if (delEveryoneBtn) {
                    delEveryoneBtn.style.display = isSentByMe ? 'flex' : 'none';
                }
                
                delModal.style.display = 'flex';
                msgIdToDelete = msgId;
                break;
            }
            case 'forward':
                openForwardModal(msgId);
                break;
            case 'reply': {
                msgIdToReply = msgId;
                const replyBar = document.getElementById('replyPreview');
                const msgEl = document.getElementById(`msg-${msgId}`);
                const replyTextRaw = msgEl.querySelector('.message-text').textContent;
                const cleanText = replyTextRaw.replace('✓✓', '').trim();
                
                let senderName = 'User';
                if (msgEl.classList.contains('sent')) {
                    senderName = 'You';
                } else {
                    const groupSender = msgEl.querySelector('.message-sender-name');
                    senderName = groupSender ? groupSender.textContent : currentChatName;
                }
                
                document.getElementById('replyToName').textContent = senderName;
                document.getElementById('replyToText').textContent = cleanText || 'Media message';
                
                replyBar.style.display = 'flex';
                messageInput.focus();
                break;
            }
        }
    }

    let msgIdToDelete = null;
    let msgIdToReply = null;

    document.getElementById('closeDeleteModal')?.addEventListener('click', () => {
        document.getElementById('deleteConfirmModal').style.display = 'none';
        msgIdToDelete = null;
    });

    document.getElementById('cancelDeleteBtn')?.addEventListener('click', () => {
        document.getElementById('deleteConfirmModal').style.display = 'none';
        msgIdToDelete = null;
    });

    document.getElementById('closeMessageInfoBtn')?.addEventListener('click', () => {
        document.getElementById('messageInfoModal').style.display = 'none';
    });

    document.getElementById('deleteForMeBtn')?.addEventListener('click', async () => {
        if (!msgIdToDelete) return;
        try {
            const res = await fetch(`${API}/messageDelete`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ messageId: msgIdToDelete })
            });
            if (res.ok) {
                document.getElementById(`msg-${msgIdToDelete}`)?.remove();
                showToast('Message deleted for you', 'success');
            } else {
                showToast('Delete failed', 'error');
            }
        } catch { showToast('Error deleting', 'error'); }
        document.getElementById('deleteConfirmModal').style.display = 'none';
        msgIdToDelete = null;
    });

    document.getElementById('deleteForEveryoneBtn')?.addEventListener('click', async () => {
        if (!msgIdToDelete) return;
        try {
            const res = await fetch(`${API}/deleteForEveryone`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ messageId: msgIdToDelete })
            });
            if (res.ok) {
                const el = document.getElementById(`msg-${msgIdToDelete}`);
                if (el) el.innerHTML = `<div class="message-bubble"><div class="message-text" style="color:var(--color-text-secondary);font-style:italic">🚫 You deleted this message</div><div class="message-meta"><span class="message-time">${formatTime(new Date().toISOString())}</span></div></div>`;
                showToast('Message deleted for everyone', 'success');
            } else {
                const err = await res.json().catch(() => ({}));
                showToast(err.detail || 'Action not allowed (only sender can delete for everyone within 10 hours)', 'error');
            }
        } catch { showToast('Error deleting', 'error'); }
        document.getElementById('deleteConfirmModal').style.display = 'none';
        msgIdToDelete = null;
    });

    function appendMessageToUI(msg) {
        if (!msg) return;
        if (msg.id && document.getElementById(`msg-${msg.id}`)) return;
        const el = createMessageElement(msg);
        messagesContainer.appendChild(el);
        if (msgSearchBar.style.display !== 'none') {
            applyMsgFilter();
        } else {
            scrollToBottom();
        }
    }

    function appendSystemMessage(text) {
        const div = document.createElement('div');
        div.className = 'message-sys';
        div.innerHTML = `<span>${escapeHtml(text)}</span>`;
        messagesContainer.appendChild(div);
        if (msgSearchBar.style.display !== 'none') {
            applyMsgFilter();
        } else {
            scrollToBottom();
        }
    }

    function scrollToBottom() {
        messagesContainer.scrollTop = messagesContainer.scrollHeight;
    }

    function onNewMessage(data) {
        const byMe     = data.sender_id == myUserId;
        const isInChat = data.group_id 
            ? (data.group_id == currentChatId && !currentChatUserId)
            : ((!byMe && data.sender_id == currentChatUserId) || (byMe && data.receiver_id == currentChatUserId));

        if (isInChat) {
            // FIX: Handle race condition where WS echo arrives before /sendMessage API responds
            if (byMe && data.id) {
                // Scenario 1: API responded first, so this ID is registered. Ignore WS echo.
                if (recentlySentIds.has(data.id)) {
                    recentlySentIds.delete(data.id);
                    fetchChatList(); // Still refresh list to update last message preview
                    return;
                }
                
                // Scenario 2: WS arrived first. Is there a pending un-ACKed optimistic message?
                // Match by content for text messages, or by file name/type for media if we had optimistic UI
                const pendingIdx = pendingTextMessages.findIndex(m => 
                    (m.content === data.content && data.message_type === 'text') ||
                    (data.message_type !== 'text' && m.fileName === (data.file_name || data.file?.file_name))
                );
                
                if (pendingIdx !== -1) {
                    const pendingMsg = pendingTextMessages[pendingIdx];
                    const tempEl = document.getElementById(pendingMsg.tempId);
                    
                    if (tempEl) {
                        tempEl.id = `msg-${data.id}`;
                        tempEl.classList.remove('failed');
                        // Replace loader with real content if it was a media loader
                        if (data.message_type !== 'text') {
                             const newEl = createMessageElement(data);
                             tempEl.innerHTML = newEl.innerHTML;
                        }
                        const tick = tempEl.querySelector('.tick');
                        if (tick) tick.id = `tick-${data.id}`;
                    }
                    
                    pendingTextMessages.splice(pendingIdx, 1);
                    recentlySentIds.add(data.id);
                    setTimeout(() => recentlySentIds.delete(data.id), 10000);
                    fetchChatList(); // Refresh list to add new chat if this was the first message
                    return;
                }
            }
            appendMessageToUI(data);
            scrollToBottom();
            if (!byMe && data.id) sendReadReceipt([data.id], data.sender_id);
        } else {
            if (!byMe) {
                const name = data.sender_name || data.sender_mobile || 'Someone';
                showToast(`New message from ${name}`, 'info');
            }
        }
        
        // Instant Sidebar Update: Update the local chats array and re-render sidebar immediately
        const chatIdx = chats.findIndex(c => 
            data.group_id ? (c.isGroup && c.id == data.group_id) : (!c.isGroup && c.user_id == (byMe ? data.receiver_id : data.sender_id))
        );

        if (chatIdx !== -1) {
            chats[chatIdx].last_message = data.content;
            chats[chatIdx].last_message_content = data.content;
            chats[chatIdx].last_message_time = data.created_at;
            chats[chatIdx].last_message_at = data.created_at;
            // Move to top
            const updated = chats.splice(chatIdx, 1)[0];
            chats.unshift(updated);
            renderChatList(chats);
        } else {
            // New chat - Attempt to manually insert into chats array for instant display
            if (!data.group_id) {
                const otherId = byMe ? data.receiver_id : data.sender_id;
                const otherMobile = byMe ? currentChatMobile : (data.sender_mobile || 'Unknown');
                const otherName = byMe ? currentChatName : (data.sender_name || `+91 ${otherMobile}`);
                
                const newChatItem = {
                    id: data.chat_id,
                    user_id: otherId,
                    mobile: otherMobile,
                    name: otherName,
                    last_message: data.content,
                    last_message_content: data.content,
                    last_message_time: data.created_at,
                    last_message_at: data.created_at,
                    unread_count: byMe ? 0 : 1,
                    isGroup: false
                };
                
                chats.unshift(newChatItem);
                renderChatList(chats);
                console.log("[ChatApp] Manually inserted new chat into sidebar:", newChatItem);
            }
            
            // Still trigger background refresh to ensure all details are synced
            fetchChatList();
        }
    }

    function onDisappearingUpdate(data) {
        // data = { type, id, receiver_type, duration, updated_by }
        if (currentChatId == data.id) {
            currentChatDisappearingDuration = data.duration;
            renderDisappearingBanner();
            // Also update the label in profile drawer if open
            updateDisappearingLabel(data.duration);
        }
        
        // Update the chat object in the global chats list
        const chat = chats.find(c => c.id == data.id);
        if (chat) chat.disappearing_duration = data.duration;
    }

    function renderDisappearingBanner() {
        const existing = messagesContainer.querySelector('.disappearing-banner');
        if (existing) existing.remove();
        
        if (currentChatDisappearingDuration > 0) {
            const durText = formatDuration(currentChatDisappearingDuration);
            const banner = document.createElement('div');
            banner.className = 'disappearing-banner';
            banner.innerHTML = `
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" class="feather"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
                <span>New messages will disappear from this chat after ${durText}.</span>
            `;
            messagesContainer.prepend(banner);
        }
    }

    function formatDuration(seconds) {
        if (seconds === 86400) return '24 hours';
        if (seconds === 604800) return '7 days';
        if (seconds === 2592000) return '90 days';
        return 'Off';
    }

    function updateDisappearingLabel(duration) {
        const labelEl = document.getElementById('drawerDisappearingLabel');
        if (labelEl) labelEl.textContent = formatDuration(duration);
        
        // Update radio buttons in selection modal
        const radios = document.getElementsByName('disappearing_duration');
        radios.forEach(r => {
            if (r.value == duration) r.checked = true;
            r.closest('.duration-option').classList.toggle('active', r.value == duration);
        });
    }

    // ====================================================
    // 8. SEND MESSAGE
    // ====================================================
    async function sendTextMessage(content) {
        if (!content.trim()) return;
        // Check if we have a destination (either a mobile for P2P or a group ID for groups)
        if (!currentChatMobile && !currentChatId) { 
            showToast('No chat selected', 'error'); return; 
        }

        const tempId = `temp-${Date.now()}`;
        // Track this optimistic message so WS can match it if it arrives first
        pendingTextMessages.push({ tempId, content });
        
        const msgData = {
            id: tempId, content, message_type: 'text',
            sender_id: myUserId, created_at: new Date().toISOString(), is_read: false
        };
        
        if (msgIdToReply) {
            msgData.reply_to_id = msgIdToReply;
        }

        appendMessageToUI(msgData);
        messageInput.value = '';
        scrollToBottom();

        try {
            const body = { messageType: 'text', content };
            if (currentChatUserId || currentChatMobile) {
                // P2P Chat — works with userId OR just mobile
                body.receiverMobile = currentChatMobile;
                body.receiverType = 'user';
            } else if (currentChatId) {
                // Group Chat
                body.receiverType = 'group';
                body.groupId = currentChatId;
            }
            if (msgIdToReply) body.replyToId = msgIdToReply;

            const res  = await fetch(`${API}/sendMessage`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify(body)
            });
            const json = await res.json();
            
            // API Responded. Remove this message from the pending queue if it's still there
            const pIdx = pendingTextMessages.findIndex(m => m.tempId === tempId);
            if (pIdx !== -1) pendingTextMessages.splice(pIdx, 1);
            
            const tempEl = document.getElementById(tempId);
            
            // The API returns the message object directly
            if (json.id) {
                // Register this real ID so WS echo is ignored
                recentlySentIds.add(json.id);
                // Auto-clean after 10 seconds in case WS echo never comes
                setTimeout(() => recentlySentIds.delete(json.id), 10000);
                
                // NEW: Update currentChatId if we were talking by mobile and chat was just created
                if (!currentChatId && json.chat_id) {
                    currentChatId = json.chat_id;
                }
                // If this message was sent via mobile lookup (currentChatUserId was null), update it now
                if (!currentChatUserId && json.receiver_id) {
                    currentChatUserId = json.receiver_id;
                }

                if (tempEl) {
                    tempEl.id = `msg-${json.id}`;
                    tempEl.classList.remove('failed');
                    const tick = tempEl.querySelector('.tick');
                    if (tick) tick.id = `tick-${json.id}`;
                }
                fetchChatList(); // update last message
                
                // Clear reply state
                if (msgIdToReply) {
                    msgIdToReply = null;
                    document.getElementById('replyPreview').style.display = 'none';
                }
            } else {
                if (tempEl) tempEl.classList.add('failed');
                showToast(json.detail || 'Failed to send', 'error');
            }
        } catch (e) {
            // API Error. Clean up pending queue
            const pIdx = pendingTextMessages.findIndex(m => m.tempId === tempId);
            if (pIdx !== -1) pendingTextMessages.splice(pIdx, 1);
            
            const tempEl = document.getElementById(tempId);
            if (tempEl) tempEl.classList.add('failed');
            
            console.error('sendMessage error:', e);
            showToast('Network error', 'error');
        }
    }

    async function sendMediaMessage(file) {
        if (!file) return;
        if (!currentChatMobile && !currentChatId) {
            showToast('No chat selected', 'error');
            return;
        }

        showToast('Uploading…', 'info');

        const fd = new FormData();
        const ext = '.' + file.name.split('.').pop().toLowerCase();
        const isMedia = [".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".wmv", ".m4v", ".3gp"].includes(ext);
        
        const endpoint = isMedia ? `${API}/sendMediaMessage` : `${API}/sendFileMessage`;

        if (currentChatUserId) {
            // P2P Chat
            fd.append('receiverType', 'user');
            fd.append('receiverMobile', currentChatMobile);
        } else if (currentChatId) {
            // Group Chat
            fd.append('receiverType', 'group');
            fd.append('groupId', currentChatId);
        }
        fd.append('file', file);
        if (msgIdToReply) {
            fd.append('replyToId', msgIdToReply);
        }

        const tempId = `temp-${Date.now()}`;
        pendingTextMessages.push({ tempId, content: file.name, fileName: file.name });
        
        const loaderMsg = {
            id: tempId, content: file.name, message_type: 'loader',
            sender_id: myUserId, created_at: new Date().toISOString(), is_read: false
        };
        appendMessageToUI(loaderMsg);
        scrollToBottom();

        try {
            const res  = await fetch(endpoint, {
                method: 'POST',
                headers: authHeaders(),
                body: fd
            });
            const json = await res.json();
            if (json.id || json.success) {
                // Register this real ID so WS echo is ignored
                if (json.id) {
                    recentlySentIds.add(json.id);
                    setTimeout(() => recentlySentIds.delete(json.id), 10000);
                }
                
                // Clear reply state
                if (msgIdToReply) {
                    msgIdToReply = null;
                    document.getElementById('replyPreview').style.display = 'none';
                }

                // Handle optimistic replacement if still in pending
                const pIdx = pendingTextMessages.findIndex(m => m.tempId === tempId);
                if (pIdx !== -1) {
                    pendingTextMessages.splice(pIdx, 1);
                    const tempEl = document.getElementById(tempId);
                    if (tempEl && json.id) {
                        tempEl.id = `msg-${json.id}`;
                        const newEl = createMessageElement(json);
                        tempEl.innerHTML = newEl.innerHTML;
                        tempEl.classList.remove('failed');
                    } else if (json.id) {
                        appendMessageToUI(json);
                    }
                } else if (json.id) {
                    appendMessageToUI(json);
                }
                
                showToast('File sent!', 'success');
                fetchChatList();
                scrollToBottom();
            } else {
                showToast(json.detail || 'Upload failed', 'error');
            }
        } catch (e) {
            console.error('sendMedia:', e);
            showToast('Upload error', 'error');
        }
    }

    // ====================================================
    // 9. READ RECEIPTS
    // ====================================================
    async function markAsRead() {
        if (!currentChatMobile && !currentChatId) return;
        try {
            let body;
            if (currentChatUserId) {
                // If it's a P2P chat
                body = currentChatId ? { chatId: currentChatId } : { chat_mobile: currentChatMobile };
            } else {
                // If it's a group chat
                body = { groupId: currentChatId };
            }
            const res = await fetch(`${API}/markAllAsRead`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify(body)
            });
            if (res.ok) {
                fetchChatList();
            }
        } catch (e) { console.error('Error marking as read:', e); }
    }

    function sendReadReceipt(ids, receiverId) {
        if (ws?.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'read_receipt', message_ids: ids, receiver_id: receiverId }));
            // Trigger a sidebar refresh to clear badge if all read
            setTimeout(fetchChatList, 500);
        }
    }

    function onReadReceipt(data) {
        (data.message_ids || []).forEach(id => {
            const el = document.getElementById(`tick-${id}`);
            if (el) { el.className = 'tick read'; el.textContent = '✓✓'; }
        });
    }

    // ====================================================
    // 10. TYPING
    // ====================================================
    function sendTyping() {
        if (!currentChatUserId || ws?.readyState !== WebSocket.OPEN) return;
        ws.send(JSON.stringify({ type: 'typing', receiver_id: currentChatUserId }));
    }

    function onTyping(data) {
        if (data.sender_id != currentChatUserId) return;
        typingIndicator.style.display = 'flex';
        document.getElementById('activeChatStatus').textContent = 'typing…';
        clearTimeout(typingTimeout);
        typingTimeout = setTimeout(() => {
            typingIndicator.style.display = 'none';
            document.getElementById('activeChatStatus').textContent = 'tap for info';
        }, 3000);
    }

    // ====================================================
    // 11. CONTACTS
    // ====================================================
    async function fetchContacts() {
        contactList.innerHTML = `<div class="loading-chats"><div class="list-loader"></div><p>Loading…</p></div>`;
        try {
            const res  = await fetch(`${API}/contacts`, { headers: authHeaders() });
            const json = await res.json();
            // /contacts returns a plain array (not { data: [...] })
            const list = Array.isArray(json) ? json : (json.data || []);
            // Map id to user_id for consistency across the app
            contacts = list.map(c => ({...c, user_id: c.user_id || c.id}));
            renderContactList();
        } catch (e) {
            contactList.innerHTML = `<div class="list-empty">Could not load contacts.</div>`;
        }
    }

    function renderContactList(filteredOverride = null) {
        contactList.innerHTML = '';
        const listToRender = filteredOverride !== null ? filteredOverride : contacts;

        if (!listToRender.length) {
            const query = searchInput.value.trim();
            if (!query) {
                contactList.innerHTML = `<div class="list-empty">Type phone number to search</div>`;
            } else {
                contactList.innerHTML = `<div class="list-empty">No user found on ChatApp with this number</div>`;
            }
            return;
        }

        // Only show contacts available on ChatApp
        const availableContacts = listToRender.filter(ct => ct.available);
        if (!availableContacts.length) {
            contactList.innerHTML = `<div class="list-empty">No user found on ChatApp with this number</div>`;
            return;
        }

        availableContacts.forEach(ct => {
            const div  = document.createElement('div');
            div.className = 'chat-item';
            const name = ct.name || `+91 ${ct.mobile}`;
            div.appendChild(makeAvatarEl(name, ct.profile_picture || ct.profile_pic));
            const info = document.createElement('div');
            info.className = 'chat-info';
            info.innerHTML = `
                <div class="chat-row-1"><span class="chat-name">${escapeHtml(name)}</span></div>
                <div class="chat-row-2"><span class="chat-preview" style="color:var(--color-primary)">On ChatApp ✓</span></div>
            `;
            div.appendChild(info);
            div.addEventListener('click', () => {
                switchTab('chats');
                const existing = chats.find(c => c.mobile == ct.mobile || c.user_id == ct.user_id);
                if (existing) openChat(existing);
                else openChat({ user_id: ct.user_id, mobile: ct.mobile, name: ct.name, profile_pic: ct.profile_picture || ct.profile_pic });
            });
            contactList.appendChild(div);
        });
    }

    // ====================================================
    // 12. CALL LIST
    // ====================================================
    async function fetchCallList() {
        callListEl.innerHTML = `<div class="loading-chats"><div class="list-loader"></div><p>Loading…</p></div>`;
        try {
            const res  = await fetch(`${API}/callList`, { headers: authHeaders() });
            const json = await res.json();
            const calls = Array.isArray(json) ? json : (json.data || []);
            callListEl.innerHTML = '';
            
            if (!calls.length) { 
                callListEl.innerHTML = `<div class="list-empty">No recent calls.</div>`; 
                return; 
            }
            
            calls.forEach(call => {
                const isMissed   = call.status === 'missed' || call.status === 'rejected';
                const isOutgoing = call.caller_id == myUserId;
                const peerId     = isOutgoing ? call.receiver_id : call.caller_id;

                // Resolve Peer Name and Mobile
                let peerName = "Unknown";
                let peerPic  = null;
                let peerMobile = null;

                const existingChat = chats.find(c => !c.isGroup && c.user_id == peerId);
                if (existingChat) {
                    peerName = existingChat.name || `+91 ${existingChat.mobile}`;
                    peerPic  = existingChat.profile_picture || existingChat.profile_pic;
                    peerMobile = existingChat.mobile;
                } else {
                    const contact = contacts.find(c => c.user_id == peerId || c.id == peerId);
                    if (contact) {
                         peerName = contact.name || `+91 ${contact.mobile}`;
                         peerPic  = contact.profile_picture || contact.profile_pic;
                         peerMobile = contact.mobile;
                    } else {
                         peerName = "User " + peerId; 
                    }
                }

                // Call Meta Info
                const callDirText  = isOutgoing ? 'Outgoing' : 'Incoming';
                const callIconSvg  = call.call_type === 'video' 
                    ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:14px;height:14px;vertical-align:middle;margin-right:2px;"><path d="M23 7l-7 5 7 5V7z"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>` 
                    : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:14px;height:14px;vertical-align:middle;margin-right:2px;"><path d="M22 16.92v3a2 2 0 01-2.18 2 19.79 19.79 0 01-8.63-3.07 19.5 19.5 0 01-6-6 19.79 19.79 0 01-3.07-8.67A2 2 0 014.11 2h3a2 2 0 012 1.72 12.84 12.84 0 00.7 2.81 2 2 0 01-.45 2.11L8.09 9.91a16 16 0 006 6l1.27-1.27a2 2 0 012.11-.45 12.84 12.84 0 002.81.7A2 2 0 0122 16.92z"/></svg>`;
                const arrowSvg = isOutgoing 
                    ? `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:14px;height:14px;vertical-align:middle;margin-right:4px;"><path d="M7 17l9.2-9.2M17 17V7H7"/></svg>`
                    : `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:14px;height:14px;vertical-align:middle;margin-right:4px;"><path d="M17 7L7.8 16.2M7 7v10h10"/></svg>`;
                
                const timeStr = formatTime(call.created_at || call.started_at);

                const div = document.createElement('div');
                div.className = 'call-log-item';
                
                div.appendChild(makeAvatarEl(peerName, peerPic));
                
                const info = document.createElement('div');
                info.className = 'chat-info';
                
                let badgeClass = 'ended';
                if (call.status === 'missed' || call.status === 'rejected') badgeClass = 'missed';
                if (call.status === 'rejected') badgeClass = 'rejected';
                
                info.innerHTML = `
                    <div class="chat-row-1">
                        <span class="chat-name">${escapeHtml(peerName)}</span>
                        <span class="chat-time">${timeStr}</span>
                    </div>
                    <div class="chat-row-2">
                        <div class="call-status-badge ${badgeClass}">
                            ${arrowSvg} ${callIconSvg} <span style="text-transform: capitalize;">${callDirText} <span style="opacity:0.7">&bull;</span> ${call.status}</span>
                        </div>
                    </div>
                `;
                div.appendChild(info);

                // Call Action Buttons Box
                const actionBox = document.createElement('div');
                actionBox.className = "call-action-btns";

                // Audio Call Button
                const btnAudio = document.createElement('button');
                btnAudio.className = "call-btn-premium";
                btnAudio.title = "Audio Call";
                btnAudio.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 16.92v3a2 2 0 01-2.18 2 19.79 19.79 0 01-8.63-3.07 19.5 19.5 0 01-6-6 19.79 19.79 0 01-3.07-8.67A2 2 0 014.11 2h3a2 2 0 012 1.72 12.84 12.84 0 00.7 2.81 2 2 0 01-.45 2.11L8.09 9.91a16 16 0 006 6l1.27-1.27a2 2 0 012.11-.45 12.84 12.84 0 002.81.7A2 2 0 0122 16.92z"/></svg>`;
                btnAudio.onclick = (e) => {
                    e.stopPropagation();
                    startWebRTCCall(peerId, peerName, peerMobile, 'audio');
                };

                // Video Call Button
                const btnVideo = document.createElement('button');
                btnVideo.className = "call-btn-premium";
                btnVideo.title = "Video Call";
                btnVideo.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M23 7l-7 5 7 5V7z"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>`;
                btnVideo.onclick = (e) => {
                    e.stopPropagation();
                    startWebRTCCall(peerId, peerName, peerMobile, 'video');
                };

                actionBox.appendChild(btnAudio);
                actionBox.appendChild(btnVideo);
                div.appendChild(actionBox);

                callListEl.appendChild(div);
            });
        } catch (e) {
            console.error('CallList Error:', e);
            callListEl.innerHTML = `<div class="list-empty">Could not load calls.</div>`;
        }
    }

    // ====================================================
    // 13. CALL SIGNALING (WebRTC)
    // ====================================================
    function getSignalPeer(data) {
        return data.sender_id || data.caller_id || data.receiver_id || data.peer_id || activeCallPeerId;
    }

    function setCallingStatus(text, statusClass = 'negotiating') {
        if (callTimerEl) {
            callTimerEl.textContent = text;
            callTimerEl.className = `status-badge ${statusClass}`;
        }
        if (audioCallTimerEl && currentCallType === 'audio') {
            audioCallTimerEl.textContent = text;
        }
    }

    function sendSignal(payload) {
        if (!ws || ws.readyState !== WebSocket.OPEN) return;
        
        const enriched = {
            ...payload,
            call_id: activeCallId || payload.call_id,
            // Correct Identification for Backend: Source vs Target
            sender_id: myUserId,
            receiver_id: activeCallPeerId,
            peer_id: activeCallPeerId, // Redundant for different backend schemas
            caller_id: myUserId, // The originator of this specific packet
            target_id: activeCallPeerId
        };
        
        ws.send(JSON.stringify(enriched));
    }

    async function initiateCall(callType) {
        if (isCallActiveInThisTab) {
            console.warn('Call already active in this tab');
            return;
        }
        isCallActiveInThisTab = true;

        if (!currentChatUserId) return;
        currentCallType = callType;
        activeCallId    = null;
        activeCallPeerId = currentChatUserId;

        // Show active call screen (outgoing) early with preview
        document.getElementById('activeCallName').textContent = currentChatName;
        document.getElementById('audioCallName').textContent = currentChatName;
        
        const mainAv = chats.find(c => c.user_id == currentChatUserId)?.profile_picture;
        
        // Mini Avatar
        activeCallAvatarMini.innerHTML = '';
        activeCallAvatarMini.appendChild(makeAvatarEl(currentChatName, mainAv));
        
        const fullAvUrl = mainAv ? (mainAv.startsWith('http') ? mainAv : `${API}/${mainAv}`) : null;
        
        // Audio Main Avatar
        audioCallAvatarMain.innerHTML = '';
        audioCallAvatarMain.style.backgroundImage = fullAvUrl ? `url("${fullAvUrl}")` : 'none';
        if (!mainAv) {
            audioCallAvatarMain.appendChild(makeAvatarEl(currentChatName, null));
        }
        
        // Dynamic Background (For both Audio and Video)
        if (audioCallBg) {
            audioCallBg.style.backgroundImage = fullAvUrl ? `url("${fullAvUrl}")` : 'none';
            audioCallBg.style.display = 'block';
        }

        callTimerEl.textContent = 'Calling…';
        if (audioCallTimerEl) audioCallTimerEl.textContent = 'Calling…';
        activeCallScreen.style.display = 'flex';
        
        if (callType === 'video') {
            audioCallUI.style.display = 'none';
            document.getElementById('muteVideoBtn').style.display = 'flex';
            document.getElementById('switchCameraBtn').style.display = 'flex';
            activeCallScreen.classList.add('video-active-ui');
            document.getElementById('videoContainer').style.display = 'block';
        } else {
            audioCallUI.style.display = 'flex';
            activeCallScreen.classList.remove('video-active-ui');
            document.getElementById('videoContainer').style.display = 'none';
        }

        // Request permissions immediately (WhatsApp style)
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            showToast('Calls are not supported on this browser (or use HTTPS).', 'error');
            endCallUI(false);
            return;
        }

        try {
            localStream = await navigator.mediaDevices.getUserMedia(
                callType === 'video' ? { audio: true, video: true } : { audio: true, video: false }
            );
            if (callType === 'video') {
                const localVideo = document.getElementById('localVideo');
                localVideo.srcObject = localStream;
                localVideo.muted = true;
                localVideo.play().catch(() => {});
            }
        } catch (e) {
            console.error('Media access error:', e);
            showToast(`${e.name === 'NotAllowedError' ? 'Permission denied.' : 'Camera/Mic error: ' + e.message}`, 'error');
            endCallUI(false);
            return;
        }

        // Setup peer connection (tracks added inside setupWebRTC)
        await setupWebRTC();
        setCallingStatus('Calling…', 'ringing');

        // Notify server to ring the other person
        sendSignal({
            type: 'call_initiate',
            call_type: callType,
            caller_id: myUserId,
            receiver_id: currentChatUserId
        });

        showToast(`${callType === 'video' ? 'Video' : 'Voice'} call to ${currentChatName}…`, 'info');
    }

    function onIncomingCall(data) {
        activeCallId  = data.call_id;
        activeCallPeerId = data.caller_id;
        currentCallType = data.call_type || 'audio';

        document.getElementById('incomingCallName').textContent = data.caller_name || data.caller_mobile || 'Unknown';
        document.getElementById('incomingCallType').textContent = `${currentCallType === 'video' ? 'Video' : 'Voice'} Call`;
        
        // WhatsApp style avatar in incoming call
        const incAvatar = document.getElementById('incomingCallAvatar');
        incAvatar.innerHTML = '';
        incAvatar.appendChild(makeAvatarEl(data.caller_name || data.caller_mobile, data.caller_pic));
        
        incomingCallOverlay.style.display = 'flex';
        ringAudio.play().catch(() => {});

        // Tell caller we're ringing
        if (ws?.readyState === WebSocket.OPEN) {
            sendSignal({ type: 'call_ringing', call_id: data.call_id });
        }
    }

    document.getElementById('answerCallBtn').addEventListener('click', async () => {
        if (isCallActiveInThisTab) return;
        isCallActiveInThisTab = true;

        // CRITICAL: Unlock audio/video elements inside user gesture for Safari autoplay policy
        const rAudio = document.getElementById('remoteAudio');
        const rVideo = document.getElementById('remoteVideo');
        if (rAudio) { rAudio.muted = false; rAudio.play().catch(()=>{}); }
        if (rVideo) { rVideo.muted = false; rVideo.play().catch(()=>{}); }

        ringAudio.pause();
        incomingCallOverlay.style.display = 'none';
        
        const callerName = document.getElementById('incomingCallName').textContent;
        const callerPic = document.getElementById('incomingCallAvatar').querySelector('img')?.src;
        
        document.getElementById('activeCallName').textContent = callerName;
        document.getElementById('audioCallName').textContent = callerName;
        activeCallAvatarMini.innerHTML = '';
        activeCallAvatarMini.appendChild(makeAvatarEl(callerName, callerPic));
        
        const fullAvUrl = callerPic ? (callerPic.startsWith('http') ? callerPic : `${API}/${callerPic}`) : null;
        audioCallAvatarMain.innerHTML = '';
        audioCallAvatarMain.style.backgroundImage = fullAvUrl ? `url("${fullAvUrl}")` : 'none';
        if (!callerPic) audioCallAvatarMain.appendChild(makeAvatarEl(callerName, null));
        if (audioCallBg) {
            audioCallBg.style.backgroundImage = fullAvUrl ? `url("${fullAvUrl}")` : 'none';
            audioCallBg.style.display = 'block';
        }
        
        activeCallScreen.style.display = 'flex';
        if (currentCallType === 'video') {
            audioCallUI.style.display = 'none';
            document.getElementById('muteVideoBtn').style.display = 'flex';
            document.getElementById('switchCameraBtn').style.display = 'flex';
            activeCallScreen.classList.add('video-active-ui');
            document.getElementById('videoContainer').style.display = 'block';
        } else {
            audioCallUI.style.display = 'flex';
            activeCallScreen.classList.remove('video-active-ui');
            document.getElementById('videoContainer').style.display = 'none';
        }

        // Get local media
        try {
            localStream = await navigator.mediaDevices.getUserMedia(
                currentCallType === 'video' ? { audio: true, video: true } : { audio: true, video: false }
            );
            if (currentCallType === 'video') {
                const localVideo = document.getElementById('localVideo');
                localVideo.srcObject = localStream;
                localVideo.muted = true;
                localVideo.play().catch(() => {});
            }
        } catch (e) {
            showToast('Camera/Mic error: ' + e.message, 'error');
            endCallUI(false);
            return;
        }

        // Setup peer connection
        await setupWebRTC();
        setCallingStatus('Connecting…', 'negotiating');

        // Notify caller that we answered — caller will then send the SDP offer
        sendSignal({ type: 'call_answer', call_id: activeCallId });
    });

    document.getElementById('rejectCallBtn').addEventListener('click', () => {
        ringAudio.pause();
        incomingCallOverlay.style.display = 'none';
        if (ws?.readyState === WebSocket.OPEN && activeCallId) {
            console.log('Rejecting call from:', activeCallPeerId);
            sendSignal({ 
                type: 'call_reject', 
                call_id: activeCallId, 
                reason: 'rejected' 
            });
        }
        activeCallId = null;
    });

    document.getElementById('endCallBtn').addEventListener('click', () => endCallUI(false));
    
    // MINIMIZE CALL LOGIC
    const minimizeCallBtn = document.getElementById('minimizeCallBtn');
    if (minimizeCallBtn) {
        minimizeCallBtn.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            activeCallScreen.classList.add('minimized');
            showToast('Call minimized', 'info');
        });
    }

    // MAXIMIZE ON CLICK
    activeCallScreen.addEventListener('click', (e) => {
        if (e.target.closest('.dock-btn') || e.target.closest('.call-controls-hub')) {
            return;
        }
        if (activeCallScreen.classList.contains('minimized')) {
            activeCallScreen.classList.remove('minimized');
        }
    });

    function setSdpBitrate(sdp, videoBitrate = 800) {
        // SDp modification often corrupts on iOS Safari. Leaving it to browser defaults.
        return sdp;
    }

    async function onCallAnswered(data) {
        if (!isCallActiveInThisTab) return;
        if (data.call_id) activeCallId = data.call_id;
        activeCallPeerId = getSignalPeer(data);
        
        // Check if this message carries an SDP answer (step 5)
        const sdpVal = data.sdp || data.description || (data.data && (data.data.sdp || data.data.description));
        let sdpType = data.sdp_type || (data.data && data.data.type) || 'answer';

        if (sdpVal && typeof sdpVal === 'string') {
            // STEP 5: Caller receives SDP answer → set remote description, we are connected!
            console.log('[CALLER] Received SDP answer, setting remote description...');
            try {
                await peerConnection.setRemoteDescription(new RTCSessionDescription({
                    type: sdpType === 'call_answer' ? 'answer' : sdpType,
                    sdp: sdpVal
                }));
                // Flush any stashed ICE candidates
                for (const cand of remoteIceCandidatesQueue) {
                    await peerConnection.addIceCandidate(new RTCIceCandidate(cand)).catch(e => console.warn('ICE flush error:', e));
                }
                remoteIceCandidatesQueue = [];
            } catch (e) {
                console.error('[CALLER] setRemoteDescription error:', e);
            }
            return;
        }

        // STEP 3: Receiver accepted (no SDP) → Caller now creates and sends the SDP offer
        console.log('[CALLER] Receiver accepted. Creating SDP offer...');
        setCallingStatus('Connecting…', 'negotiating');
        if (currentCallType === 'video') {
            document.getElementById('muteVideoBtn').style.display = 'flex';
            document.getElementById('switchCameraBtn').style.display = 'flex';
            activeCallScreen.classList.add('video-active-ui');
        }

        try {
            const offer = await peerConnection.createOffer({
                offerToReceiveAudio: true,
                offerToReceiveVideo: currentCallType === 'video'
            });
            await peerConnection.setLocalDescription(offer);
            console.log('[CALLER] Sending SDP offer to receiver');
            sendSignal({
                type: 'call_offer',
                sdp: offer.sdp,
                description: offer.sdp,
                sdp_type: 'offer'
            });
        } catch(e) {
            console.error('[CALLER] createOffer error:', e);
        }
    }

    async function onCallOffer(data) {
        if (!isCallActiveInThisTab) return;
        if (data.call_id) activeCallId = data.call_id;
        activeCallPeerId = getSignalPeer(data);
        
        // STEP 4: Receiver gets SDP offer → set remote description → create answer → send back
        const sdpVal = data.sdp || data.description || (data.data && (data.data.sdp || data.data.description));
        const sdpType = data.sdp_type || data.type || (data.data && data.data.type) || 'offer';

        if (!sdpVal) {
            console.error('[RECEIVER] call_offer has no SDP! data:', JSON.stringify(data));
            return;
        }

        try {
            console.log('[RECEIVER] Setting remote description (offer)...');
            await peerConnection.setRemoteDescription(new RTCSessionDescription({
                type: sdpType === 'call_offer' ? 'offer' : sdpType,
                sdp: sdpVal
            }));

            // Flush stashed ICE candidates
            for (const cand of remoteIceCandidatesQueue) {
                await peerConnection.addIceCandidate(new RTCIceCandidate(cand)).catch(e => console.warn('ICE flush error:', e));
            }
            remoteIceCandidatesQueue = [];

            const answer = await peerConnection.createAnswer();
            await peerConnection.setLocalDescription(answer);
            setCallingStatus('Connecting…', 'stabilizing');
            console.log('[RECEIVER] Sending SDP answer to caller');
            sendSignal({
                type: 'call_answer',
                sdp: answer.sdp,
                description: answer.sdp,
                sdp_type: 'answer'
            });
        } catch(e) {
            console.error('[RECEIVER] onCallOffer error:', e);
        }
    }

    async function onIceCandidate(data) {
        if (!isCallActiveInThisTab) return;

        let candInfo = data.candidate;
        if (!candInfo) return;
        
        let normalizedCand;
        // Handle string candidate (common from web/sendSignal)
        if (typeof candInfo === 'string') {
            normalizedCand = { 
                candidate: candInfo, 
                sdpMid: data.sdpMid || data.sdp_mid || '0', 
                sdpMLineIndex: data.sdpMLineIndex !== undefined ? data.sdpMLineIndex : (data.sdp_mline_index || 0)
            };
        } 
        // Handle object candidate (common from mobile or flushed stashed)
        else if (typeof candInfo === 'object') {
            normalizedCand = {
                candidate: candInfo.candidate || candInfo.sdpCandidate || '',
                sdpMid: candInfo.sdpMid || candInfo.sdp_mid || data.sdpMid || '0',
                sdpMLineIndex: candInfo.sdpMLineIndex ?? candInfo.sdp_mline_index ?? data.sdpMLineIndex ?? 0
            };
        }

        if (!normalizedCand) return;

        if (peerConnection && peerConnection.remoteDescription && peerConnection.remoteDescription.type) {
            try { 
                await peerConnection.addIceCandidate(new RTCIceCandidate(normalizedCand)); 
            } catch (e) { 
                console.warn('ICE add error:', e); 
            }
        } else {
            console.log('Stashing remote ICE candidate');
            remoteIceCandidatesQueue.push(normalizedCand);
        }
    }

    async function setupWebRTC() {
        const iceConfig = { 
            iceServers: [
                { urls: 'stun:stun.l.google.com:19302' },
                { urls: 'stun:stun1.l.google.com:19302' },
                { urls: 'stun:stun2.l.google.com:19302' },
                { urls: 'stun:stun3.l.google.com:19302' },
                { urls: 'stun:stun4.l.google.com:19302' },
                { urls: 'stun:stun.services.mozilla.com' },
                { urls: 'stun:stun.stunprotocol.org:3478' },
                // Free public TURN servers (Metered.ca) - critical for mobile data / symmetric NAT
                {
                    urls: 'turn:openrelay.metered.ca:80',
                    username: 'openrelayproject',
                    credential: 'openrelayproject'
                },
                {
                    urls: 'turn:openrelay.metered.ca:443',
                    username: 'openrelayproject',
                    credential: 'openrelayproject'
                },
                {
                    urls: 'turns:openrelay.metered.ca:443',
                    username: 'openrelayproject',
                    credential: 'openrelayproject'
                }
            ],
            iceTransportPolicy: 'all',
            bundlePolicy: 'max-bundle',
            rtcpMuxPolicy: 'require',
            iceCandidatePoolSize: 8
        };
        
        // Always close old connection before creating new one to prevent stale state
        if (peerConnection) {
            console.log('Closing previous WebRTC connection...');
            peerConnection.close();
            peerConnection = null;
        }
        
        peerConnection = new RTCPeerConnection(iceConfig);

        // IMMEDIATE Event Listeners (Prevents missing early candidates while waiting for Camera)
        peerConnection.onicecandidate = (event) => {
            if (event.candidate && ws?.readyState === WebSocket.OPEN) {
                if (!activeCallId) {
                    console.log('[WebRTC] Stashing local candidate (no call_id yet)');
                    pendingIceCandidatesQueue.push(event.candidate);
                    return;
                }
                const cand = event.candidate;
                sendSignal({
                    type: 'ice_candidate',
                    call_id: activeCallId,
                    candidate: cand.candidate, 
                    sdpMid: cand.sdpMid,
                    sdpMLineIndex: cand.sdpMLineIndex
                });
            }
        };

        peerConnection.ontrack = (event) => {
            console.log('[WebRTC] Remote track received, kind:', event.track.kind, 'callType:', currentCallType);
            
            const mediaEl = currentCallType === 'audio' 
                ? document.getElementById('remoteAudio') 
                : document.getElementById('remoteVideo');
                
            if (!mediaEl) return;

            // Use the native event.streams if available (Standard Chrome/Safari)
            if (event.streams && event.streams[0]) {
                if (mediaEl.srcObject !== event.streams[0]) {
                    mediaEl.srcObject = event.streams[0];
                }
            } else {
                // Fallback for primitive/mobile webviews sending isolated tracks
                if (!mediaEl.srcObject) {
                    mediaEl.srcObject = new MediaStream();
                }
                const stream = mediaEl.srcObject;
                if (!stream.getTracks().find(t => t.id === event.track.id)) {
                    stream.addTrack(event.track);
                    // Force DOM re-paint for attached media stream
                    mediaEl.srcObject = null;
                    mediaEl.srcObject = stream;
                }
            }

            mediaEl.play().catch(e => console.warn(`[WebRTC] Remote ${currentCallType} play error:`, e));
            console.log(`[WebRTC] Remote ${currentCallType} track applied and playing`);

            if (currentCallType === 'audio') {
                document.getElementById('videoContainer').style.display = 'none';
            }
        };
        
        peerConnection.onconnectionstatechange = () => {
            const state = peerConnection.connectionState;
            console.log(`[WebRTC] Connection state: ${state}`);
            if (activeCallScreen.style.display === 'flex' && state === 'connected') {
                const timerEl = document.getElementById('callTimer');
                timerEl.className = 'status-badge connected';
                if (!callTimerInterval) {
                    timerEl.textContent = '00:00';
                    if (audioCallTimerEl && currentCallType === 'audio') {
                        audioCallTimerEl.textContent = '00:00';
                    }
                    startCallTimer();
                }
            }
        };

        peerConnection.oniceconnectionstatechange = () => {
            const state = peerConnection.iceConnectionState;
            console.log(`[WebRTC] ICE Connection State: ${state}`);
            
            if (activeCallScreen.style.display === 'flex') {
                const timerEl = document.getElementById('callTimer');
                if (state === 'checking') {
                    timerEl.textContent = 'Connecting…';
                    timerEl.className = 'status-badge stabilizing';
                    if (audioCallTimerEl && currentCallType === 'audio') {
                        audioCallTimerEl.textContent = 'Connecting…';
                    }
                } else if (state === 'connected' || state === 'completed') {
                    console.log('[WebRTC] Handshake Success! Audio/Video should flow.');
                    timerEl.className = 'status-badge connected';
                    if (!callTimerInterval) {
                        timerEl.textContent = '00:00';
                        if (audioCallTimerEl && currentCallType === 'audio') {
                            audioCallTimerEl.textContent = '00:00';
                        }
                        startCallTimer();
                    }
                } else if (state === 'failed' || state === 'closed') {
                    console.error('[WebRTC] Connection Failed. Likely NAT/Firewall blocking.');
                    timerEl.textContent = 'Failed';
                    timerEl.className = 'status-badge error';
                    if (audioCallTimerEl && currentCallType === 'audio') {
                        audioCallTimerEl.textContent = 'Failed';
                    }
                    showToast('Connection failed. Network too restrictive?', 'error');
                    setTimeout(() => {
                        if (peerConnection && (peerConnection.iceConnectionState === 'failed' || peerConnection.iceConnectionState === 'closed')) {
                            endCallUI(false);
                        }
                    }, 3000);
                } else if (state === 'disconnected') {
                    timerEl.textContent = 'Reconnecting…';
                    timerEl.className = 'status-badge reconnecting';
                    if (audioCallTimerEl && currentCallType === 'audio') {
                        audioCallTimerEl.textContent = 'Reconnecting…';
                    }
                }
            }
        };

        peerConnection.onicegatheringstatechange = () => {
            console.log(`[WebRTC] ICE Gathering: ${peerConnection.iceGatheringState}`);
        };

        try {
            if (!localStream) {
                const constraints = currentCallType === 'video'
                    ? { audio: true, video: true }
                    : { audio: true, video: false };
                    
                localStream = await navigator.mediaDevices.getUserMedia(constraints);
            }
            
            peerConnection.getSenders().forEach(sender => peerConnection.removeTrack(sender));
            
            localStream.getTracks().forEach(track => {
                if (track.kind === 'video') track.contentHint = 'motion';
                if (track.kind === 'audio') track.contentHint = 'speech';
                peerConnection.addTrack(track, localStream);
            });

            if (currentCallType === 'video') {
                document.getElementById('videoContainer').style.display = 'block';
                const localVideo = document.getElementById('localVideo');
                localVideo.srcObject = localStream;
                localVideo.muted = true;
                localVideo.play().catch(() => {});
            }
        } catch (e) {
            console.error('WebRTC Media setup error:', e);
            showToast('Camera/Mic access is required for calling.', 'error');
            endCallUI(false);
            return;
        }

        peerConnection.onsignalingstatechange = () => {
            console.log(`[WebRTC] Signaling state: ${peerConnection.signalingState}`);
        };
    }

    function startCallTimer() {
        callSeconds = 0;
        clearInterval(callTimerInterval);
        callTimerInterval = setInterval(() => {
            callSeconds++;
            const duration = formatCallDuration(callSeconds);
            callTimerEl.textContent = duration;
            if (audioCallTimerEl && currentCallType === 'audio') {
                audioCallTimerEl.textContent = duration;
            }
        }, 1000);
    }

    function endCallUI(fromRemote = false) {
        console.log(`Ending call. From remote: ${fromRemote}`);
        ringAudio.pause();
        incomingCallOverlay.style.display = 'none';
        activeCallScreen.style.display    = 'none';
        activeCallScreen.classList.remove('minimized');
        audioCallUI.style.display         = 'none';
        if (audioCallBg) audioCallBg.style.display = 'none';
        
        activeCallScreen.classList.remove('ongoing-call');
        activeCallScreen.classList.remove('video-active-ui');
        document.getElementById('videoContainer').style.display = 'none';
        pendingIceCandidatesQueue = [];
        remoteIceCandidatesQueue = [];
        document.getElementById('muteVideoBtn').style.display   = 'none';
        document.getElementById('switchCameraBtn').style.display = 'none';
        clearInterval(callTimerInterval);
        callTimerEl.textContent  = '00:00';
        if (audioCallTimerEl) audioCallTimerEl.textContent = '00:00';

        // Stop media tracks immediately
        if (localStream) { 
            console.log('Stopping all local tracks');
            localStream.getTracks().forEach(t => {
                t.stop();
                console.log(`Track ${t.kind} stopped.`);
            }); 
            localStream = null; 
        }
        
        // Clear video & audio elements
        const lv = document.getElementById('localVideo');
        const rv = document.getElementById('remoteVideo');
        const ra = document.getElementById('remoteAudio');
        if (lv) lv.srcObject = null;
        if (rv) rv.srcObject = null;
        if (ra) { ra.pause(); ra.srcObject = null; }

        if (peerConnection) { 
            peerConnection.close(); 
            peerConnection = null; 
        }

        if (!fromRemote && ws?.readyState === WebSocket.OPEN && activeCallId) {
            console.log('Sending call_end signal to peer:', activeCallPeerId);
            sendSignal({ 
                type: 'call_end', 
                call_id: activeCallId,
                peer_id: activeCallPeerId
            });
        }
        
        activeCallId = null;
        isAudioMuted = false;
        isVideoMuted = false;
        callTimerInterval = null;
        callSeconds = 0;
        isCallActiveInThisTab = false; // CRITICAL: allow next call to be accepted
    }

    document.getElementById('muteAudioBtn').addEventListener('click', () => {
        if (!localStream) return;
        isAudioMuted = !isAudioMuted;
        localStream.getAudioTracks().forEach(t => t.enabled = !isAudioMuted);
        const btn = document.getElementById('muteAudioBtn');
        btn.classList.toggle('muted', isAudioMuted);
        btn.title = isAudioMuted ? 'Unmute' : 'Mute';
        if (ws?.readyState === WebSocket.OPEN && activeCallId) {
            sendSignal({ type: 'call_mute', audio: isAudioMuted, video: isVideoMuted });
        }
    });

    document.getElementById('muteVideoBtn').addEventListener('click', () => {
        if (!localStream) return;
        isVideoMuted = !isVideoMuted;
        localStream.getVideoTracks().forEach(t => t.enabled = !isVideoMuted);
        const btn = document.getElementById('muteVideoBtn');
        btn.classList.toggle('muted', isVideoMuted);
        btn.innerHTML = isVideoMuted 
            ? '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" class="feather"><path d="M16 16v1a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2m5.66 0H14a2 2 0 0 1 2 2v3.34"/><polyline points="23 7 16 12 23 17 23 7"/><line x1="1" y1="1" x2="23" y2="23"/></svg>'
            : '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" class="feather"><polygon points="23 7 16 12 23 17 23 7"/><rect x="1" y="5" width="15" height="14" rx="2" ry="2"/></svg>';
    });

    document.getElementById('switchCameraBtn').addEventListener('click', async () => {
        if (!localStream || currentCallType !== 'video') return;
        
        const videoTrack = localStream.getVideoTracks()[0];
        if (!videoTrack) return;
        
        try {
            // Simple flip for front/back on mobile
            const mode = videoTrack.getSettings().facingMode === 'user' ? 'environment' : 'user';
            const newStream = await navigator.mediaDevices.getUserMedia({
                video: { facingMode: mode }
            });
            
            const newTrack = newStream.getVideoTracks()[0];
            const sender = peerConnection.getSenders().find(s => s.track && s.track.kind === 'video');
            if (sender) {
                await sender.replaceTrack(newTrack);
                videoTrack.stop();
                localStream.removeTrack(videoTrack);
                localStream.addTrack(newTrack);
                document.getElementById('localVideo').srcObject = localStream;
            }
        } catch (e) {
            console.error('Switch camera failed:', e);
        }
    });

    function onPeerMute(data) {
        // Visual feedback could be shown here (e.g., show muted icon on peer avatar)
        console.log('Peer mute state:', data);
    }

    // ====================================================
    // 14. PROFILE DRAWER
    // ====================================================

    // Helper: set picture directly into the .profile-pic container (90px circle)
    // .profile-pic expects direct <img> or text, NOT a nested .avatar div
    function setDrawerProfilePic(picEl, name, picUrl) {
        picEl.innerHTML = '';
        picEl.style.background = '';

        if (picUrl) {
            const src = picUrl.startsWith('http') ? picUrl : `${API}/${picUrl}`;
            const img = document.createElement('img');
            img.src = src;
            img.alt = name || '';
            img.style.cssText = 'width:100%;height:100%;object-fit:cover;border-radius:50%;';
            img.addEventListener('error', () => {
                // On error fall back to initials
                picEl.innerHTML = '';
                picEl.style.background = 'rgba(255,255,255,0.25)';
                picEl.style.color = 'white';
                picEl.style.fontSize = '32px';
                picEl.style.fontWeight = '700';
                picEl.style.display = 'flex';
                picEl.style.alignItems = 'center';
                picEl.style.justifyContent = 'center';
                picEl.textContent = avatarInitials(name) || '?';
            });
            picEl.appendChild(img);
        } else if (name) {
            picEl.style.display = 'flex';
            picEl.style.alignItems = 'center';
            picEl.style.justifyContent = 'center';
            picEl.style.color = 'white';
            picEl.style.fontSize = '32px';
            picEl.style.fontWeight = '700';
            picEl.textContent = avatarInitials(name) || '?';
        } else {
            picEl.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>`;
        }
    }

    async function openProfileDrawer(id, mobile, name, profilePic, isOwnProfile = false, isGroup = false) {
        drawerIsOwnProfile = isOwnProfile;
        profileDrawer.style.display = 'flex';
        document.getElementById('drawerProfileName').textContent   = name || 'Unknown';
        document.getElementById('drawerProfileMobile').textContent = mobile ? `+91 ${mobile}` : '';
        document.getElementById('drawerProfileAbout').textContent  = 'Loading…';

        const picEl = document.getElementById('drawerProfilePic');
        setDrawerProfilePic(picEl, name, profilePic);

        // Show/hide block button (hide for groups too)
        document.getElementById('drawerActions').style.display = (isOwnProfile || isGroup) ? 'none' : 'block';
        
        // Update disappearing messages label
        updateDisappearingLabel(currentChatDisappearingDuration);
        document.getElementById('disappearingMessagesBtn').style.display = isOwnProfile ? 'none' : 'flex';

        // Reset drawer tabs to Media
        document.querySelectorAll('.drawer-tab-btn').forEach(b => b.classList.remove('active'));
        document.getElementById('drawerTabMedia').classList.add('active');
        document.getElementById('drawerTabContentMedia').style.display = 'block';
        document.getElementById('drawerTabContentDocs').style.display = 'none';
        document.getElementById('drawerTabContentLinks').style.display = 'none';

        // WhatsApp Style Header
        document.getElementById('drawerHeaderTitle').textContent = isGroup ? 'Group info' : (isOwnProfile ? 'Profile' : 'Contact info');
        
        // Reset content areas to loading
        const mediaGrid = document.getElementById('drawerMediaGrid');
        mediaGrid.innerHTML = '<div class="drawer-loading"><div class="list-loader" style="width:20px;height:20px;"></div></div>';
        document.getElementById('drawerDocsList').innerHTML  = '<div class="drawer-loading"><div class="list-loader" style="width:20px;height:20px;"></div></div>';
        document.getElementById('drawerLinksList').innerHTML = '<div class="drawer-loading"><div class="list-loader" style="width:20px;height:20px;"></div></div>';

        // Set default subtitle
        const headerSubtitle = document.getElementById('drawerProfileHeaderSubtitle');
        headerSubtitle.textContent = mobile ? `+91 ${mobile}` : '';

        // Fetch details
        if (isGroup) {
            document.getElementById('groupMembersSection').style.display = 'block';
            document.getElementById('drawerGroupMemberList').innerHTML = '<div class="drawer-loading"><div class="list-loader" style="width:20px;height:20px;"></div></div>';
            
            try {
                const res = await fetch(`${API}/groupInfo`, {
                    method: 'POST',
                    headers: authHeaders({ 'Content-Type': 'application/json' }),
                    body: JSON.stringify({ id: id })
                });
                const json = await res.json();
                if (json.name) {
                    document.getElementById('drawerProfileName').textContent = json.name;
                    document.getElementById('drawerProfileAbout').textContent = `Group · ${json.members?.length || 0} participants`;
                    document.getElementById('profileAboutSection').style.display = 'block';
                    document.getElementById('profileMobileSection').style.display = 'none';
                    document.getElementById('groupMemberCountLabel').textContent = `${json.members?.length || 0} Participants`;
                    
                    const pic = json.profile_picture || profilePic;
                    setDrawerProfilePic(picEl, json.name, pic);
                    
                    renderDrawerGroupMembers(id, json.members, json.created_by);
                    
                    // Show Add button if I am admin
                    const amIAdmin = json.members.some(m => m.id === myUserId && m.is_admin);
                    const addBtn = document.getElementById('drawerAddMemberBtn');
                    if (amIAdmin) {
                        addBtn.style.display = 'block';
                        addBtn.onclick = () => openAddMemberModal(id, json.members);
                    } else {
                        addBtn.style.display = 'none';
                    }
                }
            } catch(e) { 
                console.error('Group fetch error:', e); 
                document.getElementById('drawerGroupMemberList').innerHTML = '<div class="media-empty">Error loading members</div>';
            }

            loadDrawerMedia(null, id);
            loadDrawerDocs(null, id);
            loadDrawerLinks(null, id);
        } else if (id) {
            document.getElementById('groupMembersSection').style.display = 'none';
            try {
                const endpoint = isOwnProfile ? `${API}/getmyprofile` : `${API}/getUserProfile?user_id=${id}`;
                const res  = await fetch(endpoint, { headers: authHeaders() });
                const json = await res.json();
                const profile = isOwnProfile ? json : (json.data || json);
                if (profile) {
                    const displayName = profile.name || name || profile.mobile || 'Unknown';
                    document.getElementById('drawerProfileName').textContent  = displayName;
                    document.getElementById('drawerProfileAbout').textContent = profile.about || 'Hey there! I am using ChatApp.';
                    document.getElementById('drawerProfileMobile').textContent = profile.mobile ? `+91 ${profile.mobile}` : '';
                    document.getElementById('drawerProfileHeaderSubtitle').textContent = profile.mobile ? `+91 ${profile.mobile}` : '';
                    document.getElementById('profileAboutSection').style.display = 'block';
                    document.getElementById('profileMobileSection').style.display = 'block';
                    
                    const pic = profile.profile_picture || profile.profile_pic || profilePic || null;
                    setDrawerProfilePic(picEl, displayName, pic);
                }
            } catch(e) { console.error('Profile fetch error:', e); }

            if (!isOwnProfile) {
                loadDrawerMedia(id);
                loadDrawerDocs(id);
                loadDrawerLinks(id);
            } else {
                document.getElementById('drawerMediaGrid').innerHTML = '<div class="media-empty">No media</div>';
                document.getElementById('drawerDocsList').innerHTML  = '<div class="media-empty">No documents</div>';
                document.getElementById('drawerLinksList').innerHTML = '<div class="media-empty">No links</div>';
            }
        }
    }

    async function loadDrawerMedia(userId, groupId = null) {
        const grid = document.getElementById('drawerMediaGrid');
        try {
            const endpoint = groupId ? `${API}/groupSharedContent` : `${API}/chatSharedContent`;
            const body = groupId ? { groupId, contentType: 'media' } : { userId, contentType: 'media' };
            const res = await fetch(endpoint, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify(body)
            });
            const json = await res.json();
            const items = json.messages || [];
            grid.innerHTML = '';
            if (!items.length) {
                grid.innerHTML = '<div class="media-empty">No media shared yet</div>';
                return;
            }
            items.slice(0, 18).forEach(item => {
                const fileObj = item.file || {};
                const path = item.file_url || fileObj.file_path || '';
                const src = path.startsWith('http') ? path : (path ? `${API}/${path}` : '');
                if (!src) return;
                const isVideo = (item.message_type === 'video') || (fileObj.file_type === 'video') || path.match(/\.(mp4|avi|mov|webm)$/i);
                const cell = document.createElement('div');
                cell.className = 'media-grid-item';
                if (isVideo) {
                    cell.innerHTML = `<video src="${src}" onclick="window.open('${src}','_blank')"></video>`;
                } else {
                    cell.innerHTML = `<img src="${src}" alt="media" loading="lazy" onclick="openLightbox('${src}')">`;
                }
                grid.appendChild(cell);
            });
        } catch {
            grid.innerHTML = '<div class="media-empty">Could not load media</div>';
        }
    }

    async function loadDrawerDocs(userId, groupId = null) {
        const list = document.getElementById('drawerDocsList');
        try {
            const endpoint = groupId ? `${API}/groupSharedContent` : `${API}/chatSharedContent`;
            const body = groupId ? { groupId, contentType: 'docs' } : { userId, contentType: 'docs' };
            const res = await fetch(endpoint, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify(body)
            });
            const json = await res.json();
            const items = json.messages || [];
            list.innerHTML = '';
            if (!items.length) {
                list.innerHTML = '<div class="media-empty">No documents shared yet</div>';
                return;
            }
            items.forEach(item => {
                const fileObj = item.file || {};
                const path = item.file_url || fileObj.file_path || '';
                const src = path.startsWith('http') ? path : (path ? `${API}/${path}` : '');
                const fname = item.file_name || fileObj.file_name || path.split('/').pop() || 'Document';
                const dateStr = item.created_at ? formatTime(item.created_at) : '';
                const ext = fname.split('.').pop().toUpperCase();
                const div = document.createElement('div');
                div.className = 'doc-item';
                div.innerHTML = `
                    <div class="doc-icon">📄</div>
                    <div class="doc-info">
                        <div class="doc-name">${escapeHtml(fname)}</div>
                        <div class="doc-date">${ext} · ${dateStr}</div>
                    </div>
                `;
                if (src) div.addEventListener('click', () => window.open(src, '_blank'));
                list.appendChild(div);
            });
        } catch {
            list.innerHTML = '<div class="media-empty">Could not load documents</div>';
        }
    }

    function renderDrawerGroupMembers(groupId, members, creatorId) {
        const list = document.getElementById('drawerGroupMemberList');
        list.innerHTML = '';
        
        const amIAdmin = members.some(m => m.id === myUserId && m.is_admin);

        members.forEach(m => {
            const div = document.createElement('div');
            div.className = 'member-item';
            
            const avatarHtml = m.profile_picture 
                ? `<img src="${m.profile_picture.startsWith('http') ? m.profile_picture : API + '/' + m.profile_picture}" class="mini-avatar">`
                : `<div class="mini-avatar-text">${avatarInitials(m.name || m.mobile)}</div>`;

            div.innerHTML = `
                ${avatarHtml}
                <div class="member-info">
                    <div class="member-name">${m.id === myUserId ? 'You' : (m.name || '+' + m.mobile)}</div>
                    <div class="member-about">Available</div>
                </div>
                ${m.is_admin ? '<span class="admin-badge">Group Admin</span>' : ''}
                ${(amIAdmin && m.id !== myUserId && m.id !== creatorId) ? `
                    <button class="member-actions-btn" onclick="showMemberOptions(event, ${groupId}, ${m.id}, ${m.is_admin})">
                        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="1"/><circle cx="12" cy="5" r="1"/><circle cx="12" cy="19" r="1"/></svg>
                    </button>
                ` : ''}
            `;
            
            if (m.id !== myUserId) {
                div.addEventListener('click', () => {
                    openProfileDrawer(m.id, m.mobile, m.name, m.profile_picture, false, false);
                });
            }
            
            list.appendChild(div);
        });
    }

    window.showMemberOptions = (e, groupId, memberId, isAdmin) => {
        e.stopPropagation();
        
        // WhatsApp style: Ask what to do
        const action = confirm(isAdmin ? "Dismiss as admin?" : "Make group admin?") 
            ? 'toggleAdmin' 
            : (confirm("Remove from group?") ? 'remove' : null);

        if (action === 'toggleAdmin') {
            toggleGroupAdmin(groupId, memberId, !isAdmin);
        } else if (action === 'remove') {
            removeGroupMember(groupId, memberId);
        }
    };

    async function removeGroupMember(groupId, userId) {
        if (!confirm('Remove member from group?')) return;
        try {
            const res = await fetch(`${API}/removeGroupMember`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ groupId, userId })
            });
            if (res.ok) {
                showToast('Member removed', 'success');
                // Refresh drawer
                const chat = chats.find(c => c.id === groupId && c.isGroup);
                openProfileDrawer(groupId, null, chat?.name, chat?.profile_picture, false, true);
            }
        } catch (e) { showToast('Error removing member', 'error'); }
    }

    async function toggleGroupAdmin(groupId, memberId, isAdmin) {
        try {
            const res = await fetch(`${API}/toggleGroupAdmin`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ groupId, memberId, isAdmin })
            });
            const json = await res.json();
            if (res.ok) {
                showToast(json.message, 'success');
                // Refresh drawer
                const chat = chats.find(c => c.id === groupId && c.isGroup);
                openProfileDrawer(groupId, null, chat?.name, chat?.profile_picture, false, true);
            } else {
                showToast(json.detail || 'Failed to toggle admin', 'error');
            }
        } catch (e) { showToast('Network error', 'error'); }
    }
    async function loadDrawerLinks(userId, groupId = null) {
        const list = document.getElementById('drawerLinksList');
        try {
            const endpoint = groupId ? `${API}/groupSharedContent` : `${API}/chatSharedContent`;
            const body = groupId ? { groupId, contentType: 'links' } : { userId, contentType: 'links' };
            const res = await fetch(endpoint, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify(body)
            });
            const json = await res.json();
            const items = json.messages || [];
            list.innerHTML = '';
            if (!items.length) {
                list.innerHTML = '<div class="media-empty">No links shared yet</div>';
                return;
            }
            items.forEach(item => {
                const url = item.content || '';
                const div = document.createElement('a');
                div.className = 'link-item';
                div.href = url.startsWith('http') ? url : `https://${url}`;
                div.target = '_blank';
                div.rel = 'noopener';
                div.innerHTML = `
                    <div class="link-icon">🔗</div>
                    <div class="link-info">
                        <div class="link-url">${escapeHtml(url)}</div>
                        <div class="link-preview">${formatTime(item.created_at)}</div>
                    </div>
                `;
                list.appendChild(div);
            });
        } catch {
            list.innerHTML = '<div class="media-empty">Could not load links</div>';
        }
    }

    // Drawer tab switching
    document.querySelectorAll('.drawer-tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.drawer-tab-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const tab = btn.dataset.drawerTab;
            document.getElementById('drawerTabContentMedia').style.display = tab === 'media' ? 'block' : 'none';
            document.getElementById('drawerTabContentDocs').style.display  = tab === 'docs'  ? 'block' : 'none';
            document.getElementById('drawerTabContentLinks').style.display = tab === 'links' ? 'block' : 'none';
        });
    });

    document.getElementById('closeProfileDrawer').addEventListener('click', () => {
        profileDrawer.style.display = 'none';
    });
    profileDrawer.addEventListener('click', (e) => {
        if (e.target === profileDrawer) profileDrawer.style.display = 'none';
    });

    // Add Member Modal Logic
    let currentGroupIdForAdding = null;
    let existingMemberIds = [];

    function openAddMemberModal(groupId, members) {
        currentGroupIdForAdding = groupId;
        existingMemberIds = members.map(m => m.id);
        document.getElementById('addMemberModal').style.display = 'flex';
        renderAddMemberUserList();
    }

    async function renderAddMemberUserList() {
        const list = document.getElementById('addMemberUserList');
        
        // Get people we actually have chats with directly from chats array
        const usersFromChats = [];
        const seenMemberIds = new Set(existingMemberIds.map(id => id.toString()));
        const seenIds = new Set();
        
        chats.forEach(c => {
            if (!c.isGroup && c.user_id && c.user_id != myUserId) {
                const uid = c.user_id.toString();
                if (!seenMemberIds.has(uid) && !seenIds.has(uid)) {
                    usersFromChats.push({
                        id: uid,
                        name: c.name,
                        mobile: c.mobile,
                        profile_picture: c.profile_picture || c.profile_pic
                    });
                    seenIds.add(uid);
                }
            }
        });

        list.innerHTML = '';
        
        if (usersFromChats.length === 0) {
            list.innerHTML = `
                <div class="list-empty" style="text-align: center; padding: 30px 20px; color: var(--color-text-secondary);">
                    <svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" style="opacity: 0.5; margin-bottom: 15px;">
                        <path d="M16 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path>
                        <circle cx="9" cy="7" r="4"></circle>
                        <line x1="19" y1="8" x2="19" y2="14"></line>
                        <line x1="22" y1="11" x2="16" y2="11"></line>
                    </svg>
                    <p style="margin: 0; font-weight: 500;">No more people to add</p>
                    <p style="margin: 5px 0 0 0; font-size: 13px; opacity: 0.8;">All available users from your chats are already in this group.</p>
                </div>`;
            return;
        }

        usersFromChats.forEach(user => {
            const div = document.createElement('div');
            div.className = 'group-user-item';
            
            // Design enhancements
            div.style.display = "flex";
            div.style.alignItems = "center";
            div.style.padding = "12px 16px";
            div.style.cursor = "pointer";
            div.style.borderBottom = "1px solid var(--color-border)";
            div.style.transition = "background-color 0.2s ease";
            
            const pic = user.profile_picture;
            let avatarHtml = '';
            if (pic) {
                avatarHtml = `<img src="${pic.startsWith('http') ? pic : API + '/' + pic}" style="width: 44px; height: 44px; border-radius: 50%; object-fit: cover; margin-right: 16px; border: 1px solid var(--color-border);">`;
            } else {
                avatarHtml = `<div style="width: 44px; height: 44px; border-radius: 50%; background: var(--color-primary); color: white; display: flex; align-items: center; justify-content: center; font-weight: 600; font-size: 16px; margin-right: 16px;">${avatarInitials(user.name || user.mobile)}</div>`;
            }

            const checkboxHtml = `
                <div class="custom-checkbox" style="width: 22px; height: 22px; border: 2px solid var(--color-text-secondary); border-radius: 6px; display: flex; align-items: center; justify-content: center; margin-right: 16px; background: transparent; transition: all 0.2s; opacity: 0.5;">
                </div>
            `;

            div.innerHTML = `
                ${checkboxHtml}
                ${avatarHtml}
                <div class="user-item-info" style="flex: 1; display:flex; flex-direction:column; justify-content: center;">
                   <div style="font-weight: 600; font-size: 15px; color: var(--color-text-main); line-height: 1.2;">${escapeHtml(user.name || user.mobile)}</div>
                   ${user.name && user.mobile ? `<div style="font-size: 13px; color: var(--color-text-secondary); margin-top: 4px; line-height: 1;">+${escapeHtml(user.mobile)}</div>` : ''}
                </div>
                <input type="checkbox" name="add_member_user" value="${user.id}" style="display:none;">
            `;
            
            div.onmouseover = () => { div.style.backgroundColor = 'var(--color-surface-hover)'; };
            div.onmouseout = () => { div.style.backgroundColor = 'transparent'; };

            div.onclick = () => {
                const cb = div.querySelector('input');
                cb.checked = !cb.checked;
                
                const box = div.querySelector('.custom-checkbox');
                if (cb.checked) {
                    div.classList.add('selected');
                    box.style.border = '2px solid var(--color-primary)';
                    box.style.background = 'var(--color-primary)';
                    box.style.opacity = '1';
                    box.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>';
                } else {
                    div.classList.remove('selected');
                    box.style.border = '2px solid var(--color-text-secondary)';
                    box.style.background = 'transparent';
                    box.style.opacity = '0.5';
                    box.innerHTML = '';
                }
            };
            list.appendChild(div);
        });
    }

    document.getElementById('closeAddMemberBtn').addEventListener('click', () => {
        document.getElementById('addMemberModal').style.display = 'none';
    });

    document.getElementById('confirmAddMemberBtn').addEventListener('click', async () => {
        const selected = Array.from(document.querySelectorAll('input[name="add_member_user"]:checked')).map(cb => parseInt(cb.value));
        if (selected.length === 0) {
            showToast('Select at least one member', 'warning');
            return;
        }

        try {
            const res = await fetch(`${API}/addGroupMember`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ groupId: currentGroupIdForAdding, memberIds: selected })
            });
            const json = await res.json();
            if (res.ok) {
                showToast(json.message, 'success');
                document.getElementById('addMemberModal').style.display = 'none';
                // Refresh drawer
                const chat = chats.find(c => c.id === currentGroupIdForAdding && c.isGroup);
                openProfileDrawer(currentGroupIdForAdding, null, chat?.name, chat?.profile_picture, false, true);
                fetchChatList(); // Refresh last message in sidebar
            } else {
                showToast(json.detail || 'Failed to add members', 'error');
            }
        } catch (e) { showToast('Network error', 'error'); }
    });

    // Forward Message Logic
    let msgIdToForward = null;
    let selectedChatsForForward = []; // Array for multi-select

    function openForwardModal(msgId) {
        msgIdToForward = msgId;
        document.getElementById('forwardModal').style.display = 'flex';
        renderForwardChatList();
    }

    async function renderForwardChatList() {
        const list = document.getElementById('forwardChatList');
        const confirmBtn = document.getElementById('confirmForwardBtn');
        list.innerHTML = '<div class="list-loader"></div>';
        confirmBtn.disabled = true;
        confirmBtn.textContent = 'FORWARD MESSAGE';
        selectedChatsForForward = [];

        try {
            await fetchChatList();
            const cRes = await fetch(`${API}/contacts`, { headers: authHeaders() });
            const cData = await cRes.json();
            const freshContacts = Array.isArray(cData) ? cData : (cData.data || []);
            contacts = freshContacts;

            list.innerHTML = '';
            const recentChatsItems = [];
            const contactItems = [];
            const seenMobiles = new Set();

            // 1. Process Recent Chats
            chats.forEach(c => {
                const idKey = c.isGroup ? `group-${c.id}` : `user-${c.mobile}`;
                if (seenMobiles.has(idKey)) return;
                
                let title = c.name || (c.mobile ? '+' + c.mobile : 'Unknown');
                let subtitle = c.isGroup ? 'Group Chat' : (c.mobile ? '+' + c.mobile : '');
                
                if (!c.isGroup && title.includes(c.mobile)) {
                    subtitle = 'Recent Chat';
                }

                recentChatsItems.push({ ...c, _itemType: c.isGroup ? 'group' : 'user', _title: title, _subtitle: subtitle });
                seenMobiles.add(idKey);
            });

            // 2. Process Contacts
            freshContacts.forEach(ct => {
                if (!ct.available) return;
                const idKey = `user-${ct.mobile}`;
                if (seenMobiles.has(idKey)) return;
                
                let title = ct.name || (ct.mobile ? '+' + ct.mobile : 'Unknown');
                let subtitle = ct.mobile ? '+' + ct.mobile : '';
                
                if (title.includes(ct.mobile)) {
                    subtitle = 'ChatApp User';
                }

                contactItems.push({ ...ct, _itemType: 'user', _title: title, _subtitle: subtitle });
                seenMobiles.add(idKey);
            });

            const renderItem = (item) => {
                const div = document.createElement('div');
                div.className = 'group-user-item';

                const nameForAvatar = item._title || item.name;
                const pic = item.profile_picture || item.profile_pic;
                const avatarHtml = pic
                    ? `<img src="${pic.startsWith('http') ? pic : API + '/' + pic}" class="mini-avatar">`
                    : `<div class="mini-avatar-text">${avatarInitials(nameForAvatar)}</div>`;

                const idStr = item.id || item.user_id || item.mobile;
                const typePart = item._itemType;

                div.innerHTML = `
                    ${avatarHtml}
                    <div class="user-info">
                        <div class="user-name">${escapeHtml(item._title)}</div>
                        <div class="user-mobile">${escapeHtml(item._subtitle)}</div>
                    </div>
                    <div class="custom-checkbox"></div>
                `;
                div.onclick = () => {
                    const index = selectedChatsForForward.findIndex(s => 
                        (typePart === 'group' && s.id === item.id) || 
                        (typePart === 'user' && s.mobile === item.mobile)
                    );

                    if (index === -1) {
                        selectedChatsForForward.push({ ...item, type: typePart });
                        div.classList.add('selected');
                    } else {
                        selectedChatsForForward.splice(index, 1);
                        div.classList.remove('selected');
                    }
                    
                    const count = selectedChatsForForward.length;
                    confirmBtn.disabled = count === 0;
                    confirmBtn.textContent = count > 0 ? `FORWARD TO ${count} CHAT${count > 1 ? 'S' : ''}` : 'FORWARD MESSAGE';
                };
                return div;
            };

            const addHeading = (text) => {
                const h = document.createElement('div');
                h.className = 'forward-list-heading';
                h.textContent = text;
                list.appendChild(h);
            };

            if (recentChatsItems.length > 0) {
                addHeading('RECENT CHATS');
                recentChatsItems.forEach(item => list.appendChild(renderItem(item)));
            }
            
            if (contactItems.length > 0) {
                addHeading('CHATS ON CHATAPP');
                contactItems.forEach(item => list.appendChild(renderItem(item)));
            }

            if (recentChatsItems.length === 0 && contactItems.length === 0) {
                list.innerHTML = '<div class="list-empty">No contacts available to forward.</div>';
            }
        } catch (err) {
            console.error('Forward list error:', err);
            list.innerHTML = '<div class="list-empty">Error loading forward list</div>';
        }
    }


    document.getElementById('forwardSearch').addEventListener('input', (e) => {
        const q = e.target.value.toLowerCase();
        document.querySelectorAll('#forwardChatList .group-user-item').forEach(el => {
            const name = el.querySelector('.user-name').textContent.toLowerCase();
            const mobile = el.querySelector('.user-mobile').textContent.toLowerCase();
            if (name.includes(q) || mobile.includes(q)) {
                el.style.display = 'flex';
            } else {
                el.style.display = 'none';
            }
        });
    });

    document.getElementById('closeForwardBtn').addEventListener('click', () => {
        document.getElementById('forwardModal').style.display = 'none';
    });

    document.getElementById('confirmForwardBtn').addEventListener('click', async () => {
        if (!selectedChatsForForward.length || !msgIdToForward) return;

        const forwardTargets = [...selectedChatsForForward];
        document.getElementById('forwardModal').style.display = 'none';
        
        let successCount = 0;
        let failCount = 0;

        for (const target of forwardTargets) {
            try {
                const body = {
                    messageId: msgIdToForward,
                    receiverType: target.type
                };
                if (target.type === 'group') {
                    body.groupId = target.id;
                } else {
                    body.receiverMobile = target.mobile;
                }

                const res = await fetch(`${API}/forwardMessage`, {
                    method: 'POST',
                    headers: authHeaders({ 'Content-Type': 'application/json' }),
                    body: JSON.stringify(body)
                });
                if (res.ok) successCount++;
                else failCount++;
            } catch (e) {
                failCount++;
                console.error('Forward failed for target:', target, e);
            }
        }

        if (successCount > 0) {
            showToast(`Message forwarded to ${successCount} chat${successCount > 1 ? 's' : ''}`, 'success');
            fetchChatList();
        }
        if (failCount > 0) {
            showToast(`Failed to forward to ${failCount} chat${failCount > 1 ? 's' : ''}`, 'error');
        }
    });

    document.getElementById('myProfileBtn').addEventListener('click', () => {
        openProfileDrawer(myUserId, myMobile, myNameDisplay.textContent, null, true);
    });

    document.getElementById('chatHeaderInfo').addEventListener('click', () => {
        if (currentChatUserId) {
            const chat = chats.find(c => c.user_id == currentChatUserId) || {};
            openProfileDrawer(currentChatUserId, currentChatMobile, currentChatName, chat.profile_pic || chat.profile_picture, false, false);
        } else if (currentChatId) {
            const chat = chats.find(c => c.id == currentChatId && c.isGroup) || {};
            openProfileDrawer(currentChatId, null, currentChatName, chat.profile_picture || chat.profile_pic, false, true);
        }
    });

    document.getElementById('drawerBlockBtn').addEventListener('click', async () => {
        handleBlockToggle();
    });

    // ====================================================
    // 15. PROFILE FETCH (sidebar)
    // ====================================================
    async function fetchMyProfile() {
        try {
            const res  = await fetch(`${API}/getmyprofile`, { headers: authHeaders() });
            const json = await res.json();
            if (json.name || json.mobile) {
                myNameDisplay.textContent = json.name || `+91 ${json.mobile}`;
                const myAv = document.getElementById('myAvatar');
                myAv.innerHTML = '';
                myAv.appendChild(makeAvatarEl(json.name || `+91 ${json.mobile}`, json.profile_picture || json.profile_pic));
                
                // If user doesn't have a secret code, they MUST set it (Direct Login flow requirement)
                if (!json.secret_code) {
                    showSetSecretKeyModal();
                } else {
                    localStorage.setItem('chatSecret', json.secret_code);
                }
            }
        } catch {}
    }

    function showSetSecretKeyModal() {
        appLockModal.style.display = 'flex';
        const toggleView = document.getElementById('toggleAppLockView');
        const setupView  = document.getElementById('setupAppLockView');
        const hint       = document.getElementById('appLockHint');
        const saveBtn    = document.getElementById('saveAppLockBtn');
        const title      = document.querySelector('#appLockModal h3');

        toggleView.style.display = 'none';
        setupView.style.display = 'block';
        title.textContent = 'Set Secret Key';
        hint.textContent = 'Please set a 6-digit Secret Key for future direct logins.';
        saveBtn.textContent = 'Set Secret Key';
        
        // Temporarily change save logic for this specific case
        saveBtn.onclick = async () => {
            const pinInput = document.getElementById('appLockInput');
            const pin = pinInput.value;
            if (pin.length !== 6 || !/^\d+$/.test(pin)) {
                showToast('Secret key must be 6 digits', 'warning');
                return;
            }
            try {
                const fd = new FormData();
                fd.append('secret_code', pin);
                const res = await fetch(`${API}/profileUpdate`, {
                    method: 'POST',
                    headers: { 'Authorization': `Bearer ${token}` },
                    body: fd
                });
                if (res.ok) {
                    showToast('Secret Key set successfully!', 'success');
                    localStorage.setItem('chatSecret', pin);
                    appLockModal.style.display = 'none';
                    // Restore original title and logic
                    title.textContent = 'App Lock';
                    saveBtn.onclick = null; // Re-bind standard listener or let it be handled
                    initAppLockStandardHandlers(); 
                } else {
                    showToast('Failed to set Secret Key', 'error');
                }
            } catch (e) { showToast('Network error', 'error'); }
        };
    }

    function initAppLockStandardHandlers() {
         // This is a bit of a hack to re-attach original listener if needed, 
         // but easier to just ensure the save listener is robust
    }

    // ====================================================
    // 16. THEME
    // ====================================================
    const root = document.documentElement;
    let theme  = localStorage.getItem('theme') || 'light';
    root.setAttribute('data-theme', theme);
    updateThemeIcon(theme);

    document.getElementById('themeToggleBtn').addEventListener('click', () => {
        theme = theme === 'light' ? 'dark' : 'light';
        root.setAttribute('data-theme', theme);
        localStorage.setItem('theme', theme);
        updateThemeIcon(theme);
    });

    function updateThemeIcon(t) {
        document.getElementById('moonIconChat').style.display = t === 'dark' ? 'none' : 'block';
        document.getElementById('sunIconChat').style.display  = t === 'dark' ? 'block' : 'none';
    }

    // ====================================================
    // 17. SIDEBAR TABS
    // ====================================================
    function switchTab(tabName) {
        document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
        const btn = document.querySelector(`.tab-btn[data-tab="${tabName}"]`);
        const content = document.getElementById(`tabContent${tabName.charAt(0).toUpperCase() + tabName.slice(1)}`);
        if (btn) btn.classList.add('active');
        if (content) content.classList.add('active');
        
        searchInput.value = '';
        if (tabName === 'chats') renderChatList(chats);
        if (tabName === 'contacts') renderContactList();
    }

    document.querySelectorAll('.tab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const tab = btn.dataset.tab;
            switchTab(tab);
            if (tab === 'contacts' && !contacts.length) fetchContacts();
            if (tab === 'calls') fetchCallList();
        });
    });

    // ====================================================
    // 18. SEARCH
    // ====================================================
    let searchDebounce = null;
    searchInput.addEventListener('input', () => {
        const rawQuery = searchInput.value.trim();
        const digitsOnly = rawQuery.replace(/\D/g, ''); // strip non-digits

        const activeTab = document.querySelector('.tab-btn.active')?.dataset.tab;

        if (activeTab === 'chats' || !activeTab) {
            renderChatList(chats);
        } else if (activeTab === 'contacts') {
            if (!digitsOnly) {
                // Clear input if non-numeric typed and show hint
                renderContactList();
                return;
            }
            // Filter local contacts by phone number only
            const filteredContacts = contacts.filter(c =>
                String(c.mobile || '').includes(digitsOnly)
            );
            renderContactList(filteredContacts);
        }
    });

    // ====================================================
    // 19. SEND EVENTS
    // ====================================================
    sendMsgBtn.addEventListener('click', () => sendTextMessage(messageInput.value));

    messageInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendTextMessage(messageInput.value);
        }
    });

    let typingDebounce = null;
    messageInput.addEventListener('input', () => {
        clearTimeout(typingDebounce);
        typingDebounce = setTimeout(sendTyping, 500);
    });

    // ====================================================
    // 20. ATTACH / FILE UPLOAD
    // ====================================================
    document.getElementById('attachBtn').addEventListener('click', () => fileInput.click());
    fileInput.addEventListener('change', () => {
        const file = fileInput.files[0];
        if (file) { sendMediaMessage(file); fileInput.value = ''; }
    });

    // ====================================================
    // 21. CALL BUTTONS
    // ====================================================
    document.getElementById('voiceCallBtn').addEventListener('click', () => initiateCall('audio'));
    document.getElementById('videoCallBtn').addEventListener('click', () => initiateCall('video'));

    // ====================================================
    // 22. CHAT DROPDOWN
    // ====================================================
    document.getElementById('chatMenuBtn').addEventListener('click', (e) => {
        e.stopPropagation();
        chatDropdown.style.display = chatDropdown.style.display === 'none' ? 'block' : 'none';
    });
    document.addEventListener('click', () => { chatDropdown.style.display = 'none'; });

    document.getElementById('blockUserBtn').addEventListener('click', () => {
        chatDropdown.style.display = 'none';
        handleBlockToggle();
    });

    async function handleBlockToggle() {
        if (!currentChatUserId) return;
        const isBlocked = blockedUserIds.has(currentChatUserId);
        const endpoint = isBlocked ? `${API}/unblock` : `${API}/block`;
        
        try {
            const res  = await fetch(endpoint, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ userId: currentChatUserId })
            });
            const json = await res.json();
            if (res.ok) {
                if (isBlocked) {
                    blockedUserIds.delete(currentChatUserId);
                    showToast(`You unblocked ${currentChatName}.`, 'success');
                    appendSystemMessage(`You unblocked ${currentChatName}`);
                } else {
                    blockedUserIds.add(currentChatUserId);
                    showToast(`You blocked ${currentChatName}.`, 'success');
                    appendSystemMessage(`You blocked ${currentChatName}`);
                }
                updateBlockUI();
                profileDrawer.style.display = 'none';
            } else {
                showToast(json.detail || 'Action failed.', 'error');
            }
        } catch { showToast('Network error', 'error'); }
    }

    document.getElementById('markReadBtn').addEventListener('click', async () => {
        chatDropdown.style.display = 'none';
        try {
            const body = currentChatUserId ? { chat_mobile: currentChatMobile } : { groupId: currentChatId };
            const res = await fetch(`${API}/markAllAsRead`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify(body)
            });
            if (res.ok) {
                showToast('Messages marked as read', 'success');
                fetchChatList();
            }
        } catch { showToast('Network error', 'error'); }
    });

    document.getElementById('clearHistoryBtn').addEventListener('click', async () => {
        chatDropdown.style.display = 'none';
        try {
            if (!currentChatId && !currentChatUserId) {
                showToast('No chat selected', 'error');
                return;
            }
            const endpoint = currentChatUserId ? `${API}/clearSpecificChat` : `${API}/clearGroupChatHistory`;
            const body = currentChatUserId ? { chatId: currentChatId } : { id: currentChatId };
            
            if (currentChatUserId && !currentChatId) {
                // If it's a P2P chat and we don't have a chatId yet, it's already empty
                messagesContainer.innerHTML = `<div class="list-empty" style="margin-top:auto;">Chat cleared.</div>`;
                showToast('Chat cleared.', 'success');
                return;
            }

            const res = await fetch(endpoint, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify(body)
            });
            const json = await res.json();
            if (json.success || res.ok) {
                messagesContainer.innerHTML = `<div class="list-empty" style="margin-top:auto;">Chat cleared.</div>`;
                showToast('Chat cleared.', 'success');
                fetchChatList();
            } else {
                showToast(json.detail || 'Could not clear chat.', 'error');
            }
        } catch { showToast('Network error', 'error'); }
    });

    document.getElementById('deleteChatBtn').addEventListener('click', async () => {
        chatDropdown.style.display = 'none';
        
        const isCreator = !currentChatUserId && chats.find(c => c.isGroup && c.id === currentChatId)?.created_by == myUserId;
        const confirmMsg = isCreator 
            ? 'You are the creator. This will delete the group for EVERYONE. Continue?' 
            : 'Are you sure you want to delete this chat and all messages?';
            
        if (!confirm(confirmMsg)) return;
        try {
            if (currentChatUserId && !currentChatId) {
                // If it's P2P and no chatId, just hide the chat area locally
                activeChat.style.display = 'none';
                emptyState.style.display = 'flex';
                currentChatUserId = null;
                return;
            }

            const endpoint = currentChatUserId 
                ? `${API}/deleteChat` 
                : (isCreator ? `${API}/deleteGroup` : `${API}/deleteGroupForUser`);
                
            const body = currentChatUserId ? { chatId: currentChatId } : { groupId: currentChatId };
            const res = await fetch(endpoint, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify(body)
            });
            const json = await res.json();
            if (res.ok) {
                showToast(isCreator ? 'Group deleted for everyone.' : 'Chat deleted.', 'success');
                activeChat.style.display = 'none';
                emptyState.style.display = 'flex';
                currentChatId = null;
                currentChatUserId = null;
                fetchChatList();
            } else {
                showToast(json.detail || 'Could not delete chat.', 'error');
            }
        } catch { showToast('Network error', 'error'); }
    });
    


    document.getElementById('closeStarredMessagesBtn').addEventListener('click', () => {
        starredMessagesModal.style.display = 'none';
    });

    let selectedGroupUserIds = new Set();


    document.getElementById('closeNewGroupBtn').addEventListener('click', () => {
        newGroupModal.style.display = 'none';
        selectedGroupUserIds.clear();
    });

    function renderGroupUserList() {
        const start = performance.now();
        groupMemberList.innerHTML = '';
        
        // Use people directly from the local chats array
        const usersFromChats = [];
        const seenIds = new Set();
        
        chats.forEach(chat => {
            if (!chat.isGroup && chat.user_id && chat.user_id != myUserId) {
                const uid = chat.user_id.toString();
                if (!seenIds.has(uid)) {
                    usersFromChats.push({
                        id: uid,
                        name: chat.name,
                        mobile: chat.mobile,
                        profile_picture: chat.profile_picture || chat.profile_pic
                    });
                    seenIds.add(uid);
                }
            }
        });

        if (usersFromChats.length === 0) {
            groupMemberList.innerHTML = `
                <div class="list-empty" style="text-align: center; padding: 30px 20px; color: var(--color-text-secondary);">
                    <svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" style="opacity: 0.5; margin-bottom: 15px;">
                        <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path>
                        <circle cx="9" cy="7" r="4"></circle>
                        <path d="M23 21v-2a4 4 0 0 0-3-3.87"></path>
                        <path d="M16 3.13a4 4 0 0 1 0 7.75"></path>
                    </svg>
                    <p style="margin: 0; font-weight: 500;">No active chats available to select</p>
                    <p style="margin: 5px 0 0 0; font-size: 13px; opacity: 0.8;">Start a chat with someone to add them to a group.</p>
                </div>`;
            return;
        }

        const fragment = document.createDocumentFragment();
        
        usersFromChats.forEach(ct => {
            const div = document.createElement('div');
            const curUid = ct.id;
            const isSelected = selectedGroupUserIds.has(curUid);
            div.className = `group-user-item${isSelected ? ' selected' : ''}`;
            div.dataset.userId = curUid;
            
            // Design enhancements via inline styles as per request for good design
            div.style.display = "flex";
            div.style.alignItems = "center";
            div.style.padding = "12px 16px";
            div.style.cursor = "pointer";
            div.style.borderBottom = "1px solid var(--color-border)";
            div.style.transition = "background-color 0.2s ease";
            
            const pic = ct.profile_picture || ct.profile_pic;
            let avatarHtml = '';
            if (pic) {
                avatarHtml = `<img src="${pic.startsWith('http') ? pic : API + '/' + pic}" style="width: 44px; height: 44px; border-radius: 50%; object-fit: cover; margin-right: 16px; border: 1px solid var(--color-border);">`;
            } else {
                avatarHtml = `<div style="width: 44px; height: 44px; border-radius: 50%; background: var(--color-primary); color: white; display: flex; align-items: center; justify-content: center; font-weight: 600; font-size: 16px; margin-right: 16px;">${avatarInitials(ct.name || ct.mobile)}</div>`;
            }

            const checkboxHtml = `
                <div class="custom-checkbox" style="width: 22px; height: 22px; border: 2px solid ${isSelected ? 'var(--color-primary)' : 'var(--color-text-secondary)'}; border-radius: 6px; display: flex; align-items: center; justify-content: center; margin-right: 16px; background: ${isSelected ? 'var(--color-primary)' : 'transparent'}; transition: all 0.2s; opacity: ${isSelected ? '1' : '0.5'};">
                    ${isSelected ? '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>' : ''}
                </div>
            `;

            div.innerHTML = `
                ${checkboxHtml}
                ${avatarHtml}
                <div class="user-item-info" style="flex: 1; display:flex; flex-direction:column; justify-content: center;">
                   <div style="font-weight: 600; font-size: 15px; color: var(--color-text-main); line-height: 1.2;">${escapeHtml(ct.name || ct.mobile)}</div>
                   ${ct.name && ct.mobile ? `<div style="font-size: 13px; color: var(--color-text-secondary); margin-top: 4px; line-height: 1;">+${escapeHtml(ct.mobile)}</div>` : ''}
                </div>
            `;
            
            div.onmouseover = () => { div.style.backgroundColor = 'var(--color-surface-hover)'; };
            div.onmouseout = () => { div.style.backgroundColor = 'transparent'; };

            div.onclick = (e) => {
                const nowSelected = !selectedGroupUserIds.has(curUid);
                if (nowSelected) selectedGroupUserIds.add(curUid);
                else selectedGroupUserIds.delete(curUid);
                
                div.classList.toggle('selected', nowSelected);
                
                const box = div.querySelector('.custom-checkbox');
                if (nowSelected) {
                    box.style.border = '2px solid var(--color-primary)';
                    box.style.background = 'var(--color-primary)';
                    box.style.opacity = '1';
                    box.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"></polyline></svg>';
                } else {
                    box.style.border = '2px solid var(--color-text-secondary)';
                    box.style.background = 'transparent';
                    box.style.opacity = '0.5';
                    box.innerHTML = '';
                }
                
                // Update badge
                const badge = document.getElementById('selectedCountBadge');
                if (badge) {
                    badge.textContent = selectedGroupUserIds.size;
                    badge.style.display = selectedGroupUserIds.size > 0 ? 'inline-block' : 'none';
                }
            };
            
            fragment.appendChild(div);
        });
        
        groupMemberList.appendChild(fragment);
        console.log(`renderGroupUserList: Rendered ${usersFromChats.length} users in ${performance.now() - start}ms`);
    }

    function updateGroupSelection(userId, isSelected) {
        if (isSelected) selectedGroupUserIds.add(userId);
        else selectedGroupUserIds.delete(userId);
    }

    document.getElementById('groupAvatarBtn').addEventListener('click', () => {
        document.getElementById('groupAvatarInput').click();
    });

    document.getElementById('groupAvatarInput').addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (file) {
            const reader = new FileReader();
            reader.onload = (re) => {
                document.getElementById('groupAvatarPreview').innerHTML = `<img src="${re.target.result}" style="width:100%;height:100%;object-fit:cover;border-radius:50%;">`;
            };
            reader.readAsDataURL(file);
        }
    });

    document.getElementById('createGroupBtn').addEventListener('click', async () => {
        const groupName = document.getElementById('groupNameInput').value.trim();
        if (!groupName) {
            showToast('Enter group name', 'warning');
            return;
        }
        if (selectedGroupUserIds.size === 0) {
            showToast('Select at least one member', 'warning');
            return;
        }

        const fd = new FormData();
        fd.append('groupName', groupName);
        fd.append('createdBy', myUserId);
        fd.append('users', Array.from(selectedGroupUserIds).join(','));
        
        const picFile = document.getElementById('groupAvatarInput').files[0];
        if (picFile) fd.append('profile_picture', picFile);

        try {
            const res = await fetch(`${API}/createGroup`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${token}` },
                body: fd
            });
            const json = await res.json();
            if (res.ok) {
                showToast('Group created!', 'success');
                newGroupModal.style.display = 'none';
                document.getElementById('groupNameInput').value = '';
                document.getElementById('groupAvatarInput').value = '';
                selectedGroupUserIds.clear();
                
                // Fetch list and try to open the new group
                await fetchChatList();
                
                // Small delay to ensure chats array is updated via fetchChatList's debounce/await
                setTimeout(() => {
                    const newGrp = chats.find(c => c.isGroup && c.id === json.id);
                    if (newGrp) openChat(newGrp);
                }, 300);
            } else {
                showToast(json.detail || 'Failed to create group', 'error');
            }
        } catch (e) { showToast('Error creating group', 'error'); }
    });

    // App Lock Logic
    document.getElementById('unlockAppBtn').addEventListener('click', async () => {
        const pinInput = document.getElementById('unlockPinInput');
        const pin = pinInput.value;
        if (!pin) return;

        try {
            const res = await fetch(`${API}/appLock/verify`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ pin })
            });
            const json = await res.json();
            if (res.ok && json.success) {
                lockOverlay.style.display = 'none';
                pinInput.value = '';
                showToast('App Unlocked', 'success');
                fetchChatList();
            } else {
                showToast(json.detail || 'Incorrect PIN', 'error');
                pinInput.value = '';
            }
        } catch (e) { showToast('Verification error', 'error'); }
    });


    document.getElementById('closeAppLockBtn').addEventListener('click', () => {
        appLockModal.style.display = 'none';
    });

    function updateAppLockModalUI() {
        const toggleView = document.getElementById('toggleAppLockView');
        const setupView  = document.getElementById('setupAppLockView');
        const hint       = document.getElementById('appLockHint');
        const saveBtn    = document.getElementById('saveAppLockBtn');
        const hasPinSetup = localStorage.getItem('appLockPinSet') === 'true';
        
        if (hasPinSetup) {
            // User has already set up a PIN — show toggle view regardless
            setupView.style.display = 'none';
            toggleView.style.display = 'block';
            appLockToggle.checked = isAppLockEnabled;
        } else if (isAppLockEnabled) {
            setupView.style.display = 'none';
            toggleView.style.display = 'block';
            appLockToggle.checked = true;
        } else {
            setupView.style.display = 'block';
            toggleView.style.display = 'none';
            appLockToggle.checked = false;
            hint.textContent = 'Set a 4-6 digit PIN to protect your privacy.';
            saveBtn.textContent = 'Enable App Lock';
        }
    }

    document.getElementById('saveAppLockBtn').addEventListener('click', async () => {
        const pinInput = document.getElementById('appLockInput');
        const pin = pinInput.value;
        if (pin.length < 4) {
            showToast('PIN must be at least 4 digits', 'warning');
            return;
        }
        try {
            const res = await fetch(`${API}/appLock/setup`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ pin })
            });
            if (res.ok) {
                showToast('App lock enabled! App will now be locked on next visit.', 'success');
                isAppLockEnabled = true;
                localStorage.setItem('appLockEnabled', 'true');
                localStorage.setItem('appLockPinSet', 'true');
                updateAppLockModalUI();
                pinInput.value = '';
                appLockModal.style.display = 'none';
                
                // Show lock immediately for verification
                lockOverlay.style.display = 'flex';
                document.getElementById('unlockPinInput').focus();
            } else {
                const errJson = await res.json().catch(() => ({}));
                showToast(errJson.detail || 'Error setting up lock', 'error');
            }
        } catch (e) { showToast('Error setting up lock', 'error'); }
    });

    appLockToggle.addEventListener('change', async () => {
        const enabled = appLockToggle.checked;
        try {
            const res = await fetch(`${API}/appLock/toggle`, {
                method: 'POST',
                headers: authHeaders({ 'Content-Type': 'application/json' }),
                body: JSON.stringify({ enabled })
            });
            if (res.ok) {
                isAppLockEnabled = enabled;
                localStorage.setItem('appLockEnabled', String(enabled));
                if (!enabled) {
                    // Keep pin set flag so toggle view stays visible
                    localStorage.setItem('appLockPinSet', 'true');
                }
                showToast(`App lock ${enabled ? 'enabled' : 'disabled'}`, 'success');
                updateAppLockModalUI();
            } else {
                appLockToggle.checked = !enabled;
            }
        } catch (e) { 
            appLockToggle.checked = !enabled;
            showToast('Error toggling lock', 'error'); 
        }
    });

    document.getElementById('changePinBtn')?.addEventListener('click', () => {
        const toggleView = document.getElementById('toggleAppLockView');
        const setupView  = document.getElementById('setupAppLockView');
        const hint       = document.getElementById('appLockHint');
        const saveBtn    = document.getElementById('saveAppLockBtn');
        toggleView.style.display = 'none';
        setupView.style.display = 'block';
        hint.textContent = 'Enter your new 4-6 digit PIN to change it.';
        saveBtn.textContent = 'Save New PIN';
        document.getElementById('appLockInput').focus();
    });

    function toggleSelectMode(enabled) {
        isSelectMode = enabled;
        const cl = document.getElementById('chatList');
        if (enabled) cl.classList.add('select-mode');
        else cl.classList.remove('select-mode');

        document.getElementById('selectionActions').style.display = enabled ? 'flex' : 'none';
        
        document.querySelectorAll('.chat-item').forEach(el => {
            if (!enabled) el.classList.remove('selected');
        });
        if (!enabled) selectedChatIds.clear();
    }

    document.getElementById('cancelSelectionBtn').addEventListener('click', () => {
        toggleSelectMode(false);
    });

    document.getElementById('selectAllBtn').addEventListener('click', () => {
        const allAlreadySelected = chats.length > 0 && Array.from(document.querySelectorAll('.chat-item')).every(el => el.classList.contains('selected'));
        
        chats.forEach(c => {
            const key = c.isGroup ? `group-${c.id}` : c.user_id;
            if (allAlreadySelected) selectedChatIds.delete(key.toString());
            else selectedChatIds.add(key.toString());
        });

        document.querySelectorAll('.chat-item').forEach(el => {
            el.classList.toggle('selected', !allAlreadySelected);
        });
    });

    document.getElementById('markSelectedReadBtn').addEventListener('click', async () => {
        if (selectedChatIds.size === 0) return;
        try {
            const promises = [];
            selectedChatIds.forEach(id => {
                const chat = chats.find(c => (c.isGroup ? `group-${c.id}` : c.user_id) == id);
                if (chat) {
                    const body = chat.isGroup ? { groupId: chat.id } : { chat_mobile: chat.mobile };
                    promises.push(fetch(`${API}/markAllAsRead`, {
                        method: 'POST',
                        headers: authHeaders({ 'Content-Type': 'application/json' }),
                        body: JSON.stringify(body)
                    }));
                }
            });
            await Promise.all(promises);
            showToast('Selected chats marked as read', 'success');
            toggleSelectMode(false);
            fetchChatList();
        } catch (e) { showToast('Error marking selected chats', 'error'); }
    });

    document.getElementById('deleteSelectedBtn').addEventListener('click', async () => {
        if (selectedChatIds.size === 0) return;
        if (!confirm(`Delete ${selectedChatIds.size} selected chats?`)) return;
        try {
            const promises = [];
            selectedChatIds.forEach(id => {
                const chat = chats.find(c => (c.isGroup ? `group-${c.id}` : c.user_id) == id);
                if (chat) {
                    const isCreator = chat.isGroup && chat.created_by == myUserId;
                    const endpoint = chat.isGroup 
                        ? (isCreator ? `${API}/deleteGroup` : `${API}/deleteGroupForUser`) 
                        : `${API}/deleteChat`;
                        
                    const body = chat.isGroup ? { groupId: chat.id } : { chatId: chat.id };
                    promises.push(fetch(endpoint, {
                        method: 'POST',
                        headers: authHeaders({ 'Content-Type': 'application/json' }),
                        body: JSON.stringify(body)
                    }));
                }
            });
            await Promise.all(promises);
            showToast('Selected chats deleted', 'success');
            toggleSelectMode(false);
            fetchChatList();
            
            // If active chat was deleted, close it
            if (selectedChatIds.has(currentChatId?.toString()) || 
                (currentChatUserId && selectedChatIds.size > 0)) { // Simplified check
                // Re-verify if current active chat was among deleted
                const currentKey = currentChatUserId ? currentChatUserId.toString() : `group-${currentChatId}`;
                if (selectedChatIds.has(currentKey)) {
                    activeChat.style.display = 'none';
                    emptyState.style.display = 'flex';
                    currentChatId = null;
                    currentChatUserId = null;
                }
            }
        } catch (e) { showToast('Error deleting selected chats', 'error'); }
    });

    // ====================================================
    // 23. LOGOUT
    // ====================================================
    document.getElementById('logoutBtn').addEventListener('click', () => {
        localStorage.clear();
        window.location.href = 'index.html';
    });

    // ====================================================
    // 24. MOBILE BACK
    // ====================================================
    document.getElementById('mobileBackBtn').addEventListener('click', () => {
        document.getElementById('sidebar').style.removeProperty('display');
        document.getElementById('sidebar').style.display = '';
        // Remove inline display from chat-area so CSS media query takes over
        document.querySelector('.chat-area').style.removeProperty('display');
        document.querySelector('.chat-area').style.display = '';
        activeChat.style.display = 'none';
        emptyState.style.display = 'flex';
        document.getElementById('mobileBackBtn').style.display = 'none';
        currentChatUserId = null;
        currentChatId = null;
    });

    // Handle window resize (device rotation, etc.)
    window.addEventListener('resize', () => {
        const chatAreaEl = document.querySelector('.chat-area');
        const sidebarEl = document.getElementById('sidebar');
        const backBtn = document.getElementById('mobileBackBtn');
        const isMobile = window.innerWidth <= 768;
        const hasChatOpen = (currentChatUserId || currentChatId) && activeChat.style.display !== 'none';

        if (!isMobile) {
            // Desktop: both sidebar and chat area visible
            sidebarEl.style.removeProperty('display');
            chatAreaEl.style.removeProperty('display');
            backBtn.style.display = 'none';
        } else if (hasChatOpen) {
            // Mobile with open chat: hide sidebar, show chat area
            sidebarEl.style.display = 'none';
            chatAreaEl.style.display = 'flex';
            backBtn.style.display = 'flex';
        } else {
            // Mobile without open chat: show sidebar, hide chat area
            sidebarEl.style.removeProperty('display');
            chatAreaEl.style.removeProperty('display');
            backBtn.style.display = 'none';
        }
    });

    // ====================================================
    // 25. NEW CHAT BUTTON (show contacts tab)
    // ====================================================
    document.getElementById('newChatBtn').addEventListener('click', () => {
        switchTab('contacts');
        if (!contacts.length) fetchContacts();
    });

    // ====================================================
    // 26. HELPER (alias — already defined at top)
    // ====================================================
    // escapeHtml is defined at section 4 above

    // ====================================================
    // 27. BOOT
    // ====================================================
    async function fetchBlockedUsers() {
        try {
            const res = await fetch(`${API}/blockedUsers`, { headers: authHeaders() });
            const json = await res.json();
            if (json.users) {
                json.users.forEach(u => blockedUserIds.add(u.user_id));
            }
            // re-update UI if a chat is already open
            if (currentChatUserId) updateBlockUI();
        } catch (e) { console.error('Error fetching blocked users', e); }
    }
    
    async function checkAppLockInitial() {
        // Immediately show lock if localStorage says enabled (before API responds)
        if (localStorage.getItem('appLockEnabled') === 'true') {
            lockOverlay.style.display = 'flex';
        }
        try {
            const res = await fetch(`${API}/getmyprofile`, { headers: authHeaders() });
            if (!res.ok) return;
            const json = await res.json();
            isAppLockEnabled = !!json.is_app_lock_enabled;
            localStorage.setItem('appLockEnabled', isAppLockEnabled ? 'true' : 'false');
            if (isAppLockEnabled) {
                localStorage.setItem('appLockPinSet', 'true');
                lockOverlay.style.display = 'flex';
                document.getElementById('unlockPinInput').focus();
            } else {
                lockOverlay.style.display = 'none';
            }
        } catch (e) {
            console.warn('App lock check failed:', e);
        }
    }

    // ====================================================
    // 28. DISAPPEARING MESSAGES LOGIC
    // ====================================================
    document.getElementById('disappearingMessagesBtn').addEventListener('click', () => {
        disappearingModal.style.display = 'flex';
    });
    
    document.getElementById('closeDisappearingModal').addEventListener('click', () => {
        disappearingModal.style.display = 'none';
    });
    
    // Close modal on outside click
    disappearingModal.addEventListener('click', (e) => {
        if (e.target === disappearingModal) disappearingModal.style.display = 'none';
    });

    document.querySelectorAll('.duration-option').forEach(opt => {
        opt.addEventListener('click', async () => {
            const radio = opt.querySelector('input');
            const duration = parseInt(radio.value, 10);
            
            if (!currentChatId) return;
            
            try {
                const res = await fetch(`${API}/setDisappearingMessages`, {
                    method: 'POST',
                    headers: authHeaders({ 'Content-Type': 'application/json' }),
                    body: JSON.stringify({
                        id: currentChatId,
                        type: currentChatUserId ? 'user' : 'group',
                        duration: duration
                    })
                });
                const json = await res.json();
                if (res.ok) {
                    showToast('Disappearing messages updated', 'success');
                    disappearingModal.style.display = 'none';
                    // Note: WS event will update the local state/UI
                } else {
                    showToast(json.detail || 'Update failed', 'error');
                }
            } catch (e) {
                console.error(e);
                showToast('Network error', 'error');
            }
        });
    });

    fetchMyProfile();
    fetchBlockedUsers();
    fetchChatList();
    connectWebSocket();

    // ====================================================
    // 29. MESSAGE SEARCH LOGIC
    // ====================================================
    msgSearchBtn.addEventListener('click', () => {
        const isVisible = msgSearchBar.style.display !== 'none';
        msgSearchBar.style.display = isVisible ? 'none' : 'block';
        if (!isVisible) {
            msgSearchInput.focus();
        } else {
            resetMsgSearch();
        }
    });

    closeMsgSearchBtn.addEventListener('click', () => {
        msgSearchBar.style.display = 'none';
        resetMsgSearch();
    });

    clearMsgSearchBtn.addEventListener('click', () => {
        resetMsgSearch();
    });

    msgSearchInput.addEventListener('input', () => {
        applyMsgFilter();
    });

    msgSearchDate.addEventListener('change', () => {
        applyMsgFilter();
        // If date selected, try to scroll to the first message of that date
        if (msgSearchDate.value) {
            const dateStr = msgSearchDate.value;
            const messages = messagesContainer.querySelectorAll('.message, .message-sys');
            for (let el of messages) {
                if (el.dataset.timestamp && el.dataset.timestamp.startsWith(dateStr)) {
                    el.scrollIntoView({ behavior: 'smooth', block: 'center' });
                    break;
                }
            }
        }
    });

    function resetMsgSearch() {
        msgSearchInput.value = '';
        msgSearchDate.value = '';
        applyMsgFilter();
    }

    function applyMsgFilter() {
        const query = msgSearchInput.value.toLowerCase().trim();
        const dateQuery = msgSearchDate.value; // YYYY-MM-DD
        
        const messages = messagesContainer.querySelectorAll('.message, .message-sys');
        let visibleCount = 0;
        
        messages.forEach(el => {
            const textContent = el.querySelector('.message-text')?.textContent.toLowerCase() || '';
            const timestamp = el.dataset.timestamp || '';
            
            let matchesText = !query || textContent.includes(query);
            let matchesDate = !dateQuery || timestamp.startsWith(dateQuery);
            
            const isVisible = matchesText && matchesDate;
            el.style.display = isVisible ? 'flex' : 'none';
            if (isVisible) visibleCount++;
        });

        clearMsgSearchBtn.style.display = (query || dateQuery) ? 'flex' : 'none';
        
        // Show "No messages found" if all hidden
        let noResults = document.getElementById('msgSearchNoResults');
        if (visibleCount === 0 && (query || dateQuery)) {
            if (!noResults) {
                noResults = document.createElement('div');
                noResults.id = 'msgSearchNoResults';
                noResults.className = 'list-empty';
                noResults.innerHTML = 'No messages matching your search';
                messagesContainer.appendChild(noResults);
            }
            noResults.style.display = 'block';
        } else if (noResults) {
            noResults.style.display = 'none';
        }
    }

    // Wrap the reset in a global way when changing chats
    const originalOpenChat = openChat;
    openChat = function(...args) {
        msgSearchBar.style.display = 'none';
        resetMsgSearch();
        originalOpenChat.apply(this, args);
    };

    const originalOpenGroupChat = openGroupChat;
    openGroupChat = function(...args) {
        msgSearchBar.style.display = 'none';
        resetMsgSearch();
        originalOpenGroupChat.apply(this, args);
    };
});
