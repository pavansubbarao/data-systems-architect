exec 3<>/dev/tcp/127.0.0.1/$PORT
printf 'GET stock\r\n' >&3; read -r _ <&3; read -r n <&3; n=${n%$'\r'}
printf 'SET stock %d\r\n' $((n-1)) >&3; read -r _ <&3; echo sold
