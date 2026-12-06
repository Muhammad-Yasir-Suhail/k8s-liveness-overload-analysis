// pblproxy -- Component A as a sidecar, for applications we cannot change.
//
// The SUT exposes /livez itself (it calls progress.Begin/End around its own
// work). An off-the-shelf service such as the SockShop catalogue cannot do
// that, so this small reverse proxy sits in front of it inside the same Pod:
//
//	client -> Service -> :LISTEN (this proxy) -> 127.0.0.1:UPSTREAM (the app)
//
// Every proxied request is one unit of work for the progress tracker
// (Begin when it arrives, End(completed) when the app answers or the client
// gives up). /livez applies the same rule as in the SUT:
//
//	alive <=> nothing pending OR some request finished in the last W
//
// The proxy runs in its own container with its own CPU limit, so /livez is
// answered even when the app container is throttled by its CPU quota.
//
// /admin/exit lets the governor (Component B) restart the app: the proxy
// SIGKILLs the app process through the shared PID namespace and the kubelet
// restarts that container, which is the same action a liveness kill takes.
//
// Env: LISTEN (":8081"), UPSTREAM ("127.0.0.1:8080"), LIVENESS_WINDOW_MS
// (5000), KILL_MATCH (cmdline substring of the app process, "/app").
package main

import (
	"log"
	"net"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"syscall"
	"time"

	"g18/internal/progress"
)

func env(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}

type recorder struct {
	http.ResponseWriter
	code int
}

func (r *recorder) WriteHeader(c int) { r.code = c; r.ResponseWriter.WriteHeader(c) }

func killApp(match string) int {
	self := os.Getpid()
	n := 0
	dirs, _ := filepath.Glob("/proc/[0-9]*")
	for _, d := range dirs {
		pid, err := strconv.Atoi(filepath.Base(d))
		if err != nil || pid == self {
			continue
		}
		b, err := os.ReadFile(d + "/cmdline")
		if err != nil {
			continue
		}
		cmd := strings.ReplaceAll(string(b), "\x00", " ")
		if strings.Contains(cmd, match) && !strings.Contains(cmd, "pblproxy") {
			if syscall.Kill(pid, syscall.SIGKILL) == nil {
				log.Printf("PBL-KILL pid=%d cmd=%q", pid, cmd)
				n++
			}
		}
	}
	return n
}

func main() {
	log.SetFlags(log.LstdFlags | log.Lmicroseconds | log.LUTC)
	listen := env("LISTEN", ":8081")
	upstream := env("UPSTREAM", "127.0.0.1:8080")
	ms, _ := strconv.Atoi(env("LIVENESS_WINDOW_MS", "5000"))
	match := env("KILL_MATCH", "/app")
	tr := progress.New(time.Duration(ms) * time.Millisecond)

	target, _ := url.Parse("http://" + upstream)
	rp := httputil.NewSingleHostReverseProxy(target)
	rp.Transport = &http.Transport{
		DialContext:         (&net.Dialer{Timeout: 2 * time.Second}).DialContext,
		MaxIdleConns:        512,
		MaxIdleConnsPerHost: 512,
		IdleConnTimeout:     30 * time.Second,
	}
	rp.ErrorHandler = func(w http.ResponseWriter, r *http.Request, err error) {
		w.WriteHeader(http.StatusBadGateway)
	}

	mux := http.NewServeMux()
	mux.Handle("/livez", tr.Handler())
	mux.HandleFunc("/admin/exit", func(w http.ResponseWriter, r *http.Request) {
		n := killApp(match)
		log.Printf("PBL-EXIT requested, killed=%d", n)
		w.Write([]byte("ok\n"))
	})
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		tr.Begin()
		rec := &recorder{ResponseWriter: w, code: 200}
		rp.ServeHTTP(rec, r)
		// finished = the app produced a non-5xx answer and the client was
		// still there to get it; an abandoned request is not progress
		tr.End(rec.code < 500 && r.Context().Err() == nil)
	})
	log.Printf("PBL start listen=%s upstream=%s window=%dms", listen, upstream, ms)
	srv := &http.Server{Addr: listen, Handler: mux, ReadHeaderTimeout: 10 * time.Second}
	log.Fatal(srv.ListenAndServe())
}
