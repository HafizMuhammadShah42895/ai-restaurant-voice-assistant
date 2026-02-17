import os
import requests
from flask import Blueprint, request, jsonify, render_template, current_app

bp = Blueprint('voice', __name__)

GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
CARTESIA_API_KEY = os.environ.get("CARTESIA_API_KEY")

@bp.route('/voice-assistant')
def voice_assistant():
    return render_template('voice_assistant.html')

@bp.route('/test-json')
def test_json():
    from flask import Response
    import json
    return Response(
        json.dumps({"message": "Test successful"}),
        status=200,
        mimetype='application/json'
    )

from werkzeug.utils import secure_filename
from app.rag.ingest import replace_all_documents, clear_all_uploads, clear_vector_store

@bp.route('/upload-documents', methods=['GET', 'POST'])
def upload_documents():
    if request.method == 'POST':
        if 'files' not in request.files:
            return jsonify({"error": "No files part"}), 400
        
        files = request.files.getlist('files')
        saved_paths = []
        upload_folder = os.path.join(current_app.root_path, '..', 'uploads')
        
        if not os.path.exists(upload_folder):
            os.makedirs(upload_folder)
            
        for file in files:
            if file.filename == '':
                continue
            if file and file.filename.endswith('.pdf'):
                filename = secure_filename(file.filename)
                filepath = os.path.join(upload_folder, filename)
                file.save(filepath)
                saved_paths.append(filepath)
        
        if not saved_paths:
            return jsonify({"error": "No valid PDF files uploaded"}), 400
            
        try:
            # Clear vector store first
            clear_vector_store()
            
            # Process new documents
            from app.rag.ingest import ingest_documents
            result = ingest_documents(saved_paths)
            
            # Copy files to static/uploads folder
            static_upload_folder = os.path.join(current_app.root_path, 'static', 'uploads')
            if not os.path.exists(static_upload_folder):
                os.makedirs(static_upload_folder)
                
            import shutil
            for filepath in saved_paths:
                filename = os.path.basename(filepath)
                shutil.copy2(filepath, os.path.join(static_upload_folder, filename))
            
            return jsonify({"message": f"Documents uploaded successfully. {result}"}), 200
        except Exception as e:
            print(f"Upload error: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({"error": f"Document upload failed: {str(e)}"}), 500
        
    return render_template('upload_documents.html')

@bp.route('/delete-documents')
def delete_documents_page():
    return render_template('delete_documents.html')

@bp.route('/delete-all-documents', methods=['POST'])
def delete_all_documents():
    try:
        from app.rag.ingest import clear_vector_store, clear_all_uploads
        
        # Clear vector store (AI memory)
        vector_result = clear_vector_store()
        
        # Clear both upload folders
        uploads_result = clear_all_uploads()
        
        return jsonify({
            "message": f"All documents deleted successfully. {vector_result} {uploads_result}"
        }), 200
    except Exception as e:
        print(f"Delete error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": f"Delete failed: {str(e)}"}), 500

@bp.route('/transcribe', methods=['POST'])
def transcribe():
    if 'audio' not in request.files:
        return jsonify({"error": "No audio file provided"}), 400
        
    audio_file = request.files['audio']
    
    # Save temporarily
    temp_path = "temp_audio.webm"
    audio_file.save(temp_path)
    
    try:
        # Use Groq API for Whisper
        with open(temp_path, "rb") as file:
            files = {"file": (temp_path, file, "audio/webm")}
            data = {"model": "whisper-large-v3"}
            headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}
            
            response = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers=headers,
                files=files,
                data=data
            )
            
        if response.status_code == 200:
            text = response.json().get('text', '')
            return jsonify({"text": text})
        else:
            return jsonify({"error": f"Groq Error: {response.text}"}), 500
            
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

@bp.route('/agent-handler', methods=['POST'])
def agent_handler():
    data = request.json
    user_text = data.get('text')
    
    from langchain_core.messages import HumanMessage
    
    if not user_text:
        return jsonify({"error": "No text provided"}), 400
        
    try:
        # Lazy import to avoid circular dependency
        from app.agents.graph import app_graph
        
        inputs = {"messages": [HumanMessage(content=user_text)]}
        result = app_graph.invoke(inputs)
        
        # Get the last message content
        response_text = result['messages'][-1].content
        
        return jsonify({"response": response_text})
    except Exception as e:
        print(f"Agent Error: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"response": "Sorry, something went wrong."}), 200

@bp.route('/reset-session', methods=['POST'])
def reset_session():
    """Reset conversation state when user ends call"""
    try:
        from flask import session
        from app.agents.tools import reset_order_state
        
        # Clear conversation state
        if 'conversation_state' in session:
            session.pop('conversation_state')
        
        # Reset order state
        reset_order_state()
        
        return jsonify({"message": "Session reset successfully"}), 200
    except Exception as e:
        print(f"Session reset error: {e}")
        return jsonify({"error": str(e)}), 500

@bp.route('/tts', methods=['POST'])
def tts():
    data = request.json
    text = data.get('text')
    
    if not text:
        return jsonify({"error": "No text provided"}), 400
        
    # Use Cartesia API
    # Sonic English model ID: 694f9389-12c6-498e-9a4d-76059e4da72a (Example, check docs for latest)
    # Using a generic voice ID for now
    
    url = "https://api.cartesia.ai/tts/bytes"
    headers = {
        "Cartesia-Version": "2024-06-10",
        "X-API-Key": CARTESIA_API_KEY,
        "Content-Type": "application/json"
    }
    payload = {
        "model_id": "sonic-english",
        "transcript": text,
        "voice": {
            "mode": "id",
            "id": "79a125e8-cd45-4c13-8a67-188112f4dd22" # Faster voice
        },
        "output_format": {
            "container": "wav",
            "encoding": "pcm_s16le",
            "sample_rate": 22050
        }
    }
    
    response = requests.post(url, headers=headers, json=payload, timeout=15)
    
    try:
        if response.status_code == 200:
            # Return audio bytes
            return response.content, 200, {'Content-Type': 'audio/wav'}
        else:
            print(f"Cartesia TTS Error: {response.status_code} - {response.text}")
            return jsonify({"error": f"Cartesia Error: {response.text}"}), 500
    except requests.exceptions.Timeout:
        print("TTS timeout - skipping audio")
        return jsonify({"error": "TTS timeout"}), 500
