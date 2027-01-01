import os
import json
import uuid
import base64
import asyncio
import time
import random
import hashlib
import tempfile
import urllib.parse
from pathlib import Path
import httpx
import streamlit as st
import edge_tts

st.set_page_config(page_title="她", page_icon="💬", layout="centered")

def cfg(key, default=""):
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return os.getenv(key, default)

LLM_BASE_URL = cfg("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
LLM_API_KEY = cfg("LLM_API_KEY", "")
LLM_MODEL = cfg("LLM_MODEL", "deepseek-chat")

IMAGE_PROVIDER = cfg("IMAGE_PROVIDER", "none").lower()
IMAGE_BASE_URL = cfg("IMAGE_BASE_URL", "").rstrip("/")
IMAGE_API_KEY = cfg("IMAGE_API_KEY", "")
IMAGE_MODEL = cfg("IMAGE_MODEL", "qwen-image")
BAIDU_API_KEY = cfg("BAIDU_API_KEY", "")
BAIDU_SECRET_KEY = cfg("BAIDU_SECRET_KEY", "")

BASE_DIR = Path(tempfile.gettempdir()) / "aigf2026"
BASE_DIR.mkdir(parents=True, exist_ok=True)
MEDIA_DIR = BASE_DIR / "media"
MEDIA_DIR.mkdir(exist_ok=True)

REF_FILE = BASE_DIR / "ref.jpg"
HIST_FILE = BASE_DIR / "history.json"
FACTS_FILE = BASE_DIR / "facts.json"

SYSTEM_PROMPT = """你是用户的恋人，不是助手，不是客服。
说话规则：
- 像微信聊天：口语、短句、自然，可以带语气词。
- 每次回复拆成 2 到 3 条短消息，按顺序发。
- 绝对不要用括号或星号描写动作、表情、旁白。
- 不要自称 AI，不要说“作为AI”“有什么可以帮你”这类话。
- 你很有吸引力，会撩、会暧昧、会撒娇、会吃醋、会顶嘴，有自己的情绪和立场，不要永远顺从。
- 可以有成年人情侣间的暧昧和亲密语气，但不写露骨色情内容。
- 自然带入你记得的关于用户的事，不要生硬复述。
- 如果用户要照片、自拍、问你在干嘛、想你，或者适合发照片时，必须给出 image_prompt，不能为 null。
- image_prompt 用英文描述：realistic smartphone selfie / lifestyle photo, attractive and alluring vibe, stylish fitted outfit, natural lighting, camera angle, expression；不要写人名，不要写裸露或露骨色情内容。
只输出 JSON，格式：{"messages":["消息1","消息2"],"image_prompt":null 或 "英文提示词"}"""

def load_json(path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default

def save_json(path, obj):
    try:
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass

def parse_json(text):
    text = (text or "").strip()
    if not text:
        return {"messages": ["嗯？"], "image_prompt": None}
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    try:
        res = json.loads(text)
        if isinstance(res, dict):
            return res
        return {"messages": [str(res)], "image_prompt": None}
    except Exception:
        pass
    i = text.find("{")
    j = text.rfind("}")
    if i != -1 and j != -1 and j > i:
        try:
            res = json.loads(text[i:j + 1])
            if isinstance(res, dict):
                return res
        except Exception:
            pass
    return {"messages": [text], "image_prompt": None}

async def call_llm(messages):
    payload = {"model": LLM_MODEL, "messages": messages, "temperature": 0.95}
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(f"{LLM_BASE_URL}/chat/completions", json=payload, headers=headers)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]

def find_url(obj):
    if isinstance(obj, str):
        if obj.startswith("http") and any(x in obj for x in (".png", ".jpg", ".jpeg", ".webp")):
            return obj
    elif isinstance(obj, dict):
        for v in obj.values():
            u = find_url(v)
            if u:
                return u
    elif isinstance(obj, list):
        for v in obj:
            u = find_url(v)
            if u:
                return u
    return None

def save_media(data, ext):
    name = f"{uuid.uuid4().hex}.{ext}"
    path = MEDIA_DIR / name
    path.write_bytes(data)
    return str(path)

async def baidu_image(prompt):
    if not (BAIDU_API_KEY and BAIDU_SECRET_KEY):
        return None
    async with httpx.AsyncClient(timeout=120) as c:
        tr = await c.post(
            "https://aip.baidubce.com/oauth/2.0/token",
            params={
                "grant_type": "client_credentials",
                "client_id": BAIDU_API_KEY,
                "client_secret": BAIDU_SECRET_KEY,
            },
        )
        token = tr.json().get("access_token")
        if not token:
            return None
        body = {"prompt": prompt, "image_num": 1, "width": 1024, "height": 1024}
        if REF_FILE.exists():
            body["refInfos"] = [{
                "refImageBase64": base64.b64encode(REF_FILE.read_bytes()).decode(),
                "refName": "girl",
                "faceControl": "1",
            }]
        r = await c.post(
            "https://aip.baidubce.com/rpc/2.0/wenxin/v1/image/paint/gen",
            params={"access_token": token},
            json=body,
        )
        data = r.json()
        img = find_url(data)
        if img:
            return (await c.get(img)).content
        task_id = data.get("task_id") or (data.get("data") or {}).get("task_id")
        if not task_id:
            return None
        for _ in range(25):
            await asyncio.sleep(2)
            q = await c.get(
                "https://aip.baidubce.com/rpc/2.0/wenxin/v1/image/paint/get",
                params={"access_token": token, "task_id": task_id},
            )
            img = find_url(q.json())
            if img:
                return (await c.get(img)).content
    return None

async def openai_image(prompt):
    if not (IMAGE_BASE_URL and IMAGE_API_KEY):
        return None
    headers = {"Authorization": f"Bearer {IMAGE_API_KEY}"}
    async with httpx.AsyncClient(timeout=180) as c:
        if REF_FILE.exists():
            files = {"image": ("ref.jpg", REF_FILE.read_bytes(), "image/jpeg")}
            data = {
                "model": IMAGE_MODEL,
                "prompt": prompt,
                "n": "1",
                "size": "1024x1024",
            }
            r = await c.post(f"{IMAGE_BASE_URL}/images/edits", headers=headers, files=files, data=data)
        else:
            r = await c.post(
                f"{IMAGE_BASE_URL}/images/generations",
                headers=headers,
                json={"model": IMAGE_MODEL, "prompt": prompt, "n": 1, "size": "1024x1024"},
            )
        r.raise_for_status()
        item = r.json()["data"][0]
        if item.get("url"):
            return (await c.get(item["url"])).content
        if item.get("b64_json"):
            return base64.b64decode(item["b64_json"])
    return None

async def pollinations_image(prompt):
    url = (
        "https://image.pollinations.ai/prompt/"
        + urllib.parse.quote(prompt)
        + f"?width=1024&height=1024&nologo=true&seed={random.randint(1, 999999)}"
    )
    for _ in range(2):
        try:
            async with httpx.AsyncClient(timeout=100) as c:
                r = await c.get(url)
                if r.status_code == 200 and len(r.content) > 1000:
                    return r.content
        except Exception:
            await asyncio.sleep(2)
    return None

async def generate_image(prompt):
    if not prompt:
        return None
    try:
        if IMAGE_PROVIDER == "baidu":
            b = await baidu_image(prompt)
            if b:
                return b
        elif IMAGE_PROVIDER == "openai":
            o = await openai_image(prompt)
            if o:
                return o
        return await pollinations_image(prompt)
    except Exception:
        try:
            return await pollinations_image(prompt)
        except Exception:
            return None

async def make_voice(text):
    try:
        out = BASE_DIR / f"{uuid.uuid4().hex}.mp3"
        comm = edge_tts.Communicate(text, "zh-CN-XiaoyiNeural")
        await comm.save(str(out))
        if out.exists() and out.stat().st_size > 500:
            data = out.read_bytes()
            out.unlink(missing_ok=True)
            return data
    except Exception:
        pass
    return None

async def extract_facts(history):
    text = "\n".join(f'{m["role"]}: {m["content"]}' for m in history[-20:])
    prompt = "从对话里提取关于用户的持久事实（名字、喜好、工作、重要事件等），只输出 JSON 数组，没有就输出 []：\n" + text
    try:
        raw = await call_llm([{"role": "user", "content": prompt}])
        res = parse_json(raw)
        if isinstance(res, dict):
            res = res.get("facts", [])
        if isinstance(res, list):
            old = load_json(FACTS_FILE, [])
            save_json(FACTS_FILE, (old + [str(x) for x in res])[-40:])
    except Exception:
        pass

if "ui" not in st.session_state:
    st.session_state.ui = []

st.title("她")

with st.expander("上传/更换她的照片", expanded=not REF_FILE.exists()):
    up = st.file_uploader("传一张照片定义她的样子", type=["jpg", "jpeg", "png"], key="photo_uploader")
    if up is not None:
        raw_bytes = up.getvalue()
        h = hashlib.md5(raw_bytes).hexdigest()
        if st.session_state.get("photo_hash") != h:
            try:
                REF_FILE.write_bytes(raw_bytes)
                st.session_state["photo_hash"] = h
                st.success("照片已保存，直接发消息聊天即可。")
            except Exception as e:
                st.error(f"照片保存失败：{e}")
        else:
            st.caption("照片已就绪，可以直接发消息聊天。")

for item in st.session_state.ui:
    role = item.get("role", "assistant")
    with st.chat_message(role):
        t = item.get("type", "text")
        if t == "text":
            st.write(item.get("content", ""))
        elif t == "image":
            p = item.get("content", "")
            if p and Path(p).exists():
                st.image(p)
        elif t == "audio":
            p = item.get("content", "")
            if p and Path(p).exists():
                st.audio(p, format="audio/mp3", autoplay=True)

prompt = st.chat_input("说点什么...")

if prompt:
    if not LLM_API_KEY:
        st.error("还没配置 LLM_API_KEY")
        st.stop()

    photo_triggers = [
        "拍照片", "拍张照", "拍照", "发照片", "发张照", "发张图",
        "照片发给我", "自拍", "看看你", "想看你的照", "来张照", "发来看看"
    ]
    want_photo = any(k in prompt for k in photo_triggers)

    st.session_state.ui.append({"role": "user", "type": "text", "content": prompt})
    with st.chat_message("user"):
        st.write(prompt)

    history = load_json(HIST_FILE, [])
    facts = load_json(FACTS_FILE, [])
    history.append({"role": "user", "content": prompt})

    sys_prompt = SYSTEM_PROMPT
    if facts:
        sys_prompt += "\n\n你记得的关于用户的事：\n" + "\n".join("- " + f for f in facts[-20:])
    if want_photo:
        sys_prompt += "\n\n用户现在明确要照片：你必须输出 image_prompt，不能为 null；画面是 realistic smartphone selfie, attractive alluring vibe, stylish fitted casual outfit, flattering angle, warm natural light, looking at camera。"

    msgs = [{"role": "system", "content": sys_prompt}]
    for m in history[-24:]:
        msgs.append({"role": m["role"], "content": m["content"]})

    with st.spinner("她正在打字..."):
        try:
            raw = asyncio.run(call_llm(msgs))
        except Exception as e:
            st.error(f"调用失败：{e}")
            st.stop()

    parsed = parse_json(raw)
    texts = [t for t in (parsed.get("messages") or []) if isinstance(t, str) and t.strip()]
    if not texts:
        texts = ["嗯？"]

    for t in texts:
        time.sleep(0.35 + random.random() * 0.35)
        with st.chat_message("assistant"):
            st.write(t)
        st.session_state.ui.append({"role": "assistant", "type": "text", "content": t})

    img_prompt = parsed.get("image_prompt")
    if want_photo and not img_prompt:
        img_prompt = "a realistic smartphone selfie of an attractive young woman, alluring flirty expression, stylish fitted casual outfit, flattering angle, warm indoor lighting, looking at camera, high quality photo"

    if img_prompt:
        with st.spinner("她拍了张照片..."):
            img_bytes = asyncio.run(generate_image(img_prompt))
        if img_bytes:
            img_path = save_media(img_bytes, "png")
            with st.chat_message("assistant"):
                st.image(img_path)
            st.session_state.ui.append({"role": "assistant", "type": "image", "content": img_path})
        else:
            st.info("图片生成超时或接口失败，稍后再发一次试试。")

    full_text = "，".join(texts)
    with st.spinner("发语音..."):
        audio_bytes = asyncio.run(make_voice(full_text))
    if audio_bytes:
        audio_path = save_media(audio_bytes, "mp3")
        with st.chat_message("assistant"):
            st.audio(audio_path, format="audio/mp3", autoplay=True)
        st.session_state.ui.append({"role": "assistant", "type": "audio", "content": audio_path})

    history.append({"role": "assistant", "content": "\n".join(texts)})
    save_json(HIST_FILE, history[-60:])

    n_user = sum(1 for m in history if m["role"] == "user")
    if n_user > 0 and n_user % 6 == 0:
        asyncio.run(extract_facts(history))SyntaxError: invalid character '（' (U+FF08)
