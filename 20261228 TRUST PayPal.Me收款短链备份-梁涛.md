# PayPal.Me 收款短链备份

> 生成时间：2026-12-28 14:59（Asia/Riyadh）/ 20:00（北京时间）
> 来源：在已登录的 PayPal 账号里，通过 PayPal.Me 的 `createSlug` 接口创建（网页 SPA 卡在「添加照片」步，改为走同源 GraphQL 接口）

## 短链
**https://paypal.me/trustlayer**

- 跳转后：https://www.paypal.com/paypalme/trustlayer
- 已验证：未登录访问返回 200，收款人显示 **梁涛**

## 关键字段（createSlug 返回）
| 字段 | 值 |
|---|---|
| paypalmeSlugName | `trustlayer` |
| payerId | `PVRPWPD54W7Q4` |
| createTime | 2026-12-28T12:00:06Z |
| displayName | 梁涛 |
| userType | BUSINESS |
| supportedTransactionType | PURCHASE（商品/服务类付款） |
| isProfileStatusActive | true |
| networkIdentityStatus | OPTED_IN |
| canEditUsername | false |

## 长期有效吗？
PayPal 官方 FAQ（PayPal.Me 常见问题）：
- 「您创建链接后，该链接便永远是您的，不会失效。您随时可以启用和停用您的链接，次数不限。」
- 「PayPal.Me 链接或用户名一经创建，将无法更改；也无法删除（如需更改/删除需联系 PayPal）。」

原文：https://www.paypal.com/us/cshelp/article/paypalme-frequently-asked-questions-help432

**含义**：只要这个 PayPal 账号在正常状态、且没有在账户设置里手动停用 PayPal.Me 链接，这个链接就一直可用。它是永久的，但创建后不能自行改名。

## 付款方怎么用
1. 打开 https://paypal.me/trustlayer
2. 输入金额（USD）
3. 用 PayPal 账号/卡付款（页面语言可能随地区自动切换，属正常）

## 备注
- 账号的 PayPal 登录邮箱仍是 `Tempub1@163.com`，也可作为付款邮箱备选。
- 到账后余额以 PayPal 账户实际显示为准（币种 US$）；这是 Purchase 类付款，PayPal 会按规则收手续费。
- 管理入口：登录 PayPal → 头像/账户设置 → PayPal.Me 个人资料。
