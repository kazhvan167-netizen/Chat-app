from flask import Flask, render_template, request, redirect, session, send_from_directory, jsonify
from flask_socketio import SocketIO, emit, join_room
from flask_sqlalchemy import SQLAlchemy
from werkzeug.utils import secure_filename
from datetime import datetime
import os
import hashlib

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///chat.db'
app.config['UPLOAD_FOLDER'] = 'uploads'

db = SQLAlchemy(app)
socketio = SocketIO(app)

os.makedirs("uploads", exist_ok=True)

# ---------------- DB ----------------
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True)
    password = db.Column(db.String(200))

class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender = db.Column(db.String(50))
    receiver = db.Column(db.String(50))
    message = db.Column(db.String(500))
    msg_type = db.Column(db.String(20), default="text")
    time = db.Column(db.String(20))

with app.app_context():
    db.create_all()

online_users = set()

def hash_pass(p):
    return hashlib.sha256(p.encode()).hexdigest()

# ---------------- AUTH ----------------
@app.route("/", methods=["GET", "POST"])
def auth():
    if request.method == "POST":
        u = request.form["username"]
        p = request.form["password"]
        action = request.form["action"]

        if action == "register":
            if User.query.filter_by(username=u).first():
                return "User exists"
            db.session.add(User(username=u, password=hash_pass(p)))
            db.session.commit()

        user = User.query.filter_by(username=u, password=hash_pass(p)).first()
        if user:
            session["user"] = u
            return redirect("/chat")

    return render_template("auth.html")

# ---------------- CHAT ----------------
@app.route("/chat")
def chat():
    if "user" not in session:
        return redirect("/")
    return render_template("chat.html", user=session["user"])

# ---------------- HISTORY ----------------
@app.route("/messages/<user>")
def messages(user):
    me = session["user"]

    data = Message.query.filter(
        ((Message.sender == me) & (Message.receiver == user)) |
        ((Message.sender == user) & (Message.receiver == me))
    ).all()

    return jsonify([
        {
            "from": m.sender,
            "to": m.receiver,
            "msg": m.message,
            "type": m.msg_type,
            "time": m.time
        } for m in data
    ])

# ---------------- UPLOAD ----------------
@app.route("/upload", methods=["POST"])
def upload():
    file = request.files["file"]
    name = secure_filename(file.filename)
    path = os.path.join(app.config['UPLOAD_FOLDER'], name)
    file.save(path)
    return name

@app.route("/uploads/<name>")
def uploads(name):
    return send_from_directory("uploads", name)

# ---------------- SOCKET ----------------
@socketio.on("join")
def join(data):
    user = data["user"]
    join_room(user)
    online_users.add(user)
    emit("online", list(online_users), broadcast=True)

@socketio.on("private")
def private(data):
    msg = Message(
        sender=data["from"],
        receiver=data["to"],
        message=data["msg"],
        msg_type=data.get("type", "text"),
        time=str(datetime.now().strftime("%H:%M"))
    )
    db.session.add(msg)
    db.session.commit()

    emit("private", data, room=data["to"])
    emit("private", data, room=data["from"])

# ---------------- RUN ----------------
if __name__ == "__main__":
    socketio.run(app, host="0.0.0.0", port=5000)