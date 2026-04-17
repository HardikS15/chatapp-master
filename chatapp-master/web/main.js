document.addEventListener('DOMContentLoaded', () => {
    // --- Elements ---
    const themeToggle = document.getElementById('themeToggle');
    const moonIcon = document.getElementById('moonIcon');
    const sunIcon = document.getElementById('sunIcon');
    const root = document.documentElement;
    
    // Forms & Containers
    const mobileFormContainer = document.getElementById('mobileFormContainer');
    const otpFormContainer = document.getElementById('otpFormContainer');
    const qrFormContainer = document.getElementById('qrFormContainer');
    const successContainer = document.getElementById('successContainer');
    
    // Inputs
    const mobileInput = document.getElementById('mobileInput');
    const otpInputs = document.querySelectorAll('.otp-box');
    const apiUrlInput = document.getElementById('apiUrlInput');
    
    // Buttons & Links
    const sendOtpBtn = document.getElementById('sendOtpBtn');
    const verifyOtpBtn = document.getElementById('verifyOtpBtn');
    const backToMobileBtn = document.getElementById('backToMobileBtn');
    const switchToQrBtn = document.getElementById('switchToQrBtn');
    const switchToMobileBtn = document.getElementById('switchToMobileBtn');
    
    // Displays & Errors
    const displayMobile = document.getElementById('displayMobile');
    const mobileError = document.getElementById('mobileError');
    const otpError = document.getElementById('otpError');
    
    // Loaders & Images
    const mobileLoader = document.getElementById('mobileLoader');
    const otpLoader = document.getElementById('otpLoader');
    const qrLoader = document.getElementById('qrLoader');
    const qrImage = document.getElementById('qrImage');
    const qrWrapper = qrImage ? qrImage.closest('.qr-wrapper') : null;

    // State
    let currentMobile = '';
    let qrWs = null;

    // --- Theme Handling ---
    const savedTheme = localStorage.getItem('theme') || 'light';
    root.setAttribute('data-theme', savedTheme);
    updateThemeIcons(savedTheme);

    themeToggle.addEventListener('click', () => {
        const currentTheme = root.getAttribute('data-theme');
        const newTheme = currentTheme === 'light' ? 'dark' : 'light';
        
        root.setAttribute('data-theme', newTheme);
        localStorage.setItem('theme', newTheme);
        updateThemeIcons(newTheme);
    });

    function updateThemeIcons(theme) {
        if (theme === 'dark') {
            moonIcon.style.display = 'none';
            sunIcon.style.display = 'block';
        } else {
            moonIcon.style.display = 'block';
            sunIcon.style.display = 'none';
        }
    }

    // --- Utility Functions ---
    function showError(element, message) {
        element.textContent = message;
        element.classList.add('visible');
    }

    function hideError(element) {
        element.classList.remove('visible');
    }

    function switchContainer(hideContainer, showContainer) {
        hideContainer.classList.remove('active');
        hideContainer.classList.add('exit');
        
        setTimeout(() => {
            hideContainer.classList.remove('exit');
            // Give a tiny delay before showing the new container for smooth transition
            setTimeout(() => {
                showContainer.classList.add('active');
            }, 50);
        }, 400); // Matches CSS transition duration
    }

    // --- Format & Validation ---
    mobileInput.addEventListener('input', (e) => {
        // Only allow numbers
        e.target.value = e.target.value.replace(/[^0-9]/g, '').slice(0, 10);
        hideError(mobileError);
    });

    // --- OTP Input Handling ---
    otpInputs.forEach((input, index) => {
        input.addEventListener('input', (e) => {
            // Only allow numbers
            e.target.value = e.target.value.replace(/[^0-9]/g, '');
            hideError(otpError);
            
            // Auto focus next input
            if (e.target.value !== '' && index < otpInputs.length - 1) {
                otpInputs[index + 1].focus();
            }
        });

        input.addEventListener('keydown', (e) => {
            // Backspace handling
            if (e.key === 'Backspace') {
                if (e.target.value === '' && index > 0) {
                    otpInputs[index - 1].focus();
                } else {
                    e.target.value = ''; // clear current
                    hideError(otpError);
                }
            } else if (e.key === 'ArrowLeft' && index > 0) {
                otpInputs[index - 1].focus();
            } else if (e.key === 'ArrowRight' && index < otpInputs.length - 1) {
                otpInputs[index + 1].focus();
            } else if (e.key === 'Enter') {
                e.preventDefault();
                // If all filled, submit
                const fullOtp = Array.from(otpInputs).map(inp => inp.value).join('');
                if (fullOtp.length === 6) {
                    verifyOtpBtn.click();
                }
            }
        });

        // Paste handling
        input.addEventListener('paste', (e) => {
            e.preventDefault();
            const pastedData = (e.clipboardData || window.clipboardData).getData('text');
            const numericData = pastedData.replace(/[^0-9]/g, '').slice(0, 6);
            
            if (numericData) {
                const digits = numericData.split('');
                digits.forEach((digit, i) => {
                    if (index + i < otpInputs.length) {
                        otpInputs[index + i].value = digit;
                    }
                });
                
                // Focus the next empty input or the last one
                const nextEmptyIndex = Math.min(index + digits.length, otpInputs.length - 1);
                otpInputs[nextEmptyIndex].focus();
            }
        });
    });

    // --- Form Submissions ---
    
    // 1. Send OTP Form
    document.getElementById('mobileForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const mobileNum = mobileInput.value;
        const apiUrl = apiUrlInput.value.replace(/\/$/, ''); // Remove trailing slash
        
        if (mobileNum.length !== 10) {
            showError(mobileError, 'Please enter a valid 10-digit mobile number.');
            return;
        }

        // Set Loading State
        sendOtpBtn.classList.add('loading');
        sendOtpBtn.disabled = true;
        hideError(mobileError);

        try {
            const response = await fetch(`${apiUrl}/auth`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ mobile: parseInt(mobileNum, 10) })
            });

            const data = await response.json();

            if (response.ok) {
                // Success
                currentMobile = mobileNum;
                displayMobile.textContent = `+91 ${mobileNum.slice(0, 5)} ${mobileNum.slice(5)}`;
                
                // Switch to OTP View
                switchContainer(mobileFormContainer, otpFormContainer);
                
                // Focus first OTP input after transition
                setTimeout(() => {
                    otpInputs[0].focus();
                }, 450);
                
            } else {
                // Error from server
                showError(mobileError, data.detail || data.message || 'Failed to send OTP. Please try again.');
            }
        } catch (error) {
            console.error('Error sending OTP:', error);
            showError(mobileError, 'Network error. Please check your connection and API URL.');
        } finally {
            sendOtpBtn.classList.remove('loading');
            sendOtpBtn.disabled = false;
        }
    });

    // 2. Verify OTP Form
    document.getElementById('otpForm').addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const apiUrl = apiUrlInput.value.replace(/\/$/, '');
        const otpCode = Array.from(otpInputs).map(inp => inp.value).join('');
        
        if (otpCode.length !== 6) {
            showError(otpError, 'Please enter a valid 6-digit OTP.');
            return;
        }

        // Set Loading State
        verifyOtpBtn.classList.add('loading');
        verifyOtpBtn.disabled = true;
        hideError(otpError);

        try {
            const response = await fetch(`${apiUrl}/otpVerify`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ 
                    mobile: parseInt(currentMobile, 10),
                    otp: otpCode
                })
            });

            const data = await response.json();

            if (response.ok) {
                // Login Success
                
                // Save token to localStorage for authenticated requests later
                localStorage.setItem('chatToken', data.token);
                localStorage.setItem('chatUserId', data.user_id);
                localStorage.setItem('chatMobile', data.mobile);
                
                // Switch to Success View
                switchContainer(otpFormContainer, successContainer);
                
                // Here is where you would redirect to the actual chat interface
                        setTimeout(() => {
                                    window.location.href = 'chat.html';
                        }, 2000);
            } else {
                // OTP Error
                showError(otpError, data.detail || 'Invalid OTP entered. Try again.');
                // Clear inputs on error
                otpInputs.forEach(inp => inp.value = '');
                otpInputs[0].focus();
            }
        } catch (error) {
            console.error('Error verifying OTP:', error);
            showError(otpError, 'Network error. Please try again.');
        } finally {
            verifyOtpBtn.classList.remove('loading');
            verifyOtpBtn.disabled = false;
        }
    });

    // --- Back Navigation ---
    backToMobileBtn.addEventListener('click', (e) => {
        e.preventDefault();
        // Clear OTP inputs and errors
        otpInputs.forEach(inp => inp.value = '');
        hideError(otpError);
        
        // Switch back
        switchContainer(otpFormContainer, mobileFormContainer);
        
        // Focus mobile input
        setTimeout(() => {
            mobileInput.focus();
        }, 450);
    });

    // --- QR Login Logic ---
    let isQrActive = false;
    
    async function loadQRCode() {
        if (!isQrActive) return; // Prevent multiple loads if toggled
        
        qrLoader.style.display = 'block';
        qrImage.style.display = 'none';
        if (qrWrapper) qrWrapper.classList.remove('loaded');
        
        const apiUrl = apiUrlInput.value.replace(/\/$/, '');
        
        // --- Device Detection ---
        const ua = navigator.userAgent;
        let os = "Unknown OS";
        if (ua.indexOf("Win") != -1) os = "Windows";
        else if (ua.indexOf("Mac") != -1) os = "MacOS";
        else if (ua.indexOf("Linux") != -1) os = "Linux";
        else if (ua.indexOf("Android") != -1) os = "Android";
        else if (ua.indexOf("like Mac") != -1) os = "iOS";
        
        let browser = "Unknown Browser";
        if (ua.indexOf("Chrome") != -1) browser = "Chrome";
        else if (ua.indexOf("Firefox") != -1) browser = "Firefox";
        else if (ua.indexOf("Safari") != -1) browser = "Safari";
        else if (ua.indexOf("Edge") != -1) browser = "Edge";
        
        try {
            const response = await fetch(`${apiUrl}/generateqr?os=${os}&browser=${browser}`);
            if (!response.ok) throw new Error("Failed to load QR");
            
            const sessionId = response.headers.get('X-QR-Session-ID');
            const blob = await response.blob();
            const imgUrl = URL.createObjectURL(blob);
            
            if (qrImage.src && qrImage.src.startsWith('blob:')) {
                URL.revokeObjectURL(qrImage.src);
            }
            
            qrImage.src = imgUrl;
            qrImage.style.display = 'block';
            qrLoader.style.display = 'none';
            if (qrWrapper) qrWrapper.classList.add('loaded');
            
            connectQRWebSocket(sessionId);
        } catch (err) {
            console.error(err);
            // Optionally retry or show error
            setTimeout(loadQRCode, 3000); // Retry after 3s
        }
    }
    
    function connectQRWebSocket(sessionId) {
        if (qrWs) {
            qrWs.close();
        }
        
        const apiUrl = apiUrlInput.value.replace(/\/$/, '');
        let wsUrl;
        if (apiUrl.startsWith('https://')) {
            wsUrl = apiUrl.replace('https://', 'wss://') + `/ws/qr/${sessionId}`;
        } else {
            wsUrl = apiUrl.replace('http://', 'ws://') + `/ws/qr/${sessionId}`;
        }
        
        qrWs = new WebSocket(wsUrl);
        
        qrWs.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (data.type === 'qr_login_success') {
                // Save token and navigate
                localStorage.setItem('chatToken', data.token);
                localStorage.setItem('chatUserId', data.user_id);
                localStorage.setItem('chatMobile', data.mobile);
                localStorage.setItem('chatName', data.name);
                localStorage.setItem('qrSessionId', sessionId); // Store QR Session ID
                
                switchContainer(qrFormContainer, successContainer);
                setTimeout(() => {
                    window.location.href = 'chat.html';
                }, 2000);
            } else if (data.type === 'force_logout') {
                // If logged out from mobile while waiting on QR screen (rare but possible)
                localStorage.removeItem('chatToken');
                window.location.reload();
            } else if (data.type === 'ping') {
                qrWs.send(JSON.stringify({type: 'pong'}));
            }
        };
        
        qrWs.onclose = () => {
            // Reconnect logic or reload QR if it closed unexpectedly and user is still on QR page
            if (isQrActive && !qrFormContainer.classList.contains('exit')) {
                // If the connection drops, wait a bit and fetch a new QR
                setTimeout(() => { if(isQrActive) loadQRCode(); }, 2000);
            }
        };
    }
    
    switchToQrBtn.addEventListener('click', (e) => {
        e.preventDefault();
        isQrActive = true;
        switchContainer(mobileFormContainer, qrFormContainer);
        loadQRCode();
    });
    
    switchToMobileBtn.addEventListener('click', (e) => {
        e.preventDefault();
        isQrActive = false;
        if (qrWs) {
            qrWs.close();
            qrWs = null;
        }
        switchContainer(qrFormContainer, mobileFormContainer);
        setTimeout(() => {
            mobileInput.focus();
        }, 450);
    });

    // Trigger QR mode by default on load
    setTimeout(() => {
        switchToQrBtn.click();
    }, 100);
});
