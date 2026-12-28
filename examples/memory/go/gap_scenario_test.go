package shop

import ("fmt"; "os")

func GapSetup() any { return &Shop{stock: 1, safe: os.Getenv("SAFE") != ""} }
func GapA(w any)    { w.(*Shop).Sell() }
func GapObserve(w any) string { s := w.(*Shop); return fmt.Sprintf("stock %d sold %d", s.stock, s.sold) }
