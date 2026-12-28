package main

import (
	"bufio"
	"fmt"
	"net"
	"os"
	"strconv"
	"strings"
)

func main() {
	c, _ := net.Dial("tcp", "127.0.0.1:"+os.Getenv("PORT"))
	r := bufio.NewReader(c)
	fmt.Fprint(c, "GET stock\r\n")
	r.ReadString('\n')
	s, _ := r.ReadString('\n')
	n, _ := strconv.Atoi(strings.TrimSpace(s))
	fmt.Fprintf(c, "SET stock %d\r\n", n-1)
	r.ReadString('\n')
	fmt.Println("sold")
}
