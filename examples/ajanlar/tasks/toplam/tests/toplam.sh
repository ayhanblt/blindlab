[ "$(tr -d '[:space:]' < /workspace/toplam.txt)" = "50" ] || {
    echo "toplam.txt içinde yalnızca 50 yok"
    exit 1
}
