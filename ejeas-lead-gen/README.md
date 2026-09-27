# EJEAS 跨境银牌代理 · Lead-gen Pipeline

合规的欧洲（德国 / 英国）银牌代理客户线索发现 + 评分 + 导出工具。

> 配套业务文档见 [BRIEFING.md](./BRIEFING.md) — 产品介绍、客户画像、评分细则、红线条款。

---

## 这套工具做什么

```
┌──────────────────┐    ┌────────────────────┐    ┌──────────────┐
│  eBay Browse API │ -> │  UK Companies House│ -> │ VIES VAT 验证│
│  (DE / UK 站发现) │    │   (公司主体补全)    │    │  (官方合规) │
└──────────────────┘    └────────────────────┘    └──────────────┘
                                  │
                                  v
                       ┌──────────────────────┐
                       │ 中文卖家归属判断 + 评分│
                       └──────────────────────┘
                                  │
                                  v
                       ┌──────────────────────┐
                       │  EC / 小满 CRM CSV   │
                       └──────────────────────┘
```

**输出**：一份按评分排序的 CSV，字段对齐 EC / 小满 CRM 必填项（公司名、店铺名、邮箱、电话、地址、平台站点、归属部门、评分等级等），可直接导入。

---

## 为什么不直接爬亚马逊 / 企查查

简而言之：**法律 + 平台条款 + 实操**三方面都行不通。

- **亚马逊 ToS** 明令禁止自动化爬取，已有多个起诉判例；账号会被封。
- **GDPR / UK GDPR**：批量收集邮箱用于未经同意的商业推广，处罚最高营业额 4%。
- **企查查** 也明确禁止爬虫，并已有侵权判例。
- 反爬机制（Cloudflare / CAPTCHA / 登录墙）实操上拿不到稳定数据。

本工具走的是**完全合规**的路线：
- ✅ eBay Browse API（官方授权，每天 5000 次免费）
- ✅ UK Companies House API（英国官方，免费）
- ✅ EU VIES（欧盟官方 VAT 验证，免费、无需注册）
- ✅ 卖家公司信息：依靠 EU "Business Seller Information" 法定公示（GPSR + Omnibus Directive 强制要求）

---

## 快速开始（5 分钟）

### 1. 安装

```bash
git clone <this repo>
cd ejeas-lead-gen
pip install -r requirements.txt
```

需要 Python 3.9+。

### 2. 申请 API Key（一次性）

| API | 在哪申请 | 是否免费 | 配额 |
|-----|----------|----------|------|
| eBay Browse | https://developer.ebay.com/my/keys | ✅ 免费 | 5000 次/天 |
| Companies House | https://developer.company-information.service.gov.uk/manage-applications | ✅ 免费 | 600 次 / 5 分钟 |
| VIES | 不需要 | ✅ 免费 | 软限速 |

**eBay 申请步骤**：
1. 注册 https://developer.ebay.com/
2. 进入 "Application Keys" → 选 "Production" 一栏
3. 拿到 `App ID (Client ID)` 和 `Cert ID (Client Secret)`，复制即可

**Companies House 申请步骤**：
1. 注册 https://developer.company-information.service.gov.uk/
2. "Manage Applications" → "Register an application"
3. 类型选 **Live**（不是 Test）
4. 拿到 API Key

### 3. 配置 `.env`

```bash
cp .env.example .env
# 用任意编辑器把 key 填进去
```

```ini
EBAY_CLIENT_ID=YourAppID-PRD-xxxxxxx
EBAY_CLIENT_SECRET=PRD-xxxxxxxxxxxxxxx
COMPANIES_HOUSE_API_KEY=xxxxxxxxxxxxxxxxxxxxxx
```

### 4. 跑一次

```bash
python scripts/run.py
```

输出位置：`output/leads_YYYYMMDD_HHMM.csv`，用 Excel 直接打开（已加 UTF-8 BOM，中文不乱码）。

---

## 项目结构

```
ejeas-lead-gen/
├── BRIEFING.md              # ★ 业务摘要 + 评分卡（先看这个）
├── README.md                # 本文件
├── requirements.txt
├── .env.example
├── config/
│   ├── keywords.yaml        # 关键词清单（DE/UK × 摩托/滑雪/裁判）
│   └── scoring.yaml         # 评分权重，运营可自行调整
├── ejeas_leads/             # 核心包
│   ├── models.py            # 数据结构
│   ├── ebay_client.py       # eBay Browse API
│   ├── companies_house.py   # UK Companies House
│   ├── vies.py              # EU VIES
│   ├── chinese_detect.py    # 华人卖家归属判断
│   ├── scoring.py           # 评分引擎
│   └── pipeline.py          # 主编排器
├── scripts/
│   └── run.py               # CLI 入口
├── tests/                   # pytest，10 个测试
└── output/                  # 结果 CSV 落地点
```

---

## 关键词与评分配置

### 编辑关键词

`config/keywords.yaml`：

```yaml
ebay:
  EBAY_DE:
    motorcycle_intercom:
      - "motorrad headset intercom"
      - "motorrad gegensprechanlage"
      - "Cardo Sena intercom"   # 跟竞品一起搜，能挖到品类内的卖家
  EBAY_GB:
    motorcycle_intercom:
      - "motorcycle helmet intercom"
      - "Cardo Sena Lexin intercom"

items_per_keyword: 100  # 每个关键词搜多少件
```

新增市场 → 在 `ebay:` 下加 `EBAY_FR` / `EBAY_IT` / `EBAY_ES` 即可，代码会自动适配。

### 调整评分权重

`config/scoring.yaml`，五维加权（默认权重见 BRIEFING.md 第 3 节）：

```yaml
weights:
  product_fit: 30      # 产品契合度
  volume_capacity: 25  # 出货能力（按 eBay 反馈分）
  legitimacy: 25       # 主体合法性（VAT/工商验证）
  market_match: 10     # 市场匹配（DE/UK 本地最高）
  language_fit: 10     # 沟通归属（华人卖家归跨境部）

penalties:
  sells_competitor_same_sku: -20
  feedback_below_95_pct: -10
  no_company_resolved: -15

tiers:
  A: 80   # ≥80：48 小时内 outreach
  B: 60   # 60-79：1 周内
  # 其余：nurture
```

---

## 输出 CSV 字段说明

字段已按 EC / 小满 CRM 必填项对齐：

| 字段 | 说明 | 来源 |
|---|---|---|
| 客户姓名 | 联系人姓名 | 留空，首次接触后人工补 |
| 公司名称 | 法人公司名 | Companies House / VIES，否则取店铺名 |
| 店铺名 | eBay 用户名 | eBay Browse API |
| 店铺链接 | 直链卖家页 | 自动拼接 |
| 邮箱 / 电话 | | 留空，需访问卖家公开 Business Info 手填 |
| 地址 | 注册地址 | Companies House / VIES |
| 国家 / VAT / 公司编号 | | 三方 API |
| 平台站点 | EBAY_DE / EBAY_GB / ... | |
| 反馈分 / 反馈率 | 出货能力代理指标 | eBay Browse API |
| 样品商品 / 样品链接 | 命中的商品标题 + URL | eBay Browse API |
| 匹配关键词 | 哪个关键词搜到的 | 关键词配置 |
| **中国卖家** | 是 / 否 | 启发式判断 |
| **中国卖家依据** | 命中的信号 | 用于人工核对 |
| 在售竞品 / 竞品品牌 | Cardo / Sena / Lexin... | 标题匹配 |
| **评分 / 等级** | A / B / C | scoring.yaml |
| 评分明细 | 每维分数 | 透明可解释 |
| **归属部门** | 国内跨境部 / 国际B2B部 | 按业务规范 |
| 备注 | 自动产生的提示 | |

---

## 工作流（推荐）

### Day 1 · 跑一轮 + 筛选

```bash
python scripts/run.py
# 打开 output/leads_*.csv，按"等级"列升序，先看 A 级
```

### Day 2-3 · 逐条人工补全（必做）

A 级名单上每个卖家：
1. 点开 `店铺链接` → 找页面底部 **"Business seller information"**（EU 法律强制公示，包含公司全名、地址、邮箱、电话、VAT）
2. 把 邮箱 / 电话 / 联系人 填回 CSV
3. 如果 VAT 出现，再跑一次 `vies.py` 验证一遍

```python
from ejeas_leads.vies import ViesClient
print(ViesClient().check("DE123456789"))
```

### Day 3+ · CRM 录入 + outreach

把补完的 CSV 导入 EC / 小满，按等级派发任务。

> **3 个月规则**：根据《业务规范》第 7 条，lead 录入 3 个月内未达成订单的，部门负责人有权重新分配。系统按"录入日期"自动判定。

---

## 跑一个最小测试（不消耗任何 API 配额）

```bash
pytest tests/ -v
```

10 个单元测试覆盖：
- 中文卖家启发式（5 个 case，含反例）
- 评分引擎（A/B/C 分级、竞品惩罚、中文卖家归属、配置加载）

---

## 合规清单（每次新增数据源前对一遍）

- [ ] 数据来源是**官方 API** 或**法律强制公开**信息？
- [ ] 是否在 ToS 允许范围内？
- [ ] 数据用途是否与采集时声明的"目的"一致（GDPR 目的限制）？
- [ ] 是否对接的是 B2B 业务联系人（不是 C 端个人）？
- [ ] outreach 邮件是否包含**合法依据声明** + **退订链接**？
- [ ] 数据保留是否有限期清理机制？

> 本仓库默认所有数据均限于 B2B 招商目的，不收集 C 端用户数据。

---

## 已知局限 & 后续可拓展

| 局限 | 说明 | 缓解 |
|---|---|---|
| eBay Browse API 不直接返回卖家公司信息 | 只能拿到 username + 反馈分 | 评分流程后人工访问 storefront 抓"Business Info" |
| Companies House 仅覆盖英国 | 德国需 Handelsregister | 后续可接 OffeneRegister.de（社区版）或 Bundesanzeiger（付费） |
| VIES 不强制要求成员国披露名称地址 | 部分德国 VAT 只回 valid:true，不返回 name | 业务上可接受（已知 valid 即足够） |
| 中文卖家启发式 | 依赖 pinyin / 地名词典 | 准确率 ~85%，建议二次人工核对 |

未来可加：
- `mercadolibre.py` — Mercado Libre 卖家发现
- `ali_b2b.py` — 阿里国际站买家方向（注：用阿里官方 OpenAPI）
- `linkedin_sales_nav.py` — LinkedIn Sales Navigator export 解析
- 邮件模板生成器（中英双语 + GDPR footer）

PR welcome.

---

## 故障排查

| 报错 | 原因 | 解决 |
|---|---|---|
| `EBAY_CLIENT_ID / EBAY_CLIENT_SECRET missing` | `.env` 没填或没加载 | 检查 `.env`，确认在项目根 |
| `OAuth failed: 401` | eBay key 错或用了 sandbox 而非 production | 重新申请 production keyset |
| `Companies House 429` | 5 分钟内调用 >600 次 | 降低 `rps`（默认 1）或加 `--limit` |
| VIES `valid: false` | VAT 真的无效 / 该国未开放该号查询 | 业务上视作未验证，扣 legitimacy 分 |
| CSV 中文乱码 | Excel 没识别 BOM | 用 `工具 → 文本导入 → UTF-8` 重新打开 |

---

## License

Internal use only — Shenzhen EJEAS Intelligent Technology Co., Ltd.
