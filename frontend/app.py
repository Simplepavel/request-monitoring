from flask import Flask, render_template, request

app = Flask(__name__)


@app.get("/")
def login():
    preview_state = request.args.get("state")
    return render_template(
        "login.html",
        login_error=preview_state == "error",
        registration_success=preview_state == "success",
    )


@app.get("/register")
def register():
    return render_template(
        "register.html",
        email_exists=request.args.get("state") == "email-exists",
    )


@app.get("/health")
def health():
    return {"status": "ok", "service": "request-monitoring-frontend"}
