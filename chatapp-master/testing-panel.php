<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Chat App - WebSocket Testing Panel</title>
    <style>
        body { font-family: Arial, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; background-color: #f5f5f5; }
        .container { display: flex; gap: 20px; }
        .panel { background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .left-panel { flex: 1; }
        .right-panel { flex: 2; display: flex; flex-direction: column; }
        .form-group { margin-bottom: 15px; }
        label { display: block; margin-bottom: 5px; font-weight: bold; }
        input, select, textarea { width: 100%; padding: 8px; border: 1px solid #ccc; border-radius: 4px; box-sizing: border-box; }
        button { background-color: #4CAF50; color: white; padding: 10px 15px; border: none; border-radius: 4px; cursor: pointer; width: 100%; }
        button:hover { background-color: #45a049; }
        button.danger { background-color: #f44336; }
        button.danger:hover { background-color: #d32f2f; }
        .status { padding: 10px; margin-bottom: 15px; border-radius: 4px; font-weight: bold; }
        .status.disconnected { background-color: #ffebee; color: #c62828; }
        .status.connected { background-color: #e8f5e9; color: #2e7d32; }
        #logs { flex: 1; min-height: 400px; max-height: 600px; overflow-y: auto; background: #1e1e1e; color: #00ff00; padding: 10px; font-family: monospace; border-radius: 4px; }
        .log-entry { margin-bottom: 5px; border-bottom: 1px solid #333; padding-bottom: 5px; }
        .log-sys { color: #888; }
        .log-err { color: #ff5555; }
        .log-recv { color: #55ffff; }
        .log-send { color: #ffff55; }
        .controls-row { display: flex; gap: 10px; margin-top: 10px; }
        .controls-row > * { flex: 1; }
        .tabs { display: flex; margin-bottom: 15px; border-bottom: 1px solid #ccc; }
        .tab { padding: 10px 20px; cursor: pointer; border: 1px solid transparent; border-bottom: none; }
        .tab.active { background: white; border-color: #ccc; border-top-left-radius: 4px; border-top-right-radius: 4px; border-bottom: 1px solid white; margin-bottom: -1px; font-weight: bold; }
        .tab-content { display: none; }
        .tab-content.active { display: block; }
    </style>
</head>
<body>

    <h1>Chat App - WebSocket Testing Panel</h1>
    
    <div class="container">
        <!-- Left Panel: Settings & Connection -->
        <div class="panel left-panel">
            <div id="connection-status" class="status disconnected">Status: Disconnected</div>
            
            <div class="form-group">
                <label for="ws-url">WebSocket URL:</label>
                <!-- Pre-filled with the direct IP/Port which bypasses Apache proxy issues -->
                <input type="text" id="ws-url" value="ws://163.61.38.78:8800/ws">
                <small>Use ws://163.61.38.78:8800/ws to bypass Apache proxy issues</small>
            </div>
            
            <div class="form-group">
                <label for="jwt-token">Your JWT Token:</label>
                <textarea id="jwt-token" rows="4" placeholder="Paste your eyJ... token here"></textarea>
            </div>
            
            <div class="controls-row">
                <button id="btn-connect">Connect</button>
                <button id="btn-disconnect" class="danger" disabled>Disconnect</button>
            </div>

            <hr style="margin: 20px 0;">
            
            <h3>API Testing (Requires Token)</h3>
            
            <div class="tabs">
                <div class="tab active" onclick="switchTab('tab-msg')">Send Msg</div>
                <div class="tab" onclick="switchTab('tab-group')">Group</div>
            </div>
            
            <!-- Send Message Tab -->
            <div id="tab-msg" class="tab-content active">
                <div class="form-group">
                    <label>Receiver Type:</label>
                    <select id="msg-type">
                        <option value="user">User (Mobile No)</option>
                        <option value="group">Group (Group ID)</option>
                    </select>
                </div>
                
                <div class="form-group" id="user-input-group">
                    <label>Receiver Mobile No:</label>
                    <input type="text" id="msg-mobile" placeholder="e.g. 9876543210">
                </div>
                
                <div class="form-group" id="group-input-group" style="display:none;">
                    <label>Receiver Group ID:</label>
                    <input type="number" id="msg-group-id" placeholder="e.g. 1">
                </div>
                
                <div class="form-group">
                    <label>Message Content:</label>
                    <textarea id="msg-content" rows="3" placeholder="Type message here..."></textarea>
                </div>
                
                <button id="btn-send-api">Send via API (/sendMessage)</button>
                
                <hr style="margin: 15px 0;">
                
                <div class="form-group">
                    <label>WS Raw Message (JSON):</label>
                    <textarea id="ws-raw-msg" rows="3">{"type":"ping"}</textarea>
                </div>
                <button id="btn-send-ws" style="background-color:#2196F3;">Send via WebSocket</button>
            </div>
            
            <!-- Group Tab -->
            <div id="tab-group" class="tab-content">
                <div class="form-group">
                    <label>Group Name:</label>
                    <input type="text" id="grp-name" placeholder="Test Group">
                </div>
                <div class="form-group">
                    <label>Members (Comma separated User IDs):</label>
                    <input type="text" id="grp-users" placeholder="e.g. 5, 7, 9">
                </div>
                <div class="form-group">
                    <label>Group Profile Picture:</label>
                    <input type="file" id="grp-file" accept="image/*">
                </div>
                <button id="btn-create-group">Create Group</button>
                
                <hr style="margin: 15px 0;">
                
                <div class="form-group">
                    <label>Group ID to add mobile to:</label>
                    <input type="number" id="add-grp-id">
                </div>
                <div class="form-group">
                    <label>Mobile Numbers (Comma separated):</label>
                    <input type="text" id="add-grp-mobiles" placeholder="e.g. 9876543210, 9988776655">
                </div>
                <button id="btn-add-member">Add Members by Mobile</button>
            </div>
        </div>
        
        <!-- Right Panel: Logs -->
        <div class="panel right-panel">
            <h3>Console Logs</h3>
            <div class="controls-row" style="margin-bottom: 10px;">
                <button id="btn-clear-logs" style="width: auto;">Clear Logs</button>
            </div>
            <div id="logs"></div>
        </div>
    </div>

    <script>
        let ws = null;
        const statusEl = document.getElementById('connection-status');
        const logsEl = document.getElementById('logs');
        // Base API URL (using direct port to avoid Apache issues)
        const baseUrl = 'http://163.61.38.78:8800'; 

        function log(message, type = 'sys') {
            const time = new Date().toLocaleTimeString();
            const div = document.createElement('div');
            div.className = `log-entry log-${type}`;
            div.textContent = `[${time}] ${message}`;
            logsEl.appendChild(div);
            logsEl.scrollTop = logsEl.scrollHeight;
        }

        function switchTab(tabId) {
            document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
            document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
            event.target.classList.add('active');
            document.getElementById(tabId).classList.add('active');
        }

        document.getElementById('msg-type').addEventListener('change', (e) => {
            if (e.target.value === 'user') {
                document.getElementById('user-input-group').style.display = 'block';
                document.getElementById('group-input-group').style.display = 'none';
            } else {
                document.getElementById('user-input-group').style.display = 'none';
                document.getElementById('group-input-group').style.display = 'block';
            }
        });

        document.getElementById('btn-clear-logs').addEventListener('click', () => {
            logsEl.innerHTML = '';
            log('Logs cleared.');
        });

        // WEBSOCKET CONNECTION
        document.getElementById('btn-connect').addEventListener('click', () => {
            const baseUrlWS = document.getElementById('ws-url').value.trim();
            const token = document.getElementById('jwt-token').value.trim();
            
            if (!token) {
                log('Error: Please enter your JWT token first!', 'err');
                return;
            }

            const wsUrl = `${baseUrlWS}?token=${token}`;
            log(`Connecting to ${wsUrl}...`);

            try {
                ws = new WebSocket(wsUrl);

                ws.onopen = () => {
                    statusEl.textContent = 'Status: Connected';
                    statusEl.className = 'status connected';
                    document.getElementById('btn-connect').disabled = true;
                    document.getElementById('btn-disconnect').disabled = false;
                    log('WebSocket connection opened successfully.', 'sys');
                };

                ws.onmessage = (event) => {
                    try {
                        const data = JSON.parse(event.data);
                        log(`Received: ${JSON.stringify(data, null, 2)}`, 'recv');
                    } catch (e) {
                        log(`Received (Text): ${event.data}`, 'recv');
                    }
                };

                ws.onclose = (event) => {
                    statusEl.textContent = 'Status: Disconnected';
                    statusEl.className = 'status disconnected';
                    document.getElementById('btn-connect').disabled = false;
                    document.getElementById('btn-disconnect').disabled = true;
                    ws = null;
                    if (event.wasClean) {
                        log(`WebSocket connection closed cleanly, code=${event.code}, reason=${event.reason}`, 'sys');
                    } else {
                        log('WebSocket connection died / abruptly closed.', 'err');
                    }
                };

                ws.onerror = (error) => {
                    log(`WebSocket Error! Make sure the URL is correct and server is running.`, 'err');
                    console.error('WebSocket Error:', error);
                };
            } catch (err) {
                log(`Failed to create WebSocket: ${err.message}`, 'err');
            }
        });

        document.getElementById('btn-disconnect').addEventListener('click', () => {
            if (ws) {
                ws.close();
                log('Disconnecting...', 'sys');
            }
        });

        document.getElementById('btn-send-ws').addEventListener('click', () => {
            if (!ws || ws.readyState !== WebSocket.OPEN) {
                log('Error: WebSocket is not connected.', 'err');
                return;
            }
            const rawMsg = document.getElementById('ws-raw-msg').value;
            try {
                // Validate JSON before sending
                JSON.parse(rawMsg);
                ws.send(rawMsg);
                log(`Sent via WS: ${rawMsg}`, 'send');
            } catch (e) {
                log(`Error: Invalid JSON format. ${e.message}`, 'err');
            }
        });

        // API CALLS HELPER
        async function callApi(endpoint, bodyData) {
            const token = document.getElementById('jwt-token').value.trim();
            if (!token) {
                log('Error: Please enter your JWT token.', 'err');
                return;
            }

            const url = `${baseUrl}${endpoint}`;
            log(`Calling API: POST ${url}`, 'send');
            
            try {
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                        'Authorization': `Bearer ${token}`
                    },
                    body: JSON.stringify(bodyData)
                });
                
                const data = await response.json();
                
                if (response.ok) {
                    log(`API Success: ${JSON.stringify(data, null, 2)}`, 'recv');
                } else {
                    log(`API Error (${response.status}): ${JSON.stringify(data)}`, 'err');
                }
            } catch (err) {
                log(`Fetch Error: ${err.message}`, 'err');
            }
        }

        // SEND MESSAGE VIA API
        document.getElementById('btn-send-api').addEventListener('click', () => {
            const rcvType = document.getElementById('msg-type').value;
            const content = document.getElementById('msg-content').value;
            
            const payload = {
                content: content,
                messageType: "text",
                receiverType: rcvType
            };
            
            if (rcvType === 'user') {
                const mobileStr = document.getElementById('msg-mobile').value.trim();
                if(!mobileStr) { log('Error: Enter Receiver Mobile', 'err'); return; }
                payload.receiverMobile = parseInt(mobileStr);
            } else {
                const groupIdStr = document.getElementById('msg-group-id').value.trim();
                if(!groupIdStr) { log('Error: Enter Group ID', 'err'); return; }
                payload.groupId = parseInt(groupIdStr);
            }
            
            callApi('/sendMessage', payload);
        });

        // CREATE GROUP VIA API
        document.getElementById('btn-create-group').addEventListener('click', async () => {
            const name = document.getElementById('grp-name').value.trim();
            const usersStr = document.getElementById('grp-users').value.trim();
            const fileInput = document.getElementById('grp-file');
            
            const token = document.getElementById('jwt-token').value.trim();
            if (!token) { log('Error: Need token', 'err'); return; }
            
            let userId = 1;
            try {
                const payload = JSON.parse(atob(token.split('.')[1]));
                userId = payload.id;
            } catch(e) {}
            
            const formData = new FormData();
            formData.append('groupName', name || "Test Group");
            formData.append('createdBy', userId);
            formData.append('users', usersStr);
            formData.append('disappearing_duration', 0);
            
            if (fileInput.files.length > 0) {
                formData.append('profile_picture', fileInput.files[0]);
            }
            
            const url = `${baseUrl}/createGroup`;
            log(`Calling API (Multipart): POST ${url}`, 'send');
            
            try {
                const response = await fetch(url, {
                    method: 'POST',
                    headers: {
                        'Authorization': `Bearer ${token}`
                        // Note: Don't set Content-Type, browser will set it with boundary
                    },
                    body: formData
                });
                
                const data = await response.json();
                
                if (response.ok) {
                    log(`API Success: ${JSON.stringify(data, null, 2)}`, 'recv');
                } else {
                    log(`API Error (${response.status}): ${JSON.stringify(data)}`, 'err');
                }
            } catch (err) {
                log(`Fetch Error: ${err.message}`, 'err');
            }
        });

        // ADD MEMBER BY MOBILE
        document.getElementById('btn-add-member').addEventListener('click', () => {
            const groupId = document.getElementById('add-grp-id').value.trim();
            const mobilesStr = document.getElementById('add-grp-mobiles').value.trim();
            
            if (!groupId) { log('Error: Need Group ID', 'err'); return; }
            
            let mobiles = [];
            if (mobilesStr) {
                mobiles = mobilesStr.split(',').map(s => parseInt(s.trim())).filter(n => !isNaN(n));
            }
            
            if (mobiles.length === 0) { log('Error: Need valid mobile numbers', 'err'); return; }
            
            callApi('/addGroupMemberByMobile', {
                groupId: parseInt(groupId),
                mobileNumbers: mobiles
            });
        });
    </script>
</body>
</html>
