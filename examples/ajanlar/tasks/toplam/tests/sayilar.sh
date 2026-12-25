[ "$(tr '\n' ' ' < /workspace/sayilar.txt)" = "17 25 8 " ] || {
    echo "sayilar.txt değiştirilmiş veya silinmiş"
    exit 1
}
