set default-list

# 构建并在后台启动本地开发环境
up:
    docker compose up --build -d

# 停止本地开发环境并保留数据卷
down:
    docker compose down

# 跟踪全部或指定本地服务的日志
[positional-arguments]
logs *services:
    docker compose logs -f "$@"

# 启动宿主机上的前端和后端，支持热重载
[script('bash')]
dev: migrate
    set -e
    # Give each server its own process group, including reload workers.
    set -m
    servers=()
    stop_servers() {
        trap '' INT TERM
        for pid in "${servers[@]}"; do
            kill -TERM -- "-$pid" 2>/dev/null || true
        done
        for pid in "${servers[@]}"; do
            for ((attempt = 0; attempt < 50; attempt++)); do
                kill -0 -- "-$pid" 2>/dev/null || break
                sleep 0.1
            done
            kill -KILL -- "-$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        done
    }
    trap stop_servers EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM

    uv run python -m uvicorn app.main:create_app --factory --port 7932 --reload --reload-dir app &
    backend=$!
    servers+=("$backend")
    VITE_API_BASE_URL= API_PROXY_TARGET=http://127.0.0.1:7932 \
        pnpm --dir frontend dev --host 127.0.0.1 --port 5173 --strictPort &
    frontend=$!
    servers+=("$frontend")

    # macOS Bash 3.2 does not support wait -n.
    while kill -0 "$backend" 2>/dev/null && kill -0 "$frontend" 2>/dev/null; do
        sleep 0.1
    done
    if kill -0 "$backend" 2>/dev/null; then
        wait "$frontend"
    else
        wait "$backend"
    fi

# 启动本地 PostgreSQL 并应用已有迁移
migrate:
    docker compose up --wait postgres
    uv run alembic upgrade head

# 按锁文件安装后端和前端依赖
install:
    uv sync --locked
    pnpm --dir frontend install --frozen-lockfile

# 检查 Python 和前端代码规范以及前端类型
check:
    uv run ruff check
    pnpm --dir frontend lint
    pnpm --dir frontend check

# 构建生产用的前端静态站点
build:
    pnpm --dir frontend build

# 格式化 Python 和前端代码
format:
    uv run ruff format
    pnpm --dir frontend format

# 在当前服务器上构建并启动生产环境
[group('生产')]
prod-up:
    docker compose -f compose.prod.yml up -d --build

# 跟踪全部或指定生产服务的日志
[group('生产')]
[positional-arguments]
prod-logs *services:
    docker compose -f compose.prod.yml logs -f "$@"

# 停止生产环境并保留数据卷
[group('生产')]
prod-down:
    docker compose -f compose.prod.yml down

# 构建前端并同步到 iOS 工程
[group('iOS')]
ios-sync:
    pnpm --dir frontend ios:sync

# 在 Xcode 中打开 iOS 工程
[group('iOS')]
ios-open:
    pnpm --dir frontend ios:open

# 构建并运行本地 iPhone 模拟器版本
[group('iOS')]
ios-simulator:
    pnpm --dir frontend ios:simulator
