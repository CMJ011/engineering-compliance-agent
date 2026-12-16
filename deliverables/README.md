# 交付物索引

本目录统一存放**工程资料合规问答 Agent** 项目的全部交付文件（不再散落在 `E:\AiWorkSpace\hemes-agent`）。

| 文件 | 内容 |
|---|---|
| `01_工程资料合规问答Agent_系统设计流程文档.docx` | 系统设计流程文档（Word） |
| `工程资料合规问答Agent_设计流程文档.md` | 同上 Markdown 源稿 |
| `工程资料合规问答Agent_教学讲解.pptx` | 17 页教学讲解 PPT（含讲师备注） |
| `工程资料合规问答Agent_教学讲解_讲稿.md` | 逐页讲稿 |
| `04_工程资料合规问答Agent_项目问答整理.docx` | 项目问答整理（62 题，问题下附回答，Word） |
| `工程资料合规问答Agent_项目问答整理.md` | 同上 Markdown 源稿 |
| `工程资料合规问答Agent_UI预览.png` | 当前纯白问答封面 UI 预览截图 |

测试文档：

- `test_docs/公开招标文件_HXJC2025GG056_实验楼修缮改造工程.pdf`：公开招标文件（国家林业和草原局政府网公开 PDF）
- `test_docs/公开招标文件_HXJC2025GG056_全文提取.txt`：PDF 自动提取全文
- `test_docs/README.md`：来源、SHA-256、测试资料域 `public-tender`、上传演示与建议测试问题
- `test_docs/项目专用质量与验收要求_测试私有文件.docx`：上传演示用私有测试文件
- `test_docs/上传演示_上传完成.png`、`test_docs/上传演示_回答.png`：上传演示截图
- `test_docs/单工作区_来源标注.png`：单工作区双库检索与「标准库 / 你提供的文件」来源标签
- `test_docs/无提示_封面.png`、`test_docs/无提示_回答.png`：移除隐私提示后的界面
- `test_docs/大模型精炼_回答.png`：上传文件问答由 LLM 精炼后的回答页

说明：

- 公开招标文件 PDF 与自动提取全文为第三方原始资料，仅保留在本机 `F:\engineering-compliance-agent\deliverables\test_docs\`，不随 GitHub 上传；README 保留来源 URL 与 SHA-256，可按说明重新下载。
- `02_转行AI应用开发_30天作战方案`、`03_简历_诚实版_填空稿` 属于求职材料，不是本项目交付物，仍保留在 `E:\AiWorkSpace\hemes-agent`。
- Markdown 转 Word 的排版脚本已同步到本项目 `tools/md2docx.py`。
