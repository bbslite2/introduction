# 企業資訊策略領航者｜個人品牌一頁式網站與表單後端

![HTML5](https://img.shields.io/badge/HTML5-E34F26?style=flat-square&logo=html5&logoColor=white)
![CSS3](https://img.shields.io/badge/CSS3-1572B6?style=flat-square&logo=css3&logoColor=white)
![Vanilla JS](https://img.shields.io/badge/JavaScript-Vanilla-F7DF1E?style=flat-square&logo=javascript&logoColor=black)
![Google Apps Script](https://img.shields.io/badge/Google%20Apps%20Script-4285F4?style=flat-square&logo=google&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-6d28d9?style=flat-square)

> **「真正的數位轉型，不該讓第一線人員在焦慮中摸索，而是讓系統在無聲中完成進化。」**

這是一個採用**行動版優先（Mobile-First）**設計的響應式（RWD）個人品牌一頁式網站，專為橫跨「連鎖零售百貨」與「大型醫療體系」的企業資訊策略領航者所打造。全站採用**純原生 HTML / CSS / JavaScript** 開發，不依賴任何外部前端框架或函式庫，並搭配符合最小權限原則的 **Google Apps Script（GAS）** 作為無伺服器（Serverless）表單後端，將合作洽談資料安全寫入 Google 試算表。

---

## ✨ 專案亮點

### 🎨 前端設計與互動體驗 (`index.html`)
- **行動版優先 RWD 排版**：在手機、平板與桌面瀏覽器皆具備完整易讀的版面配置，首屏採「左文右圖」自適應設計。
- **雙色主題切換**：預設為優雅的**淡紫色（淺色模式）**，並支援一鍵切換為沉穩的**深藏青色（深色模式）**，自動記憶使用者偏好。
- **核心系統心跳監測（Canvas）**：以原生 `<canvas>` 搭配時間軸驅動繪製即時 ECG 心跳波紋（相容 iOS Safari 60Hz/120Hz ProMotion 與低耗電模式），呼應「核心系統轉換零中斷」的專業理念。
- **互動式實戰歷程**：內建三階段切換器，清楚呈現「百貨新館 POS 雙軌並行」與「40+ 醫療院所深夜黃金 10 小時 HIS 升級」的導入節奏。
- **背景音樂控制器**：內建原生 HTML5 `<audio>` 播放器與動態音浪指示，預設靜音不干擾瀏覽，由訪客自主決定開啟或暫停。
- **線上合作洽談視窗（Modal）**：支援前端必填驗證、防重複送出、送出後一鍵複製洽談摘要與快速銜接 LINE 聯繫。

### 🔍 SEO / GEO / AEO 三合一架構
- **SEO**：完整配置 Meta Tags、Open Graph 與 Twitter Card，確保在 LINE、Facebook 與 LinkedIn 分享時自動呈現形象照與專業摘要。
- **GEO（生成式引擎最佳化）**：導入 JSON-LD `@graph` 知識圖譜（`ProfilePage` + `Person`），明確標註 `sameAs` 社群連結與 `knowsAbout` 專業領域，提升 AI 搜尋引擎（ChatGPT / Gemini / Perplexity）的辨識與引用準確度。
- **AEO（答案引擎最佳化）**：內建原生 `<details>` 語意化「關鍵問答（FAQ）」區塊，並與 `FAQPage` 結構化資料 100% 同步。

### 🛡️ 資安與後端寫入架構 (`Code.gs`)
- **最小權限原則（`@OnlyCurrentDoc`）**：透過 `@OnlyCurrentDoc` 標籤嚴格限制腳本僅能存取所綁定的單一試算表，無法讀取帳號內其他雲端檔案。
- **避開 CORS 預檢錯誤**：前端採用 `Content-Type: text/plain;charset=utf-8` 搭配 `redirect: "follow"` 發送 Simple Request，完美略過 GAS 不支援 `OPTIONS` 預檢的限制。
- **公式注入防護（Formula Injection）**：後端自動過濾以 `=`、`+`、`-`、`@` 開頭的輸入值，防止惡意試算表公式執行。
- **併發寫入鎖定**：採用 `LockService.getScriptLock()` 避免多人同時送出表單造成資料錯位。

---

## 📁 檔案結構

```text
.
├── index.html      # 單一檔案完整前端（HTML + CSS + 原生 JavaScript）
├── Code.gs         # Google Apps Script 後端程式（寫入 Google 試算表）
└── README.md       # 專案說明與部署文件
```

---

## 🚀 快速部署指南

### 步驟一：部署前端至 GitHub Pages
1. 將本專案上傳至您的 GitHub Public Repository。
2. 前往 Repository 的 **Settings** → **Pages**。
3. 在 **Build and deployment** → **Source** 選擇 `Deploy from a branch`。
4. **Branch** 選擇 `main`（或 `master`）與 `/ (root)`，點擊 **Save**。
5. 等待約 1–2 分鐘，即可透過 `https://<您的帳號>.github.io/<專案名稱>/` 公開瀏覽網站。

### 步驟二：部署 Google Apps Script 後端 (`Code.gs`)
1. 建立或開啟一個目標 **Google 試算表**。
2. 點選上方選單「**擴充功能**」→「**Apps Script**」。
3. 將本專案中的 `Code.gs` 完整程式碼貼入編輯器並儲存。
4. 點擊右上角「**部署**」→「**新增部署作業**」→ 類型選擇「**網頁應用程式**」：
   - **執行身分**：選擇「**我**」
   - **誰可以存取**：選擇「**所有人**」
5. 完成權限授權（因已宣告 `@OnlyCurrentDoc`，僅會要求存取當前試算表）。
6. 複製產生的網頁應用程式網址（結尾為 `/exec`），填入 `index.html` 中的 `GAS_WEB_APP_URL` 變數即可完成串接。

> **欄位自動初始化**：首次收到表單送出時，`Code.gs` 會自動建立名為 `合作洽談紀錄` 的工作表，並凍結與填入標準標題列（建立時間、姓名／稱呼、企業／機構名稱、聯絡方式、合作主題、合作需求簡述、來源頁面）。

---

## 📬 交流與聯繫

歡迎就企業數位轉型、核心系統轉換、資安架構或 AI 治理等議題進行交流：

- **LinkedIn**：[stephenchang1970](https://www.linkedin.com/in/stephenchang1970)
- **Facebook**：[@bbslite](https://www.facebook.com/bbslite)
- **Instagram**：[@bbslite](https://www.instagram.com/bbslite/)
- **LINE**：`bbslite_tbs2`（[點擊加入好友](https://line.me/ti/p/CGCpm8cy3d)）

---

## 📄 授權與聲明

本專案為個人品牌展示與開源技術交流用途。若您參考本專案架構建立個人網站，請記得替換 `index.html` 內的個人資料、形象照連結、社群連結與 `GAS_WEB_APP_URL`。
