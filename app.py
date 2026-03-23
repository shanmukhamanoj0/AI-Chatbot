import os
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from models import init_db, SessionLocal, User, Conversation, Message
from chatbot.ai import generate_reply

load_dotenv()
init_db()

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = os.getenv("SECRET_KEY", "change-this-secret")

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "index"

class LoginUser(UserMixin):
    def __init__(self, id):
        self.id = str(id)

@login_manager.user_loader
def load_user(user_id):
    db = SessionLocal()
    u = db.query(User).filter(User.id == int(user_id)).first()
    db.close()
    if not u:
        return None
    return LoginUser(u.id)

@app.route("/")
def index():
    db = SessionLocal()
    convs = []
    if current_user.is_authenticated:
        convs = db.query(Conversation).filter(Conversation.user_id == int(current_user.get_id())).order_by(Conversation.created_at.desc()).all()
    db.close()
    return render_template("index.html", user=current_user if current_user.is_authenticated else None, conversations=convs)

@app.route("/register", methods=["POST"])
def register():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "").strip()
    if not username or not password:
        flash("Username & password required", "error")
        return redirect(url_for("index"))
    db = SessionLocal()
    if db.query(User).filter(User.username == username).first():
        db.close()
        flash("Username taken", "error")
        return redirect(url_for("index"))
    user = User(username=username, password_hash=generate_password_hash(password))
    db.add(user); db.commit(); db.close()
    flash("Registered! Please log in.", "success")
    return redirect(url_for("index"))

@app.route("/login", methods=["POST"])
def login():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "").strip()
    db = SessionLocal()
    user = db.query(User).filter(User.username == username).first()
    if not user or not check_password_hash(user.password_hash, password):
        db.close()
        flash("Invalid credentials", "error")
        return redirect(url_for("index"))
    login_user(LoginUser(user.id))
    db.close()
    flash("Logged in", "success")
    return redirect(url_for("index"))

@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Logged out", "info")
    return redirect(url_for("index"))

@app.route("/api/new_conv", methods=["POST"])
def new_conv():
    db = SessionLocal()
    title = request.json.get("title", "Conversation")
    user_id = int(current_user.get_id()) if current_user.is_authenticated else None
    conv = Conversation(user_id=user_id, title=title)
    db.add(conv); db.commit(); db.refresh(conv); db.close()
    return jsonify({"ok": True, "conversation_id": conv.id})

@app.route("/api/conversations")
def list_convs():
    db = SessionLocal()
    if not current_user.is_authenticated:
        db.close()
        return jsonify([])
    convs = db.query(Conversation).filter(Conversation.user_id == int(current_user.get_id())).order_by(Conversation.created_at.desc()).all()
    out = [{"id": c.id, "title": c.title} for c in convs]
    db.close()
    return jsonify(out)

@app.route("/api/conversation/<int:conv_id>")
def get_conv(conv_id):
    db = SessionLocal()
    conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
    if not conv:
        db.close()
        return jsonify({"error":"not found"}), 404
    if conv.user_id and (not current_user.is_authenticated or int(current_user.get_id()) != conv.user_id):
        db.close()
        return jsonify({"error":"forbidden"}), 403
    msgs = [{"role": m.role, "content": m.content} for m in conv.messages]
    db.close()
    return jsonify({"id": conv.id, "title": conv.title, "messages": msgs})

@app.route("/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True)
    message = data.get("message","").strip()
    conv_id = data.get("conversation_id")
    if not message:
        return jsonify({"error":"empty"}), 400
    db = SessionLocal()
    if conv_id:
        conv = db.query(Conversation).filter(Conversation.id == conv_id).first()
        if not conv:
            conv = Conversation(user_id=int(current_user.get_id()) if current_user.is_authenticated else None)
            db.add(conv); db.commit(); db.refresh(conv)
    else:
        conv = Conversation(user_id=int(current_user.get_id()) if current_user.is_authenticated else None)
        db.add(conv); db.commit(); db.refresh(conv)
    m_user = Message(conversation_id=conv.id, role="user", content=message)
    db.add(m_user); db.commit()
    raw_msgs = db.query(Message).filter(Message.conversation_id == conv.id).order_by(Message.created_at).all()
    history = []
    for r in raw_msgs[-16:]:
        history.append({"role": r.role, "content": r.content})
    try:
        reply = generate_reply(message, history=history)
    except Exception:
        reply = "Server error while generating reply."
    m_bot = Message(conversation_id=conv.id, role="assistant", content=reply)
    db.add(m_bot); db.commit()
    db.close()
    return jsonify({"reply": reply, "conversation_id": conv.id})

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print("Starting Flask on port", port)
    app.run(host="0.0.0.0", port=port, debug=True)
