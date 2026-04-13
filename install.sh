#!/data/data/com.termux/files/usr/bin/bash
# SanClaw installer for Termux

INSTALL_DIR="$HOME/sanclaw"
BIN_DIR="$HOME/.local/bin"

echo "🐾 Installing SanClaw..."

# Dependencies
pip install requests --quiet

# Bin dir
mkdir -p "$BIN_DIR"

# sanclaw-groq
cat > "$BIN_DIR/sanclaw-groq" << 'EOF'
#!/data/data/com.termux/files/usr/bin/bash
cd "$HOME/sanclaw" && python sanclaw.py groq
EOF

# sanclaw-local
cat > "$BIN_DIR/sanclaw-local" << 'EOF'
#!/data/data/com.termux/files/usr/bin/bash
cd "$HOME/sanclaw" && python sanclaw.py local
EOF

chmod +x "$BIN_DIR/sanclaw-groq" "$BIN_DIR/sanclaw-local"

# PATH
if ! echo "$PATH" | grep -q "$HOME/.local/bin"; then
    echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
    echo "✅ Added ~/.local/bin to PATH (restart shell or: source ~/.bashrc)"
fi

echo ""
echo "✅ SanClaw installed!"
echo "   Run: sanclaw-groq"
echo "   Run: sanclaw-local"
echo ""
echo "📝 Edit ~/sanclaw/config.json to set your Groq API key."
