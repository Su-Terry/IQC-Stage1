# Alpha Factory - WorldQuant BRAIN 自動化工廠
# 一鍵啟動和管理腳本

.PHONY: help start stop logs status restart harvest test clean setup

# 預設目標
help:
	@echo "🏭 Alpha Factory - WorldQuant BRAIN 自動化工廠"
	@echo ""
	@echo "📋 可用指令:"
	@echo "  start          - 啟動整座工廠 (docker-compose up --build -d)"
	@echo "  stop           - 停止工廠運作 (docker-compose down)"
	@echo "  restart        - 重啟工廠 (stop + start)"
	@echo "  logs           - 查看主控台日誌 (dispatcher 輸出)"
	@echo "  logs-all       - 查看所有服務日誌"
	@echo "  status         - 檢查工廠狀態"
	@echo "  diagnose       - 完整診斷工具 (疑難排解用)"
	@echo "  harvest        - 收割菁英 Alpha (執行收割腳本)"
	@echo "  harvest-info   - 查看資料庫統計資訊"
	@echo ""
	@echo "🧪 測試指令:"
	@echo "  test           - 執行所有測試"
	@echo "  test-api       - 測試 API 功能"
	@echo "  test-zmq       - 測試 ZeroMQ 通訊"
	@echo "  test-generator - 測試 Alpha 生成器"
	@echo ""
	@echo "🛠️  維護指令:"
	@echo "  setup          - 初始化環境 (安裝依賴)"
	@echo "  clean          - 清理暫存檔案和容器"
	@echo "  clean-db       - 清理資料庫 (需確認，刪除所有 Alpha 資料)"
	@echo "  clean-db-force - 強制清理資料庫 (無確認)"
	@echo "  build          - 只建構 Docker 映像檔"
	@echo ""
	@echo "📖 更多資訊請參考 CLAUDE.md"

# === 工廠控制指令 ===

start:
	@echo "🚀 啟動 Alpha Factory..."
	@echo "📦 建構並啟動所有服務..."
	@echo "🔥 火力全開模式: Dispatcher 將每 2 秒生成一個新 Alpha"
	docker-compose up --build -d
	@echo ""
	@echo "✅ Alpha Factory 已啟動並開始生成 Alpha!"
	@echo "💡 使用以下指令監控:"
	@echo "   make logs     - 查看主控台輸出 (應該會看到 Tasks sent 數字增加)"
	@echo "   make status   - 檢查服務狀態"
	@echo "   make harvest  - 收割高品質 Alpha"
	@echo ""
	@echo "🎯 預期行為:"
	@echo "   • Dispatcher 每 2 秒生成新 Alpha 並派發"
	@echo "   • 3 個 Workers 並發處理回測"
	@echo "   • 高品質 Alpha 自動存入資料庫"

stop:
	@echo "🛑 停止 Alpha Factory..."
	docker-compose down
	@echo "✅ Alpha Factory 已停止"

restart:
	@echo "🔄 重啟 Alpha Factory..."
	@$(MAKE) stop
	@sleep 2
	@$(MAKE) start

logs:
	@echo "📊 查看 Dispatcher 主控台日誌 (按 Ctrl+C 退出)..."
	@echo "🔍 關注以下指標:"
	@echo "   • Tasks sent: 應該每 2 秒增加 1"
	@echo "   • Results received: Worker 完成回測的數量"
	@echo "   • Alphas stored: fitness > 1.0 的高品質 Alpha"
	@echo ""
	docker-compose logs -f dispatcher

logs-all:
	@echo "📊 查看所有服務日誌 (按 Ctrl+C 退出)..."
	docker-compose logs -f

status:
	@echo "📋 Alpha Factory 狀態:"
	@docker-compose ps
	@echo ""
	@echo "💾 磁碟使用:"
	@du -sh data/ logs/ 2>/dev/null || echo "  目錄尚未建立"
	@echo ""
	@echo "🔍 快速診斷:"
	@echo "正在檢查 Dispatcher 是否在生成 Alpha..."
	@timeout 5 docker-compose logs --tail=10 dispatcher | grep -E "(Tasks sent|生成|generate)" || echo "  ⚠️  未檢測到 Alpha 生成活動"

diagnose:
	@echo "🔍 Alpha Factory 診斷工具"
	@echo "==============================="
	@echo "1. 容器狀態:"
	@docker-compose ps
	@echo ""
	@echo "2. 檢查 Dispatcher 最近 20 行日誌:"
	@docker-compose logs --tail=20 dispatcher
	@echo ""
	@echo "3. 檢查資料庫統計:"
	@$(MAKE) harvest-info

build:
	@echo "🔨 建構 Docker 映像檔..."
	docker-compose build

# === Alpha 收割指令 ===

harvest:
	@echo "🚜 啟動 Alpha 收割機..."
	@mkdir -p data
	uv run python scripts/harvest.py
	@echo ""
	@echo "💎 收割完成! 菁英 Alpha 已匯出到 data/elite_alphas.csv"

harvest-info:
	@echo "📊 查看資料庫統計資訊..."
	@mkdir -p data
	uv run python scripts/harvest.py --info-only

harvest-filter:
	@echo "🔍 使用自定義篩選條件收割 Alpha..."
	@echo "範例: make harvest-filter FITNESS=1.5 TURNOVER=0.2"
	@mkdir -p data
	uv run python scripts/harvest.py --fitness $(FITNESS) --turnover $(TURNOVER)

# === 測試指令 ===

test:
	@echo "🧪 執行所有測試..."
	uv run pytest tests/ -v
	@echo "✅ 所有測試完成"

test-api:
	@echo "🧪 測試 WorldQuant BRAIN API..."
	uv run python tests/test_api.py

test-zmq:
	@echo "🧪 測試 ZeroMQ 通訊層..."
	uv run python tests/test_zmq.py

test-generator:
	@echo "🧪 測試 Alpha 生成器..."
	uv run pytest tests/test_generator.py -v

# === 開發工具指令 ===

setup:
	@echo "🛠️  初始化開發環境..."
	@echo "檢查 uv 是否已安裝..."
	@command -v uv >/dev/null 2>&1 || { echo "❌ 請先安裝 uv: pip install uv"; exit 1; }
	@echo "安裝 Python 依賴..."
	uv sync
	@echo "建立必要目錄..."
	@mkdir -p data logs scripts
	@echo "✅ 環境初始化完成"

clean:
	@echo "🧹 清理暫存檔案..."
	@echo "移除 Python 快取..."
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	@echo "清理 Docker 容器和映像檔..."
	docker-compose down --rmi local --volumes --remove-orphans 2>/dev/null || true
	@echo "清理測試檔案..."
	rm -f /tmp/test_alpha_factory.db 2>/dev/null || true
	@echo "✅ 清理完成"

clean-db:
	@echo "🗑️  清理資料庫檔案..."
	@echo "⚠️  警告: 這將刪除所有儲存的 Alpha 資料!"
	@read -p "確定要繼續嗎? [y/N]: " confirm && [ "$$confirm" = "y" ] || { echo "❌ 已取消"; exit 1; }
	@echo "刪除本地資料庫檔案..."
	rm -f data/alpha_results.db 2>/dev/null || true
	@echo "刪除備份和日誌檔案..."
	rm -f data/*.db-* 2>/dev/null || true
	rm -f logs/*.log 2>/dev/null || true
	@echo "清理 Docker volume 中的資料庫..."
	docker-compose down 2>/dev/null || true
	docker volume rm iqc-stage1_data 2>/dev/null || echo "  Docker volume 不存在或已清理"
	@echo "重建資料庫目錄..."
	mkdir -p data logs
	@echo "✅ 資料庫清理完成！下次啟動將使用全新的資料庫"

clean-db-force:
	@echo "🗑️  強制清理資料庫檔案 (無確認)..."
	@echo "刪除本地資料庫檔案..."
	rm -f data/alpha_results.db 2>/dev/null || true
	@echo "刪除備份和日誌檔案..."
	rm -f data/*.db-* 2>/dev/null || true
	rm -f logs/*.log 2>/dev/null || true
	@echo "清理 Docker volume..."
	docker-compose down 2>/dev/null || true
	docker volume rm iqc-stage1_data 2>/dev/null || echo "  Docker volume 不存在或已清理"
	@echo "重建資料庫目錄..."
	mkdir -p data logs
	@echo "✅ 資料庫強制清理完成！"

# === 進階指令 ===

demo:
	@echo "🎬 執行 Alpha Factory 演示..."
	@echo "1. 啟動測試模式 Dispatcher..."
	@mkdir -p data
	uv run python src/dispatcher/main.py --sample &
	@sleep 3
	@echo "2. 啟動一個 Worker..."
	uv run python src/worker/main.py &
	@sleep 5
	@echo "3. 檢查結果..."
	@$(MAKE) harvest-info
	@echo "4. 停止演示..."
	@pkill -f "python src/" 2>/dev/null || true
	@echo "✅ 演示完成"

dev-dispatcher:
	@echo "🚀 啟動開發模式 Dispatcher (持續生成 Alpha)..."
	@mkdir -p data logs
	uv run python src/dispatcher/main.py --continuous --generation-interval 3.0

dev-worker:
	@echo "👷 啟動開發模式 Worker..."
	uv run python src/worker/main.py

lint:
	@echo "🔍 程式碼品質檢查..."
	@command -v black >/dev/null 2>&1 && black --check src/ tests/ scripts/ || echo "⚠️ black 未安裝"
	@command -v isort >/dev/null 2>&1 && isort --check-only src/ tests/ scripts/ || echo "⚠️ isort 未安裝"
	@command -v mypy >/dev/null 2>&1 && mypy src/ || echo "⚠️ mypy 未安裝"

format:
	@echo "✨ 格式化程式碼..."
	@command -v black >/dev/null 2>&1 && black src/ tests/ scripts/ || echo "⚠️ black 未安裝"
	@command -v isort >/dev/null 2>&1 && isort src/ tests/ scripts/ || echo "⚠️ isort 未安裝"

# === 監控指令 ===

monitor:
	@echo "📊 啟動 Alpha Factory 監控面板..."
	@echo "=== 服務狀態 ==="
	@$(MAKE) status
	@echo ""
	@echo "=== 即時日誌 (按 Ctrl+C 停止) ==="
	@$(MAKE) logs

# === 變數設置 ===
FITNESS ?= 1.0
TURNOVER ?= 0.3
OUTPUT ?= data/elite_alphas.csv