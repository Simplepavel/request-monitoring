from flask import Flask, render_template

app = Flask(__name__)


@app.get("/")
def login():
    return render_template("login.html")


@app.get("/register")
def register():
    return render_template("register.html")


@app.get("/health")
def health():
    return {"status": "ok", "service": "request-monitoring-frontend"}
