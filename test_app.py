import os, tempfile, unittest
from app import app, init_db, db

class TaskTests(unittest.TestCase):
    def setUp(self):
        app.config["DATABASE"] = os.path.join(tempfile.mkdtemp(), "test.db")
        with app.app_context(): init_db()
        self.c = app.test_client()

    def post(self, url, **data):
        self.c.get("/login")
        with self.c.session_transaction() as s: data["csrf"] = s["csrf"]
        return self.c.post(url, data=data, follow_redirects=True)

    def row(self):
        with app.app_context(): return db().execute("SELECT * FROM tasks").fetchone()

    def test_full_flow(self):
        self.assertIn(b"Account created", self.post("/register", username="asha", password="secret1").data)
        self.assertIn(b"Wrong username", self.post("/login", username="asha", password="bad").data)
        self.post("/login", username="asha", password="secret1")
        self.post("/task/new", title="Lab record", priority="High", deadline="2027-01-05")
        self.assertEqual((self.row()["priority"], self.row()["deadline"]), ("High", "2027-01-05"))
        self.post("/task/1/edit", title="Final record", priority="Low")
        self.assertEqual(self.row()["title"], "Final record")
        self.post("/task/1/toggle")
        self.assertEqual(self.row()["completed"], 1)
        self.post("/logout")
        self.post("/login", username="demo", password="demo123")
        self.assertEqual(self.post("/task/1/delete").status_code, 404)
        self.post("/logout")
        self.post("/login", username="asha", password="secret1")
        self.post("/task/1/delete")
        self.assertIsNone(self.row())

    def test_requires_login(self):
        self.assertIn("/login", self.c.get("/").headers["Location"])

    def test_short_password(self):
        self.assertIn(b"at least", self.post("/register", username="asha", password="123").data)

    def test_duplicate_user(self):
        self.assertIn(b"taken", self.post("/register", username="demo", password="secret1").data)

    def test_blank_title(self):
        self.post("/login", username="demo", password="demo123")
        self.assertIn(b"Enter a title", self.post("/task/new", title="  ", priority="Low").data)
        self.assertIsNone(self.row())

    def test_missing_csrf(self):
        self.assertEqual(self.c.post("/login", data={}).status_code, 400)

if __name__ == "__main__": unittest.main()
