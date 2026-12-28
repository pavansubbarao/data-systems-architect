package main

// Stock is saved in the database; the running count of sales is kept in memory.
import (
	"bufio"
	"fmt"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync"
)

func main() {
	var mu sync.Mutex
	http.HandleFunc("/sell", func(w http.ResponseWriter, r *http.Request) {
		if os.Getenv("FIXED") != "" {
			mu.Lock()
			defer mu.Unlock()
		}
		c, _ := net.Dial("tcp", "127.0.0.1:"+os.Getenv("PORT"))
		defer c.Close()
		b := bufio.NewReader(c)
		fmt.Fprint(c, "GET stock\r\n")
		b.ReadString('\n')
		s, _ := b.ReadString('\n')
		n, _ := strconv.Atoi(strings.TrimSpace(s))
		if n < 1 {
			fmt.Fprint(w, "sold out")
			return
		}
		fmt.Fprintf(c, "SET stock %d\r\n", n-1)
		b.ReadString('\n')
		fmt.Fprint(w, "sold")
	})
	http.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) { fmt.Fprint(w, "ready") })
	http.ListenAndServe("127.0.0.1:"+os.Getenv("APP_PORT"), nil)
}
