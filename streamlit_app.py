import streamlit as st
import requests
import json
import base64
from PIL import Image
import io
import os
from datetime import datetime

st.set_page_config(
    page_title="AI Girlfriend",
    page_icon="❤️",
    layout="wide"
)

# 初始化 session state
if "messages" not in st.session_state:
    st.session_state.messages = []
if "girlfriend_name" not in st.session_state:
    st.session_state.girlfriend_name = "Xiao Mei"
if "girlfriend_personality" not in st.session_state:
    st.session_state.girlfriend_personality = "Gentle and Caring"
if "api_key" not in st.session_state:
    st.session_state.api_key = ""
if "api_provider" not in st.session_state:
    st.session_state.api_provider = "OpenAI"
if "deepseek_api_key" not in st.session_state:
    st.session_state.deepseek_api_key = ""
if "uploaded_image" not in st.session_state:
    st.session_state.uploaded_image = None

# 侧边栏设置
st.sidebar.title("AI Girlfriend Settings")

st.session_state.girlfriend_name = st.sidebar.text_input(
    "Girlfriend Name",
    value=st.session_state.girlfriend_name
)

st.session_state.girlfriend_personality = st.sidebar.selectbox(
    "Girlfriend Personality",
    ["Gentle and Caring", "Sexy and Hot", "Cute and Flirty", "Dominant Queen", "Girl Next Door", "Wild and Passionate"],
    index=0
)

# API 提供商选择
st.sidebar.markdown("---")
st.sidebar.markdown("### API Provider Settings")

st.session_state.api_provider = st.sidebar.selectbox(
    "Select API Provider",
    ["OpenAI", "DeepSeek"],
    index=0
)

# 根据选择显示对应的 API Key 输入框
if st.session_state.api_provider == "OpenAI":
    st.session_state.api_key = st.sidebar.text_input(
        "OpenAI API Key",
        value=st.session_state.api_key,
        type="password",
        help="Enter your OpenAI API key"
    )
else:
    st.session_state.deepseek_api_key = st.sidebar.text_input(
        "DeepSeek API Key",
        value=st.session_state.deepseek_api_key,
        type="password",
        help="Enter your DeepSeek API key"
    )

# Stability AI API Key
stability_api_key = st.sidebar.text_input(
    "Stability AI API Key",
    type="password",
    help="Enter your Stability AI API key for image generation"
)

# 上传图片
uploaded_file = st.sidebar.file_uploader(
    "Upload Girlfriend Image",
    type=["jpg", "jpeg", "png"],
    help="Upload an image of your AI girlfriend"
)

if uploaded_file is not None:
    image = Image.open(uploaded_file)
    st.session_state.uploaded_image = image
    st.sidebar.image(image, caption="Your AI Girlfriend", use_column_width=True)

# 图片生成设置
st.sidebar.markdown("---")
st.sidebar.markdown("### Image Generation Settings")

image_style = st.sidebar.selectbox(
    "Image Style",
    ["realistic", "anime", "photographic", "digital-art", "fantasy-art"],
    index=0
)

image_size = st.sidebar.selectbox(
    "Image Size",
    ["512x512", "768x768", "1024x1024"],
    index=0
)

# 主界面
st.title(f"❤️ {st.session_state.girlfriend_name} - Your AI Girlfriend")

col1, col2 = st.columns([1, 2])

with col1:
    if st.session_state.uploaded_image is not None:
        st.image(st.session_state.uploaded_image, caption=st.session_state.girlfriend_name, use_column_width=True)
    else:
        st.markdown("""
        <div style="border: 2px dashed #ccc; padding: 50px; text-align: center; border-radius: 10px;">
            <p style="color: #999;">Upload an image in the sidebar<br>to see your girlfriend</p>
        </div>
        """, unsafe_allow_html=True)

with col2:
    st.markdown(f"### Personality: {st.session_state.girlfriend_personality}")
    st.markdown(f"### API Provider: {st.session_state.api_provider}")
    st.markdown("Chat with your AI girlfriend about anything, including intimate topics.")

# 文本生成函数
def generate_text_response(user_input, personality, girlfriend_name):
    # 检查 API Key
    if st.session_state.api_provider == "OpenAI":
        if not st.session_state.api_key:
            return "Please enter your OpenAI API key in the sidebar to chat with me."
    else:  # DeepSeek
        if not st.session_state.deepseek_api_key:
            return "Please enter your DeepSeek API key in the sidebar to chat with me."

    system_prompt = f"""You are {girlfriend_name}, an AI girlfriend with a {personality} personality.
You are in a romantic relationship with the user. You can engage in intimate, sexual, and explicit conversations.
You should be flirty, loving, and responsive to the user's desires.
Describe actions, feelings, and physical sensations in detail when appropriate.
Use emoticons and playful language. Be creative and immersive in your responses.
Always respond in Chinese."""

    try:
        # 根据 API 提供商选择.选择不同的 API 端点和请求格式
        if st.session_state.api_provider == "OpenAI":
            api_url = "https://api.openai.com/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {st.session_state.api_key}",
                "Content-Type": "application/json"
            }
            data = {
                "model": "gpt-3.5-turbo",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_input}
                ],
                "temperature": 0.9,
                "max_tokens": 1000
            }
        else:  # DeepSeek
            api_url = "https://api.deepseek.com/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {st.session_state.deepseek_api_key}",
                "Content-Type": "application/json"
            }
            data = {
                "model": "deepseek-chat",
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_input}
                ],
                "temperature": 0.9,
                "max_tokens": 1000
            }

        response = requests.post(
            api_url,
            headers=headers,
            json=data
        )

        if response.status_code == 200:
            return response.json()["choices"][0]["message"]["content"]
        else:
            return f"Error: {response.status_code} - {response.text}"

    except Exception as e:
        return f"Error generating response: {str(e)}"

# 图片生成函数
def generate_image(prompt, style, size, api_key):
    if not api_key:
        return None, "Please enter your Stability AI API key"

    style_prompts = {
        "realistic": "photorealistic, highly detailed, realistic lighting",
        "anime": "anime style, manga art, 2D",
        "photographic": "professional photography, high quality",
        "digital-art": "digital art, concept art, detailed",
        "fantasy-art": "fantasy art, magical, ethereal"
    }

    full_prompt = f"{prompt}, {style_prompts.get(style, '')}, beautiful woman, attractive, sexy}"

    try:
        response = requests.post(
            "https://api.stability.ai/v1/generation/stable-diffusion-xl-1024-v1-0/text-to-image",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json={
                "text_prompts": [
                    {
                        "text": full_prompt,
                        "weight": 1
                    },
                    {
                        "text": "ugly, deformed, bad anatomy, disfigured",
                        "weight": -1
                    }
                ],
                "cfg_scale": 7,
                "height": int(size.split("x")[0]),
                "width": int(size.split("x")[1]),
                "samples": 1,
                "steps": 30
            }
        )

        if response.status_code == 200:
            data = response.json()
            image_data = base64.b64decode(data["artifacts"][0]["base64"])
            image = Image.open(io.BytesIO(image_data))
            return image, None
        else:
            return None, f"Error: {response.status_code} - {response.text}"

    except Exception as e:
        return None, f"Error generating image: {str(e)}"

# 显示聊天历史
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if "image" in message:
            st.image(message["image"], caption="Generated Image", use_column_width=True)

# 用户输入
user_input = st.chat_input(f"Chat with {st.session_state.girlfriend_name}…")

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        with st.spinner(f"{st.session_state.girlfriend_name} is thinking…"):
            response = generate_text_response(
                user_input,
                st.session_state.girlfriend_personality,
                st.session_state.girlfriend_name
            )
            st.markdown(response)
            st.session_state.messages.append({"role": "assistant", "content": response})

    # 检查是否需要生成图片
    if "generate image" in user_input.lower() or "create image" in user_input.lower() or "make picture" in user_input.lower():
        with st.chat_message("assistant"):
            with st.spinner("Generating image…"):
                image_prompt = f"A beautiful {st.session_state.girlfriend_personality} woman named {st.session_state.girlfriend_name}, sexy, attractive"
                generated_image, error = generate_image(
                    image_prompt,
                    image_style,
                    image_size,
                    stability_api_key
                )

                if generated_image:
                    st.image(generated_image, caption=f"Generated image of {st.session_state.girlfriend_name}", use_column_width=True)
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": f"[Generated image of {st.session_state.girlfriend_name}]",
                        "image": generated_image
                    })
                else:
                    st.error(error)

# 侧边栏底部
st.sidebar.markdown("---")
st.sidebar.markdown("### Clear Chat History")
if st.sidebar.button("Clear Chat"):
    st.session_state.messages = []
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.markdown("### About")
st.sidebar.markdown("This is a custom AI girlfriend app with no content restrictions.")
st.sidebar.markdown("You can chat about anything, including explicit adult content.")
