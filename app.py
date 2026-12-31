import os, secrets, sqlite3
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["DATABASE"] = os.path.join(app.root_path, "tasks.db")

def db():
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn: conn.close()

def init_db():
    db().executescript("""
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS tasks(
      id INTEGER PRIMARY KEY,
      user_id INTEGER NOT NULL REFERENCES users(id),
      title TEXT NOT NULL, description TEXT, deadline TEXT,
      priority TEXT NOT NULL CHECK(priority IN ('Low','Medium','High')),
      completed INTEGER NOT NULL DEFAULT 0);
    """)
    db().execute("INSERT OR IGNORE INTO users(username,password) VALUES(?,?)",
                 ("demo", generate_password_hash("demo123", method="pbkdf2:sha256")))
    db().commit()

@app.before_request
def csrf():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)

def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if "user_id" not in session: return redirect(url_for("login"))
        return view(*a, **kw)
    return wrapped

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["username"].strip()
        pw = request.form["password"]
        if len(name) < 3 or len(pw) < 6:
            flash("Use at least 3 characters for the username and 6 for the password.")
        else:
            try:
                db().execute("INSERT INTO users(username,password) VALUES(?,?)",
                             (name, generate_password_hash(pw)))
                db().commit()
                flash("Account created. Log in to continue.")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That username is taken.")
    return render_template("auth.html", mode="Register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE username=?",
                         (request.form["username"].strip(),)).fetchone()
        if u and check_password_hash(u["password"], request.form["password"]):
            session.clear()
            session["user_id"], session["name"] = u["id"], u["username"]
            return redirect(url_for("dashboard"))
        flash("Wrong username or password.")
    return render_template("auth.html", mode="Log in")

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/")
@login_required
def dashboard():
    tasks = db().execute("""SELECT * FROM tasks WHERE user_id=? ORDER BY
        IFNULL(NULLIF(deadline,''),'9999'),
        CASE priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END""",
        (session["user_id"],)).fetchall()
    pending = [t for t in tasks if not t["completed"]]
    done = [t for t in tasks if t["completed"]]
    return render_template("dashboard.html", total=len(tasks), pending=pending, done=done)

def own_task(task_id):
    t = db().execute("SELECT * FROM tasks WHERE id=? AND user_id=?",
                     (task_id, session["user_id"])).fetchone()
    return t or abort(404)

@app.route("/task/new", methods=["GET", "POST"])
@app.route("/task/<int:task_id>/edit", methods=["GET", "POST"])
@login_required
def task_form(task_id=None):
    task = own_task(task_id) if task_id else None
    if request.method == "POST":
        f = request.form
        title, priority = f["title"].strip(), f["priority"]
        if not title or priority not in ("Low", "Medium", "High"):
            flash("Enter a title and choose a priority.")
        else:
            values = (title, f.get("description", "").strip(), f.get("deadline", ""), priority)
            if task:
                db().execute("UPDATE tasks SET title=?,description=?,deadline=?,priority=? WHERE id=?",
                             values + (task_id,))
            else:
                db().execute("INSERT INTO tasks(title,description,deadline,priority,user_id) VALUES(?,?,?,?,?)",
                             values + (session["user_id"],))
            db().commit()
            return redirect(url_for("dashboard"))
    return render_template("form.html", task=task)

@app.post("/task/<int:task_id>/<action>")
@login_required
def task_action(task_id, action):
    own_task(task_id)
    if action == "toggle":
        db().execute("UPDATE tasks SET completed=1-completed WHERE id=?", (task_id,))
    elif action == "delete":
        db().execute("DELETE FROM tasks WHERE id=?", (task_id,))
    else:
        abort(404)
    db().commit()
    return redirect(url_for("dashboard"))

with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run()
