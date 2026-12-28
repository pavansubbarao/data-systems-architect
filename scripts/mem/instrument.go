// Go: writes copies of a package's files with a gap before every statement, for `go build -overlay`.
// The project's own files are not changed. Used by mem_test.py.
package main

import (
	"encoding/json"
	"fmt"
	"go/ast"
	"go/parser"
	"go/token"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

const hook = `
import (
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"runtime"
	"strconv"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

var gapA, gapB atomic.Int64
var gapN, gapAt int
var gapLet func()
var gapInfo = map[string]interface{}{"hit": false, "late": false, "where": "", "steps": []interface{}{}}

func gapID() int64 {
	var b [64]byte
	id, _ := strconv.ParseInt(string(bytes.Fields(b[:runtime.Stack(b[:], false)])[1]), 10, 64)
	return id
}
func gapStep(who, kind, text, more string) {
	s := append(gapInfo["steps"].([]interface{}), map[string]string{"who": who, "kind": kind, "text": text, "more": more})
	if len(s) > 60 { s = s[len(s)-60:] }
	gapInfo["steps"] = s
}
func gapPoint(spot, code string) {
	if gapA.Load() == 0 || gapA.Load() != gapID() { return }
	if gapN == gapAt {
		gapN++
		gapInfo["hit"], gapInfo["where"] = true, spot+"  "+code
		gapStep("tool", "pause", "Worker A is stopped before: "+code, spot)
		gapLet()
		return
	}
	gapN++
	if gapInfo["hit"] == false { gapStep("A", "run", code, spot) }
}
func gapDo(f func(interface{}), w interface{}) (r []string) {
	defer func() { if e := recover(); e != nil { r = []string{"raised", fmt.Sprint(e)} } }()
	f(w)
	return []string{"ok", ""}
}
func TestGapScenario(t *testing.T) {
	w, res := GapSetup(), map[string]interface{}{}
	mode := os.Getenv("GAP_MODE")
	gapAt, _ = strconv.Atoi(os.Getenv("GAP_AT"))
	if mode == "pause" {
		block, _ := strconv.ParseFloat(os.Getenv("GAP_BLOCK"), 64)
		doneA, doneB, started := make(chan []string, 1), make(chan []string, 1), false
		gapLet = func() {
			started = true
			end := make(chan bool)
			go func() { r := gapDo(GapWorkerB, w); doneB <- r; close(end) }()
			select {
			case <-end: gapStep("B", "end", "runs from start to end", "")
			case <-time.After(time.Duration(block * float64(time.Second))): gapInfo["late"] = true; gapStep("B", "note", "Worker B waits for worker A", "")
			}
			gapStep("tool", "go", "Worker A goes on", "")
		}
		go func() { gapA.Store(gapID()); r := gapDo(GapA, w); gapA.Store(0); doneA <- r }()
		res["A"] = <-doneA
		if started { res["B"] = <-doneB }
		gapStep("A", "end", "finishes", "")
	} else {
		for _, x := range strings.Split(mode, " then ") {
			if x == "A" { res["A"] = gapDo(GapA, w) } else { res["B"] = gapDo(GapWorkerB, w) }
		}
	}
	res["state"] = GapObserve(w)
	o, _ := json.Marshal(res)
	gapInfo["outcome"] = string(o)
	g, _ := json.Marshal(gapInfo)
	fmt.Println("\nGAP " + string(g))
	os.Exit(0)
}
`

func main() {
	dir, scenario, tmp, overlay, trace := os.Args[1], os.Args[2], os.Args[3], os.Args[4], os.Args[5]
	files, _ := filepath.Glob(filepath.Join(dir, "*.go"))
	replace, pkg, hasB := map[string]string{}, "", false
	if src, err := os.ReadFile(scenario); err == nil { hasB = strings.Contains(string(src), "func GapB(") }
	for i, f := range files {
		src, err := os.ReadFile(f)
		if err != nil { panic(err) }
		set := token.NewFileSet()
		t, err := parser.ParseFile(set, f, src, parser.ParseComments)
		if err != nil { fmt.Fprintln(os.Stderr, err); os.Exit(1) }
		if f == scenario { pkg = t.Name.Name; continue }
		if strings.HasSuffix(f, "_test.go") || !strings.Contains(f, trace) { continue }
		lines, cuts := strings.Split(string(src), "\n"), map[int]string{}
		add := func(list []ast.Stmt) {
			for _, s := range list {
				if _, skip := s.(*ast.LabeledStmt); skip { continue }
				if _, skip := s.(*ast.CaseClause); skip { continue }
				if _, skip := s.(*ast.CommClause); skip { continue }
				p := set.Position(s.Pos())
				cuts[p.Offset] = fmt.Sprintf("gapPoint(%q, %q); ", fmt.Sprintf("%s:%d", filepath.Base(f), p.Line), strings.TrimSpace(lines[p.Line-1]))
			}
		}
		ast.Inspect(t, func(n ast.Node) bool {
			switch x := n.(type) {
			case *ast.BlockStmt: add(x.List)
			case *ast.CaseClause: add(x.Body)
			case *ast.CommClause: add(x.Body)
			}
			return true
		})
		var at []int
		for o := range cuts { at = append(at, o) }
		sort.Sort(sort.Reverse(sort.IntSlice(at)))
		out := string(src)
		for _, o := range at { out = out[:o] + cuts[o] + out[o:] }
		name := filepath.Join(tmp, fmt.Sprintf("file%d.go", i))
		os.WriteFile(name, []byte(out), 0o644)
		replace[f] = name
	}
	b := "GapA"
	if hasB { b = "GapB" }
	// gapPoint must live in a normal file, the test in a test file: both are virtual
	parts := strings.SplitN(hook, "func gapDo(", 2)
	head := parts[0]
	imports := head[:strings.Index(head, "var gapA")]
	body := head[strings.Index(head, "var gapA"):]
	normal := "package " + pkg + "\n\nimport (\n\t\"bytes\"\n\t\"runtime\"\n\t\"strconv\"\n\t\"sync/atomic\"\n)\n\n" + body
	test := "package " + pkg + "\n" + strings.NewReplacer("\t\"bytes\"\n", "", "\t\"runtime\"\n", "", "\t\"sync/atomic\"\n", "").Replace(imports) + "\nvar GapWorkerB = " + b + "\n\nfunc gapDo(" + parts[1]
	for n, s := range map[string]string{"zz_gap_hook.go": normal, "zz_gap_run_test.go": test} {
		os.WriteFile(filepath.Join(tmp, n), []byte(s), 0o644)
		replace[filepath.Join(dir, n)] = filepath.Join(tmp, n)
	}
	j, _ := json.Marshal(map[string]any{"Replace": replace})
	os.WriteFile(overlay, j, 0o644)
}
