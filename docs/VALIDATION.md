# 验证记录

验证日期：2026-08-13

## 自动测试

已通过 22 项测试，覆盖：

- 双色球 2026 规则映射的全部标准奖级；
- 双色球福运奖开启、关闭和状态未知；
- 大乐透 2026 七奖级中奖条件；
- 大乐透旧九奖级中奖条件；
- 两种彩票规则切换期号边界；
- 大乐透固定奖上调档；
- 大乐透一等奖追加与倍数计算；
- 双色球复式注数和票面金额复算；
- 派奖调整项计入总奖金；
- 大乐透官方 API 基本、追加和派奖行分离；
- 双色球官方 API 标准奖与活动奖分离；
- SQLite 完整工作流；
- `LOTTERY_TRACKER_DB`、`PLUGIN_DATA` 和兼容数据目录的路径优先级；
- `.codex-plugin/plugin.json` 与 Python 包版本一致；
- GitHub 市场条目指向仓库根插件；
- 发布包包含插件清单、正式 Skill、兼容 Skill 和核心程序；
- 发布包排除 SQLite、WAL/SHM、缓存、字节码和包元数据；
- SHA-256 sidecar 与发布 ZIP 一致。

测试命令：

```bash
python -m unittest discover -s tests -v
```

结果：

```text
Ran 22 tests
OK
```

## CLI 与数据库冒烟验证

以下流程已实际运行通过：

1. 初始化独立数据库；
2. 导入双色球开奖 JSON；
3. 导入双色球复式投注 JSON；
4. 执行兑奖；
5. 生成 5 组候选组合；
6. 生成 Markdown 周报；
7. 执行 SQLite `integrity_check`；
8. 从发布 ZIP 解压后重新初始化数据库并再次运行 `integrity_check`。

结果：

```text
SQLite integrity_check: ok
```

## 插件与发布包验证

已完成：

- `.codex-plugin/plugin.json` 必填字段和版本一致性检查；
- `skills/china-lottery-tracker/SKILL.md` 与 `agents/openai.yaml` 路径检查；
- `.agents/plugins/marketplace.json` 来源、安装策略和认证策略检查；
- 根目录独立 Skill 兼容入口检查；
- MIT 许可证、变更日志和安全/隐私说明；
- GitHub Actions Python 3.11–3.13 测试矩阵；
- 标签触发的 Release、SHA-256 和构建来源证明流程；
- 固定时间戳、排序文件列表的可复现 ZIP 构建；
- ZIP 完整性和 SHA-256 校验；
- 独立临时目录二次构建并比较哈希；
- 从 ZIP 解压后运行完整测试套件。

同一源树连续两次构建必须得到相同的 ZIP SHA-256。

## 尚未在交付环境直接验证的部分

当前沙盒未稳定完成两个官方网站 JSON 接口的真实网络同步端到端测试。接口地址、请求头、字段兼容逻辑及合成响应解析测试均已完成；首次在用户电脑运行时应执行：

```bash
python -m lottery_tracker sync ssq --count 3
python -m lottery_tracker sync dlt --count 3
```

若官网调整接口或触发访问限制，应使用官方页面人工核对并导入开奖 JSON。程序会保留人工或未核验状态，不会伪装成自动核验结果。
