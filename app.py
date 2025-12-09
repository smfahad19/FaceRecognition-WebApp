from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import cv2
import numpy as np
import base64
import json
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your-secret-key-here'

# MySQL connector
try:
    import mysql.connector
    db_config = {
        'host': 'localhost',
        'user': 'root',
        'password': 'fahad497',
        'database': 'face_auth'
    }
    
    def get_db_connection():
        return mysql.connector.connect(**db_config)
        
except ImportError:
    import pymysql
    
    def get_db_connection():
        return pymysql.connect(
            host='localhost',
            user='root',
            password='fahad497',
            database='face_auth',
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )

def decode_base64_image(data):
    """Base64 image ko decode karo"""
    try:
        if ',' in data:
            data = data.split(',')[1]
        
        image_data = base64.b64decode(data)
        nparr = np.frombuffer(image_data, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        return img
        
    except Exception as e:
        print(f"Image decode error: {e}")
        return None

def detect_face_simple(image):
    """Simple face detection - bas check karo face hai ya nahi"""
    try:
        # Convert to grayscale
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        # Face detection
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        
        # Face detect karo with optimal parameters
        faces = face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=5,
            minSize=(100, 100)
        )
        
        print(f"DEBUG: Faces detected: {len(faces)}")
        return len(faces) > 0
        
    except Exception as e:
        print(f"Face detection error: {e}")
        return False

def extract_face_features(image):
    """Face features extract karo"""
    try:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        
        # Face detection
        face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
        faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(100, 100))
        
        if len(faces) == 0:
            return None
        
        # Largest face lo
        x, y, w, h = max(faces, key=lambda rect: rect[2] * rect[3])
        face_roi = gray[y:y+h, x:x+w]
        
        # Resize to standard size
        face_resized = cv2.resize(face_roi, (100, 100))
        
        # Simple features
        features = []
        
        # Global histogram
        hist = cv2.calcHist([face_resized], [0], None, [16], [0, 256])
        features.extend(hist.flatten())
        
        # Mean and standard deviation
        features.append(np.mean(face_resized))
        features.append(np.std(face_resized))
        
        # Convert to list
        features = [float(x) for x in features]
        
        return features
        
    except Exception as e:
        print(f"Feature extraction error: {e}")
        return None

def compare_faces(features1, features2, threshold=0.8):
    """Do faces ko compare karo"""
    if features1 is None or features2 is None:
        return False
    
    if len(features1) != len(features2):
        return False
    
    # Cosine similarity
    features1 = np.array(features1)
    features2 = np.array(features2)
    
    norm1 = np.linalg.norm(features1)
    norm2 = np.linalg.norm(features2)
    
    if norm1 == 0 or norm2 == 0:
        return False
    
    similarity = np.dot(features1, features2) / (norm1 * norm2)
    print(f"Face similarity: {similarity:.4f}")
    
    return similarity > threshold

@app.route('/')
def index():
    return render_template('register.html')

@app.route('/register', methods=['POST'])
def register():
    try:
        username = request.form['username']
        email = request.form['email']
        face_image_data = request.form['face_image']
        
        print(f"Registering user: {username}")
        
        # Image decode karo
        image = decode_base64_image(face_image_data)
        if image is None:
            return jsonify({'success': False, 'message': 'Invalid image!'})
        
        # Face detect karo
        if not detect_face_simple(image):
            return jsonify({'success': False, 'message': 'No face detected! Please ensure face is clearly visible.'})
        
        # Features extract karo
        face_features = extract_face_features(image)
        if face_features is None:
            return jsonify({'success': False, 'message': 'Could not process face features!'})
        
        # Database mein save karo
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if user exists
        cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
        if cursor.fetchone():
            cursor.close()
            conn.close()
            return jsonify({'success': False, 'message': 'Username already exists!'})
        
        # Insert user
        cursor.execute(
            "INSERT INTO users (username, email, face_data) VALUES (%s, %s, %s)",
            (username, email, json.dumps(face_features))
        )
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return jsonify({
            'success': True, 
            'message': 'Registration successful! You can now login.'
        })
        
    except Exception as e:
        print(f"Registration error: {e}")
        return jsonify({'success': False, 'message': f'Error: {str(e)}'})

@app.route('/login_page')
def login_page():
    return render_template('login.html')

@app.route('/login', methods=['POST'])
def login():
    try:
        face_image_data = request.form['face_image']
        
        print("Login attempt...")
        
        # Image decode karo
        image = decode_base64_image(face_image_data)
        if image is None:
            return jsonify({'success': False, 'message': 'Invalid image!'})
        
        # Face detect karo
        if not detect_face_simple(image):
            return jsonify({'success': False, 'message': 'No face detected! Please ensure face is clearly visible.'})
        
        # Features extract karo
        login_features = extract_face_features(image)
        if login_features is None:
            return jsonify({'success': False, 'message': 'Could not process face!'})
        
        # Database se users get karo
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        
        cursor.execute("SELECT id, username, face_data FROM users")
        users = cursor.fetchall()
        
        # Match find karo
        matched_user = None
        for user in users:
            stored_features = json.loads(user['face_data'])
            if compare_faces(stored_features, login_features):
                matched_user = user
                print(f"Match found: {user['username']}")
                break
        
        cursor.close()
        conn.close()
        
        if matched_user:
            session['user_id'] = matched_user['id']
            session['username'] = matched_user['username']
            return jsonify({
                'success': True, 
                'message': f'Login successful! Welcome {matched_user["username"]}'
            })
        else:
            return jsonify({'success': False, 'message': 'Face not recognized! Please register first.'})
            
    except Exception as e:
        print(f"Login error: {e}")
        return jsonify({'success': False, 'message': f'Login failed: {str(e)}'})

# 🆕 YEH NAYA ENDPOINT ADD KARO
@app.route('/test_face_detection', methods=['POST'])
def test_face_detection():
    """Real-time face detection ke liye test endpoint"""
    try:
        face_image_data = request.form['face_image']
        image = decode_base64_image(face_image_data)
        
        if image is None:
            return jsonify({'face_detected': False, 'error': 'Invalid image'})
        
        face_detected = detect_face_simple(image)
        
        return jsonify({
            'face_detected': face_detected,
            'image_shape': image.shape if image is not None else 'None'
        })
        
    except Exception as e:
        print(f"Test face detection error: {e}")
        return jsonify({'face_detected': False, 'error': str(e)})

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    return render_template('success.html', username=session['username'])

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

if __name__ == '__main__':
    app.run(debug=True, port=5000)