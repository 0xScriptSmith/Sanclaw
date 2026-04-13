#!/data/data/com.termux/files/usr/bin/bash
# SanClaw - Local Model Launcher
# Starts llama.cpp server with your Gemma model

BINARY="$HOME/llama.cpp/build/bin/llama-server"
MODEL="/sdcard/DCIM/ai-agent-sandbox/Agent/gemma-4-E2B-it-Q4_K_M.gguf"
PORT=8080
CTX=4096       # context window size
THREADS=4      # CPU threads (safe for most Android devices)
GPU_LAYERS=0   # 0 = CPU only (safe default for Termux)

# ── Colors ──────────────────────────────────
CYAN="\033[96m"
GREEN="\033[92m"
YELLOW="\033[93m"
RED="\033[91m"
GRAY="\033[90m"
RESET="\033[0m"

echo ""
echo -e "${CYAN}🐾 SanClaw — Local Model Launcher${RESET}"
echo -e "${GRAY}────────────────────────────────────${RESET}"
echo -e "  Binary : $BINARY"
echo -e "  Model  : $(basename $MODEL)"
echo -e "  Port   : $PORT"
echo -e "  Threads: $THREADS"
echo -e "  GPU    : $GPU_LAYERS layers (CPU-only mode)"
echo -e "${GRAY}────────────────────────────────────${RESET}"

# ── Checks ──────────────────────────────────

# Check binary exists
if [ ! -f "$BINARY" ]; then
    echo -e "${RED}❌ llama-server not found at:${RESET}"
    echo -e "   $BINARY"
    echo -e "${YELLOW}   Build it: cd ~/llama.cpp && cmake -B build && cmake --build build${RESET}"
    exit 1
fi

# Check model exists
if [ ! -f "$MODEL" ]; then
    echo -e "${RED}❌ Model file not found at:${RESET}"
    echo -e "   $MODEL"
    exit 1
fi

# Check if port already in use
if lsof -i :$PORT > /dev/null 2>&1; then
    echo -e "${YELLOW}⚠️  Port $PORT already in use.${RESET}"
    echo -e "   Is llama-server already running?"
    echo -e "   Kill it: pkill llama-server"
    echo ""
    read -p "   Kill existing and restart? [y/N]: " KILL
    if [ "$KILL" = "y" ] || [ "$KILL" = "Y" ]; then
        pkill llama-server
        sleep 1
        echo -e "${GREEN}   Killed. Restarting...${RESET}"
    else
        echo -e "${YELLOW}   Keeping existing server. Try: sanclaw-local${RESET}"
        exit 0
    fi
fi

# ── Launch ──────────────────────────────────
echo ""
echo -e "${GREEN}🚀 Starting llama-server...${RESET}"
echo -e "${GRAY}   (Press Ctrl+C to stop the server)${RESET}"
echo ""

"$BINARY" \
    --model "$MODEL" \
    --port $PORT \
    --ctx-size $CTX \
    --threads $THREADS \
    --n-gpu-layers $GPU_LAYERS \
    --host 127.0.0.1 \
    --log-disable

# If server exits
echo ""
echo -e "${YELLOW}⚠️  Server stopped.${RESET}"
