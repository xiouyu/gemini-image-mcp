# Gemini 圖片生成 MCP server（agy 版）

讓**桌面版 Claude** 可以叫 Google Gemini（Nano Banana）生成或修改圖片。

背後是透過 Google Antigravity 的 `agy` CLI 畫圖，用的是**你自己登入 agy 的 Google 帳號方案額度**（例如 Google AI Pro），不需要 Gemini API key，也不用開 API 付費。每個人用自己的帳號、自己的額度。

圖片存在自己電腦上（預設 `圖片\gemini`），同時回傳一張預覽給 Claude 看。每張大約 30 秒到 2 分鐘。

## 提供的工具

| 工具 | 用途 |
|---|---|
| `generate_image` | 用文字描述生成圖片，可指定長寬比（1:1、16:9、9:16 等）和檔名 |
| `edit_image` | 修改電腦上現有的一張圖片（換背景、改風格、加東西），另存新檔，不覆蓋原圖 |
| `check_quota` | 查看 agy 帳號剩餘額度（5 小時與每週） |

## 需要準備

- Windows 10 / 11
- 桌面版 Claude（Claude Desktop）
- [Python 3.10 以上](https://www.python.org/downloads/)（安裝時勾選 **Add python.exe to PATH**）
- 一個 Google 帳號，有 Google AI 方案（例如 Google AI Pro）。能畫幾張依你的方案額度而定

## 安裝步驟

### 1. 安裝並登入 agy CLI

開 PowerShell 執行（官方安裝說明：<https://antigravity.google/docs/cli/install>）：

```powershell
irm https://antigravity.google/cli/install.ps1 | iex
```

裝好後**重開一個 PowerShell 視窗**，登入你的 Google 帳號：

```powershell
agy login
```

確認看得到額度：

```powershell
agy usage
```

> 如果出現「無法辨識 agy」，代表 PATH 還沒生效。重開電腦，或直接用完整路徑 `$env:LOCALAPPDATA\agy\bin\agy.exe usage`。

### 2. 下載這個專案

放在一個固定、之後不會搬動的位置，例如 `C:\Users\你的帳號\gemini-image-mcp`：

```powershell
git clone <這個 repo 的網址> "$env:USERPROFILE\gemini-image-mcp"
```

沒有 git 的話，在 GitHub 頁面按 **Code → Download ZIP**，解壓縮到同樣位置。

> 之後若搬動資料夾，要重新做第 3、4 步。

### 3. 執行 setup.bat

到資料夾裡**點兩下 `setup.bat`**。它會：

1. 建立獨立的 Python 環境並安裝套件
2. 檢查 agy 有沒有登入（會印出你的額度）
3. 印出一段設定，**整段複製起來**，下一步要用

印出來的內容大概長這樣（路徑會是你自己的）：

```json
  "gemini-image": {
    "command": "C:\\Users\\你的帳號\\gemini-image-mcp\\.venv\\Scripts\\python.exe",
    "args": [
      "C:\\Users\\你的帳號\\gemini-image-mcp\\server.py"
    ],
    "env": {
      "AGY_PATH": "C:\\Users\\你的帳號\\AppData\\Local\\agy\\bin\\agy.exe"
    }
  }
```

### 4. 加進 Claude 設定檔

打開桌面版 Claude → **設定（Settings）→ Developer → Edit Config**，會打開 `claude_desktop_config.json`。

**情況 A：檔案裡還沒有 `mcpServers`**，把整個檔案改成（保留原本其他設定的話，把 `mcpServers` 加在最外層大括號裡）：

```json
{
  "mcpServers": {
    "gemini-image": { ...第 3 步複製的內容... }
  }
}
```

**情況 B：已經有 `mcpServers`**（例如裝過別的 MCP），把第 3 步那段貼進去，跟其他 server 並列，**中間記得加逗號**：

```json
{
  "mcpServers": {
    "其他-server": { ...原本的設定，不要動... },
    "gemini-image": { ...第 3 步複製的內容... }
  }
}
```

存檔。

> 不確定 JSON 格式對不對，可以貼到 <https://jsonlint.com> 檢查。格式錯了 Claude 會讀不到任何 MCP。

### 5. 完全關閉 Claude 再重開

從右下角**系統匣**的 Claude 圖示按右鍵 → 結束。只關視窗不算。

### 6. 測試

跟 Claude 說：

> 用 Gemini 畫一隻在月球上喝咖啡的貓，16:9

第一次使用時 Claude 會詢問是否允許使用這個工具，按允許即可。圖片會存在 `圖片\gemini` 資料夾。

## 日常使用

- **畫圖**：「用 Gemini 畫……」，可以指定長寬比、檔名
- **修圖**：「把 C:\…\xxx.png 的背景換成……」，會另存新檔，不覆蓋原圖
- **查額度**：「查一下 Gemini 畫圖額度」
- 每張大約用掉 Gemini 5 小時額度的 3%（以 Google AI Pro 實測，依方案不同）

## 疑難排解

| 狀況 | 處理方式 |
|---|---|
| Claude 裡看不到 gemini-image 工具 | 確認設定檔 JSON 格式正確、路徑正確，並從系統匣完全退出 Claude 再開 |
| 「找不到 agy CLI」 | 確認第 1 步有裝好；或在設定檔 `env` 的 `AGY_PATH` 填 `agy.exe` 的完整路徑 |
| agy 回覆沒登入 / 驗證錯誤 | PowerShell 執行 `agy login` 重新登入 |
| 「No capacity available」（503） | Google 伺服器暫時滿載，等幾十秒再試 |
| 額度用完 | 用「查一下 Gemini 畫圖額度」看重置時間 |
| 存成 `.jpg` 不是 `.png` | 正常，agy 有時會這樣存，兩種都能用 |
| 其他錯誤 | Claude 的 MCP log：`%APPDATA%\Claude\logs\mcp-server-gemini-image.log`（Microsoft Store 版 Claude 的位置可能不同） |

## 選填設定（放在設定檔的 `env` 裡）

| 變數 | 預設值 | 說明 |
|---|---|---|
| `AGY_PATH` | 自動尋找 | `agy.exe` 的完整路徑 |
| `AGY_MODEL` | `gemini-4-hydrogen-medium` | agy 用來處理請求的模型（畫圖本身由 agy 內建的圖片工具負責）。可用 `agy models` 查 |
| `AGY_TIMEOUT` | `300` | 單張最多等幾秒 |
| `GEMINI_IMAGE_OUTPUT_DIR` | `%USERPROFILE%\Pictures\gemini` | 圖片存放資料夾 |

## 注意

- Gemini 生成的圖片都帶有 Google 的 SynthID 浮水印（肉眼看不到）。
- 請各自用自己的 Google 帳號登入 agy，不要共用帳號。
