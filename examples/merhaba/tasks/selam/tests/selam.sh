# Teslim /workspace içindedir, bu klasör /tests olarak görünür.
[ "$(head -n 1 /workspace/selam.txt)" = "Merhaba Dünya" ] || {
    echo "selam.txt 'Merhaba Dünya' ile başlamıyor"
    exit 1
}
