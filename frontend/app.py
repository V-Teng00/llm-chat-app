import streamlit as st
import requests
import os

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")

st.title("Chat with AI")

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    st.chat_message(msg["role"]).write(msg["content"])

if prompt := st.chat_input("Say something"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.chat_message("user").write(prompt)

    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_text = ""
        response = requests.post(
            "http://localhost:8000/chat",
            json={"message": prompt},
            stream=True,
        )
        for chunk in response.iter_content(chunk_size=None, decode_unicode=True):
            full_text += chunk
            placeholder.markdown(full_text)

    st.session_state.messages.append({"role": "assistant", "content": full_text})