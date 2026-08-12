# China Lottery Tracker Plugin

[![CI](https://github.com/weipch-1980/china-lottery-tracker-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/weipch-1980/china-lottery-tracker-skill/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE.txt)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](pyproject.toml)

面向 ChatGPT 与 Codex 的本地优先插件，只处理：

- 中国福利彩票 **双色球**（`ssq`）
- 中国体育彩票 **超级大乐透**（`dlt`）

它将实际投注、官方开奖、逐注兑奖、周报、备份以及下一期 5 组**非预测性随机分散号码**保存到独立 SQLite 档案，不与其他项目混用。

## 重要边界

- 本项目用于记录、复核和报告，不能替代实体票、官方开奖公告或官方兑奖机构。
- 一等奖、二等奖等浮动奖缺少当期官方单注奖金时保持待核定，不自行估算。
- 历史数据只用于减少候选组合之间的重复、分散结构和复盘，不会提高任一合法单式组合的数学中奖概率。
- 不使用本项目鼓励增加投注、追损或作出“保证中奖”判断。
- 不保存身份证、银行卡、支付凭证、账户令牌等敏感信息。

## 插件结构

本仓库同时提供当前插件格式和独立 Skill 兼容入口：

```text
.codex-plugin/plugin.json                         插件清单
.agents/plugins/marketplace.json                 GitHub/仓库市场入口
skills/china-lottery-tracker/SKILL.md             插件内正式 Skill
skills/china-lottery-tracker/agents/openai.yaml   Skill 展示元数据
SKILL.md                                          独立 Skill 兼容入口
lottery_tracker/                                  标准库 Python 核心
```

## 从 GitHub 安装到 Codex

仓库发布后，添加市场源：

```bash
codex plugin marketplace add weipch-1980/china-lottery-tracker-skill
```

然后在 ChatGPT 桌面应用的 **Plugins Directory** 中选择 `Wei Pengcheng Lottery Tools`，安装 **中国彩票兑奖与周报**。

也可以克隆仓库后作为本地市场测试：

```bash
git clone https://github.com/weipch-1980/china-lottery-tracker-skill.git
codex plugin marketplace add ./china-lottery-tracker-skill
```

## 数据库存放

CLI 按以下优先级选择数据库：

1. `LOTTERY_TRACKER_DB` 指定的完整路径；
2. 插件环境中的 `PLUGIN_DATA/lottery.sqlite3`；
3. 兼容环境中的 `CLAUDE_PLUGIN_DATA/lottery.sqlite3`；
4. 普通源码目录中的 `data/lottery.sqlite3`。

因此，安装后的可变记录不会依赖只读插件源码目录。

## 本地 Python 使用

```bash
git clone https://github.com/weipch-1980/china-lottery-tracker-skill.git
cd china-lottery-tracker-skill
python -m lottery_tracker init
python -m unittest discover -s tests -v
```

可选安装命令行入口：

```bash
python -m pip install -e .
lottery-tracker status
```

项目只依赖 Python 标准库，要求 Python 3.11 或更高版本。

## 独立数据库

主要数据表：

| 表 | 用途 |
|---|---|
| `imports` | 上传或导入文件及 SHA-256 去重记录 |
| `draws` | 开奖号码、日期、来源和规则状态 |
| `draw_prizes` | 各奖级官方单注奖金及中奖注数 |
| `tickets` | 实际购买的彩票 |
| `bets` | 每张票的选号明细和原子组合数 |
| `settlements` | 逐注、逐奖级兑奖结果 |
| `ticket_adjustments` | 派奖或临时活动奖金调整 |
| `recommendations` | 每期候选组合、随机种子和结构指标 |
| `weekly_reports` | 周报正文和内容校验值 |

数据库、上传票据、周报和备份均被 `.gitignore` 与发布构建器排除。

## 首次检查

```bash
python -m lottery_tracker init
python -m lottery_tracker doctor
python -m lottery_tracker status
```

## 每期工作流

### 1. 转录并导入实际彩票

根据示例创建结构化 JSON：

```bash
python -m lottery_tracker import-ticket examples/ssq_ticket.json
python -m lottery_tracker import-ticket examples/dlt_ticket.json
```

导入时会：

- 计算单式、复式或胆拖包含的原子注数；
- 按倍数和大乐透追加方式复算票面金额；
- 对导入文件做 SHA-256 去重；
- 在票面金额不一致时停止导入。

票据照片中存在模糊号码时，必须人工二次核对，不能静默猜测。

### 2. 同步官方开奖

```bash
python -m lottery_tracker sync ssq --count 5
python -m lottery_tracker sync dlt --count 5
```

内置适配器只面向：

- 中国福利彩票官方来源：`cwl.gov.cn`
- 中国体育彩票官方来源：`lottery.gov.cn`

官方接口临时不可用时，应先在官网人工核对，再按示例导入：

```bash
python -m lottery_tracker import-draw examples/ssq_draw.json
python -m lottery_tracker import-draw examples/dlt_draw.json
```

人工导入不会伪装成自动抓取结果。

### 3. 兑奖

```bash
python -m lottery_tracker settle ssq 2026089
python -m lottery_tracker settle dlt 26089
python -m lottery_tracker settle-all
```

输出区分：

- 已核验固定奖或官方浮动奖金额；
- 大乐透追加奖金；
- 已确认的派奖或临时活动奖金；
- 待规则状态确认；
- 待官方单注奖金；
- 人工或未核验开奖数据。

### 4. 录入派奖或临时活动调整

活动受期号、票型、金额或渠道限制，因此不永久写进常规奖级规则：

```powershell
python -m lottery_tracker add-adjustment 12 50 `
  --category promotion `
  --source-url "https://www.lottery.gov.cn/..." `
  --note "已按当期官方活动规则核对" `
  --confirmed
```

只有官方域名且显式使用 `--confirmed` 的调整项才计入已核验奖金。

### 5. 生成下一期 5 组号码

```bash
python -m lottery_tracker recommend ssq 2026090 --count 5
python -m lottery_tracker recommend dlt 26090 --count 5
```

推荐器保存目标期号、随机种子、策略版本、号码、结构评分以及奇偶、区间、和值和连号等审计特征。候选组合与真实购票记录完全分开。

## 每周周报

传入该周任意一天，系统按周一至周日生成报告：

```bash
python -m lottery_tracker settle-all
python -m lottery_tracker weekly-report 2026-08-10
python -m lottery_tracker doctor
python -m lottery_tracker backup
```

周报区分：

- 本周实际购票支出；
- 已核验中奖金额；
- 待核定或暂定金额；
- 双色球和大乐透分项；
- 各奖级中奖次数；
- 累计投入、累计中奖和累计净额；
- 候选组合理论回看，且不计入真实盈亏。

## 规则版本

当前代码按期号选择已实现的规则版本：

- 双色球第 `2026014` 期起使用项目编码的 2026 规则映射；
- 大乐透第 `26014` 期起使用七奖级映射；
- 大乐透第 `26013` 期及以前保留旧九奖级映射；
- 双色球特殊奖项和大乐透固定奖上调依据开奖记录中的规则状态，不默认开启或关闭。

彩票规则未来可能调整。新增规则生效前，必须增加明确的期号边界、测试用例和官方来源说明，不能覆盖历史规则。

详细设计：

- [`docs/RULES_AND_DECISIONS.md`](docs/RULES_AND_DECISIONS.md)
- [`docs/CODEX_RUNBOOK.md`](docs/CODEX_RUNBOOK.md)
- [`docs/VALIDATION.md`](docs/VALIDATION.md)
- [`docs/PUBLISHING.md`](docs/PUBLISHING.md)

## 构建发布包

```bash
python scripts/build_release.py
```

输出：

```text
dist/china-lottery-tracker-plugin-v1.0.0.zip
dist/china-lottery-tracker-plugin-v1.0.0.sha256
```

验证：

```bash
python -m zipfile -t dist/china-lottery-tracker-plugin-v1.0.0.zip
cd dist
sha256sum -c china-lottery-tracker-plugin-v1.0.0.sha256
```

推送 `v*` 标签后，GitHub Actions 会重新运行测试、构建发布包、校验 SHA-256、生成构建来源证明并创建 GitHub Release。

## 测试

```bash
python -m unittest discover -s tests -v
python scripts/build_release.py
python -m zipfile -t dist/*.zip
```

## License

MIT，见 [`LICENSE.txt`](LICENSE.txt)。
