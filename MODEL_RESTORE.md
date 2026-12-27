# 模型恢复

仓库中的 chat.7z.001 等分卷是 chat.gguf 的无压缩备份。先通过 Git LFS 获取所有分卷的实际内容，并将它们放在同一目录。

用 Bandizip 或 7-Zip 打开 chat.7z.001，把 chat.gguf 解压到项目根目录。分卷不会自动解压。

runtime 中的 GGUF 文件也由 Git LFS 管理。