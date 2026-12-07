# The Weekly Culture

Curated advances in bioinformatics and microbial ecology: a weekly digest that GitHub Actions builds,
an AI model (OpenAI by default) curates and GitHub Pages serves. Nothing goes live until you have looked at it.

## How a week runs

| When | Workflow | What happens |
|---|---|---|
| When you run it | **Build an issue** | Fetches last week's bioRxiv preprints and new PubMed papers, asks the AI model to pick 25 and summarise them, checks every DOI against Crossref, publishes a preview and opens a `Review YYYY-Www` issue (GitHub emails you). |
| When you are happy | **Publish an issue** | Drops any paper numbers you type in, moves the week into the archive, updates the site and closes the review issue. |
| Whenever you change a file | **Deploy site** | Rebuilds and redeploys, so edits to `config.json` show up within a minute or two. |

## Files

| Path | What it is |
|---|---|
| `config.json` | Everything you are likely to change: name, about text, links, sections, radar keywords, papers per week, model, sources |
| `pipeline/` | The Python steps: `plan`, `fetch_week`, `curate`, `verify`, `build`, `publish`, `review_issue` |
| `site/template.html` | The page design |
| `docs/` | The built site that GitHub Pages serves (`docs/issues/` holds every published week as JSON) |
| `data/pending/` | Weeks waiting for your review |
| `.github/workflows/` | The three workflows above |

## 每周流程（中文）

1. 想出新一期时：**Actions** → **Build an issue** → **Run workflow**（日期留空 = 上一周），约 5–8 分钟后收到 `Review 2026-W50` 邮件。
2. 打开邮件里的预览链接，从头看一遍。每篇论文前面的黄色数字是它的编号。
3. 打开仓库的 **Actions** → **Publish an issue** → **Run workflow**。要删掉的论文，在框里填编号，比如 `3, 7`；全部保留就留空。然后点绿色的 **Run workflow**。
4. 一两分钟后网站更新，那个 Review issue 会自动关闭。
5. 如果某周没有发布，预览会一直保留，之后在 `week` 框里填上那一周的编号（例如 `2026-W50`）就能补发。

## 常见修改（都在 `config.json`，点铅笔图标编辑后 Commit 即可）

- 姓名、简介、链接：`about`（链接留空就不显示；Email 那项直接填邮箱地址）
- 雷达关键词：`radar`
- 每周篇数和精选数：`curation.papers`、`curation.highlights`
- 模型：`curation.provider` 填 `openai` 或 `anthropic`，`curation.model` 填对应的模型名
- 运行时间：`.github/workflows/weekly.yml` 里的 `cron`（用的是 UTC 时间）

## Running it by hand

```bash
python pipeline/plan.py                 # which week is due
python pipeline/fetch_week.py 2026-W50 2026-12-07 2026-12-13
OPENAI_API_KEY=... python pipeline/curate.py 2026-W50
python pipeline/verify.py 2026-W50
python pipeline/build.py                # writes docs/, including docs/preview/2026-W50/
python pipeline/publish.py --remove "3, 7"
```

Python 3.10 or later, standard library only.
