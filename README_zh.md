# dd1-ai-mod-art-pipeline

[English](./README.md) | [简体中文](./README_zh.md)

一套面向 **《暗黑地牢 1》（Darkest Dungeon 1）职业 Mod** 的端到端 AI 辅助美术、**序列帧（Flipbook）动画**、**预乘 Alpha（PMA）打包** 与 **Spine 2.1.27 校验** 工作流工具链。

本仓库聚焦于打通“AI 生图 / 图生视频”到“DD1 十年前老引擎渲染规范”之间的最后一公里，专门解决游戏内白边闪烁、AI 走路鬼畜、480p 纹理抖动、头身比例跑偏与二进制 `.skel` 打包问题。

> **定位声明**：这套管线**不能**把 AI 生成变成大师级逐帧手绘；它解决的是工程合规性、~3.9 头身比例统一、单步态循环抽取、零白边 PMA 贴图，以及预算可控的门控迭代流程。在工坊发布作品时，请务必在简介前端如实声明 AI 辅助制作。

---

## 核心特性

- **混合序列帧架构（Hybrid Flipbook）**：只把视频生成额度用在最影响观感的 3 个循环动画（`idle`、`combat`、`walk`）；攻击采用“静态单帧 + 单一 `.fx` 来源 + Spine 骨骼 `20` 位移曲线”，`defend` 与 `defend_<mode>` 严格遵循 18/18 原版英雄实证规律保持 **`dur = 0.000s` 静止姿态（`bones: []`）**，消除闪避循环抖动。
- **严格 PMA 数学转换与零容忍审计**：所有导出图集严格满足 `max(R,G,B) <= Alpha` 且 `Alpha == 0 => RGB == 0`，配合 `pma_audit.py` 自动审计与 `from_pma()` 还原，彻底消除游戏内白边。
- **单步态周期自动切帧**：`find_walk_stride.py` 通过下半身 45% 区域灰度 L1 曲线（自动过滤峰值平顶并支持 RGBA 透明度加权）跳过“半步换脚极小值”，精确截取一个完整同脚周期。
- **解剖身高对齐、`x = 0` 水平核查与自适应分级调色**：`audit_world_scales.py` 在统一地面基线（默认 `y_bot = 0.0u`，支持 `--y-offset`）上核查全部动作并按**头顶至脚底解剖身高**对齐（避免高领/王冠/长柄法杖压小人体比例），同时校验相对 Spine `x = 0`（`floor` 原点）的脚心水平偏移 `x_ft`；`dd1_grade.py` + `grade_compare_board.py` 提供 5+1 双峰分级预设、发光色保护与**帧锁噪点**。
- **纯 Python Spine 2.1.27 `.skel` 打包与多形态零新增贴图别名**：支持零外部商业软件依赖的 `.skel` 读写、`spine21.py` 字节级往返验证、`<= 3072x2048` 自动缩帧适配，以及多形态 `combat_<mode>` / `defend_<mode>` 零新增 PNG 复用。
- **即插即用的 AI Agent Skill**：既可纯命令行运行（含 `ai_image.py --check-models` 模型探测），也可直接放入支持 `SKILL.md` 的 AI 编程代理中作为技能使用。

---

## 管线架构概览

### 1. 五阶段门控工作流（Gate 0 – Gate 4）
1. **Gate 0 — 备份与密钥卫生**：操作前备份现有 `mod/` 美术资源；API 密钥与地址全部通过环境变量读取。
2. **Gate 1 — 概念与参考锁定（0 视频消耗）**：提取单帧未打光原版英雄作为 ~3.8–4.1 头身比例蓝图，拼装 Master Reference Card，并锁定单帧画风参考图。
3. **Gate 2 — 单动作端到端验证（仅跑 `idle`）**：生成首尾帧闭环且锁定右向视线的 `idle` 视频，抠图打包并导出与未打光参考英雄的并排预览 GIF，确认比例和贴图无误后再烧后续视频额度。
4. **Gate 3 — 全姿势总览与统一比例审计**：在提交剩余视频和批产前，核查 `combat` / 起手半步 `walk` 主帧的肩臂解剖、武器左右手、手指数量与 `>=12%` 留白，并用 `audit_world_scales.py` 在统一地面基线（`y_bot = 0.0u`、解剖身高对齐及 `x = 0` 水平 `x_ft` 对齐）上完成全动作核验。
5. **Gate 4 — 自适应调色、PMA 打包、审计与发布**：通过 `recommend_dd1_preset()` + `grade_compare_board.py` 选定预设（避免二次压黑暗色立绘/封面），默认保留原版美德/折磨光晕与铁冠，派生 4 套独立 `_A/_B/_C/_D` 皮肤，跑通 `pma_audit.py`（0 失败），隔离干净的工坊目录 `mod/`（含 `modfiles.txt`、0 `starting_save/`、`Short <= 255B`、`Desc < 8,000B`、禁用行内 `[code]` 标签）与本地测试目录 `mods/<Mod>/` 及独立 `1920x1080` 双语照片墙 `<Mod>_workshop_gallery/`（单张 PNG/GIF `< 2 MB`、剔除本地开发参数），实机验收后再推送工坊。

### 2. 前后端职责切分

| 层级 | 负责内容 | 具体细节 |
| :--- | :--- | :--- |
| **生图提示词（前端）** | 不可逆的造型与构图 | ~3.9 头身比、锐利蘸水笔墨线、大块黑影、迈步瞬间、武器手朝向、`>=12%` 绿幕/蓝幕留白、**无地面阴影** |
| **Python 脚本（后端）** | 确定性调色、骨骼与引擎合规 | 阴影密度压暗（`dd1_grade.py`）、帧锁羊皮纸噪点、发光特效保护、430px 身高对齐、脚底质心锚定、`to_pma()` |

---

## 仓库结构与脚本说明

```text
dd1-ai-mod-art-pipeline/
├── SKILL.md                        # AI Agent Skill 入口（适用于 Antigravity / Claude Code / Codex / Cursor）
├── README.md                       # 英文文档
├── README_zh.md                    # 中文文档
├── LICENSE                         # MIT 开源协议（Copyright (c) 2026 BellaCiao）
├── requirements.txt                # Pillow, numpy, requests
├── .env.example                    # 环境变量配置模板（无真实密钥）
├── docs/
│   ├── dd1_engine_pitfalls.md      # PMA 数学原理、Spine 2.1.27 契约、图集上限与工坊上传坑点
│   ├── prompt_and_api_playbook.md  # 参考图锁定、单步态数学、图集切分与自检清单
│   └── retrospective_zh.md         # 工程实战复盘与真实踩坑记录
├── scripts/
│   ├── video_to_frames.py          # FFmpeg 抽帧 + 绿/蓝幕智能抠图、分色去溢色 + pad_on_chroma 预清理
│   ├── find_walk_stride.py         # 下半身 L1 谷底分析器（过滤峰值平顶、兼容 RGBA），定位单个完整步态周期
│   ├── pack_flipbook.py            # 帧归一化、贴地锚定（--y-offset）、3072x2048 自动适配与 PMA/.atlas/.skel 打包
│   ├── audit_world_scales.py       # 全动作统一 Spine 2.1.27 世界身高、接地基线与 x=0 水平偏移对比审计图生成
│   ├── dd1_grade.py                # Straight-Alpha 5+1 双峰分级预设 + recommend_dd1_preset + 帧锁噪点
│   ├── grade_compare_board.py      # 真实地牢背景上的多预设调色并排对照图生成
│   ├── grade_mod_sprites.py        # 幂等按皮肤独立调色工具（默认 --skins A）及可选封面分级
│   ├── pma_audit.py                # 全量 PNG 零容忍 PMA 合规审计
│   ├── spine21.py                  # Spine 2.1.x 二进制 .skel 读写与字节级往返校验
│   ├── update_modfiles.py          # 生成按字典序排列的 UTF-8 无 BOM / LF 格式 modfiles.txt（排除 starting_save 与 .log）
│   ├── ai_image.py                 # 通用 OpenAI 兼容 /v1/images 生图/改图脚本（支持 --check-models 模型探测）
│   ├── seedance_video.py           # 跨平台 Seedance 兼容图生视频任务提交与轮询脚本
│   └── seedance_video.ps1          # Windows PowerShell 版 Seedance 图生视频脚本
└── tests/
    └── test_pipeline_smoke.py      # 离线合成测试套件（零外部素材、零网络请求）
```

### 常用命令速查

```bash
# 1. 提取走路视频全帧 -> 定位单步态周期 -> 按单周期重采样 32 帧
python scripts/video_to_frames.py --video path/to/walk.mp4 --frames 32 --fps 30 --key-color green
python scripts/find_walk_stride.py --frames-dir path/to/frames_all
python scripts/video_to_frames.py --video path/to/walk.mp4 --start-frame 0 --end-frame 31 --frames 32 --fps 30 --prefix walk --key-color green

# 2. 打包为 PMA 图集 + .atlas + Spine 2.1.27 .skel（含 Route B 后期分级）
python scripts/pack_flipbook.py \
  --frames-dir path/to/frames_cut \
  --anim walk \
  --hero my_hero \
  --out-mod path/to/mod \
  --ref-skel path/to/template_flipbook.skel \
  --duration 1.07 \
  --target-h 430 \
  --dd1-grade post_heavy_v2 \
  --emissive-hue cool_cyan \
  --preview-gif path/to/walk_preview.gif

# 3. 从备份幂等批量调色英雄多皮肤及封面图
python scripts/grade_mod_sprites.py --mod-root path/to/mod --hero my_hero --preset post_heavy_v2 --include-covers

# 4. 审计整个 mod 目录的 PMA 合规性（必须返回 0）
python scripts/pma_audit.py --mod-root path/to/mod

# 5. 验证 .skel 二进制完整性并刷新 modfiles.txt
python scripts/spine21.py "path/to/mod/heroes/my_hero/anim/*.skel"
python scripts/update_modfiles.py --mod-root path/to/mod
```

---

## 快速开始

### 环境要求
- **Python 3.10+**（已在 Python 3.12 验证）
- **FFmpeg** 已加入系统 `PATH`（`video_to_frames.py` 解码 `.mp4` 时需要）

### 安装与离线自检

```bash
git clone https://github.com/<your-username>/dd1-ai-mod-art-pipeline.git
cd dd1-ai-mod-art-pipeline
pip install -r requirements.txt

# 运行全离线合成冒烟测试（无需游戏本体文件或任何 API Key）
python -m unittest discover -s tests -v
```

### 配置外部 API（可选）
如需调用 `scripts/ai_image.py` 或 `scripts/seedance_video.py` / `.ps1`，请参考 `.env.example` 在终端环境变量中配置 `IMAGE_API_BASE`、`IMAGE_API_KEY`、`VIDEO_API_BASE`、`VIDEO_API_KEY`（切勿将真实密钥写入仓库）。

---

## 作为 AI Agent Skill 安装

仓库根目录自带标准 [SKILL.md](./SKILL.md)。你可以直接将整个文件夹复制或软链接到你的 AI 编程工具 Skills 目录中（如 `~/.gemini/config/skills/dd1-ai-mod-art-pipeline`、`~/.claude/skills/` 或 `.agents/skills/`），AI 代理就会自动按五阶段门控与引擎硬约束执行工作流。

---

## 配套生态

- **《暗黑地牢 1》机制代码与语法静态检查知识库**：本仓库仅专注 **美术、动画、PMA 打包与工坊发布工具链**。如果需要 `.darkest`、Buff/Effect 机制词条查询、2026 Build 28385 新特性及静态配置校验，请配合外部开源社区项目 [Non-night/darkest-dungeon-kb](https://github.com/Non-night/darkest-dungeon-kb) 使用（本项目未打包其文件，请遵循原仓库自身协议）。

---

## 延伸阅读

- [引擎坑点与打包契约](./docs/dd1_engine_pitfalls.md) — PMA 数学、双色键溢色抑制、Spine 2.1.27 缩放与锚定、`defend`/`death` 双动画契约及 Steam 工坊 CLI 坑点。
- [提示词、参考锁定与 API 手册](./docs/prompt_and_api_playbook.md) — Gate 1 比例蓝图、留白与左右手约束、Seedance 参数及透明网格切分。
- [工程复盘：AI 管线硬刚 DD1 美术的踩坑记录](./docs/retrospective_zh.md) — 关于混合序列帧、未打光基准与 AI 美术社区边界的真实总结。

---

## 法律、版权与 AI 声明

- **开源协议**：基于 [MIT License](./LICENSE) 开源（`Copyright (c) 2026 BellaCiao`）。
- **不含任何游戏资产**：本仓库不包含任何《暗黑地牢 1》游戏本体文件、第三方 Mod 资源或受版权保护的角色素材。
- **非官方工具**：与 Red Hook Studios 无任何关联或背书关系。
- **社区礼仪**：使用本管线制作并在 Steam 创意工坊公开发布 Mod 时，建议在页面最前方诚实标注 AI 辅助制作说明。
