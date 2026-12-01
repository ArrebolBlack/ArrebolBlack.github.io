# 个人主页 · 博客发文指南

一篇博客对应一个目录。以 `blog_src/robot-notes/post.md` 为例，发布后的地址是 `/blog/robot-notes.html`。你可以修改标题。目录名决定永久链接，发布后请保持稳定。

## 1. 新建文章

在项目根目录打开 PowerShell，使用 Python 3.12 或更新版本。首次使用时安装依赖。

```powershell
python -m pip install -r requirements.txt
```

复制模板，给新目录取一个唯一的名字，使用小写英文字母、数字和短横线。

```powershell
Copy-Item -Recurse blog_src/_template blog_src/robot-notes
New-Item -ItemType Directory -Force blog_src/robot-notes/images
```

打开 `blog_src/robot-notes/post.md`。顶部两行 `---` 之间是文章信息，下面是 Markdown 正文。写作期间保留模板中的 `draft: true`。

```markdown
---
title: "机器人实验笔记"
date: "2026-12-01"
summary: "记录这次抓取实验的设置和主要发现。"
tags: ["机器人", "实验笔记"]
image: "images/setup.jpg"
draft: true
---

## 实验设置

![桌面上的机械臂和相机](images/setup.jpg)
```

把日期换成实际发文日期，把 `setup.jpg` 换成你放在 `images/` 里的文件。没有封面时可以删掉 `image` 字段。正文支持列表、链接、表格和围栏代码块。首页按文章日期从新到旧展示前三篇，博客列表展示全部已发布文章。

## 2. 本地预览

写作时，可以指定一篇草稿加入本地预览。

```powershell
python build.py --serve --preview-post robot-notes
```

打开 [本地博客列表](http://127.0.0.1:8000/blog.html)，点击文章核对标题、正文和配图。保存修改后，刷新浏览器即可重新构建并查看。按 `Ctrl+C` 退出。

准备发布时把该文的 `draft` 改为 `false`，运行 `python build.py --serve`，从[本地首页](http://127.0.0.1:8000/)检查读者即将看到的版本。预览使用临时目录。需要生成可部署的 `_site/` 时，运行 `python build.py`。

## 3. 推送发布

此仓库的部署工作流使用 GitHub Actions，发布源可在仓库的 **Settings → Pages → Build and deployment → Source** 中查看。

确认预览后，将文章目录连同图片提交到 `main` 分支并推送。以下命令适用于当前已在 `main` 分支的情况。

```powershell
git add -- blog_src/robot-notes
git commit -m "发布机器人实验笔记"
git push origin main
```

GitHub Actions 构建并发布站点，可以在仓库的 **Actions** 页面查看进度。成功后可从[线上博客列表](https://arrebolblack.github.io/blog.html)打开文章。日常发文只需提交文章目录。

要撤下文章，将 `draft` 改回 `true`，提交并推送。以下划线开头的目录（包括 `_template` 和已有草稿）始终排除在站点构建之外。这个 GitHub 仓库是公开的，希望保密的稿件和图片请留在本机，直到可以公开时再提交。
