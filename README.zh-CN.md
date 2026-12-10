# claude-pick

[English](README.md) · 简体中文 · [Deutsch](README.de.md)

我用这个终端选择器，按标题、工作目录或会话 ID 查找本地的 Claude Code 会话。它把最近修改的会话排在最前面，每个标题旁边显示项目文件夹、文件大小和修改时间。

## 从克隆目录运行

我在 macOS 上用 Python 3.9.6 和 3.14.6，在仓库目录里测试过这些命令。选择器使用 Python 的 `curses` 模块。我不用登录、也不用打开会话就能打印列表。

```sh
./claude-pick --list
```

每一行显示会话 ID 的前八个字符和最多 60 个字符的标题。最后一行给出会话数量。

要选择一个会话，我在终端里打开选择器。

```sh
./claude-pick
```

我输入文字来过滤列表，用方向键选中一行，按 Enter 恢复会话，或按 Esc 退出。要恢复会话，我的 `PATH` 里需要有能用的 Claude Code。选择器会把 `--resume` 和完整的会话 ID 传给 `claude`。如果记录的工作目录是绝对路径且可以访问，它就使用这个目录；否则保留我启动选择器时所在的目录。

只有在我用下面这个参数启动时，选择器才会请求 Remote Control。我的 Claude Code 必须支持 `--remote-control` 才能用这个选项。

```sh
./claude-pick --remote-control
```

## 安装一份副本

要在本地 bin 目录里放一份，我在克隆目录里运行这些命令。

```sh
mkdir -p "$HOME/.local/bin"
install -m 755 ./claude-pick "$HOME/.local/bin/claude-pick"
"$HOME/.local/bin/claude-pick" --list
```

## 选择器读取什么

我的会话日志放在 `~/.claude/projects` 下。选择器读取每个可见项目目录里直接存放的非空 `.jsonl` 文件。它依次使用最后一个非空的自定义标题、最后一个非空的摘要、第一条非空的用户消息文本。三者都没有时，显示 `(untitled)`。

第一次扫描会读取每个日志。之后的扫描对元数据仍然一致的文件，会复用 `~/.cache/claude-pick-v3.json` 里的标题和工作目录。这个缓存里可能包含第一条用户消息的文本。

## 离线测试

我在克隆目录里运行测试套件。

```sh
python3 tests/smoke.py
```

它使用合成的日志、临时 home 目录、模拟终端，以及一个 `claude` 的替身。
