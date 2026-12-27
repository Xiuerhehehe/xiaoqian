# 小千 4B · Windows 本地助手

双击 Start.cmd 启动，Stop.cmd 关闭，Restart.cmd 重启。浏览器访问 http://127.0.0.1:19940/ 。支持聊天增强 v0.7、经典 v0.6 和关闭适配器。关闭适配器后仍保留人设及记忆功能。使用原有的识图、附件、粘贴、搜索、项目、历史、临时对话、分层记忆、主题和上下文压缩等功能。

普通会话和记忆存放在当前 Windows 账户的 AppData/LocalLow/XiaoQian-Community/data，服务状态和日志在同级的 19940 目录。首次启动有独立空库，不读取旧版数据库。同一账户运行多个社区版副本会共用社区版数据。先关闭原版释放显存。默认设备 Vulkan1，可用环境变量 XQ_DEVICE 指定其他可用 Vulkan 设备。

## 换电脑运行

使用 Windows x64、Python 3.12 和兼容的 Vulkan 驱动。在本目录运行以下命令安装依赖。已有兼容 Python 环境和完整离线资源的电脑可以直接启动。

~~~bat
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

仓库包含两份 LoRA、程序和网页。请配套放入 chat.gguf、runtime 和 semantic，详见 assets.json。chat.gguf 是这两份适配器使用的 Qwen3.5 4B MrEcho3453 Q4_K_M 聊天权重副本，不能用任意同名文件替换。运行 python -B check_assets.py 核对资源。原设定为 RTX 3050 Ti Laptop 4GB，启动前检查显存。

## 准备发布

只提交 Git 允许的项目文件，先检查 git status。请勿把整个本地目录直接拖进网页上传。大模型、推理运行库、语义组件及本机数据默认排除，另行分发配套资源才可完整运行。上传前核对权重、运行库和形象素材的来源与再分发许可。本项目没有代为指定许可证。请勿把个人记录、导出的记忆或日志加入仓库。
