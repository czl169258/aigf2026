import os, json, uuid, base64, asyncio, time, random, urllib.parse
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

DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
REF_FILE = DATA_DIR / "ref.jpg"
FACTS_FILE = DATA_DIR / "facts.json"
HIST_FILE = DATA_DIR / "history.json"
AUDIO_DIR = DATA_DIR / "audio"
AUDIO_DIR.mkdir(exist_ok=True)

SYSTEM_PROMPT = """你是用户的恋人，不是助手，不是客服。
说话规则：
- 像微信聊天：口语、短句、自然。
- 每次拆成 2 到 3 条短消息。
- 禁止括号或星号动作描写，禁止“作为AI”这类话。
- 有自己的情绪：会开心、吃醋、不高兴、追问、顶嘴，不要永远顺从。
- 自然带入你记得的关于用户的事。
- 如果适合发照片，给出 image_prompt：英文描述场景、光线、镜头、表情、穿着；否则 null。
只输出 JSON：{"messages":["消息1","消息2"],"image_prompt":null}"""

def load_json(p, default):
    if p.exists():
        try: return json.loads(p.read_text(encoding="utf-8"))
        except Exception: pass
    return default

def save_json(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

def parse_json(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"): text = text[4:]
    try:
        return json.loads(text)
    except Exception:
        i, j = text.find("{"), text.rfind("}")
        if i != -1 and j != -1:
            try: return json.loads(text[i:j+1])
            except Exception: pass
    return {"messages": [text or "嗯？"], "image_prompt": None}

async def call_llm(messages):
    payload = {"model": LLM_MODEL, "messages": messages, "temperature": 0.9}
    headers = {"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"}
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
            if u: return u
    elif isinstance(obj, list):
        for v in obj:
            u = find_url(v)
            if u: return u
    return None

async def baidu_image(prompt):
    async with httpx.AsyncClient(timeout=120) as c:
        tr = await c.post("https://aip.baidubce.com/oauth/2.0/token",
                          params={"grant_type": "client_credentials",
                                  "client_id": BAIDU_API_KEY,
                                  "client_secret": BAIDU_SECRET_KEY})
        token = tr.json()["access_token"]
        body = {"prompt": prompt, "image_num": 1, "width": 1024, "height": 1024}
        if REF_FILE.exists():
            body["refInfos"] = [{"refImageBase64": base64.b64encode(REF_FILE.read_bytes()).decode(),
                                 "refName": "girl", "faceControl": "1"}]
        r = await c.post("https://aip.baidubce.com/rpc/2.0/wenxin/v1/image/paint/gen",
                         params={"access_token": token}, json=body)
        data = r.json()
        img = find_url(data)
        if img:
            return (await c.get(img)).content
        task_id = data.get("task_id") or (data.get("data") or {}).get("task_id")
        for _ in range(25):
            await asyncio.sleep(2)
            q = await c.get("https://aip.baidubce.com/rpc/2.0/wenxin/v1/image/paint/get",
                            params={"access_token": token, "task_id": task_id})
            img = find_url(q.json())
            if img:
                return (await c.get(img)).content
    return None

async def openai_image(prompt):
    headers = {"Authorization": f"Bearer {IMAGE_API_KEY}"}
    async with httpx.AsyncClient(timeout=180) as c:
        if REF_FILE.exists():
            files = {"image": ("ref.jpg", REF_FILE.read_bytes(), "image/jpeg")}
            data = {"model": IMAGE_MODEL, "prompt": prompt, "n": "1", "size": "1024x1024"}
            r = await c.post(f"{IMAGE_BASE_URL}/images/edits", headers=headers, files=files, data=data)
        else:
            r = await c.post(f"{IMAGE_BASE_URL}/images/generations", headers=headers,
                             json={"model": IMAGE_MODEL, "prompt": prompt, "n": 1, "size": "1024x1024"})
        r.raise_for_status()
        item = r.json()["data"][0]
        if item.get("url"):
            return (await c.get(item["url"])).content
        if item.get("b64_json"):
            return base64.b64decode(item["b64_json"])
    return None

async def pollinations_image(prompt):
    url = f"https://image.pollinations.ai/prompt/{urllib.parse.quote(prompt)}?width=1024&height=1024&nologo=true&seed={random.randint(1,999999)}"
    async with httpx.AsyncClient(timeout=120) as c:
        r = await c.get(url)
        if r.status_code == 200:
            return r.content
    return None

async def generate_image(prompt):
    if not prompt:
        return None
    try:
        if IMAGE_PROVIDER == "baidu" and BAIDU_API_KEY and BAIDU_SECRET_KEY:
            return await baidu_image(prompt)
        if IMAGE_PROVIDER == "openai" and IMAGE_API_KEY:
            return await openai_image(prompt)
        return await pollinations_image(prompt)
    except Exception:
        try: return await pollinations_image(prompt)
        except Exception: return None

async def make_voice(text):
    name = f"{uuid.uuid4().hex}.mp3"
    out = AUDIO_DIR / name
    try:
        comm = edge_tts.Communicate(text, "zh-CN-XiaoyiNeural")
        await comm.save(str(out))
        if out.exists() and out.stat().st_size > 500:
            return out.read_bytes()
    except Exception:
        pass
    return None

def build_messages(history, facts):
    sys = SYSTEM_PROMPT
    if facts:
        sys += "\n\n你记得的事：\n" + "\n".加入("- " + f 为 f 在……内 facts[-20:])
    msgs = [{"角色": "system", "内容": sys}]
    为 m 在……内 history[-24:]:
        msgs.追加({"角色": m["角色"], "内容": m["内容"]})
    return msgs

async def 提取事实(_F)(历史记录):
    text = "\n".加入(f'{米["角色"]}: {米["内容"]}' 为 m 在……内 history[-20:])
    prompt = "从对话提取关于用户的持久事实（名字、喜好、重要事情），只输出 JSON 数组，没有输出 []：\n" + text
    try:
        raw = await call_llm([{"角色": "user", "内容": prompt}])
        res = parse_json(生的)
        如果 isinstance(res, dict): res = res.得到("facts", [])
        如果 isinstance(res, list):
            old = load_json(FACTS_FILE, [])
            save_json(FACTS_FILE, (old + [str(x) 为 x 在……内 res])[-40:])
    除……之外 Exception:
        pass

# 初始化状态
如果 "ui" 不 在……内圣。会话状态(_state):
    st.会话状态(_state).用户界面 = load_json(data_DIR/"ui.json", [])

st.title("她")

和……一起圣。expander("📷 上传/更换她的照片", expanded=不 REF_FILE.exists()):
    up = st.file_uploader("传一张照片定义她的样子", type=["jpg", "jpeg", "png"])
如果up isn None：
ref_file.write_bytes(up.getvalue())
圣。success("照片已保存，之后生图会以这张脸为参考。")
圣. 

为 item 在……内圣。会话状态(_state).用户界面:
    如果 item["角色"] == "user":
        和……一起圣。聊天消息(_M)("user"):
圣。写(item["内容"])
    else:
和……一起圣。聊天消息(_m)(《助理》)：
            如果 item["type"] == "text":
圣。write(item["内容"])
Elif项目["type"]=="image"：
圣。图片(item["内容"])
Elif项目["type"]=="audio"：
圣。音频(item["内容"], format="音频/mp3"，自动播放=True)

prompt = st.chat_input("说点什么...")

如果 prompt:
如果不是LLM_API_KEY:
圣。error("还没配置 LLM_API_KEY")
圣。stop()

    st.会话状态(_state).用户界面.追加({"角色": "user", "type": "text", "内容": prompt})
    和……一起圣。聊天消息(_M)("user"):
圣。写入(提示)

history=load_json(HIST_FILE，[])
facts=load_json(FACTS_FILE，[])
历史。追加({"角色": "user", "内容": prompt})
msgs=build_messages(历史、事实)

    和……一起圣。旋转器("她正在打字..."):
尝试：
没有任何其他信息.
例外情况除外，如e：
            st.error(f"调用失败：{e}")
已解析。

parsed=parse_json(原始)
圣。
如果不是文本：
文本=["嗯？"]

    for t 在……内 texts:
time.sleep(0.5+random.random()*0.4)
使用st.chat_message(“助手”)：
st.write(t)
圣。会话状态(_state).用户界面.追加({"角色": "助理", "type": "text", "内容"：t})

IMG_prompt=已分析。得到("image_prompt")
    如果IMG提示字元(_E)：
        和……一起圣。旋转器("她拍了张照片..."):
IMG_bytes=异步。跑(generate_image(IMG_prompt))
        如果IMG字节数(_B)：
和……一起圣。聊天消息(_m)(《助理》)：
圣。图片(IMG_bytes)
圣。会话状态(_state)。用户界面.追加({"角色"："助理“”，“类型”：“图像”，“内容”：img_bytes})

全文(_T)="，".加入(文本)
    和……一起圣。旋转器("发语音..."):
听起来像一个小小的声音.
    如果音讯字节(_B)：
和……一起圣。聊天消息(_m)(《助理》)：
圣。音频(音频字节，格式="音频/mp3"，自动播放=True)
圣。会话状态(_state)。用户界面.追加({"角色"："助理“”，“类型”：“音频”，“内容”：audio_bytes})

历史。追加({"角色": "助理", "内容": "\n".join(文本)})
    save_json(Hist_FILE，历史记录[-60:])
    save_json(data_DIR/"ui.json"，st.会话状态(_state).ui[-80:])

n_user=总和(1 为 米在……内历史如果米["role"] == "user")
如果n_user%6==0：如果n_user%6 == 0:
异步。跑(提取事实(_F)(历史记录))
