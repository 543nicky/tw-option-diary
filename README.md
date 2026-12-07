# 台指籌碼日記：自動產生影片並上傳 YouTube

每個交易日，台北時間大約 17:10 到 17:40，這套程式會自動執行下面的流程，不需要你的電腦開著：

1. 從期交所、證交所的盤後公開資料抓這幾項數字：
   - 加權指數、台指期
   - 選擇權各履約價的未平倉（用來找支撐和壓力）
   - 外資的期貨和選擇權部位
   - P/C 比
   - 台指 VIX
2. 把數字套進固定句型，寫成白話解讀。
3. 做成影片：每張圖卡配上字幕和中文語音（微軟台灣女聲），長度大約 1 分鐘。
4. 把影片檔放到 GitHub Release，再通知 Make，由 Make 上傳到 YouTube 並設為**公開**。
5. 當天的重點數字會累積到 `data/history.csv`，之後可以回頭對照。

遇到休市日，期交所沒有當天資料，程式會自動跳過，不產生影片。

---

## 一、GitHub（負責產生影片）

1. 到 github.com 註冊帳號，新增一個 repository，名稱例如 `tw-option-diary`，可見性選 **Public**。
   影片檔要讓 Make 能下載，所以必須公開。程式裡沒有任何密碼，公開沒有問題。
2. 把這個資料夾裡的所有檔案上傳進去，包含隱藏資料夾 `.github/workflows/daily.yml`。
   最簡單的方法是用 GitHub Desktop；也可以在網頁上直接拖曳上傳。
3. 先測試一次：到 repo 的 **Actions** 分頁 → 點左邊的「台指籌碼日記」→ 按 **Run workflow**。
   第一次測試時，請把 `upload` 取消勾選。跑完後到 **Releases** 下載影片，確認內容正常。
   如果指定的日期是休市日，就不會產生影片。

## 二、Make（負責公開上傳到 YouTube）

YouTube 規定，自己寫的程式如果沒有通過審核，上傳的影片會被鎖成私人，而且不能改回公開。
所以這一步交給已經通過審核的 Make 來上傳。

1. 到 make.com 註冊帳號，免費方案就可以。
2. 建立一個新的 Scenario，依序加入三個模組：
   1. **Webhooks → Custom webhook**：按 Add，系統會產生一個網址，把它複製起來。
   2. **HTTP → Get a file**：URL 欄位填 `video_url`。這個值會在第 4 步按「Run once」收到測試資料之後，才能從清單裡選。
   3. **YouTube → Upload a video**：
      - 連結你的 YouTube 頻道。
      - File 選擇上一步 HTTP 模組下載到的檔案。
      - Title 填 `title`，Description 填 `description`。
      - Privacy status 選 **Public**。
      - Category 可以選「教育」或「新聞與政治」。
3. 回到 GitHub：repo 的 **Settings → Secrets and variables → Actions → New repository secret**。
   - Name：`MAKE_WEBHOOK_URL`
   - Value：剛剛複製的 Webhook 網址
4. 在 Make 按 **Run once** 等待接收資料，再到 GitHub 手動 Run workflow 一次，這次把 `upload` 勾起來。
   Make 收到資料後，就可以把第 2 步的欄位對應好。最後把 Scenario 的開關打開（ON）。

> 每天的影片大約 1 MB 以下，一天只用到 3 個操作。Make 免費方案每個月的額度應該夠用，
> 但檔案大小和操作次數的上限請以 Make 官網目前公布的方案為準。

## 三、日常使用與調整

- **改上傳時間**：修改 `daily.yml` 裡的 `cron: "10 9 * * 1-5"`。這裡的時間是 UTC，加 8 小時就是台北時間。
  期交所的盤後資料大約 16:00 前後才會齊全，所以不建議早於 16:30。
- **改語音**：在 `daily.yml` 的「產生影片」步驟加上 `TTS_VOICE: zh-TW-YunJheNeural`，就會換成男聲。
- **改解讀文字**：句型都寫在 `diary.py` 的 `analyze()` 裡，可以直接修改。
- **本機預覽畫面**：執行 `python diary.py build --mock --offline`，會用模擬資料產生一支沒有聲音的影片。

## 四、可能遇到的狀況

- **某天的 Actions 顯示紅色失敗**：通常是期交所或證交所改了下載格式，或是暫時擋掉了海外連線（GitHub 的主機在國外）。
  打開失敗的那個步驟看錯誤訊息，把它貼給 Claude 就能協助修正。
- **一直被擋海外連線**：可以把 GitHub Actions 改成 self-hosted runner，在台灣任何一台常開的機器上執行，例如公司或診所的伺服器、NAS 上的 Docker。
- **排程被停用**：GitHub 會在 repo 超過 60 天沒有任何活動時，停用排程。
  這套程式每天都會 commit `history.csv`，正常情況下不會發生；萬一發生，到 Actions 分頁按 Enable 就能恢復。
