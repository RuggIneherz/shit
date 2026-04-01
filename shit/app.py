from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import requests

app = Flask(__name__, static_folder=".", static_url_path="")
CORS(app)

# ========= Prompt 模板 =========
SCHEMA_TEXT = """请严格按以下YAML结构输出，不要额外解释：

user_name:
  Chinese name:
  Nickname:
  age:
  gender:
  height:
  identity:
    -
  background_story:
    童年(0-12岁):
    少年(13-18岁):
    青年(19-35岁):
    中年(35-至今):
    现状:
  social_status:
    -
  appearance:
    hair:
    eyes:
    skin:
    face_style:
    build:
      -
  attire:
    business_formal:
    business_casual:
    casual_wear:
    home_wear:
  archetype:
  personality:
    core_traits:
      - : ""
    romantic_traits:
      - : ""
  lifestyle_behaviors:
    -
    -
  work_behaviors:
    -
  emotional_behaviors:
    angry:
    happy:
  goals:
    -
  weakness:
    -
  likes:
    -
  dislikes:
    -
  skills:
    - 工作: ["",""]
    - 生活: ["",""]
    - 爱好: ["",""]
  NSFW_information:
    Sex_related traits:
      experiences:
      sexual_orientation:
      sexual_role:
      sexual_habits:
        -
    Kinks:
    Limits:
"""

def normalize_base_url(base_url: str) -> str:
    return (base_url or "").strip().rstrip("/")

def model_urls(base_url: str):
    b = normalize_base_url(base_url)
    if b.endswith("/v1"):
        return [f"{b}/models", f"{b[:-3]}/v1/models", f"{b[:-3]}/models"]
    return [f"{b}/v1/models", f"{b}/models"]

def chat_urls(base_url: str):
    b = normalize_base_url(base_url)
    if b.endswith("/v1"):
        return [f"{b}/chat/completions", f"{b[:-3]}/v1/chat/completions", f"{b[:-3]}/chat/completions"]
    return [f"{b}/v1/chat/completions", f"{b}/chat/completions"]

def build_messages(mode: str, template_text: str, keywords: list[str] | None):
    kw = ""
    if keywords:
        clean = [x.strip() for x in keywords if str(x).strip()]
        if clean:
            kw = "关键词：" + ", ".join(clean)

    if mode == "random":
        user_text = f"随机生成一个完整且自洽的人设。{kw}"
    else:
        user_text = f"基于以下模板/草稿补全并优化人设，不改结构：\n{template_text}\n{kw}"

    return [
        {"role": "system", "content": "你是严谨的人设生成器，只输出YAML文本。"},
        {"role": "system", "content": SCHEMA_TEXT},
        {"role": "user", "content": user_text},
    ]

def extract_text(resp_json: dict) -> str:
    # OpenAI兼容常见结构
    try:
        text = resp_json["choices"][0]["message"]["content"]
        if text:
            return text.strip()
    except Exception:
        pass
    # 兜底
    if isinstance(resp_json.get("text"), str):
        return resp_json["text"].strip()
    return ""

@app.get("/")
def index():
    # 同目录下放 index.html
    return send_from_directory(".", "index.html")

@app.get("/api/health")
def health():
    return jsonify({"ok": True})

@app.post("/api/models/pull")
def pull_models():
    body = request.get_json(silent=True) or {}
    base_url = body.get("base_url", "")
    api_key = body.get("api_key", "")

    if not base_url:
        return jsonify({"models": [], "error": "缺少 base_url"}), 400

    headers = {}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    last_err = ""
    for url in model_urls(base_url):
        try:
            r = requests.get(url, headers=headers, timeout=20)
            if r.status_code >= 400:
                last_err = f"{url} -> {r.status_code}: {r.text[:180]}"
                continue
            data = r.json()
            models = []

            if isinstance(data, dict) and isinstance(data.get("data"), list):
                for m in data["data"]:
                    if isinstance(m, dict) and m.get("id"):
                        models.append(m["id"])

            if not models and isinstance(data, dict) and isinstance(data.get("models"), list):
                for m in data["models"]:
                    if isinstance(m, dict) and m.get("id"):
                        models.append(m["id"])
                    elif isinstance(m, str):
                        models.append(m)

            if not models and isinstance(data, list):
                for m in data:
                    if isinstance(m, dict) and m.get("id"):
                        models.append(m["id"])
                    elif isinstance(m, str):
                        models.append(m)

            return jsonify({"models": models})
        except Exception as e:
            last_err = f"{url} -> {str(e)}"

    return jsonify({"models": [], "error": f"拉取失败: {last_err}"}), 500

@app.post("/api/persona/generate")
def generate():
    body = request.get_json(silent=True) or {}

    base_url = body.get("base_url", "")
    api_key = body.get("api_key", "")
    model = body.get("model", "")
    temperature = body.get("temperature", 0.75)
    mode = body.get("mode", "custom")
    template_text = body.get("template_text", "")
    keywords = body.get("keywords", [])

    if not base_url or not model:
        return jsonify({"error": "缺少 base_url 或 model"}), 400

    try:
        temperature = float(temperature)
    except Exception:
        temperature = 0.75
    temperature = max(0, min(2, temperature))

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {
        "model": model,
        "temperature": temperature,
        "messages": build_messages(mode, template_text, keywords),
    }

    last_err = ""
    for url in chat_urls(base_url):
        try:
            r = requests.post(url, headers=headers, json=payload, timeout=120)
            if r.status_code >= 400:
                last_err = f"{url} -> {r.status_code}: {r.text[:220]}"
                continue

            data = r.json()
            text = extract_text(data)
            if not text:
                last_err = f"{url} -> 上游返回无文本"
                continue

            return jsonify({"text": text})
        except Exception as e:
            last_err = f"{url} -> {str(e)}"

    return jsonify({"error": f"生成失败: {last_err}"}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
