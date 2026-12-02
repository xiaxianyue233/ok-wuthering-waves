<div align="center">
  <h1 align="center">
    <img src="https://raw.githubusercontent.com/ok-oldking/ok-wuthering-waves/master/icons/icon.png" width="200" alt="ok-ww logo"/>
    <br/>
    ok-ww
  </h1> 
  
  <p>
    一个基于图像识别的鸣潮自动化程序，支持后台运行，基于 <a href="https://ok-script.com">ok-script</a> 开发。
    <br />
    An image-recognition-based automation tool for Wuthering Waves, with background mode support, developed with <a href="https://ok-script.com">ok-script</a>.
  </p>
  
  <p><i>通过 Windows 接口模拟用户进行操作，无内存读取、无文件修改</i></p>
</div>

<!-- Badges -->
<div class="badge-row">
  <img src="https://img.shields.io/badge/platform-Windows-blue" alt="平台" />
  <a href="https://discord.gg/vVyCatEBgA"><img src="https://img.shields.io/discord/296598043787132928?color=5865f2&amp;label=%20Discord" alt="Discord" /></a>
</div>

<p align="center"><strong>官方网站：</strong> <a href="https://ok-script.com/ok-ww">https://ok-script.com/ok-ww</a></p>

### [English](../en/index.md) | 简体中文 | [繁體中文](../zh-TW/index.md) | [日本語](../ja/index.md)

**演示与教程:** [![YouTube](https://img.shields.io/badge/YouTube-%23FF0000.svg?style=for-the-badge&logo=YouTube&logoColor=white)](https://youtu.be/h6P1KWjdnB4)

---

## ⚠️ 免责声明

本软件为外部辅助工具，旨在自动化《鸣潮》的部分游戏流程。它完全通过模拟常规用户界面与游戏交互，遵循相关法律法规。本项目旨在简化用户的重复性操作，不会破坏游戏平衡或提供不公平优势，也绝不会修改任何游戏文件或数据。

本软件开源、免费，仅供个人学习与交流使用，请勿用于任何商业或营利性目的。开发者团队拥有本项目的最终解释权。因使用本软件而产生的任何问题，均与本项目及开发者无关。

请注意，根据库洛官方的《鸣潮》公平运营声明：
> 严禁利用任何第三方工具破坏游戏体验。
> 我们将严厉打击使用外挂、加速器、作弊软件、宏脚本等违规工具的行为，这些行为包括但不限于自动挂机、技能加速、无敌模式、瞬移、修改游戏数据等操作。
> 一经查证，我们将视违规情况和次数，采取包括但不限于扣除违规收益、冻结或永久封禁游戏账号等措施。

**使用本软件即表示您已阅读、理解并同意以上声明，并自愿承担一切潜在风险。**

## ✨ 主要功能
<img width="1774" height="1182" alt="QQ_1762960844719" src="https://github.com/user-attachments/assets/c5eb0145-0d45-44f9-85b3-184de0ef20bf" />

*   **高分辨率支持**: 流畅运行于 4K 及以下所有 16:9 分辨率（最低 1280x720）。部分功能兼容 21:9 等超宽屏。
*   **后台模式**: 支持游戏窗口最小化或被遮挡时在后台运行，不影响您使用电脑。
*   **智能识别**: 全角色自动识别，无需手动配置技能序列，一键启动。
*   **自动静音**: 在后台运行时，可自动将游戏静音。

### 荣耀之丘自动对战（实验）

在 16:9 简体中文 Windows 客户端打开「激斗！向着荣耀之丘」的 NPC「选择挑战」页，然后从 OK-WW「日常活动」启动「荣耀之丘·自动对战（实验）」。准备页可使用 PostMessage 后台点按，拖牌、调速以及后台点按无响应的结算需要游戏在前台。运行时请保持窗口未最小化。任务使用已保存的卡组，支持从部署阶段继续。识别到失败结算后会重新打开原对手的挑战页，并轮换可用的卡组和战术。取得胜利后保留结算页。

默认策略使用坎特蕾拉和「双镰坚守」。核心为飞廉之猩 ×1。普通卡为车刃镰、箭簇熊、游鳞机枢、青羽鹭、巡徊猎手、先锋幼岩、碎獠猪、工头布偶、寒霜陆龟、咕咕河豚，各 ×2。起手优先留车刃镰、先锋幼岩、巡徊猎手和能过牌或回能的一费牌。

夏空挑战此前曾用该卡组分段实测，第 7 回合取胜。主动技能「适者生存」未在该胜局中触发。当前夏空备战方案使用「冰火调谐」和珂莱塔。遇到不认识的牌或未确认的操作，任务会停在当前回合。实测范围和换机复测步骤见[活动自动化交接](../development/event-handoff.md)。

旧版可以从「选择挑战」启动「旧版挑战并结算」，让任务按对手选好已保存的组合，完成挑战并确认胜利结算。双镰坚守与冰火调谐各有起手规则。起手牌名需要完整识别才能自动换牌。

旧版的「自动构筑卡组」会从空槽按牌名逐张构筑。由「选择挑战」进入时使用对手对应的配方，由空卡组编辑页进入时使用「卡组策略」指定的配方。脚本核对 1 张核心声骸、20 张通常声骸和卡组名称后保存。旧版构筑仍待实机复测。

在《荣耀之丘：激斗重燃》的「选择挑战」或「卡组构筑」页，把任务模式设为「自动构筑卡组」。「构筑预设」可选齐卡的官方预设，也可指定「战锋重铸·解锁并换入角鳄」「热熔召集」或「热熔调律」。热熔配方会先核对库存和所需活动货币，再解锁指定卡牌，在空槽保存 1 张领域、1 张核心声骸和 20 张其他卡牌。构筑期间请保持鸣潮在前台。

《荣耀之丘：激斗重燃》的卡利斯和安妮塔已有分段实机胜利记录，测试使用尤诺和「战锋重铸」。新版自动对战需要鸣潮处于前台，脚本会读取领域充能、奇藏选择和海维夏核心提示。对局、卡牌解锁和赛程的验证进度见[活动自动化交接](../development/event-handoff.md#激斗重燃实测)。

「自动推进赛程」可从终端、活动页或决斗家搜寻开始。「激斗重燃对手」可指定已支持的对手，也可选「自动选择未通关对手」。任务按名单中的通关标记、首胜奖励和「前往」按钮选择对手。「自动对战」可直接从「选择挑战」开始，按对手选用已保存的满编卡组和对应角色，部分对手失败后会换一套方案重试。

## 🔧 疑难解答 (Troubleshooting)

如果遇到问题，请在提问前按以下步骤逐一排查：

1.  **杀毒软件**：将软件的安装目录添加到您的杀毒软件（包括 Windows Defender）的**信任区或白名单**中，以防文件被误删或拦截。
2.  **显示设置**：
    *   一般可以开启游戏内滤镜。
    *   可以开启 Windows HDR，但必须关闭 Auto HDR（自动 HDR）。
    *   建议关闭显卡滤镜，例如 RTX HDR、RTX 动态亮丽（RTX Dynamic Vibrance）、AMD 锐化等。
    *   使用游戏默认的亮度设置。
    *   关闭任何在游戏画面上显示信息的叠加层（如 MSI Afterburner、Fraps 等显示的帧率）。
3.  **自定义按键**：如果您修改了游戏内的默认按键，请务必在 `ok-ww` 的设置中进行同步配置。仅支持设置中列出的按键。
4.  **软件版本**：检查并确保您使用的是最新版本的 `ok-ww`。
5.  **游戏性能**：请确保游戏能稳定在 **60 FPS** 运行。如果帧率不稳定，请尝试降低游戏画质或分辨率。
6.  **游戏断线**：在 `ok-ww` 设置中开启“启动后关闭启动器”，确保启动器进程未在运行；或者使用源码运行。
7.  **OpenVINO 报错**：如果遇到 `0x000005` 报错，并且使用的是带 NPU 的 Intel CPU，请更新至 Intel 最新的 NPU 驱动。
8.  **寻求帮助**：如果以上步骤都无法解决您的问题，请通过 Discord 提交详细的错误报告。
9.  **关闭自动奔跑**：游戏设置里关闭自动奔跑。
10. **为所有角色装备主声骸**：队伍中的每个角色都必须装备主声骸（画面右下角应显示声骸技能图标）。任何一个角色未装备主声骸时，自动战斗将无法正常运行，并可能反复锁定敌人而不攻击。

---

## 💻 开发者专区

### 从源码运行

开发环境、源码运行和贡献说明请参阅[贡献指南](../development/contributing.md)。

### AI 技能

在支持项目技能的编码代理中打开本仓库，即可通过技能名称或自然语言提出相关请求。有关具体用法、准备工作和执行流程，请询问编码代理。

使用队伍评估或改进技能前，请先选好队伍，并进入游戏中的「深境再临」或「终焉矩阵」。

| 技能 | 简介 |
| --- | --- |
| [evaluate-team](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/evaluate-team/SKILL.md) | 通过多次战斗评估当前队伍的自动战斗循环并提出建议。 |
| [improve-team](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/improve-team/SKILL.md) | 根据队伍评估结果提出并验证角色自动战斗改进。 |
| [ok-script-develop](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/ok-script-develop/SKILL.md) | 使用 ok-script 开发和验证游戏自动化功能。 |
| [ok-script-tasks](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/ok-script-tasks/SKILL.md) | 创建、修改或审查自动化任务。 |
| [ok-ww-characters](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/ok-ww-characters/SKILL.md) | 开发、审查和测试角色自动战斗逻辑。 |
| [ok-script-i18n](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/ok-script-i18n/SKILL.md) | 添加、同步和编译任务界面翻译。 |
| [pr-review](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/pr-review/SKILL.md) | 审查或合并本项目的 GitHub PR。 |
| [deploy](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/deploy/SKILL.md) | 提交已完成的修改，创建版本标签并发布。 |
| [use-local-venv](https://github.com/ok-oldking/ok-wuthering-waves/blob/master/.agents/skills/use-local-venv/SKILL.md) | 运行 Python 命令时优先使用仓库的本地虚拟环境。 |

### 命令行参数

您可以通过命令行参数实现自动化启动。

```powershell
# 示例：启动后自动执行日常任务（一条龙），并在任务完成后退出程序
.\.venv\Scripts\python.exe main.py -t DailyTask -e
```

*   `-t` 或 `--task`: 启动后自动执行指定任务，可填写任务的类名（如 `DailyTask`）或任务名称。
*   `-e` 或 `--exit`: 任务执行完毕后自动退出程序。

常用任务（`-t` 可填写类名）：

| 类名 | 任务 |
| --- | --- |
| `DailyTask` | 日常一条龙 |
| `FarmEchoTask` | 刷4C(大世界/副本) |
| `NightmareNestTask` | 梦魇巢穴 |
| `TacetTask` | 无音区 |
| `ForgeryTask` | 凝素领域 |
| `SimulationTask` | 模拟领域 |
| `CultivationTask` | 刷共鸣者材料 |
| `MultiAccountDailyTask` | 多账号一条龙 |
| `MultiAccountConfigTask` | 多账号配置执行 |
| `MergeEchoTask` | 融合已弃置声骸 |
| `EnhanceEchoTask` | 批量强化声骸 |
| `ChangeEchoTask` | 批量修改声骸主属性 |
| `GardenTask` | 自动周常乐园 |

## 💬 加入我们

*   **Discord**: [点击加入](https://discord.gg/vVyCatEBgA)

本项目基于 [ok-script](https://ok-script.com) 框架开发，简单易维护。欢迎有兴趣的开发者使用 [ok-script](https://ok-script.com) 开发您自己的自动化项目。

## ❤️ 赞助与致谢

### 赞助商 (Sponsors)
*   **EXE 签名**: Free code signing provided by [SignPath.io](https://signpath.io/), certificate by [SignPath Foundation](https://signpath.org/).

### 致谢
*   [lazydog28/mc_auto_boss](https://github.com/lazydog28/mc_auto_boss)
*   [ok-oldking/OnnxOCR](https://github.com/ok-oldking/OnnxOCR)
*   [zhiyiYo/PyQt-Fluent-Widgets](https://github.com/zhiyiYo/PyQt-Fluent-Widgets)
*   [Toufool/AutoSplit](https://github.com/Toufool/AutoSplit)
