from flask import Flask, request, jsonify, render_template, redirect, url_for, session
from google import genai
from dotenv import load_dotenv
import os
import requests
import time
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from authlib.integrations.flask_client import OAuth

from components_data import components
from batch_fetch import batch_fetch_components
from build_generator import generate_builds
from recommender import recommend

# -----------------------------------
# LOAD ENV VARIABLES
# -----------------------------------
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SERPER_API_KEY = os.getenv("SERPER_API_KEY")

GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
SECRET_KEY = os.getenv("SECRET_KEY")

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL")
ADMIN_EMAIL_PASSWORD = os.getenv("ADMIN_EMAIL_PASSWORD")
GOOGLE_FORM_EMBED_URL = os.getenv("GOOGLE_FORM_EMBED_URL", "")

if not GEMINI_API_KEY:
    raise RuntimeError("❌ GEMINI_API_KEY not found in .env")

if not SERPER_API_KEY:
    raise RuntimeError("❌ SERPER_API_KEY not found in .env")

if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
    raise RuntimeError("❌ GOOGLE_CLIENT_ID or GOOGLE_CLIENT_SECRET not found in .env")

if not SECRET_KEY:
    raise RuntimeError("❌ SECRET_KEY not found in .env")

if not ADMIN_EMAIL or not ADMIN_EMAIL_PASSWORD:
    raise RuntimeError("❌ ADMIN_EMAIL or ADMIN_EMAIL_PASSWORD not found in .env")

# -----------------------------------
# APP INIT
# -----------------------------------
app = Flask(__name__)
app.secret_key = SECRET_KEY

# -----------------------------------
# GEMINI CONFIG
# -----------------------------------
client = genai.Client(api_key=GEMINI_API_KEY)

# -----------------------------------
# SERPER CONFIG
# -----------------------------------
SERPER_URL = "https://google.serper.dev/search"

# Cache buy links (in memory)
BUY_LINK_CACHE = {}
BUY_LINK_TTL = 60 * 24 * 60 * 60  # 60 days

# -----------------------------------
# GOOGLE OAUTH CONFIG
# -----------------------------------
oauth = OAuth(app)
google = oauth.register(
    name="google",
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={"scope": "openid email profile"},
)

# -----------------------------------
# INITIAL DATA LOAD (2 MONTH CACHE)
# -----------------------------------
print("🔄 Fetching component prices (2 months cache)...")
COMP_DB = batch_fetch_components(components)
print("✅ Server ready!")

# -----------------------------------
# LOGIN CHECK (HELPER)
# -----------------------------------
def is_logged_in():
    return "user" in session

# -----------------------------------
# BUY LINK FETCHER (TYPE 2)
# -----------------------------------
def fetch_buy_link(component_name):
    now = time.time()

    if component_name in BUY_LINK_CACHE:
        if now - BUY_LINK_CACHE[component_name]["time"] < BUY_LINK_TTL:
            return BUY_LINK_CACHE[component_name]["link"]

    query = f"{component_name} buy online India Amazon Flipkart"

    try:
        resp = requests.post(
            SERPER_URL,
            headers={"X-API-KEY": SERPER_API_KEY, "Content-Type": "application/json"},
            json={"q": query, "num": 5},
            timeout=10
        ).json()

        best_link = None

        for item in resp.get("organic", []):
            link = item.get("link", "")
            if "amazon" in link or "flipkart" in link:
                best_link = link
                break

        if not best_link and resp.get("organic"):
            best_link = resp["organic"][0].get("link", "")

        if not best_link:
            best_link = ""

        BUY_LINK_CACHE[component_name] = {"link": best_link, "time": now}
        return best_link

    except Exception as e:
        print("❌ Serper link error:", e)
        return ""

# -----------------------------------
# GEMINI EXPLANATION FUNCTION
# -----------------------------------
def generate_explanations(builds, budget, category):
    if not builds:
        return []

    prompt = f"""
You are an expert PC hardware consultant.

User Budget: ₹{budget}
Usage Category: {category}

Explain WHY each of the following 3 PC builds was recommended.
Explain clearly, in separate paragraphs, one paragraph per build.
Do NOT number the paragraphs.

PC Builds:
"""

    for i, b in enumerate(builds, start=1):
        prompt += f"""
Build {i}:
CPU: {b['cpu']}
GPU: {b['gpu']}
RAM: {b['ram']}
Storage: {b['storage']}
Total Price: ₹{b['price']}
"""

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt
        )

        text = (response.text or "").strip()
        if not text:
            return ["Explanation unavailable"] * len(builds)

        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

        if len(paragraphs) >= len(builds):
            return paragraphs[:len(builds)]

        if len(paragraphs) == 1:
            return [paragraphs[0]] * len(builds)

        return ["Explanation unavailable"] * len(builds)

    except Exception as e:
        print("❌ Gemini error:", e)
        return ["Explanation unavailable"] * len(builds)

# -----------------------------------
# EMAIL SENDER
# -----------------------------------
def send_email(to_email, subject, body):
    msg = MIMEMultipart()
    msg["From"] = ADMIN_EMAIL
    msg["To"] = to_email
    msg["Subject"] = subject

    msg.attach(MIMEText(body, "plain"))

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls()
        server.login(ADMIN_EMAIL, ADMIN_EMAIL_PASSWORD)
        server.send_message(msg)

# -----------------------------------
# FRONTEND (ONE PAGE)
# -----------------------------------
@app.route("/")
def home():
    return render_template(
        "index.html",
        logged_in=is_logged_in(),
        user=session.get("user", {}),
        google_form_embed_url=GOOGLE_FORM_EMBED_URL
    )

# -----------------------------------
# GOOGLE LOGIN ROUTES
# -----------------------------------
@app.route("/login/google")
def login_google():
    redirect_uri = url_for("auth_callback", _external=True)
    return google.authorize_redirect(redirect_uri)

@app.route("/auth/callback")
def auth_callback():
    token = google.authorize_access_token()
    user_info = token.get("userinfo")

    # Save user session
    session["user"] = {
        "name": user_info.get("name"),
        "email": user_info.get("email"),
        "picture": user_info.get("picture")
    }

    return redirect(url_for("home"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

# -----------------------------------
# QUERY EMAIL API (CONTACT FORM)
# -----------------------------------
@app.route("/send-query", methods=["POST"])
def send_query():
    data = request.json
    name = data.get("name", "User")
    email = data.get("email", "")
    subject = data.get("subject", "New Query")
    message = data.get("message", "")

    if not email or not message:
        return jsonify({"success": False, "msg": "Email and message required"}), 400

    # Email to admin
    admin_body = f"""
New Query Received:

Name: {name}
Email: {email}
Subject: {subject}

Message:
{message}
"""
    # Confirmation email to user
    user_body = f"""
Hello {name},

✅ Your query has been received successfully.

Subject: {subject}

We will contact you soon.

Regards,
PC Build Recommender Team
"""

    try:
        send_email(ADMIN_EMAIL, f"[PC Query] {subject}", admin_body)
        send_email(email, "✅ Query Received - PC Build Recommender", user_body)
        return jsonify({"success": True})
    except Exception as e:
        print("❌ Email error:", e)
        return jsonify({"success": False, "msg": "Email failed"}), 500

# -----------------------------------
# RECOMMENDATION API
# -----------------------------------
@app.route("/recommend", methods=["POST"])
def recommend_pc():
    data = request.json

    budget = int(data.get("budget", 0))
    category = data.get("category", "gaming")

    builds = generate_builds(COMP_DB, budget)
    result = recommend(builds, category, budget)

    if result.empty:
        return jsonify([])

    output = []
    for _, row in result.iterrows():
        build = {
            "cpu": row["cpu"],
            "gpu": row["gpu"],
            "ram": row["ram"],
            "storage": row["storage"],
            "price": int(row["price_real"]),
            "rating": round(float(row["rating_real"]), 1),
        }

        build["links"] = {
            "cpu": fetch_buy_link(build["cpu"]),
            "gpu": fetch_buy_link(build["gpu"]),
            "ram": fetch_buy_link(build["ram"]),
            "storage": fetch_buy_link(build["storage"])
        }

        output.append(build)

    explanations = generate_explanations(output, budget, category)
    for i in range(len(output)):
        output[i]["explanation"] = explanations[i]

    return jsonify(output)

# -----------------------------------
# APP ENTRY POINT
# -----------------------------------
if __name__ == "__main__":
    print("🚀 Running on http://127.0.0.1:5000")
    app.run(debug=True)
