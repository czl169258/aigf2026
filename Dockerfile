FROM如何使用
工作目录/应用程序
RUNPIP安装--no-cache-dir fastapi"uvicorn[标准]"httptx python-多部分pydantic
COPY . .
CMD ["uvicorn", "主要：应用", "--主机", "0.0.0.0", "--端口", "7860"]
