# GitHub 发布说明

目标仓库：

```text
weipch-1980/china-lottery-tracker-skill
```

建议建立为公开仓库，并在创建时初始化 `README.md`，便于后续通过 GitHub API 或本地 Git 推送首个完整提交。

## 发布前检查

```bash
python -m unittest discover -s tests -v
python scripts/build_release.py
python -m zipfile -t dist/china-lottery-tracker-plugin-v1.0.0.zip
cd dist
sha256sum -c china-lottery-tracker-plugin-v1.0.0.sha256
```

公共仓库不得包含：

- 实际彩票照片或个人投注数据库；
- 身份证、银行卡、支付凭证或账号令牌；
- `data/*.sqlite3` 及 WAL/SHM 文件；
- `uploads/`、`reports/`、`backups/` 中的运行数据；
- 本地配置、Python 缓存、构建目录或包元数据。

`.gitignore` 和发布构建器已排除常规运行数据，但提交前仍应检查 `git status`。

## 使用 GitHub CLI 发布

在已安装并登录 GitHub CLI 的电脑上：

```bash
git init -b main
git add .
git commit -m "Publish China Lottery Tracker Plugin v1.0.0"
gh repo create weipch-1980/china-lottery-tracker-skill --public --source=. --remote=origin --push
git tag -a v1.0.0 -m "China Lottery Tracker Plugin v1.0.0"
git push origin v1.0.0
```

标签会触发 `.github/workflows/release.yml`：

1. 运行测试；
2. 构建插件 ZIP；
3. 验证 ZIP 和 SHA-256；
4. 生成构建来源证明；
5. 创建 GitHub Release 并上传两个文件。

## Codex 市场安装

仓库可访问后：

```bash
codex plugin marketplace add weipch-1980/china-lottery-tracker-skill
```

然后在 ChatGPT 桌面应用的 Plugins Directory 中选择对应市场并安装插件。
