from flask import Flask, render_template, redirect, url_for, request, session
import sqlite3

app  = Flask(__name__)
app.secret_key = "iambuildingashitwebsite"

def is_loggedin():
    return "user_id" in session

def get_db_conn():
    conn = sqlite3.connect("info.db")
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def home():
    return render_template("index.html")

@app.route('/dashboard')
def dashboard():
    if not is_loggedin():
        return redirect(url_for("login"))
    

    return render_template("dashboard.html")


@app.route('/login', methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        conn = get_db_conn()
        user = conn.execute(
        "SELECT * FROM users WHERE username = ? AND password = ?",
        (username, password)
        ).fetchone()
        conn.close()
        if user:
            session['user_id'] = user["id"]
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html')

    if is_loggedin():
        return redirect(url_for("dashboard"))
    return render_template("login.html")

@app.route('/register', methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        if len(password) >= 8:
            return
        conn = get_db_conn()
        conn.execute(
        "INSERT INTO users(username, password) VALUES (?, ?)",
        (username, password)
        )
        conn.commit()
        conn.close()
        return redirect(url_for("login"))

    if is_loggedin():
        return redirect(url_for("dashboard"))
    return render_template("register.html")

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)