document.addEventListener('DOMContentLoaded', () => {
    const recordButton = document.getElementById('recordButton');
    const endButton = document.getElementById('endButton');
    const callStatus = document.getElementById('callStatus');
    const chatBox = document.getElementById('chat-box');

    let mediaRecorder;
    let audioChunks = [];
    let isRecording = false;

    recordButton.addEventListener('click', async () => {
        if (!isRecording) {
            await startRecording();
        } else {
            stopRecording();
        }
    });

    endButton.addEventListener('click', () => {
        endSession();
    });

    async function startRecording() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            mediaRecorder = new MediaRecorder(stream);
            audioChunks = [];

            mediaRecorder.ondataavailable = (event) => {
                audioChunks.push(event.data);
            };

            mediaRecorder.onstop = async () => {
                const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
                await processAudio(audioBlob);
            };

            mediaRecorder.start();
            isRecording = true;
            
            recordButton.innerHTML = '<i class="fas fa-stop"></i><span>Stop Recording</span>';
            recordButton.className = 'main-button recording';
            callStatus.textContent = 'Recording...';
            
        } catch (err) {
            console.error('Error accessing microphone:', err);
            alert('Could not access microphone. Please check your permissions.');
        }
    }

    function stopRecording() {
        if (mediaRecorder && isRecording) {
            mediaRecorder.stop();
            mediaRecorder.stream.getTracks().forEach(track => track.stop());
            isRecording = false;
            
            recordButton.innerHTML = '<i class="fas fa-microphone"></i><span>Start Recording</span>';
            recordButton.className = 'main-button';
            callStatus.textContent = 'Processing...';
        }
    }

    async function processAudio(audioBlob) {
        const formData = new FormData();
        formData.append('audio', audioBlob);

        try {
            const sttResponse = await fetch('/transcribe', {
                method: 'POST',
                body: formData
            });
            
            const sttData = await sttResponse.json();
            const userText = sttData.text;

            addMessage(userText, 'user');
            callStatus.textContent = 'Thinking...';
            
            const agentResponse = await fetch('/agent-handler', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ text: userText })
            });
            
            const agentData = await agentResponse.json();
            const botResponse = agentData.response;

            addMessage(botResponse, 'bot');
            callStatus.textContent = 'Speaking...';

            try {
                const ttsResponse = await fetch('/tts', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ text: botResponse })
                });

                if (ttsResponse.ok) {
                    const audioBlob = await ttsResponse.blob();
                    const audioUrl = URL.createObjectURL(audioBlob);
                    const audio = new Audio(audioUrl);
                    audio.play();

                    audio.onended = () => {
                        callStatus.textContent = 'Ready to record';
                    };
                } else {
                    callStatus.textContent = 'Ready to record';
                }
            } catch (error) {
                callStatus.textContent = 'Ready to record';
            }

        } catch (err) {
            console.error('Error:', err);
            callStatus.textContent = 'Error - Try again';
            addMessage("Sorry, something went wrong. Please try again.", 'bot');
        }
    }
    
    function addMessage(text, sender) {
        const welcomeScreen = chatBox.querySelector('.welcome-screen');
        if (welcomeScreen) welcomeScreen.remove();

        const div = document.createElement('div');
        div.className = `chat-bubble ${sender === 'user' ? 'user-bubble' : 'bot-bubble'}`;
        
        if (text.includes('http')) {
            div.innerHTML = text.replace(/(https?:\/\/[^\s]+)/gi, 
                '<a href="$1" target="_blank" style="color: #00d2d3; text-decoration: underline;">$1</a>');
        } else {
            div.textContent = text;
        }
        
        chatBox.appendChild(div);
        chatBox.scrollTop = chatBox.scrollHeight;
    }

    function endSession() {
        // Stop recording if active
        if (isRecording && mediaRecorder) {
            mediaRecorder.stop();
            mediaRecorder.stream.getTracks().forEach(track => track.stop());
            isRecording = false;
        }

        // Reset UI
        recordButton.innerHTML = '<i class="fas fa-microphone"></i><span>Start Recording</span>';
        recordButton.className = 'main-button';
        callStatus.textContent = 'Ready to record';

        // Clear chat
        chatBox.innerHTML = `
            <div class="welcome-screen">
                <div class="welcome-avatar">
                    <i class="fas fa-utensils"></i>
                </div>
                <h3>Welcome!</h3>
                <p>I can help you with:</p>
                <div class="features">
                    <span><i class="fas fa-shopping-cart"></i> Orders</span>
                    <span><i class="fas fa-list"></i> Menu</span>
                    <span><i class="fas fa-info"></i> Info</span>
                </div>
            </div>
        `;

        // Reset session on server
        fetch('/reset-session', { method: 'POST' }).catch(() => {});
    }
});