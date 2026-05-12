from PyPDF2 import PdfReader
import re
from flask import Flask, render_template, request, session, redirect, url_for
import requests
import sqlite3


def init_db():
    conn = sqlite3.connect("chat_history.db")
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question TEXT,
        answer TEXT
    )
    """)

    conn.commit()
    conn.close()


init_db()


def get_ai_response(prompt):
    import requests

    try:
        response = requests.post(
            "http://localhost:11434/api/generate",
            json={
                "model": "gemma3:1b",
                "prompt": f"""
Give a short and clear answer.

Question: {prompt}
Answer:
""",
"stream": False
    }
 )

        data = response.json()
        raw = data.get("response", "")
        raw = raw.split("Question:")[0]
        raw = raw.split("User question:")[0]

        #  CLEANING START
        lines = raw.split("\n")

        cleaned = []
        seen = set()

        for line in lines:
            line = line.strip()

            if not line:
                continue

            #  remove junk labels
            if any(x in line.lower() for x in ["ai answer", "user question", "question:"]):
                continue

            #  remove duplicate lines
            if line in seen:
                continue

            seen.add(line)
            cleaned.append(line)

        return "\n".join(cleaned)

    except Exception as e:
        print("ERROR:", e)
        return "AI error"
from database.db_connection import get_db_connection


app = Flask(__name__)
app.secret_key='secret123'


def build_context_prompt(question):
    return f"""
Answer the question clearly and briefly.

Question:
{question}

Answer:
"""
    

# Home page
@app.route('/')
def home():
    return render_template('index.html')

# Login page
@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()
        cursor = conn.cursor()

        query = "SELECT * FROM users WHERE email=%s AND password=%s"
        cursor .execute(query,(email,password))

        user = cursor.fetchone()

        if user:
            session['user'] = user[1]
            return redirect(url_for('dashboard'))
        else:
         return "Invalid Credentials"

    return render_template('login.html')


@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()
        cursor = conn.cursor()

        query = "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)"
        cursor.execute(query, (name, email, password))

        conn.commit()
        conn.close()

        return redirect(url_for('login'))

    return render_template('signup.html')

# Dashboard protected
@app.route('/dashboard')
def dashboard():

    conn = sqlite3.connect("chat_history.db")
    cursor = conn.cursor()

    cursor.execute("SELECT question, answer FROM chats")
    chats = cursor.fetchall()

    conn.close()

    if 'user' in session:
        return render_template('dashboard.html', chats=chats)
    else:
        return redirect(url_for('login'))
    
    

from flask import request, session, jsonify

@app.route('/ask', methods=['POST'])
def ask():
    question = request.form['question']

    if 'chat' not in session:
        session['chat'] = []

    answer = get_ai_response(question)

    answer = answer.replace("AI answer:", "").strip()

    conn = sqlite3.connect("chat_history.db")
    cursor = conn.cursor()

    cursor.execute(
        "INSERT INTO chats (question, answer) VALUES (?, ?)",
        (question, answer)
    )

    conn.commit()
    conn.close()

    session['chat'].append({
        "question": question,
        "answer": answer
    })

    return jsonify({
        "question": question,
        "answer": answer
    })

@app.route('/resume', methods=['POST'])
def resume_analyzer():
    file = request.files['resume']

    if not file:
        return "No file uploaded"

    

    reader = PdfReader(file)
    content = ""

    for page in reader.pages:
        content += page.extract_text() or ""
    

    if not content.strip():
        content = "Resume content not readable"

    prompt = f"""
Analyze this resume professionally.

Return response ONLY in this format:

🔹 Professional Summary:
(write short summary)

🔹 Strengths:
- point 1
- point 2
- point 3

🔹 Weaknesses:
- point 1
- point 2

🔹 Skills:
- skill 1
- skill 2

🔹 Suggestions for Improvement:
- suggestion 1
- suggestion 2

Resume Data:
{content}
"""
    result = get_ai_response(prompt)
    result = result.replace("\n", "<br>")

    result = result.replace("Strengths:", "<strong>Strengths:</strong><br>")
    result = result.replace("Weaknesses:", "<br><strong>Weaknesses:</strong><br>")
    result = result.replace("Suggestions:", "<br><strong>Suggestions:</strong><br>")
    result = result.replace("\n", "<br>")
    
    
    return render_template("dashboard.html", resume_result=result)


@app.route('/upload', methods=['POST'])
def upload():

    file = request.files['file']
    custom_prompt = request.form.get("custom_prompt")

    try:

        # PDF FILE
        if file.filename.endswith(".pdf"):

            reader = PdfReader(file)
            content = ""

            for page in reader.pages:

                text = page.extract_text()
                

                if text:
                    content += text

        # TXT / OTHER FILES
        else:

            raw_data = file.read()

            content = raw_data.decode("utf-8", errors="ignore")

        # CLEAN CONTENT
        content = content.strip()
        content = content[:4000]

        # PROMPT
        if custom_prompt:

            prompt = f"{custom_prompt}\n\n{content}"

        else:

           prompt = f"""
You are an AI study assistant.

Read these notes carefully and create:
- short summary
- important points
- simple language
- bullet points only

Notes:
{content}
"""


        # AI RESPONSE
        summary = get_ai_response(prompt)
        summary = summary.encode("utf-8", "ignore").decode("utf-8")

        # FORMAT RESPONSE
        summary = summary.replace("\n", "<br>")
        summary = summary.replace("- ", "<br>• ")

        
        return render_template(
    'dashboard.html',
    summary=summary
)

    except Exception as e:

        print("UPLOAD ERROR:", e)

        return "Upload error"
    
@app.route('/clear_chats')
def clear_chats():

    conn = sqlite3.connect("chat_history.db")
    cursor = conn.cursor()
    session.pop("summary", None)
    session.pop("resume_result", None)

    cursor.execute("DELETE FROM chats")

    conn.commit()
    conn.close()

    return redirect(url_for('dashboard'))    
    
    

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('login'))
    

init_db()

if __name__ == '__main__':
    app.run(debug=True)